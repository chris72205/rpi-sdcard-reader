# Power-Loss Safety

## Overview

The SD Card Manager is designed to survive power loss at any point during operation. This document explains the mechanisms that ensure no data is lost even if power is cut mid-transfer.

## Core Safety Principles

### 1. Copy-Then-Delete Workflow

**Never delete source until destination verified.**

```
SD Card (source) ──copy──> SSD ──copy──> NAS ──verify──> Delete from SD
                    ↑                      ↑               ↑
                    Safe                   Safe            ONLY safe point
```

If power lost at any point before deletion, source data remains intact.

### 2. State Persistence

**Save state after every file operation.**

Every file copied, verified, or deleted is immediately recorded to disk with fsync. On restart, the system knows exactly where it left off.

### 3. Atomic Operations

**No partial writes visible.**

All file operations use atomic patterns:
- Write to `.tmp` file
- Fsync
- Rename to final name

Rename is atomic at filesystem level - file either exists completely or not at all.

### 4. Verification Before Deletion

**Triple-check before point of no return.**

Before deleting anything from SD card:
1. Verify all files on SSD
2. Verify all files on NAS
3. Verify all checksums match
4. Verify NAS still accessible

## State File Design

### Location

`/var/lib/sdcard-manager/state/transfer-state.json`

### Structure

```json
{
  "id": "transfer-abc123",
  "card_id": "TrailCam-1",
  "card_uuid": "1234-5678",
  "started_at": "2025-12-03T14:30:00Z",
  "current_phase": "sd_to_ssd",
  "files": [
    {
      "source_path": "/media/sdcard/IMG_0001.JPG",
      "ssd_path": "/mnt/ssd/TrailCam-1/2025-12-03/IMG_0001.JPG",
      "nas_path": "/mnt/nas/TrailCam-1/2025-12-03/IMG_0001.JPG",
      "checksum": "sha256:abc123...",
      "ssd_copied": true,
      "nas_copied": false,
      "verified": false,
      "deleted": false
    }
  ]
}
```

### Atomic State Updates

```go
func (s *StateManager) Save(ts *TransferState) error {
    tmpPath := s.statePath + ".tmp"

    // 1. Write to temp file
    file, err := os.Create(tmpPath)
    if err != nil {
        return err
    }
    defer file.Close()

    data, _ := json.MarshalIndent(ts, "", "  ")
    if _, err := file.Write(data); err != nil {
        return err
    }

    // 2. Sync to disk (critical!)
    if err := file.Sync(); err != nil {
        return err
    }

    file.Close()

    // 3. Atomic rename
    return os.Rename(tmpPath, s.statePath)
}
```

**Key**: `Sync()` ensures data on disk before rename. Without it, power loss could result in partial state file.

## Recovery Scenarios

### Scenario 1: Power Loss During SD → SSD

**State Before Power Loss**:
- 100 files total
- 45 files copied to SSD
- State saved after file #45

**On Restart**:
1. Load state file
2. See phase = "sd_to_ssd"
3. See 45 files marked as `ssd_copied = true`
4. Check if SD card still present
5. If present: Resume from file #46
6. If not present: Display "Waiting for card TrailCam-1"

**Verification**:
- Verify checksums of 45 already-copied files
- If mismatch detected, recopy that file
- Continue with remaining files

### Scenario 2: Power Loss During SSD → NAS

**State Before Power Loss**:
- All files on SSD
- 20 files copied to NAS
- State saved after file #20

**On Restart**:
1. Load state file
2. See phase = "ssd_to_nas"
3. See 20 files marked as `nas_copied = true`
4. Check if NAS accessible
5. If yes: Verify 20 files on NAS, resume from #21
6. If no: Wait for network connection

**Network Check**:
- Verify NAS still mounted
- Ping NAS host
- Verify 20 files still exist on NAS
- Compare checksums of NAS files

### Scenario 3: Power Loss During Deletion

**State Before Power Loss**:
- All files verified on NAS
- 10 files deleted from SD
- State saved after file #10

**On Restart**:
1. Load state file
2. See phase = "deleting"
3. See 10 files marked as `deleted = true`
4. **Critical**: Verify NAS files still exist
5. If all NAS files exist: Resume deletion from file #11
6. If any NAS file missing: ABORT - do not delete remaining

**Safety Check**:
```go
func (e *Engine) resumeDeletion(ts *TransferState) error {
    // Verify NAS files still exist
    for _, file := range ts.Files {
        if _, err := os.Stat(file.NASPath); err != nil {
            return fmt.Errorf("NAS file missing after power loss: %s", file.NASPath)
        }
    }

    // Safe to continue deletion
    return e.deleteFromSD(ts)
}
```

### Scenario 4: Corruption Detection

**Corrupted State File**:
- Invalid JSON
- Missing required fields
- Impossible state (e.g., verified but not copied)

**Response**:
1. Log critical error
2. Move corrupted file to `.corrupted`
3. Display error to user
4. Do not attempt automatic recovery
5. Manual intervention required

## File Operation Safety

### Atomic File Writes

**Pattern**:
```go
// Write to temp
tmpPath := path + ".tmp"
file, _ := os.Create(tmpPath)
file.Write(data)

// Sync to disk
file.Sync()
file.Close()

// Atomic rename
os.Rename(tmpPath, path)
```

**Why Safe**:
- Rename is atomic (POSIX guarantee)
- Power loss during write: temp file incomplete, original untouched
- Power loss after sync: temp file complete, rename happens on recovery
- Power loss during rename: Either old or new file exists, never partial

### Checksum Verification

**Why SHA256**:
- Cryptographically secure
- Detects corruption reliably
- Fast enough for our use case
- Standard library support

**When Calculated**:
- During first copy (SD → SSD)
- Stored in state file
- Verified during SSD → NAS copy
- Verified again before deletion

**Corruption Detection**:
```go
if calculatedChecksum != storedChecksum {
    // File corrupted during copy or on disk
    // Recopy from source
    return errChecksumMismatch
}
```

## Filesystem Considerations

### Fsync Guarantees

**What fsync() does**:
- Flushes file data to disk
- Flushes file metadata to disk
- Returns only when data persistent

**What it doesn't guarantee**:
- Parent directory metadata (need fsync on dir too)
- Disk cache (handled by disk controller)

**Our Usage**:
```go
file.Write(data)
file.Sync()  // fsync() called here
file.Close()
```

### Ext4 Considerations

SSD typically formatted as ext4:

**Benefits**:
- Journaling protects metadata
- Atomic rename
- Good fsync support

**Settings**:
```
/mnt/ssd ext4 defaults,noatime 0 2
```

- `noatime`: Don't update access times (faster, less wear)

### CIFS/SMB Considerations

NAS mounted via CIFS:

**Challenges**:
- Network protocol, not local filesystem
- Fsync may not guarantee remote durability
- Network interruption during write

**Mitigations**:
- Verify checksums after copy
- Don't delete from SD until verification complete
- If verification fails, recopy

## Testing Power-Loss Safety

### Integration Test

```go
func TestPowerLossRecovery(t *testing.T) {
    // 1. Start transfer
    transfer := startTransfer(t, testSDCard)

    // 2. Wait for partial completion
    waitForFiles(t, transfer, 20)

    // 3. Simulate power loss (kill process)
    killProcess(t, transfer)

    // 4. Verify state file exists and is valid
    state := loadState(t)
    assert.Equal(t, 20, len(state.CompletedFiles))

    // 5. Restart process
    transfer = restartTransfer(t)

    // 6. Verify recovery
    assert.Equal(t, "Resuming transfer", transfer.Status)

    // 7. Wait for completion
    waitForCompletion(t, transfer)

    // 8. Verify all files transferred
    verifyAllFiles(t, transfer)
}
```

### Manual Testing

1. Start transfer of large number of files
2. Monitor state file updates
3. Pull power plug mid-transfer
4. Restart system
5. Verify transfer resumes correctly
6. Check no files lost or corrupted

## Failure Modes

### Acceptable Failures

These result in retry, not data loss:

- Network disconnection during NAS copy
- SD card removed during copy
- Transient I/O errors
- Checksum mismatch (recopy)

### Unacceptable Failures

These should NEVER happen:

- Data deleted from SD before verified on NAS
- Partial file visible to user
- Corrupted files on destination
- State file inconsistent with reality

### Critical Path

**Point of No Return**: Deletion phase

Before this phase:
- All source data intact on SD card
- Power loss = resume transfer
- No data can be lost

During this phase:
- Triple verification before each deletion
- State saved after each deletion
- If NAS files disappear, STOP immediately

## Best Practices

### Configuration

```yaml
transfer:
  verify_checksums: true        # Always verify
  retry_count: 3                # Retry failed operations
  retry_delay_seconds: 30       # Wait before retry
```

### Monitoring

Watch for:
- Repeated recovery attempts (may indicate hardware issue)
- Checksum mismatches (may indicate failing hardware)
- State file corruption (filesystem issues)

### Maintenance

- Test recovery periodically
- Verify state file readable
- Check filesystem health (`fsck`)
- Monitor disk SMART data

## Recovery Guarantees

### What We Guarantee

1. **No Silent Data Loss**: If data is deleted from source, it's verified on destination
2. **Resumable**: Transfer can be resumed from any interruption point
3. **Atomic State**: State file always consistent (never partially written)
4. **Verified Integrity**: All files checksummed and verified

### What We Don't Guarantee

1. **Performance**: Recovery may be slower than normal transfer
2. **Infinite Retries**: After max retries, transfer may fail
3. **Hardware Failures**: Cannot recover from failed SD card or disk
4. **User Errors**: Cannot recover from manual file deletion

## Debugging

### State File Issues

```bash
# Check state file
cat /var/lib/sdcard-manager/state/transfer-state.json | jq

# Validate JSON
jq empty /var/lib/sdcard-manager/state/transfer-state.json

# Check last modification
ls -l /var/lib/sdcard-manager/state/

# View state history
journalctl -u sdcard-manager | grep "State saved"
```

### Recovery Logs

```bash
# Check for recovery events
journalctl -u sdcard-manager | grep -i recover

# See what files were resumed
journalctl -u sdcard-manager | grep "Resuming"

# Check for failures
journalctl -u sdcard-manager | grep ERROR
```
