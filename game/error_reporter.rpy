# game/error_reporter.rpy
# Universal error handler with HTTP reporting for Ren'Py games.
# https://github.com/YOUR_USERNAME/renpy-error-reporter

init -1 python:
    import os
    import json
    import datetime
    import platform as _platform
    import base64
    import pickle
    import urllib.request
    import urllib.error

    # === CONFIGURATION ===

    # Endpoint to send error reports to
    ERROR_REPORT_ENDPOINT = "http://127.0.0.1:8000/renpy-error"

    # Include save data dump in reports
    ERROR_REPORT_INCLUDE_SAVE_DATA = True

    # Send reports in developer mode (config.developer == True)
    ERROR_REPORT_SEND_IN_DEV = True

    # Enable debug output to console
    ERROR_REPORT_DEBUG = False

    # Server config (fetched at runtime)
    _er_server_config = None

    # === HELPER FUNCTIONS ===

    def _er_log(msg):
        """Debug logging."""
        if ERROR_REPORT_DEBUG:
            print("[ERROR_REPORTER] " + str(msg))

    def _er_fetch_server_config():
        """
        Fetch configuration from server.
        Returns config dict or None if server unavailable.
        """
        global _er_server_config

        config_url = ERROR_REPORT_ENDPOINT + "/config"
        _er_log("Fetching server config from " + config_url)

        try:
            req = urllib.request.Request(config_url, method="GET")
            resp = urllib.request.urlopen(req, timeout=3)
            data = resp.read().decode("utf-8")
            _er_server_config = json.loads(data)
            _er_log("Server config: " + str(_er_server_config))
            return _er_server_config
        except Exception as e:
            _er_log("Server unavailable: " + repr(e))
            _er_server_config = None
            return None

    def _er_get_max_text_size():
        """Get max text size from server config or use default."""
        if _er_server_config and "max_text_size" in _er_server_config:
            return _er_server_config["max_text_size"]
        return 200 * 1024  # Default fallback

    def _er_show_confirm(message):
        """Shows confirmation dialog. Returns True/False."""
        try:
            def ask():
                return renpy.call_screen("confirm",
                    message=message,
                    yes_action=Return(True),
                    no_action=Return(False)
                )
            return renpy.invoke_in_new_context(ask)
        except Exception as e:
            _er_log(f"confirm failed: {e}")
            return True  # Send by default

    def _er_show_info(message):
        """Shows info dialog (OK button only)."""
        try:
            def show():
                renpy.call_screen("confirm",
                    message=message,
                    yes_action=Return(True),
                    no_action=None
                )
            renpy.invoke_in_new_context(show)
        except Exception as e:
            _er_log(f"info dialog failed: {e}")
            # Fallback to Windows API
            try:
                import ctypes
                if hasattr(ctypes, 'windll'):
                    ctypes.windll.user32.MessageBoxW(0, message, "Error Report", 0x40 | 0x40000)
                    return
            except:
                pass
            print(f"[ERROR_REPORTER] {message}")

    def _er_safe_read_text(path, max_size=None):
        """Safely read text file with size limit."""
        if not path:
            return None
        if max_size is None:
            max_size = _er_get_max_text_size()
        try:
            with open(path, "rb") as f:
                data = f.read(max_size)
        except Exception:
            return None

        for enc in ("utf-8", "cp1251", "latin-1"):
            try:
                return data.decode(enc, errors="replace")
            except Exception:
                pass
        return data.decode("utf-8", errors="replace")

    def _er_collect_log():
        """Collect Ren'Py log file content."""
        try:
            log_name = config.log
        except Exception:
            log_name = None

        if not log_name:
            return None

        try:
            log_path = os.path.join(config.basedir, log_name)
        except Exception:
            log_path = log_name

        return _er_safe_read_text(log_path)

    def _er_collect_game_state():
        """Force save the game and collect current state."""
        if not ERROR_REPORT_INCLUDE_SAVE_DATA:
            return None

        state = {}
        save_slot = "_error_report"

        # Force save
        try:
            _er_log("Attempting to force save...")
            renpy.save(save_slot)
            _er_log(f"Saved to slot: {save_slot}")
        except Exception as e:
            _er_log(f"renpy.save() failed: {e}")
            try:
                renpy.loadsave.save(save_slot)
                _er_log("renpy.loadsave.save() succeeded")
            except Exception as e2:
                _er_log(f"renpy.loadsave.save() also failed: {e2}")

        # Read the saved file
        savedir = getattr(config, "savedir", None)
        if savedir:
            try:
                all_files = os.listdir(savedir)
                for fname in all_files:
                    if fname.startswith(save_slot) and fname.endswith('.save'):
                        save_path = os.path.join(savedir, fname)
                        _er_log(f"Reading save: {save_path}")
                        with open(save_path, "rb") as f:
                            raw = f.read()
                        state["save_b64"] = base64.b64encode(raw).decode("ascii")
                        state["save_size"] = len(raw)
                        _er_log(f"Save read: {len(raw)} bytes")
                        break
            except Exception as e:
                _er_log(f"Error reading save: {e}")

        # Collect store variables
        try:
            store_dict = {}
            for name in dir(renpy.store):
                if name.startswith('_'):
                    continue
                try:
                    val = getattr(renpy.store, name)
                    if callable(val) or isinstance(val, type) or type(val).__name__ == 'module':
                        continue
                    json.dumps(val)
                    store_dict[name] = val
                except:
                    try:
                        store_dict[name] = repr(val)[:500]
                    except:
                        pass
            state["store"] = store_dict
            _er_log(f"Collected {len(store_dict)} store variables")
        except Exception as e:
            _er_log(f"Error collecting store: {e}")

        # Current label/node
        try:
            ctx = renpy.game.context()
            if ctx and ctx.current:
                state["current_node"] = ctx.current
        except Exception as e:
            _er_log(f"Error getting context: {e}")

        if not state:
            return None

        return state

    def _er_build_payload(short_tb, full_tb, tb_file):
        """Build JSON payload for sending."""
        _er_log("build_payload: starting")

        try:
            renpy_ver = renpy.version_only
        except Exception:
            renpy_ver = getattr(renpy, "version", "unknown")

        _er_log("build_payload: renpy_ver = " + str(renpy_ver))

        meta = {
            "game_name": getattr(config, "name", None),
            "game_version": getattr(config, "version", None),
            "renpy_version": renpy_ver,
            "developer_mode": bool(getattr(config, "developer", False)),
            "timestamp_utc": datetime.datetime.utcnow().isoformat() + "Z",
            "platform": {
                "system": _platform.system(),
                "release": _platform.release(),
                "version": _platform.version(),
                "machine": _platform.machine(),
                "python": _platform.python_version(),
            },
        }

        _er_log("build_payload: reading tb_file")
        tb_file_text = _er_safe_read_text(tb_file)
        _er_log("build_payload: collecting game_state")
        game_state = _er_collect_game_state()
        _er_log("build_payload: collecting log")
        log_text = _er_collect_log()
        _er_log("build_payload: building payload")

        payload = {
            "type": "renpy_error",
            "meta": meta,
            "traceback": {
                "short": short_tb,
                "full": full_tb,
                "file_text": tb_file_text,
                "source": "config.exception_handler",
            },
            "log": log_text,
            "game_state": game_state,
        }

        _er_log("build_payload: done!")
        return payload

    def _er_send_payload(payload):
        """Send POST JSON to ERROR_REPORT_ENDPOINT. Returns server message or None."""
        _er_log("Preparing to send to " + ERROR_REPORT_ENDPOINT)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        _er_log("Payload size: " + str(len(data)) + " bytes")

        req = urllib.request.Request(
            ERROR_REPORT_ENDPOINT,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            resp = urllib.request.urlopen(req, timeout=5)
            _er_log("Sent successfully! Response: " + str(resp.status))

            try:
                resp_data = resp.read().decode("utf-8")
                resp_json = json.loads(resp_data)
                message = resp_json.get("message", "Error report sent.")
                _er_log("Server message: " + message)
                return message
            except:
                return "Error report sent."
        except Exception as e:
            _er_log("SEND ERROR: " + repr(e))
            return None

    # === MAIN HANDLER ===

    def _er_exception_handler(short_tb, full_tb, tb_file):
        """
        Exception handler for config.exception_handler.
        Signature: short traceback, full traceback, traceback file path.
        """
        _er_log("=== EXCEPTION HANDLER CALLED ===")
        _er_log("short_tb: " + str(short_tb)[:200])
        _er_log("tb_file: " + str(tb_file))

        is_dev = getattr(config, "developer", False)
        _er_log("Developer mode: " + str(is_dev) + ", Send in dev: " + str(ERROR_REPORT_SEND_IN_DEV))

        if is_dev and not ERROR_REPORT_SEND_IN_DEV:
            _er_log("Skipping send (dev mode)")
            return False

        # Check server availability and get config
        server_config = _er_fetch_server_config()
        if server_config is None:
            _er_log("Server unavailable - not offering to send report")
            return False

        # Ask for permission
        if not _er_show_confirm("An error occurred.\n\nSend report to developer?"):
            _er_log("User declined to send report")
            return False

        server_message = None
        try:
            _er_log("Collecting payload...")
            payload = _er_build_payload(short_tb, full_tb, tb_file)
            _er_log("Payload ready, sending...")
            server_message = _er_send_payload(payload)
        except Exception as e:
            _er_log("EXCEPTION in handler: " + repr(e))
            import traceback
            _er_log(traceback.format_exc())
            server_message = "Failed to send error report."

        # Show server response
        if server_message:
            _er_show_info(server_message)

        _er_log("=== HANDLER FINISHED ===")
        return False

    # Register handler
    _er_log("Registering exception handler...")
    config.exception_handler = _er_exception_handler
    _er_log("Exception handler registered!")
