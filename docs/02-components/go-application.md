# Go Application Architecture

## Overview

The Go application (`sdcard-manager`) is the core of the system, responsible for file transfers, system monitoring, state management, and orchestration. It's designed as a long-running service that starts on boot and runs headlessly.

## Package Structure

```
cmd/sdcard-manager/
└── main.go                    # Application entry point

internal/
├── config/                    # Configuration management
│   ├── config.go             # Load and validate config
│   └── types.go              # Config data structures
│
├── storage/                   # Storage layer
│   ├── monitor.go            # USB device monitoring
│   ├── identifier.go         # SD card identification
│   ├── space.go              # Disk space calculations
│   └── mounts.go             # Mount point management
│
├── transfer/                  # File transfer engine
│   ├── engine.go             # Transfer orchestration
│   ├── copier.go             # File copying with checksums
│   ├── verifier.go           # Checksum verification
│   ├── state.go              # Transfer state tracking
│   └── types.go              # Transfer data structures
│
├── network/                   # Network detection
│   ├── detector.go           # Network state monitoring
│   ├── nas.go                # NAS connectivity checking
│   └── types.go              # Network data structures
│
├── display/                   # Display communication
│   ├── client.go             # Unix socket client
│   ├── messages.go           # Message formatting
│   └── protocol.go           # Protocol definitions
│
└── state/                     # State management
    ├── manager.go            # State persistence
    ├── persistence.go        # File I/O operations
    └── types.go              # State data structures

pkg/                           # Public packages
├── fsutil/                    # File system utilities
│   ├── copy.go               # Optimized file copying
│   ├── checksum.go           # Checksum calculations
│   └── atomic.go             # Atomic file operations
│
└── sockutil/                  # Socket utilities
    ├── server.go             # Unix socket server
    └── client.go             # Unix socket client
```

## Main Application Flow

### Entry Point (`cmd/sdcard-manager/main.go`)

```go
package main

import (
    "context"
    "flag"
    "os"
    "os/signal"
    "syscall"

    "github.com/chris72205/rpi-sdcard-reader/internal/config"
    "github.com/chris72205/rpi-sdcard-reader/internal/display"
    "github.com/chris72205/rpi-sdcard-reader/internal/network"
    "github.com/chris72205/rpi-sdcard-reader/internal/state"
    "github.com/chris72205/rpi-sdcard-reader/internal/storage"
    "github.com/chris72205/rpi-sdcard-reader/internal/transfer"
    "go.uber.org/zap"
)

var (
    Version   string = "dev"
    BuildTime string = "unknown"
)

func main() {
    // Parse command-line flags
    configPath := flag.String("config", "/etc/sdcard-manager/config.yaml", "Path to config file")
    flag.Parse()

    // Initialize logger
    logger, _ := zap.NewProduction()
    defer logger.Sync()

    logger.Info("Starting SD Card Manager",
        zap.String("version", Version),
        zap.String("build_time", BuildTime))

    // Load configuration
    cfg, err := config.Load(*configPath)
    if err != nil {
        logger.Fatal("Failed to load config", zap.Error(err))
    }

    // Initialize state manager
    stateMgr := state.NewManager(cfg.StateDir, logger)

    // Recover any incomplete transfers
    if err := stateMgr.RecoverIncompleteTransfers(); err != nil {
        logger.Error("Failed to recover transfers", zap.Error(err))
    }

    // Initialize display client
    displayClient := display.NewClient(cfg.Display.SocketPath, logger)

    // Initialize components
    networkDetector := network.NewDetector(cfg.NetworkConfig, logger)
    storageMonitor := storage.NewMonitor(cfg.Storage, logger)
    transferEngine := transfer.NewEngine(cfg, stateMgr, displayClient, logger)

    // Create cancellable context
    ctx, cancel := context.WithCancel(context.Background())
    defer cancel()

    // Start background goroutines
    go storageMonitor.Watch(ctx)
    go networkDetector.Watch(ctx)
    go transferEngine.ManageDisplayUpdates(ctx)

    // Setup signal handling
    sigChan := make(chan os.Signal, 1)
    signal.Notify(sigChan, syscall.SIGTERM, syscall.SIGINT)

    // Main event loop
    logger.Info("Entering main event loop")

    for {
        select {
        case card := <-storageMonitor.NewCardChannel():
            logger.Info("New SD card detected", zap.String("label", card.Label))
            go transferEngine.HandleNewCard(ctx, card)

        case netState := <-networkDetector.StateChannel():
            logger.Info("Network state changed",
                zap.Bool("connected", netState.Connected),
                zap.String("network", netState.NetworkName))
            go transferEngine.HandleNetworkChange(ctx, netState)

        case <-sigChan:
            logger.Info("Received shutdown signal")
            cancel()
            return

        case <-ctx.Done():
            logger.Info("Context cancelled, shutting down")
            return
        }
    }
}
```

## Key Components

### 1. Configuration Management (`internal/config/`)

#### config.go

```go
package config

import (
    "fmt"
    "os"

    "gopkg.in/yaml.v3"
)

func Load(path string) (*Config, error) {
    file, err := os.Open(path)
    if err != nil {
        return nil, fmt.Errorf("failed to open config: %w", err)
    }
    defer file.Close()

    var cfg Config
    if err := yaml.NewDecoder(file).Decode(&cfg); err != nil {
        return nil, fmt.Errorf("failed to decode config: %w", err)
    }

    if err := cfg.Validate(); err != nil {
        return nil, fmt.Errorf("invalid config: %w", err)
    }

    return &cfg, nil
}

func (c *Config) Validate() error {
    if c.Storage.SSDMount == "" {
        return fmt.Errorf("ssd_mount is required")
    }
    if c.Storage.NASMount == "" {
        return fmt.Errorf("nas_mount is required")
    }
    // Additional validation...
    return nil
}
```

#### types.go

```go
package config

type Config struct {
    App      AppConfig      `yaml:"app"`
    Storage  StorageConfig  `yaml:"storage"`
    Transfer TransferConfig `yaml:"transfer"`
    Network  NetworkConfig  `yaml:"network"`
    Display  DisplayConfig  `yaml:"display"`
    Cards    CardsConfig    `yaml:"cards"`
    Paths    PathsConfig    `yaml:"paths"`
}

type AppConfig struct {
    StateDir string `yaml:"state_dir"`
    LogLevel string `yaml:"log_level"`
    LogFile  string `yaml:"log_file"`
}

type StorageConfig struct {
    SSDMount       string  `yaml:"ssd_mount"`
    NASMount       string  `yaml:"nas_mount"`
    SDCardBase     string  `yaml:"sd_card_base"`
    MinSSDSpaceGB  float64 `yaml:"min_ssd_space_gb"`
}

// ... other config types
```

### 2. Storage Monitor (`internal/storage/monitor.go`)

```go
package storage

import (
    "context"
    "os"
    "path/filepath"
    "time"

    "go.uber.org/zap"
)

type Monitor struct {
    config      *StorageConfig
    logger      *zap.Logger
    newCardChan chan *SDCard
    identifier  *Identifier
}

func NewMonitor(cfg *StorageConfig, logger *zap.Logger) *Monitor {
    return &Monitor{
        config:      cfg,
        logger:      logger,
        newCardChan: make(chan *SDCard, 10),
        identifier:  NewIdentifier(cfg, logger),
    }
}

func (m *Monitor) NewCardChannel() <-chan *SDCard {
    return m.newCardChan
}

func (m *Monitor) Watch(ctx context.Context) {
    ticker := time.NewTicker(2 * time.Second)
    defer ticker.Stop()

    seenCards := make(map[string]bool)

    for {
        select {
        case <-ticker.C:
            m.checkForNewCards(seenCards)

        case <-ctx.Done():
            m.logger.Info("Storage monitor shutting down")
            close(m.newCardChan)
            return
        }
    }
}

func (m *Monitor) checkForNewCards(seen map[string]bool) {
    // Scan /media/* for mounted SD cards
    matches, _ := filepath.Glob(filepath.Join(m.config.SDCardBase, "*"))

    for _, mountPoint := range matches {
        if seen[mountPoint] {
            continue
        }

        // Check if it's a valid mount
        if !isValidMount(mountPoint) {
            continue
        }

        // Try to identify the card
        card, err := m.identifier.IdentifyCard(mountPoint)
        if err != nil {
            m.logger.Error("Failed to identify card",
                zap.String("mount", mountPoint),
                zap.Error(err))
            continue
        }

        // Mark as seen and notify
        seen[mountPoint] = true
        m.newCardChan <- card
    }
}
```

### 3. Transfer Engine (`internal/transfer/engine.go`)

```go
package transfer

import (
    "context"
    "fmt"
    "time"

    "github.com/chris72205/rpi-sdcard-reader/internal/display"
    "github.com/chris72205/rpi-sdcard-reader/internal/state"
    "go.uber.org/zap"
)

type Engine struct {
    cfg           *Config
    stateMgr      *state.Manager
    displayClient *display.Client
    logger        *zap.Logger
    copier        *Copier
    verifier      *Verifier
}

func (e *Engine) HandleNewCard(ctx context.Context, card *SDCard) {
    e.logger.Info("Starting transfer for card", zap.String("label", card.Label))

    // Create new transfer state
    transferState := e.stateMgr.CreateTransfer(card)

    // Execute state machine
    if err := e.runTransferStateMachine(ctx, transferState); err != nil {
        e.logger.Error("Transfer failed", zap.Error(err))
        e.displayClient.SendError(err.Error())
        return
    }

    e.logger.Info("Transfer complete", zap.String("label", card.Label))
}

func (e *Engine) runTransferStateMachine(ctx context.Context, ts *state.TransferState) error {
    for {
        switch ts.CurrentPhase {
        case state.PhaseSDToSSD:
            if err := e.copySDToSSD(ctx, ts); err != nil {
                return err
            }
            ts.TransitionTo(state.PhaseWaitingNetwork)

        case state.PhaseWaitingNetwork:
            if err := e.waitForNetwork(ctx, ts); err != nil {
                return err
            }
            ts.TransitionTo(state.PhaseSSDToNAS)

        case state.PhaseSSDToNAS:
            if err := e.copySSDToNAS(ctx, ts); err != nil {
                return err
            }
            ts.TransitionTo(state.PhaseVerifying)

        case state.PhaseVerifying:
            if err := e.verifyNASFiles(ctx, ts); err != nil {
                return err
            }
            ts.TransitionTo(state.PhaseDeleting)

        case state.PhaseDeleting:
            if err := e.deleteFromSD(ctx, ts); err != nil {
                return err
            }
            ts.TransitionTo(state.PhaseComplete)

        case state.PhaseComplete:
            e.stateMgr.MarkComplete(ts)
            return nil

        default:
            return fmt.Errorf("unknown phase: %v", ts.CurrentPhase)
        }
    }
}
```

### 4. File Copier (`internal/transfer/copier.go`)

```go
package transfer

import (
    "crypto/sha256"
    "encoding/hex"
    "fmt"
    "io"
    "os"
    "path/filepath"
)

type Copier struct {
    bufferSize int
}

func (c *Copier) CopyWithChecksum(src, dst string) (checksum string, err error) {
    // Ensure destination directory exists
    if err := os.MkdirAll(filepath.Dir(dst), 0755); err != nil {
        return "", fmt.Errorf("mkdir failed: %w", err)
    }

    // Open source file
    srcFile, err := os.Open(src)
    if err != nil {
        return "", fmt.Errorf("open source: %w", err)
    }
    defer srcFile.Close()

    // Create temp destination file
    tmpDst := dst + ".tmp"
    dstFile, err := os.Create(tmpDst)
    if err != nil {
        return "", fmt.Errorf("create dest: %w", err)
    }
    defer func() {
        dstFile.Close()
        if err != nil {
            os.Remove(tmpDst)
        }
    }()

    // Setup checksum hasher
    hasher := sha256.New()
    multiWriter := io.MultiWriter(dstFile, hasher)

    // Copy with buffer
    buffer := make([]byte, c.bufferSize)
    if _, err = io.CopyBuffer(multiWriter, srcFile, buffer); err != nil {
        return "", fmt.Errorf("copy failed: %w", err)
    }

    // Sync to disk
    if err = dstFile.Sync(); err != nil {
        return "", fmt.Errorf("sync failed: %w", err)
    }

    // Close before rename
    dstFile.Close()

    // Atomic rename
    if err = os.Rename(tmpDst, dst); err != nil {
        return "", fmt.Errorf("rename failed: %w", err)
    }

    // Return checksum
    checksum = hex.EncodeToString(hasher.Sum(nil))
    return checksum, nil
}
```

### 5. Network Detector (`internal/network/detector.go`)

```go
package network

import (
    "context"
    "os/exec"
    "strings"
    "time"

    "go.uber.org/zap"
)

type Detector struct {
    config      *NetworkConfig
    logger      *zap.Logger
    stateChan   chan NetworkState
    currentState *NetworkState
}

func (d *Detector) Watch(ctx context.Context) {
    ticker := time.NewTicker(5 * time.Second)
    defer ticker.Stop()

    for {
        select {
        case <-ticker.C:
            newState := d.detectNetwork()
            if d.hasChanged(newState) {
                d.currentState = &newState
                d.stateChan <- newState
            }

        case <-ctx.Done():
            d.logger.Info("Network detector shutting down")
            close(d.stateChan)
            return
        }
    }
}

func (d *Detector) detectNetwork() NetworkState {
    state := NetworkState{
        Connected:   false,
        NetworkName: "",
        NASReachable: false,
    }

    // Check WiFi SSID
    if ssid := d.getCurrentWiFiSSID(); ssid != "" {
        if d.isSafeNetwork("wifi", ssid) {
            state.Connected = true
            state.NetworkName = ssid
            state.NetworkType = "wifi"
            state.NASReachable = d.verifyNAS()
        }
    }

    // Check Ethernet
    if !state.Connected && d.isEthernetConnected() {
        if d.isSafeNetwork("ethernet", "") {
            state.Connected = true
            state.NetworkName = "Ethernet"
            state.NetworkType = "ethernet"
            state.NASReachable = d.verifyNAS()
        }
    }

    return state
}

func (d *Detector) getCurrentWiFiSSID() string {
    // Use nmcli or iwgetid to get current SSID
    cmd := exec.Command("nmcli", "-t", "-f", "active,ssid", "dev", "wifi")
    output, err := cmd.Output()
    if err != nil {
        return ""
    }

    lines := strings.Split(string(output), "\n")
    for _, line := range lines {
        if strings.HasPrefix(line, "yes:") {
            return strings.TrimPrefix(line, "yes:")
        }
    }

    return ""
}

func (d *Detector) verifyNAS() bool {
    for _, cmd := range d.config.NAS.VerifyCommands {
        if err := exec.Command("sh", "-c", cmd).Run(); err != nil {
            return false
        }
    }
    return true
}
```

### 6. Display Client (`internal/display/client.go`)

```go
package display

import (
    "encoding/json"
    "net"
    "time"

    "go.uber.org/zap"
)

type Client struct {
    socketPath string
    timeout    time.Duration
    logger     *zap.Logger
}

func (c *Client) SendUpdate(status DisplayStatus) error {
    msg := Message{
        Type:      "status_update",
        Timestamp: time.Now(),
        Data:      status,
    }

    data, err := json.Marshal(msg)
    if err != nil {
        return err
    }

    // Connect to Unix socket
    conn, err := net.DialTimeout("unix", c.socketPath, c.timeout)
    if err != nil {
        c.logger.Warn("Failed to connect to display service", zap.Error(err))
        return err
    }
    defer conn.Close()

    // Send message
    _, err = conn.Write(data)
    if err != nil {
        c.logger.Warn("Failed to send display update", zap.Error(err))
    }

    return err
}
```

### 7. State Manager (`internal/state/manager.go`)

```go
package state

import (
    "encoding/json"
    "fmt"
    "os"
    "path/filepath"
    "sync"

    "go.uber.org/zap"
)

type Manager struct {
    stateDir     string
    logger       *zap.Logger
    activeStates map[string]*TransferState
    mu           sync.RWMutex
}

func (m *Manager) Save(ts *TransferState) error {
    m.mu.Lock()
    defer m.mu.Unlock()

    statePath := filepath.Join(m.stateDir, "transfer-state.json")
    tmpPath := statePath + ".tmp"

    // Marshal to JSON
    data, err := json.MarshalIndent(ts, "", "  ")
    if err != nil {
        return err
    }

    // Write to temp file
    file, err := os.Create(tmpPath)
    if err != nil {
        return err
    }
    defer file.Close()

    if _, err := file.Write(data); err != nil {
        return err
    }

    // Sync to disk
    if err := file.Sync(); err != nil {
        return err
    }

    file.Close()

    // Atomic rename
    return os.Rename(tmpPath, statePath)
}

func (m *Manager) Load() (*TransferState, error) {
    statePath := filepath.Join(m.stateDir, "transfer-state.json")

    data, err := os.ReadFile(statePath)
    if err != nil {
        if os.IsNotExist(err) {
            return nil, nil
        }
        return nil, err
    }

    var ts TransferState
    if err := json.Unmarshal(data, &ts); err != nil {
        return nil, err
    }

    return &ts, nil
}
```

## Concurrency Model

### Goroutines

1. **Storage Monitor**: Polls for USB devices
2. **Network Detector**: Checks network status
3. **Display Updater**: Sends periodic updates
4. **Transfer Handler**: One per active transfer (typically just one)

### Channels

- `newCardChan`: Storage Monitor → Main Loop
- `stateChan`: Network Detector → Main Loop
- `ctx.Done()`: Shutdown signal to all goroutines

### Synchronization

- State Manager uses `sync.RWMutex` for concurrent access
- All file operations are sequential (no concurrent file copying)
- Display updates use timeouts to prevent blocking

## Error Handling

### Error Categories

1. **Recoverable**: Network loss, temporary I/O errors
   - Action: Retry with exponential backoff
   - Log warning, continue

2. **User-Actionable**: Unknown card, disk full
   - Action: Display error, wait for intervention
   - Log error, pause

3. **Fatal**: Invalid config, corrupted state
   - Action: Log fatal, exit
   - System will restart via systemd

### Retry Logic

```go
func (e *Engine) copyWithRetry(src, dst string) error {
    var err error
    for attempt := 0; attempt < e.cfg.Transfer.RetryCount; attempt++ {
        if attempt > 0 {
            time.Sleep(time.Duration(e.cfg.Transfer.RetryDelaySeconds) * time.Second)
        }

        _, err = e.copier.CopyWithChecksum(src, dst)
        if err == nil {
            return nil
        }

        e.logger.Warn("Copy failed, retrying",
            zap.Int("attempt", attempt+1),
            zap.Error(err))
    }

    return fmt.Errorf("copy failed after %d attempts: %w",
        e.cfg.Transfer.RetryCount, err)
}
```

## Performance Optimizations

1. **Buffer Size**: 1MB for file copying (USB3 optimized)
2. **Streaming Checksums**: No extra disk reads
3. **Atomic Operations**: Single fsync per file
4. **Efficient Polling**: 2s for storage, 5s for network
5. **Minimal Goroutines**: Only essential background tasks

## Testing Strategy

### Unit Tests

- Each package has `_test.go` files
- Mock interfaces for dependencies
- Table-driven tests for edge cases

### Integration Tests

- Test complete transfer flows
- Simulate power loss
- Test network disconnections
- Verify state recovery

### Benchmarks

- File copy performance
- Checksum calculation speed
- State file I/O latency
