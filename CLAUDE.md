# CLAUDE.md - AI Assistant Context

## Project Overview

**SD Card Manager** - Automated file transfer system for Raspberry Pi 5 trail camera workflow. Transfers files SD→SSD→NAS with power-loss safety and e-Paper status display.

**Use Case**: Field operation visiting 10+ cameras with 2-3 reusable SD cards. Copy to SSD in field, sync to NAS when back at HQ on safe network.

## Tech Stack & Architecture

- **Go 1.21** - Main application (file transfers, orchestration, network detection)
- **SQLite** - State persistence (cards, transfers, files, events, stats)
- **Python 3.13** - E-Paper display service only (separate process, ZeroMQ IPC)
- **ZeroMQ** - Non-blocking message passing between Go and Python (<1ms latency)
- **systemd** - Service management

### Key Design Decisions

1. **SQLite over JSON**: Complex state tracking needs relational queries. See `docs/WHY-SQLITE.md`
2. **Separate Python service**: e-Paper library requires root + SPI access, isolated from main Go app
3. **ZeroMQ IPC**: Non-blocking PUSH/PULL sockets for instant display updates (`ipc:///var/lib/sdcard-manager/zmq-display-*`)
4. **ext4 for SSD**: Not exfat (no Unix permissions), not NFS (this is the source)
5. **Immediate SD deletion**: Delete from SD after SSD copy (not after NAS) - cards reused in field

### Transfer Workflow (CRITICAL)

```
1. SD → SSD (copy all files with SHA256)
2. Delete from SD (enable card reuse in field)
3. Wait for safe network
4. SSD → NAS (incremental sync)
5. Complete
```

**NOT**: SD→SSD→wait→NAS→delete (cards would stay full in field)

## Hardware Specifics

- **Display**: Waveshare 2.7" e-Paper HAT **V2** (264x176) - use `epd2in7_V2` module
- **SSD**: 1TB ext4, reduce reserved space: `sudo tune2fs -m 1 /dev/sda2`
- **Pi**: Raspberry Pi 5, SPI enabled for display

## Critical Implementation Details

### File Copying
- 1MB buffer size for USB3 optimization
- Streaming SHA256 (no extra read pass)
- Atomic operations: write to `.tmp` then rename
- State persisted after each file with fsync
- Directory structure: `/mnt/ssd/{label}/{date}-{timestamp}/` where timestamp is unix epoch to ensure uniqueness when same card used multiple times per day

### SD Card Identification
1. Check for `.card-label.txt` in root (preferred)
2. Fallback to UUID mapping in `/etc/sdcard-manager/card-mappings.json`
3. Unknown cards rejected with error

### Network Detection
- Only sync on specific WiFi SSIDs or ethernet (configured in `network-config.json`)
- NAS reachability verified (ping + mount check)
- Blocks NAS sync until safe network confirmed

### Display Updates
- **Time updates**: Every 20 seconds using fast refresh (~1 second)
- **Full refresh**: Forced every 180 seconds (3 minutes) to prevent burn-in
- **During transfer**: Every 45 seconds with full refresh
- **User interactions**: Full refresh on button presses, menu navigation (acceptable)
- Shows: time, operation, progress, SSD space, IP, network status
- **Note**: True partial refresh (display_Partial) causes severe display garbling on this hardware

## Common Gotchas & Solutions

### 1. Display Stays Blank
**Problem**: Service runs, logs show "Rendered:", screen blank
**Cause**: Using `epd2in7` instead of `epd2in7_V2`
**Solution**: Update `display_renderer.py:17` to `from waveshare_epd import epd2in7_V2`

### 2. Waveshare Library Installation
**Problem**: PyPI package is empty stub
**Solution**: Manual copy from GitHub repo
```bash
git clone https://github.com/waveshare/e-Paper
sudo cp -r e-Paper/RaspberryPi_JetsonNano/python/lib/waveshare_epd /usr/local/lib/python3.13/dist-packages/
```

### 3. GPIO Permission Errors
**Problem**: E-Paper service can't access GPIO
**Solution**: Run as root (systemd User=root, Group=root)

### 4. ZeroMQ Binding Errors
**Problem**: "Failed to bind socket" - Python service won't start
**Cause**: Previous instance didn't clean up properly
**Solution**: Wait 5 seconds between stop/start, or use `systemctl restart` instead of separate stop/start

### 5. SSD Permission Errors
**Problem**: `chown` fails on exfat
**Solution**: Reformat as ext4, not exfat

### 6. Font Display Issues
**Problem**: Display shows "Could not load fonts"
**Solution**: `sudo apt-get install fonts-dejavu fonts-dejavu-core`

## Logging Configuration

Both services log to systemd journald with automatic size-based rotation:

**Configuration**:
- Location: `/etc/systemd/journald.conf.d/sdcard-manager.conf`
- Max size: 500MB (automatically rotates when full)
- No time-based deletion (keeps logs as long as space permits)
- Estimated capacity: 500-1,250 days of logs

**Go Application** (sdcard-manager):
- Uses Uber Zap structured logging (JSON format)
- Level configurable in `config.yaml` (default: info)
- Output: journald via stdout

**Python Service** (epaper-display):
- Uses Python standard logging
- Level: INFO (hardcoded)
- Output: journald via stdout only (no local file)

**View logs**:
```bash
# Both services
sudo journalctl -u sdcard-manager -u epaper-display -f

# Just Go app
sudo journalctl -u sdcard-manager -f

# Just Python service
sudo journalctl -u epaper-display -f

# Check disk usage
journalctl --disk-usage
```

**Future**: Log offloading to NAS infrastructure is stubbed in `internal/logging/offloader.go` but not yet active.

## File Structure

```
cmd/sdcard-manager/main.go          # Entry point, event loop
internal/
  config/                            # YAML config loading
  database/                          # SQLite schema + CRUD
  state/                             # High-level state management
  storage/                           # SD card detection, identification
  transfer/                          # File copy engine, checksums
  network/                           # Network detection, NAS verification
  display/                           # ZeroMQ client (PUSH/PULL)
  logging/                           # Log offloader (stubbed for future NAS sync)
epaper-service/
  epaper_server.py                   # ZeroMQ server (runs as root)
  display_renderer.py                # E-Paper rendering (uses epd2in7_V2)
  button_handler.py                  # Button event handling
scripts/install.sh                   # Automated installation
```

## Key Files for Changes

### Adding Transfer Features
- `internal/transfer/engine.go` - State machine orchestration
- `internal/transfer/copier.go` - File copying with checksums
- `internal/state/manager.go` - State persistence API

### Display Changes
- `epaper-service/display_renderer.py` - Layout and rendering
- `internal/display/client.go` - Go→Python communication

### Storage/Detection
- `internal/storage/monitor.go` - USB device polling
- `internal/storage/identifier.go` - Card label/UUID lookup

### Network
- `internal/network/detector.go` - Safe network detection
- Uses `nmcli`, `iwgetid`, `ip` commands

## Database Schema

6 tables: `cards`, `transfers`, `files`, `events`, `stats`, `schema_version`

Key relationships:
- Card → Transfers (1:many)
- Transfer → Files (1:many)
- All entities can have Events

See `internal/database/schema.go` for full DDL.

## Configuration Files

- `/etc/sdcard-manager/config.yaml` - Main config
- `/etc/sdcard-manager/network-config.json` - Safe networks + NAS
- `/etc/sdcard-manager/card-mappings.json` - UUID→label mappings
- `/etc/sdcard-manager/nas-credentials.conf` - CIFS credentials
- `/etc/systemd/journald.conf.d/sdcard-manager.conf` - Log size limits (500MB max)

## Testing & Deployment

### Local Development
```bash
make deps      # Install dependencies
make test      # Run tests
make build     # Build for current platform
make build-arm # Cross-compile for ARM64
```

### Deploy to Pi
```bash
rsync -avz --progress . chris@rpi-sdreader.local:/tmp/rpi-sdcard-reader/
ssh chris@rpi-sdreader.local "cd /tmp/rpi-sdcard-reader && sudo ./scripts/install.sh"
```

### Verify Deployment
```bash
sudo systemctl status epaper-display sdcard-manager
sudo journalctl -u epaper-display -f
sudo journalctl -u sdcard-manager -f

# Test display updates by inserting an SD card and checking logs for instant delivery:
# [Go]    19:08:38.430 - Display update sent via ZeroMQ (elapsed: 0.5ms)
# [Python] 19:08:38.431 - Received message from Go
```

## Auto-Sync Settings

The system supports configurable automatic sync behavior when SD cards are inserted:

### Settings (all default to disabled)
- **Auto-sync known cards**: Automatically sync known cards when inserted (SD→SSD→NAS)
- **Auto-sync unknown cards**: Automatically sync unknown cards to UUID-based folder `/mnt/ssd/UNKNOWN-{UUID}/`
- **Auto-configure unknown cards**: Generate label and configure unknown cards automatically before syncing

### Configuration
- Settings stored in database `settings` table with keys: `sync_auto_known_cards`, `sync_auto_unknown_cards`, `sync_auto_configure_unknown`
- Configured via e-Paper display: Settings → Synchronization
- Checkboxes can be toggled independently

### Behavior
- **Known cards with auto-sync enabled**: Immediately starts SD→SSD→NAS transfer workflow
- **Known cards with auto-sync disabled**: Card detected but waits for manual sync (future feature)
- **Unknown cards with auto-configure enabled**: Generates label `CAMERA-{random}-{uuid[:8]}`, creates `.card-label.txt`, adds to database, then checks auto-sync known setting
- **Unknown cards with auto-sync unknown enabled**: Syncs to UNKNOWN folder, card remains unknown
- **All disabled**: Card detection displayed, no automatic action

### File Deletion
Only image/video files are deleted from SD after SSD copy:
- **Deleted**: JPG, JPEG, RAW, CR2, CR3, NEF, ARW, DNG, ORF, RW2, PEF, RAF, MP4, MOV, AVI, MTS (hardcoded list in `transfer/copier.go`)
- **Preserved**: Camera config files, firmware, hidden files (including `.card-label.txt`)

## Important Constraints

1. **Never skip deletion**: Files MUST be deleted from SD after SSD copy (not after NAS)
2. **Power-loss safety**: State persisted with fsync after every file operation
3. **No auto-format**: Never auto-format SD cards (but auto-configuration of unknown cards is supported via settings)
4. **Network isolation**: Never sync to NAS on untrusted networks
5. **Display refresh limits**: Max every 45s to avoid e-Paper burn-in

## Future Work (Not Yet Implemented)

- Button interface for manual operations
- Phone WiFi connection for adding new cards
- Web dashboard for monitoring
- Email/SMS notifications
- Battery level monitoring
- Graceful shutdown via buttons

## Debugging Tips

1. **Check SPI enabled**: `ls /dev/spidev*` should show spidev0.0, spidev0.1
2. **Test display hardware**: `cd /tmp/e-Paper/.../examples && sudo python3 epd_2in7_V2_test.py`
3. **Check mounts**: `df -h | grep -E "ssd|nas"`
4. **View state**: `cat /var/lib/sdcard-manager/state/sdcard-manager.db` (SQLite)
5. **Network status**: `nmcli -t -f active,ssid dev wifi | grep '^yes'`
6. **USB speed**: `lsusb -t` should show "5000M" for USB3 devices
7. **View logs**: `sudo journalctl -u sdcard-manager -u epaper-display -f`
8. **Check log disk usage**: `journalctl --disk-usage` (should be under 500MB)
9. **Search logs**: `sudo journalctl -u sdcard-manager | grep -i error`
10. **Logs since boot**: `sudo journalctl -u sdcard-manager -b`

## Important Claude Development Rules

- Never try to upload code on your own. Make changes in this repo and let the user know when it can be copied/deployed to the Raspberry Pi.
- Always update docs whenever a feature is added or changed to eliminate stale documentation.

## Documentation

See `docs/` directory:
- `01-architecture/` - System design, data flow, state machine
- `02-components/` - Go app, Python service, communication
- `03-operations/` - Transfer workflow, power-loss safety
- `04-configuration/` - System setup, config reference
- `05-deployment/` - Troubleshooting (start here for issues!)
- `06-development/` - Testing, contributing

**Most useful**: `docs/05-deployment/troubleshooting.md` - Real deployment issues + solutions
