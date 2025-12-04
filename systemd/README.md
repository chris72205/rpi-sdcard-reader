# Systemd Service Files

This directory contains systemd service unit files for both services.

## Files

- **`sdcard-manager.service`** - Go service (main SD card processing)
- **`epaper-display.service`** - Python service (ePaper display)

## Installation

### Install Both Services

```bash
# Copy service files
sudo cp systemd/*.service /etc/systemd/system/

# Reload systemd daemon
sudo systemctl daemon-reload

# Enable both services to start on boot
sudo systemctl enable sdcard-manager
sudo systemctl enable epaper-display

# Start both services
sudo systemctl start epaper-display
sudo systemctl start sdcard-manager
```

### Verify Installation

```bash
# Check both services are running
sudo systemctl status epaper-display
sudo systemctl status sdcard-manager

# View logs
sudo journalctl -u epaper-display -f
sudo journalctl -u sdcard-manager -f

# View logs from both services together
sudo journalctl -u epaper-display -u sdcard-manager -f
```

## Service Dependencies

The services have these relationships:

```
sdcard-manager.service
├── After: network.target, epaper-display.service
└── Wants: epaper-display.service
```

- **`After=epaper-display.service`**: Starts after ePaper service (if available)
- **`Wants=epaper-display.service`**: Prefers ePaper service but starts anyway if it's not available

This means:
- Go service will start even if Python service fails
- Go service will wait for Python if it's starting up
- Both services are resilient to each other's failures

## Service Management

### Start/Stop Individual Services

```bash
# Python ePaper service
sudo systemctl start epaper-display
sudo systemctl stop epaper-display
sudo systemctl restart epaper-display

# Go SD card manager
sudo systemctl start sdcard-manager
sudo systemctl stop sdcard-manager
sudo systemctl restart sdcard-manager
```

### Start/Stop Both Services

```bash
# Stop both
sudo systemctl stop sdcard-manager epaper-display

# Start both (in optimal order)
sudo systemctl start epaper-display sdcard-manager

# Restart both
sudo systemctl restart epaper-display sdcard-manager
```

### Enable/Disable Auto-Start

```bash
# Enable auto-start on boot
sudo systemctl enable epaper-display
sudo systemctl enable sdcard-manager

# Disable auto-start on boot
sudo systemctl disable epaper-display
sudo systemctl disable sdcard-manager

# Check if enabled
sudo systemctl is-enabled epaper-display
sudo systemctl is-enabled sdcard-manager
```

## Logging

### View Logs

```bash
# Last 50 lines
sudo journalctl -u sdcard-manager -n 50
sudo journalctl -u epaper-display -n 50

# Follow logs in real-time
sudo journalctl -u sdcard-manager -f
sudo journalctl -u epaper-display -f

# Both services together
sudo journalctl -u sdcard-manager -u epaper-display -f

# With timestamps
sudo journalctl -u sdcard-manager -u epaper-display -f -o short-precise

# Filter by time
sudo journalctl -u sdcard-manager --since "1 hour ago"
sudo journalctl -u sdcard-manager --since "2025-12-03 22:00:00"
```

### Log Locations

Logs are stored in systemd journal:
- `/var/log/journal/` (persistent if configured)
- Query with `journalctl`

## Troubleshooting

### Service Won't Start

```bash
# Check status and errors
sudo systemctl status sdcard-manager
sudo systemctl status epaper-display

# View detailed error logs
sudo journalctl -xe -u sdcard-manager
sudo journalctl -xe -u epaper-display

# Check service file syntax
sudo systemd-analyze verify /etc/systemd/system/sdcard-manager.service
sudo systemd-analyze verify /etc/systemd/system/epaper-display.service
```

### Service Crashes Repeatedly

```bash
# Check crash logs
sudo journalctl -u sdcard-manager --since "10 minutes ago"

# Disable auto-restart temporarily for debugging
sudo systemctl stop sdcard-manager
sudo /usr/local/bin/sdcard-manager --config /etc/sdcard-manager/config.yaml

# Re-enable after fixing
sudo systemctl start sdcard-manager
```

### Modify Service Files

```bash
# Edit service file
sudo nano /etc/systemd/system/sdcard-manager.service

# After editing, reload and restart
sudo systemctl daemon-reload
sudo systemctl restart sdcard-manager
```

## Service Configuration

### sdcard-manager.service

- **User**: `root` (needs hardware access)
- **WorkingDirectory**: `/opt/rpi-sdcard-reader`
- **ExecStart**: `/usr/local/bin/sdcard-manager --config /etc/sdcard-manager/config.yaml`
- **Restart**: Always (5 second delay)

### epaper-display.service

- **User**: `root` (needs GPIO/SPI access)
- **WorkingDirectory**: `/opt/rpi-sdcard-reader/epaper-service`
- **ExecStart**: `/usr/bin/python3 /opt/rpi-sdcard-reader/epaper-service/epaper_server.py`
- **Restart**: Always (5 second delay)

## Testing Resilience

### Test Service Recovery

```bash
# Kill Go service, watch it restart
sudo kill -9 $(pgrep sdcard-manager)
sudo journalctl -u sdcard-manager -f

# Kill Python service, watch it restart
sudo kill -9 $(pgrep -f epaper_server)
sudo journalctl -u epaper-display -f
```

### Test Startup Order

```bash
# Stop both
sudo systemctl stop sdcard-manager epaper-display

# Start Go first (should log display connection warnings)
sudo systemctl start sdcard-manager
sleep 5
sudo journalctl -u sdcard-manager -n 20

# Start Python (Go should connect immediately)
sudo systemctl start epaper-display
sleep 5
sudo journalctl -u sdcard-manager -n 20
```

## Boot Sequence

When system boots with both services enabled:

1. **System Init**
2. **network.target** reached
3. **epaper-display.service** starts (no dependencies)
4. **sdcard-manager.service** starts (waits for epaper-display if starting)
5. Both services running and communicating

Timeline: ~1-2 seconds for both services to be fully operational.
