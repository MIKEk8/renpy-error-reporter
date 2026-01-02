#!/usr/bin/env python3
"""
Error Report Server for Ren'Py games.
Receives error reports from error_reporter.rpy and saves them to disk.

Usage: python server.py
Endpoint: POST http://127.0.0.1:8000/renpy-error
"""

import json
import os
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler

HOST = "127.0.0.1"
PORT = 8000
REPORTS_DIR = "reports"


class ReportHandler(BaseHTTPRequestHandler):
    # Server configuration (sent to clients)
    MAX_PAYLOAD_SIZE = 500 * 1024  # 500 KB max report size
    MAX_TEXT_SIZE = 200 * 1024     # 200 KB max for logs/traceback

    def do_GET(self):
        """Return server configuration for clients."""
        if self.path != "/renpy-error/config":
            self.send_error(404, "Not Found")
            return

        config = {
            "status": "ok",
            "max_payload_size": self.MAX_PAYLOAD_SIZE,
            "max_text_size": self.MAX_TEXT_SIZE,
        }

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(config).encode("utf-8"))

    def do_POST(self):
        if self.path != "/renpy-error":
            self.send_error(404, "Not Found")
            return

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            self.send_error(400, "Empty body")
            return

        if content_length > self.MAX_PAYLOAD_SIZE:
            self.send_error(413, f"Payload too large. Max: {self.MAX_PAYLOAD_SIZE} bytes")
            return

        body = self.rfile.read(content_length)

        try:
            report = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as e:
            self.send_error(400, f"Invalid JSON: {e}")
            return

        # Save report
        filename = self._save_report(report)

        # Print to console
        self._print_report(report, filename)

        # Response to client with user message
        response = {
            "status": "ok",
            "file": filename,
            "message": "Error report sent to developer. Thank you!",
            # You can customize the response:
            # "message": "This is a known issue. Fix in progress: https://...",
        }
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode("utf-8"))

    def _save_report(self, report):
        import uuid
        import base64

        os.makedirs(REPORTS_DIR, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = uuid.uuid4().hex[:8]
        base_name = f"{timestamp}_{unique_id}"

        report_filename = f"{REPORTS_DIR}/{base_name}_report.json"
        save_filename = f"{REPORTS_DIR}/{base_name}_save.save"

        # Extract and save .save file separately
        game_state = report.get("game_state")
        if game_state and game_state.get("save_b64"):
            try:
                save_data = base64.b64decode(game_state["save_b64"])
                with open(save_filename, "wb") as f:
                    f.write(save_data)
                print(f"Save file saved: {save_filename} ({len(save_data)} bytes)")
            except Exception as e:
                print(f"Error saving save file: {e}")

        with open(report_filename, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        return report_filename

    def _print_report(self, report, filename):
        meta = report.get("meta", {})
        tb = report.get("traceback", {})

        print("\n" + "=" * 60)
        print("NEW ERROR REPORT")
        print("=" * 60)
        print(f"File: {filename}")
        print(f"Game: {meta.get('game_name')} v{meta.get('game_version')}")
        print(f"Ren'Py: {meta.get('renpy_version')}")
        print(f"Time (UTC): {meta.get('timestamp_utc')}")
        print(f"Dev mode: {meta.get('developer_mode')}")

        platform = meta.get("platform", {})
        print(f"Platform: {platform.get('system')} {platform.get('release')}")
        print(f"Python: {platform.get('python')}")

        print("\n--- TRACEBACK (short) ---")
        print(tb.get("short", "N/A"))

        if tb.get("full"):
            print("\n--- TRACEBACK (full) ---")
            full = tb["full"]
            if len(full) > 2000:
                print(full[:2000] + "\n... (truncated)")
            else:
                print(full)

        game_state = report.get("game_state")
        if game_state:
            print(f"\n--- GAME STATE ---")
            if "save_size" in game_state:
                print(f"Save data: {game_state['save_size']} bytes")
            if "current_node" in game_state:
                print(f"Current node: {game_state['current_node']}")
            if "store" in game_state:
                store = game_state["store"]
                print(f"Store variables ({len(store)}):")
                for k, v in list(store.items())[:10]:
                    print(f"  {k} = {repr(v)[:100]}")

        print("=" * 60 + "\n")

    def log_message(self, format, *args):
        # Quiet logging (errors only)
        pass


def main():
    server = HTTPServer((HOST, PORT), ReportHandler)
    print(f"Server started: http://{HOST}:{PORT}")
    print(f"Endpoint: POST http://{HOST}:{PORT}/renpy-error")
    print(f"Reports saved to: {REPORTS_DIR}/")
    print("Press Ctrl+C to stop\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped")
        server.shutdown()


if __name__ == "__main__":
    main()
