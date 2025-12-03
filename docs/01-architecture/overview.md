# System Architecture Overview

## Introduction

The SD Card Manager is a headless, battery-powered file transfer system designed for Raspberry Pi 5. It automatically transfers files from trail camera SD cards to local SSD storage, then syncs to a NAS when on a safe network. The system is designed for reliability, power-loss safety, and minimal maintenance.

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Raspberry Pi 5 System                       │
│                                                                 │
│  ┌────────────────────────────────────────────────────────┐   │
│  │              Go Application (sdcard-manager)            │   │
│  │                                                          │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │   │
│  │  │   Storage    │  │   Transfer   │  │   Network    │ │   │
│  │  │   Monitor    │  │    Engine    │  │   Detector   │ │   │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘ │   │
│  │         │                  │                  │         │   │
│  │         └──────────────────┴──────────────────┘         │   │
│  │                            │                            │   │
│  │                    ┌───────▼────────┐                  │   │
│  │                    │ State Manager  │                  │   │
│  │                    └───────┬────────┘                  │   │
│  │                            │                            │   │
│  │                    ┌───────▼────────┐                  │   │
│  │                    │ Display Client │                  │   │
│  │                    └───────┬────────┘                  │   │
│  └────────────────────────────┼─────────────────────────────┘   │
│                                │ Unix Socket                    │
│  ┌────────────────────────────▼─────────────────────────────┐   │
│  │         Python Service (epaper-display)                  │   │
│  │                                                          │   │
│  │    ┌──────────────┐              ┌──────────────┐       │   │
│  │    │   Display    │              │    Button    │       │   │
│  │    │   Renderer   │              │   Handler    │       │   │
│  │    └──────┬───────┘              └──────────────┘       │   │
│  │           │                                              │   │
│  └───────────┼──────────────────────────────────────────────┘   │
│              │ SPI/GPIO                                         │
│  ┌───────────▼──────────────────────────────────────────────┐   │
│  │            Waveshare 2.7" e-Paper HAT                    │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                 │
│  Hardware I/O:                                                  │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐               │
│  │ SD Card    │  │    SSD     │  │    NAS     │               │
│  │ (USB3)     │  │  (USB3)    │  │ (Network)  │               │
│  └────────────┘  └────────────┘  └────────────┘               │
└─────────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

### Go Application (Main Service)

**Purpose**: Core orchestration, file operations, and system monitoring

**Key Components**:

1. **Storage Monitor** (`internal/storage/monitor.go`)
   - Watches for USB device insertions
   - Detects SD card mounting
   - Identifies cards using label files or UUID mappings
   - Notifies transfer engine of new cards

2. **Transfer Engine** (`internal/transfer/engine.go`)
   - Orchestrates the entire transfer workflow
   - Manages state machine transitions
   - Coordinates file copying, verification, and deletion
   - Handles errors and retries

3. **Network Detector** (`internal/network/detector.go`)
   - Monitors WiFi and Ethernet connections
   - Identifies safe networks by SSID
   - Verifies NAS reachability
   - Notifies engine of network state changes

4. **State Manager** (`internal/state/manager.go`)
   - Persists transfer state to disk
   - Enables power-loss recovery
   - Tracks file-level progress
   - Maintains transfer history

5. **Display Client** (`internal/display/client.go`)
   - Communicates with Python service
   - Sends status updates via Unix socket
   - Formats display messages
   - Manages update timing

### Python Service (Display Service)

**Purpose**: E-Paper HAT control and rendering

**Key Components**:

1. **E-Paper Server** (`epaper-service/epaper_server.py`)
   - Unix domain socket server
   - Receives status updates from Go app
   - Manages display state
   - Handles graceful shutdown

2. **Display Renderer** (`epaper-service/display_renderer.py`)
   - Uses Waveshare library for e-Paper control
   - Renders status information to display
   - Manages partial/full refresh cycles
   - Handles font rendering and layout

3. **Button Handler** (`epaper-service/button_handler.py`)
   - GPIO button event detection
   - Button debouncing
   - Future: Command interface back to Go app

## Data Flow

### Normal Operation Flow

```
1. SD Card Inserted
   └─> Storage Monitor detects insertion
       └─> Identifies card (label file or UUID)
           └─> Notifies Transfer Engine
               └─> Engine creates transfer state

2. SD → SSD Transfer
   └─> For each file:
       └─> Copy with streaming SHA256 checksum
           └─> Atomic write (temp + rename)
               └─> Save state after each file
                   └─> Update display every 45s

3. Wait for Network
   └─> Network Detector monitors connections
       └─> Checks for safe WiFi/Ethernet
           └─> Verifies NAS reachability
               └─> Notifies engine when ready

4. SSD → NAS Transfer
   └─> For each file:
       └─> Copy to NAS
           └─> Verify checksum
               └─> Save state after each file

5. Verification
   └─> Verify all checksums on NAS
       └─> Compare against stored checksums
           └─> Mark verification phase complete

6. Deletion
   └─> Only after full verification
       └─> Delete files from SD card one by one
           └─> Save state after each deletion
               └─> Mark transfer complete
```

## State Persistence

### State File Structure

Location: `/var/lib/sdcard-manager/state/transfer-state.json`

The state file is the critical component for power-loss recovery. It contains:
- Transfer ID and timestamps
- Card identification
- Current phase
- Per-file progress (source, dest, checksum, status)
- Error log

**Write Strategy**:
- Atomic writes (temp file + rename)
- Fsync after every update
- Updated after each file operation
- Enables resume from exact point

### Recovery Process

On startup:
1. Load state file
2. Check for incomplete transfers
3. Verify destination files exist
4. Compare checksums for completed files
5. Resume from last completed file
6. If SD card not present, wait for reinsertion

## Communication Protocol

### Unix Domain Socket

**Socket Path**: `/var/run/epaper-display.sock`

**Message Format**: JSON over stream socket

```json
{
  "type": "status_update",
  "timestamp": "2025-12-03T15:45:30Z",
  "data": {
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
    "network_status": "Home WiFi",
    "errors": []
  }
}
```

**Benefits of Unix Sockets**:
- Faster than TCP for local communication
- No network stack overhead
- File system permissions for access control
- Simple request/response pattern

## Design Principles

### 1. Power-Loss Safety

**Problem**: Battery-powered device may lose power at any time

**Solutions**:
- State persisted after every file operation
- Fsync ensures durability
- Atomic file operations (no partial writes)
- Copy-then-delete workflow
- Resume capability on restart

### 2. Data Integrity

**Problem**: Files must not be corrupted or lost

**Solutions**:
- SHA256 checksums calculated during copy
- Checksums verified before deletion
- No deletion until all files verified
- Error logging for failed operations

### 3. Modularity

**Problem**: Easier maintenance when code changes are rare

**Solutions**:
- Clear separation: Go for logic, Python for display
- Well-defined interfaces
- Independent services
- Comprehensive documentation

### 4. Performance

**Problem**: Fast transfers to minimize battery usage

**Solutions**:
- USB3 optimization (1MB buffers)
- Streaming checksums (no extra reads)
- Efficient polling intervals
- CPU limits to prevent overheating

### 5. Reliability

**Problem**: Must work unattended in field

**Solutions**:
- Automatic service restart on failure
- Network detection and retry
- Comprehensive error handling
- Display shows current status

## File System Layout

### Application Files

```
/usr/local/bin/
└── sdcard-manager              # Go binary

/opt/epaper-service/
├── epaper_server.py            # Python service
├── display_renderer.py
└── button_handler.py

/etc/sdcard-manager/
├── config.yaml                 # Main configuration
├── network-config.json         # Safe networks
├── card-mappings.json          # UUID → label mappings
└── nas-credentials.conf        # NAS credentials

/var/lib/sdcard-manager/
└── state/
    └── transfer-state.json     # Active transfer state

/var/log/sdcard-manager/
└── app.log                     # Application logs
```

### Storage Mounts

```
/mnt/ssd/                       # Local SSD mount
└── {card-label}/
    └── {YYYY-MM-DD}/
        └── [files]

/mnt/nas/                       # NAS mount
└── {card-label}/
    └── {YYYY-MM-DD}/
        └── [files]

/media/sdcard/                  # SD card auto-mount
└── .card-label.txt             # Card identification file
```

## Security Considerations

### User Permissions

- Application runs as `sdcard` user (non-root)
- Member of: `gpio`, `spi`, `plugdev` groups
- Minimal privileges principle

### File Permissions

- State directory: `0700` (only sdcard user)
- Config files: `0600` (only sdcard user)
- NAS credentials: `0600`, separate file
- Socket: `0666` (both services need access)

### Network Security

- NAS credentials stored separately
- No passwords in config files
- Network validation before transfers
- Optional: TLS for NAS connection (SMB3)

## Resource Constraints

### Battery Considerations

- CPU limit: 50% (systemd CPUQuota)
- Memory limit: 512MB
- E-Paper updates minimized (power on refresh only)
- Efficient polling intervals
- No unnecessary background tasks

### Memory Usage

- Stream file copies (no full file in memory)
- Small state files (<100KB typically)
- Limited goroutines
- Target: <100MB resident memory

### Storage Usage

- State files: ~1MB per transfer
- Logs: Rotated, limited size
- No local caching beyond state

## Error Handling Philosophy

### Categories

1. **Recoverable Errors**
   - Network temporarily unavailable
   - SD card temporarily removed
   - NAS temporarily unreachable
   - Action: Retry with backoff

2. **User-Actionable Errors**
   - Unknown SD card
   - SSD full
   - Invalid configuration
   - Action: Display error, log, wait for user

3. **Fatal Errors**
   - Corrupted state file
   - Missing critical files
   - Hardware failure
   - Action: Log, display, graceful degradation

### Error Response

- All errors logged to journal
- Critical errors shown on display
- State preserved for debugging
- Automatic retry for transient failures
- No data loss scenarios

## Future Architecture Considerations

### Planned Enhancements

1. **Button Interface**
   - Python service captures button events
   - Sends commands to Go app via socket
   - Go app processes commands

2. **Phone Configuration**
   - Temporary WiFi AP on Pi
   - Web interface for card management
   - QR code on display for connection

3. **Remote Monitoring**
   - Optional cloud reporting
   - REST API for status queries
   - Prometheus metrics export

### Extensibility Points

- Plugin system for storage backends
- Custom transfer strategies
- Notification channels
- Display themes
