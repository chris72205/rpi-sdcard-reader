# E-Paper Display Service Installation

## Prerequisites

Install required Python packages:
```bash
sudo apt-get update
sudo apt-get install -y python3-pil python3-pip python3-spidev
pip3 install waveshare-epd rpi-lgpio
```

## Installation

### 1. Copy Service Files

```bash
# Create installation directory
sudo mkdir -p /opt/rpi-sdcard-reader/epaper-service

# Copy all Python files
sudo cp -r epaper-service/* /opt/rpi-sdcard-reader/epaper-service/

# Set permissions
sudo chmod +x /opt/rpi-sdcard-reader/epaper-service/epaper_server.py
```

### 2. Install Systemd Service

```bash
# Copy service file
sudo cp epaper-service/epaper-display.service /etc/systemd/system/

# Reload systemd
sudo systemctl daemon-reload

# Enable service to start on boot
sudo systemctl enable epaper-display

# Start the service
sudo systemctl start epaper-display
```

### 3. Verify Service Status

```bash
# Check service status
sudo systemctl status epaper-display

# View logs
sudo journalctl -u epaper-display -f
```

## Service Management

```bash
# Start service
sudo systemctl start epaper-display

# Stop service
sudo systemctl stop epaper-display

# Restart service
sudo systemctl restart epaper-display

# View logs
sudo journalctl -u epaper-display -n 50

# Follow logs in real-time
sudo journalctl -u epaper-display -f
```

## Resilience Features

### Both Services Handle Each Other Being Down

**Python Service:**
- Creates Unix socket and waits for connections
- Handles connection errors gracefully
- Continues running even if Go service disconnects

**Go Service:**
- Retries display updates every interval
- Logs warnings when Python service is unavailable
- Continues normal operation without display

### Startup Order

Services can start in any order:
- If **Go starts first**: Logs display connection warnings until Python starts
- If **Python starts first**: Waits for Go to connect
- When both running: Full bi-directional communication works

### Service Recovery

Both services have `Restart=always` configured:
- Automatically restart on crashes
- 5-second delay between restart attempts
- Logs all restart attempts via systemd

## Testing

### Test Service Start/Stop Order

```bash
# Scenario 1: Python first, then Go
sudo systemctl start epaper-display
sleep 2
sudo systemctl start sdcard-manager

# Scenario 2: Go first, then Python
sudo systemctl start sdcard-manager
sleep 2
sudo systemctl start epaper-display

# Scenario 3: Restart Python while Go running
sudo systemctl restart epaper-display
# Go should log warnings briefly, then reconnect

# Scenario 4: Restart Go while Python running
sudo systemctl restart sdcard-manager
# Python should log connection handling, continue
```

### Test Button Press → Command Flow

1. SSH into Pi
2. Press button 4 (Settings) on display
3. Navigate menu with buttons 1/2/3
4. Select menu item (button 3)
5. Check Go service logs: `sudo journalctl -u sdcard-manager -f`
6. Should see: "Command received" logs

## Troubleshooting

### Python Service Won't Start

```bash
# Check logs
sudo journalctl -u epaper-display -n 50

# Common issues:
# 1. Missing dependencies
sudo apt-get install -y python3-pil python3-spidev
pip3 install waveshare-epd rpi-lgpio

# 2. Permission issues
sudo chmod +x /opt/rpi-sdcard-reader/epaper-service/epaper_server.py
sudo chown -R root:root /opt/rpi-sdcard-reader/epaper-service

# 3. Socket directory doesn't exist
sudo mkdir -p /var/lib/sdcard-manager
sudo chmod 755 /var/lib/sdcard-manager
```

### Go Service Can't Connect

```bash
# Check if Python service is running
sudo systemctl status epaper-display

# Check socket exists
ls -la /var/lib/sdcard-manager/epaper-display.sock

# Check socket permissions
# Should be: srw-rw-rw- (0666)

# If socket has wrong permissions
sudo systemctl restart epaper-display
```

### Display Not Updating

```bash
# Check both services are running
sudo systemctl status epaper-display
sudo systemctl status sdcard-manager

# Check for errors in logs
sudo journalctl -u epaper-display -n 50
sudo journalctl -u sdcard-manager -n 50

# Test display manually
cd /opt/rpi-sdcard-reader/epaper-service
sudo python3 test_display.py
```

## Mock Mode (Development)

For testing without hardware:

```bash
# Edit epaper_server.py, set mock mode
# Or let it auto-detect (if waveshare_epd not available)

# Display will be saved as PNG files
ls -la /tmp/epaper-display/
open /tmp/epaper-display/latest.png
```

## Architecture

```
┌─────────────────────────────────────┐
│   systemd (init system)             │
│                                     │
│  ┌──────────────┐  ┌─────────────┐│
│  │sdcard-manager│  │epaper-display││
│  │  (Go)        │  │  (Python)    ││
│  └──────┬───────┘  └──────┬───────┘│
└─────────┼──────────────────┼────────┘
          │                  │
          │  Unix Socket     │
          │ (bi-directional) │
          └──────────────────┘
```

- **Go → Python**: Status updates (operation, progress, network)
- **Python → Go**: Button events, commands (toggle_sync, etc.)
- **Both directions**: Works even if one service restarts
