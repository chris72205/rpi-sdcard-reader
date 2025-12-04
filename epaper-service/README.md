# E-Paper Display Service

Python service for controlling the Waveshare 2.7" e-Paper HAT.

## Features

- **Standalone operation** - Works without Go app, shows system info
- **Unix socket server** - Receives status updates from Go app
- **Mock mode** - Runs without physical display (saves PNG files)
- **Periodic updates** - Updates display every 5 minutes when idle
- **Configurable refresh** - 45 seconds during transfers, 5 min idle

## Files

- `epaper_server.py` - Main service (Unix socket server)
- `display_renderer.py` - E-Paper rendering logic
- `button_handler.py` - Button event handling (stub)
- `protocol.py` - Message protocol definitions
- `test_display.py` - Test script for sending messages
- `requirements.txt` - Python dependencies

## Installation

### On Raspberry Pi

```bash
# Install dependencies
sudo apt-get install python3-pip python3-pil python3-numpy

# Install Python packages (includes waveshare-epd from PyPI)
cd epaper-service
pip3 install --break-system-packages -r requirements.txt
```

### On Development Machine (Mock Mode)

```bash
# Install Pillow for image generation
pip3 install Pillow

# Service will run in mock mode and save PNG files
```

## Running

### Standalone Mode

```bash
# Start service
sudo python3 epaper_server.py

# Or run as systemd service
sudo systemctl start epaper-display
```

The service will:
- Show current time (updates every 5 minutes)
- Show IP address
- Show SSD space
- Show network status
- Show "Idle" operation

### Mock Mode (Development)

If Waveshare library is not available, service runs in mock mode:
- Display images saved to `/tmp/epaper-display/`
- View images: `open /tmp/epaper-display/latest.png` (macOS)
- View images: `xdg-open /tmp/epaper-display/latest.png` (Linux)

## Testing

```bash
# Run test script (sends various status messages)
python3 test_display.py
```

Tests include:
- Idle status
- Copying with progress bar
- Waiting for network
- Syncing to NAS
- Error status
- Complete status

### Manual Testing

Send a custom message:

```bash
echo '{"type":"status_update","data":{"operation":"Test","ip_address":"192.168.1.100"}}' | \
  nc -U /var/run/epaper-display.sock
```

## Display Layout

```
┌────────────────────────────────────────────────────┐
│ 15:45:30                        192.168.1.150      │ ← Time + IP
├────────────────────────────────────────────────────┤
│                                                    │
│ Status: Copying files                              │ ← Operation
│ SD: TrailCam-1 → SSD                               │ ← Detail
│                                                    │
│ 145/320 files                                      │ ← Progress
│ ████████████░░░░░░░░░░░  45%                       │ ← Bar
│ 2.0 GB / 4.5 GB                                    │ ← Bytes
│                                                    │
│ SSD: 234.5 GB free                                 │ ← SSD space
│                                                    │
│ Network: WiFi: HomeNetwork-5G                      │ ← Network
└────────────────────────────────────────────────────┘
```

## Message Protocol

### Status Update Message

```json
{
  "type": "status_update",
  "timestamp": "2025-12-03T15:45:30Z",
  "data": {
    "time": "15:45:30",
    "operation": "Copying files",
    "operation_detail": "SD: TrailCam-1 → SSD",
    "progress": {
      "current": 145,
      "total": 320,
      "bytes_copied": 2147483648,
      "bytes_total": 4831838208
    },
    "ssd_space_gb": 234.5,
    "ip_address": "192.168.1.150",
    "network_status": "WiFi: HomeNetwork-5G",
    "errors": []
  }
}
```

### Data Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `type` | string | Yes | Always "status_update" |
| `timestamp` | string | Yes | ISO 8601 timestamp |
| `data.time` | string | No | Current time (HH:MM:SS) |
| `data.operation` | string | Yes | Current operation |
| `data.operation_detail` | string | No | Additional detail |
| `data.progress` | object | No | Progress information |
| `data.ssd_space_gb` | number | No | SSD free space (GB) |
| `data.ip_address` | string | No | Current IP |
| `data.network_status` | string | No | Network status |
| `data.errors` | array | No | Error messages |

## Logging

Logs written to:
- **Console**: stdout
- **File**: `/var/log/sdcard-manager/epaper-display.log`

View logs:
```bash
tail -f /var/log/sdcard-manager/epaper-display.log

# Or via systemd
journalctl -u epaper-display -f
```

## Troubleshooting

### Service won't start

```bash
# Check logs
journalctl -u epaper-display -n 50

# Check permissions
ls -la /var/run/epaper-display.sock

# Check SPI enabled
ls /dev/spidev*
```

### Display not updating

```bash
# Test with simple message
echo '{"type":"status_update","data":{"operation":"Test"}}' | \
  nc -U /var/run/epaper-display.sock

# Check if service is receiving messages
journalctl -u epaper-display -f
```

### Mock mode not working

```bash
# Check output directory
ls -la /tmp/epaper-display/

# View latest image
open /tmp/epaper-display/latest.png  # macOS
xdg-open /tmp/epaper-display/latest.png  # Linux
```

## Development

### Running Locally

```bash
# Run in foreground with debug logging
python3 epaper_server.py

# In another terminal, send test messages
python3 test_display.py
```

### Adding New Fields

1. Update `protocol.py` with new field definition
2. Update `epaper_server.py` to handle new field
3. Update `display_renderer.py` to render new field
4. Update this README

## Future Features

- Button handler implementation
- Bidirectional communication (buttons → Go app)
- Configuration via socket
- Display themes
- Animation support
