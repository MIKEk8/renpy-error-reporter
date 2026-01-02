# Ren'Py Error Reporter

Automatic error reporting system for Ren'Py games. Captures exceptions, collects game state, and sends detailed reports to your server.

## Features

- **Automatic error capture** via `config.exception_handler`
- **User consent dialog** before sending reports
- **Complete game state** including save data that can be loaded to reproduce the error
- **Store variables** snapshot at the moment of error
- **Full traceback** with file paths and line numbers
- **Platform information** (OS, Python version, Ren'Py version)
- **Game log** contents
- **Server response** displayed to user (can include links to issue tracker)
- **Cross-platform** dialogs with Windows API fallback

## Installation

### Game Side (Ren'Py)

1. Copy `game/error_reporter.rpy` to your game's `game/` folder
2. Edit the configuration at the top of the file:

```python
# Your server endpoint
ERROR_REPORT_ENDPOINT = "http://your-server.com/renpy-error"

# Include save data in reports (can be large)
ERROR_REPORT_INCLUDE_SAVE_DATA = True

# Send reports even in developer mode
ERROR_REPORT_SEND_IN_DEV = True

# Enable debug logging
ERROR_REPORT_DEBUG = False
```

### Server Side

1. Run the included server:
```bash
python server.py
```

Or integrate the endpoint into your existing backend. The server receives POST requests with JSON body.

## Report Format

```json
{
  "type": "renpy_error",
  "meta": {
    "game_name": "Your Game",
    "game_version": "1.0",
    "renpy_version": "8.4.1",
    "developer_mode": false,
    "timestamp_utc": "2026-01-02T12:00:00Z",
    "platform": {
      "system": "Windows",
      "release": "10",
      "python": "3.12.7"
    }
  },
  "traceback": {
    "short": "...",
    "full": "...",
    "file_text": "..."
  },
  "log": "...",
  "game_state": {
    "save_b64": "base64-encoded .save file",
    "save_size": 16000,
    "current_node": ["game/script.rpy", 12345, 1],
    "store": {
      "player_name": "Alice",
      "score": 100
    }
  }
}
```

## Server Configuration

Before showing the confirmation dialog, the client fetches server configuration:

```
GET /renpy-error/config
```

Response:
```json
{
  "status": "ok",
  "max_payload_size": 512000,
  "max_text_size": 204800
}
```

If the server is unavailable, the user won't be prompted to send a report (logged silently).

The server also validates payload size and rejects oversized reports (HTTP 413).

## Server Response

The server can return a custom message to display to the user:

```json
{
  "status": "ok",
  "message": "Error report sent. Thank you!"
}
```

You can customize this to show issue tracker links:

```json
{
  "message": "Known issue. Track progress: https://github.com/you/game/issues/42"
}
```

## File Structure

Reports are saved with matching timestamps:
```
reports/
  20260102_120000_a1b2c3d4_report.json  # Full report
  20260102_120000_a1b2c3d4_save.save    # Extracted save file
```

The `.save` file can be copied to the game's save directory to reproduce the exact game state at the moment of the error.

## How It Works

1. When an exception occurs, the handler intercepts it
2. Client checks server availability (`GET /renpy-error/config`)
3. If server unavailable: skip silently, show standard error screen
4. If server available: user sees confirmation dialog
5. If confirmed:
   - Game state is force-saved to a temporary slot
   - Report is assembled with traceback, save data, and metadata (respecting server limits)
   - Report is sent to your server
   - Server response is displayed to user
6. Standard Ren'Py error screen is shown

## Configuration Options

### Client (error_reporter.rpy)

| Variable | Default | Description |
|----------|---------|-------------|
| `ERROR_REPORT_ENDPOINT` | `http://127.0.0.1:8000/renpy-error` | Server URL |
| `ERROR_REPORT_INCLUDE_SAVE_DATA` | `True` | Include save file in report |
| `ERROR_REPORT_SEND_IN_DEV` | `True` | Send reports in developer mode |
| `ERROR_REPORT_DEBUG` | `False` | Print debug info to console |

### Server (server.py)

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_PAYLOAD_SIZE` | `512000` | Max total report size (bytes) |
| `MAX_TEXT_SIZE` | `204800` | Max size for logs/traceback (bytes) |

## Requirements

- Ren'Py 8.0+
- Python 3.8+ (for server)

## License

MIT License
