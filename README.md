# SD Card Manager for Raspberry Pi

Automated SD card file transfer system for Raspberry Pi 5, designed for trail cameras. Transfers files from SD cards to local SSD storage, then syncs to NAS when on a safe network. Built with power-loss safety, headless operation, and real-time status updates via e-Paper display.

## Features

- **Automated File Transfer**: SD card -> SSD -> NAS workflow
- **Power-Loss Safe**: State persistence with fsync, atomic operations
- **SD Card Identification**: Label files with UUID fallback
- **Network-Aware**: Only syncs to NAS on specific WiFi/Ethernet networks
- **E-Paper Display**: Real-time status updates on Waveshare 2.7" HAT
- **Headless Operation**: Auto-starts on boot via systemd
- **Fast Transfers**: USB3 optimized with 1MB buffers
- **Data Integrity**: SHA256 checksums for all files

## Hardware Requirements

- Raspberry Pi 5
- Waveshare 2.7" e-Paper HAT V2 (264x176)
- USB3 SD card reader
- USB3 External SSD (1TB recommended, formatted as ext4)
- External battery pack (optional)

## Tech Stack

- **Go** - Main application (file transfers, orchestration, network detection)
- **SQLite** - Database for state, card mappings, logs, and statistics
- **Python** - E-Paper HAT service (display updates only)
- **systemd** - Service management and auto-start

## Quick Start

### Prerequisites

On Raspberry Pi OS:

```bash
sudo apt-get update
sudo apt-get install -y \
    python3-pip \
    python3-pil \
    python3-numpy \
    libopenjp2-7 \
    libtiff5 \
    cifs-utils \
    udev
```

### Installation

1. **Clone the repository**:
```bash
git clone https://github.com/chris72205/rpi-sdcard-reader.git
cd rpi-sdcard-reader
```

2. **Build for ARM64** (on your development machine):
```bash
make build-arm
```

3. **Deploy to Raspberry Pi**:
```bash
make deploy PI_HOST=raspberrypi.local PI_USER=pi
```

Or manually copy and install:
```bash
# Copy files to Pi
scp bin/sdcard-manager-arm64 pi@raspberrypi.local:/tmp/sdcard-manager
scp -r epaper-service pi@raspberrypi.local:/tmp/
scp -r systemd/*.service pi@raspberrypi.local:/tmp/
scp scripts/install.sh pi@raspberrypi.local:/tmp/

# SSH into Pi and install
ssh pi@raspberrypi.local
chmod +x /tmp/install.sh
sudo /tmp/install.sh
```

### Configuration

1. **Edit main config** at `/etc/sdcard-manager/config.yaml`:
```bash
sudo nano /etc/sdcard-manager/config.yaml
```

2. **Configure safe networks** at `/etc/sdcard-manager/network-config.json`:
```bash
sudo nano /etc/sdcard-manager/network-config.json
```

3. **Set up NAS credentials** at `/etc/sdcard-manager/nas-credentials.conf`:
```bash
sudo nano /etc/sdcard-manager/nas-credentials.conf
```
```
username=your-nas-user
password=your-nas-password
domain=WORKGROUP
```

4. **Add SD card mappings** at `/etc/sdcard-manager/card-mappings.json`:
```bash
sudo nano /etc/sdcard-manager/card-mappings.json
```

5. **Restart services**:
```bash
sudo systemctl restart sdcard-manager epaper-display
```

## SD Card Labeling

For each SD card, create a `.card-label.txt` file in the root directory:

```bash
# Example: Label for "Spring Camera"
echo "Spring-Camera" > /media/sdcard/.card-label.txt
```

Files from this card will be stored at:
- SSD: `/mnt/ssd/Spring-Camera/2025-12-03/`
- NAS: `/mnt/nas/Spring-Camera/2025-12-03/`

If no label file exists, the system will fall back to UUID mapping in [card-mappings.json](configs/card-mappings.json).

## Usage

### Monitoring

Check service status:
```bash
systemctl status sdcard-manager epaper-display
```

View logs:
```bash
# Both services (follow mode)
journalctl -u sdcard-manager -u epaper-display -f

# Individual services
journalctl -u sdcard-manager -f
journalctl -u epaper-display -f

# Check log disk usage (max 500MB, auto-rotates)
journalctl --disk-usage
```

Check transfer state:
```bash
cat /var/lib/sdcard-manager/state/transfer-state.json | jq
```

### Normal Operation

1. Insert SD card into USB reader
2. System automatically:
   - Identifies the card
   - Copies files to SSD with checksums
   - Waits for safe network connection
   - Copies files to NAS
   - Verifies all checksums
   - Deletes files from SD card
3. Remove SD card when e-Paper shows "Complete"

### E-Paper Display

The display shows:
- **Current time** (updates with other content)
- **Current operation** (Idle, Copying, Syncing, etc.)
- **Progress** (files copied, bytes transferred)
- **SSD space remaining**
- **IP address** (if connected)
- **Network status**

Update frequency:
- During file copy: Every 45 seconds (or on events)
- Idle: Every 5 minutes

## Development

### Project Structure

```
rpi-sdcard-reader/
 cmd/sdcard-manager/     # Main application entry point
 internal/               # Private application code
    config/             # Configuration loading
    storage/            # USB monitoring, SD card identification
    transfer/           # File transfer engine
    network/            # Network detection
    display/            # E-Paper client
    state/              # State persistence
 pkg/                    # Public, reusable packages
 epaper-service/         # Python e-Paper display service
 configs/                # Configuration examples
 systemd/                # Service files
 scripts/                # Build and deployment scripts
 docs/                   # Documentation
 test/                   # Tests
```

### Building Locally

```bash
# Install dependencies
make deps

# Run tests
make test

# Build for current platform
make build

# Build for Raspberry Pi (ARM64)
make build-arm
```

### Testing

```bash
# Run all tests
make test

# View coverage
open coverage.html
```

## Documentation

Comprehensive documentation is available in the [docs/](docs/) directory:

- **Architecture**: [docs/01-architecture/](docs/01-architecture/)
- **Components**: [docs/02-components/](docs/02-components/)
- **Operations**: [docs/03-operations/](docs/03-operations/)
- **Configuration**: [docs/04-configuration/](docs/04-configuration/)
- **Deployment**: [docs/05-deployment/](docs/05-deployment/)
- **Development**: [docs/06-development/](docs/06-development/)

## Troubleshooting

### Services won't start

Check logs:
```bash
journalctl -u sdcard-manager -n 50
journalctl -u epaper-display -n 50
```

Verify permissions:
```bash
ls -la /var/lib/sdcard-manager
ls -la /etc/sdcard-manager
```

### SD card not detected

Check USB connections:
```bash
lsusb
lsblk
```

Monitor udev events:
```bash
udevadm monitor --subsystem-match=block
```

### NAS connection fails

Test NAS connectivity:
```bash
ping nas.local
smbclient -L //nas.local -N
```

Check mount point:
```bash
mount | grep nas
ls -la /mnt/nas
```

### E-Paper display not updating

Check Python service:
```bash
systemctl status epaper-display
journalctl -u epaper-display -f
```

Test socket:
```bash
echo '{"type":"status_update","data":{"operation":"Test"}}' | nc -U /var/lib/sdcard-manager/epaper-display.sock
```

## Safety Features

### Power-Loss Protection

- State persisted to JSON after every file
- Atomic file operations (temp file + rename)
- Fsync ensures durability
- Automatic recovery on restart

### Data Integrity

- SHA256 checksums calculated during copy
- No extra disk reads for verification
- Files deleted only after full verification
- Prevents data loss from trail camera filename resets

## Future Enhancements

- Button interface for card management
- Phone WiFi connection for adding new cards
- Web dashboard for remote monitoring
- Email/SMS notifications
- Battery level monitoring
- Graceful shutdown controls

## License

MIT License - see [LICENSE](LICENSE) for details

## Contributing

See [docs/06-development/contributing.md](docs/06-development/contributing.md)

## Support

For issues and questions:
- GitHub Issues: https://github.com/chris72205/rpi-sdcard-reader/issues
- Documentation: [docs/](docs/)

