# Testing Strategy

## Overview

Testing the SD Card Manager involves unit tests, integration tests, and hardware testing on the actual Raspberry Pi.

## Test Types

### 1. Unit Tests

Test individual functions and components in isolation.

### 2. Integration Tests

Test complete workflows end-to-end.

### 3. Hardware Tests

Test on actual Raspberry Pi with real hardware.

## Unit Testing

### Running Unit Tests

```bash
# Run all tests
go test ./...

# With coverage
go test -cover ./...

# With coverage report
go test -coverprofile=coverage.out ./...
go tool cover -html=coverage.out -o coverage.html
open coverage.html
```

### Writing Unit Tests

Example test file structure:

```go
// internal/transfer/copier_test.go
package transfer

import (
    "os"
    "path/filepath"
    "testing"
)

func TestCopier_CopyWithChecksum(t *testing.T) {
    // Setup
    tmpDir := t.TempDir()
    srcFile := filepath.Join(tmpDir, "source.txt")
    dstFile := filepath.Join(tmpDir, "dest.txt")

    // Create test file
    testData := []byte("test content")
    if err := os.WriteFile(srcFile, testData, 0644); err != nil {
        t.Fatal(err)
    }

    // Test
    copier := &Copier{bufferSize: 1024}
    checksum, err := copier.CopyWithChecksum(srcFile, dstFile)

    // Verify
    if err != nil {
        t.Errorf("Copy failed: %v", err)
    }

    // Check file exists
    if _, err := os.Stat(dstFile); err != nil {
        t.Errorf("Destination file not created")
    }

    // Check checksum
    expectedChecksum := "9a0364..." // Pre-calculated
    if checksum != expectedChecksum {
        t.Errorf("Checksum mismatch: got %s, want %s", checksum, expectedChecksum)
    }

    // Check content
    dstData, _ := os.ReadFile(dstFile)
    if string(dstData) != string(testData) {
        t.Errorf("Content mismatch")
    }
}
```

### Test Coverage Goals

| Package | Target Coverage |
|---------|----------------|
| `internal/transfer` | 80% |
| `internal/state` | 90% |
| `internal/storage` | 70% |
| `internal/network` | 60% |
| `pkg/fsutil` | 85% |

## Integration Testing

### Test Complete Transfer Flow

```go
// test/integration/transfer_test.go
package integration

import (
    "testing"
    "time"
)

func TestCompleteTransferFlow(t *testing.T) {
    if testing.Short() {
        t.Skip("Skipping integration test")
    }

    // 1. Setup test environment
    env := setupTestEnv(t)
    defer env.Cleanup()

    // 2. Create mock SD card with test files
    sdCard := env.CreateMockSDCard("TestCam", 10) // 10 test files

    // 3. Start transfer
    transfer := env.StartTransfer(sdCard)

    // 4. Wait for SD → SSD phase
    if err := waitForPhase(transfer, "sd_to_ssd_complete", 30*time.Second); err != nil {
        t.Fatal(err)
    }

    // 5. Verify files on SSD
    env.VerifyFilesOnSSD(t, sdCard)

    // 6. Enable test network
    env.EnableNetwork()

    // 7. Wait for SSD → NAS phase
    if err := waitForPhase(transfer, "ssd_to_nas_complete", 60*time.Second); err != nil {
        t.Fatal(err)
    }

    // 8. Verify files on NAS
    env.VerifyFilesOnNAS(t, sdCard)

    // 9. Wait for completion
    if err := waitForPhase(transfer, "complete", 30*time.Second); err != nil {
        t.Fatal(err)
    }

    // 10. Verify files deleted from SD
    env.VerifySDCardEmpty(t, sdCard)
}
```

### Test Power Loss Recovery

```go
func TestPowerLossRecovery(t *testing.T) {
    env := setupTestEnv(t)
    defer env.Cleanup()

    sdCard := env.CreateMockSDCard("TestCam", 100)

    // Start transfer
    transfer := env.StartTransfer(sdCard)

    // Wait for partial completion (50 files)
    waitForFiles(t, transfer, 50)

    // Simulate power loss
    env.KillProcess(transfer)

    // Verify state file
    state := env.LoadState(t)
    if len(state.CompletedFiles) != 50 {
        t.Errorf("Expected 50 completed files, got %d", len(state.CompletedFiles))
    }

    // Restart
    transfer = env.RestartTransfer()

    // Verify recovery
    if transfer.Status != "resuming" {
        t.Errorf("Transfer should be resuming, got: %s", transfer.Status)
    }

    // Wait for completion
    waitForCompletion(t, transfer)

    // Verify all files transferred
    env.VerifyAllFilesTransferred(t, sdCard)
}
```

## Hardware Testing

### Prerequisites

- Actual Raspberry Pi 5
- Waveshare e-Paper HAT installed
- SD card reader
- Test SD cards
- SSD
- Network access to NAS (or mock NAS)

### Manual Test Checklist

#### 1. Display Test

```bash
# SSH into Pi
ssh pi@raspberrypi.local

# Test e-Paper service
sudo systemctl status epaper-display

# Send test message
echo '{"type":"status_update","data":{"operation":"Hardware Test"}}' | \
    nc -U /var/run/epaper-display.sock

# Verify display shows "Hardware Test"
```

#### 2. SD Card Detection Test

- [ ] Insert SD card
- [ ] Check logs: `journalctl -u sdcard-manager -f`
- [ ] Verify card detected
- [ ] Verify label read correctly
- [ ] Remove card
- [ ] Verify detection of removal

#### 3. File Transfer Test

- [ ] Insert SD card with test files
- [ ] Wait for transfer to start
- [ ] Monitor display for progress
- [ ] Verify files appear on SSD
- [ ] Connect to safe network
- [ ] Verify files copy to NAS
- [ ] Verify checksums match
- [ ] Verify files deleted from SD card

#### 4. Network Detection Test

- [ ] Start with no network
- [ ] Verify "Waiting for network" displayed
- [ ] Connect to safe WiFi
- [ ] Verify transfer to NAS starts
- [ ] Disconnect network mid-transfer
- [ ] Verify transfer pauses
- [ ] Reconnect network
- [ ] Verify transfer resumes

#### 5. Power Loss Test

- [ ] Start large transfer
- [ ] Wait for partial completion
- [ ] **Pull power plug**
- [ ] Reconnect power
- [ ] Verify service starts
- [ ] Verify transfer resumes
- [ ] Verify all files eventually transferred
- [ ] Verify no data loss

#### 6. Button Test (Future)

- [ ] Press each button
- [ ] Verify GPIO events logged
- [ ] (When implemented) Verify button actions work

### Performance Benchmarks

Run on actual hardware:

```bash
# Time a 4GB transfer
time {
    # Insert SD card with 4GB of files
    # Wait for transfer to complete
}

# Expected: ~3-5 minutes total
# SD → SSD: ~40s (100 MB/s)
# SSD → NAS: ~80s (50 MB/s)
# Verification: ~40s
# Deletion: <1s
```

## Test Data Generation

### Create Test SD Card

```bash
#!/bin/bash
# Generate test files for SD card testing

MOUNT="/media/sdcard"
COUNT=100
SIZE_KB=1024  # 1MB files

# Create label
echo "TestCam" > $MOUNT/.card-label.txt

# Create test files
mkdir -p $MOUNT/DCIM

for i in $(seq 1 $COUNT); do
    # Generate random file
    dd if=/dev/urandom of=$MOUNT/DCIM/IMG_$(printf "%04d" $i).JPG bs=1024 count=$SIZE_KB
done

echo "Created $COUNT test files"
```

### Mock NAS Server

For testing without real NAS:

```bash
# Install Samba
sudo apt-get install samba

# Create share
sudo mkdir -p /srv/mock-nas
sudo chown nobody:nogroup /srv/mock-nas

# Configure Samba
sudo nano /etc/samba/smb.conf
```

Add:

```ini
[photos]
   path = /srv/mock-nas
   browseable = yes
   writable = yes
   guest ok = yes
   read only = no
```

Restart:

```bash
sudo systemctl restart smbd
```

## Continuous Integration

### GitHub Actions (Example)

```yaml
# .github/workflows/test.yml
name: Test

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2

      - name: Set up Go
        uses: actions/setup-go@v2
        with:
          go-version: 1.21

      - name: Run tests
        run: |
          go test -v -race -coverprofile=coverage.out ./...

      - name: Upload coverage
        uses: codecov/codecov-action@v2
        with:
          files: ./coverage.out
```

## Test Helpers

### Test Environment Setup

```go
type TestEnv struct {
    TmpDir    string
    SSDPath   string
    NASPath   string
    SDPath    string
    StateDir  string
}

func setupTestEnv(t *testing.T) *TestEnv {
    tmpDir := t.TempDir()

    env := &TestEnv{
        TmpDir:   tmpDir,
        SSDPath:  filepath.Join(tmpDir, "ssd"),
        NASPath:  filepath.Join(tmpDir, "nas"),
        SDPath:   filepath.Join(tmpDir, "sd"),
        StateDir: filepath.Join(tmpDir, "state"),
    }

    // Create directories
    os.MkdirAll(env.SSDPath, 0755)
    os.MkdirAll(env.NASPath, 0755)
    os.MkdirAll(env.SDPath, 0755)
    os.MkdirAll(env.StateDir, 0755)

    return env
}

func (e *TestEnv) Cleanup() {
    os.RemoveAll(e.TmpDir)
}
```

## Debugging Tests

### Verbose Output

```bash
go test -v ./internal/transfer
```

### Run Specific Test

```bash
go test -v -run TestCopier_CopyWithChecksum ./internal/transfer
```

### Keep Test Artifacts

```go
func TestWithArtifacts(t *testing.T) {
    tmpDir, _ := os.MkdirTemp("", "test-*")
    // Don't defer cleanup
    t.Logf("Test artifacts in: %s", tmpDir)

    // ... test code ...

    if t.Failed() {
        t.Logf("Preserving artifacts due to failure")
    } else {
        os.RemoveAll(tmpDir)
    }
}
```

## Test Metrics

Track these metrics over time:

- Test coverage percentage
- Test execution time
- Flaky test rate
- Hardware test pass rate

## Best Practices

1. **Isolation**: Each test should be independent
2. **Cleanup**: Always clean up test artifacts
3. **Deterministic**: Tests should be repeatable
4. **Fast**: Unit tests should run in <1s each
5. **Clear Failures**: Good error messages on failure
