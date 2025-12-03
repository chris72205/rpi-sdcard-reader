# Transfer State Machine

## Overview

The transfer state machine manages the lifecycle of file transfers from SD card insertion to completion. It ensures safe, recoverable transfers with clear phases and transitions.

## State Diagram

```
                    ┌──────────────────┐
                    │      IDLE        │ ◄─────────────────┐
                    │                  │                   │
                    │ No active        │                   │
                    │ transfer         │                   │
                    └────────┬─────────┘                   │
                             │                             │
                             │ Event: SD Card Inserted     │
                             │                             │
                             ▼                             │
                    ┌──────────────────┐                   │
                    │   SD_TO_SSD      │                   │
                    │                  │                   │
                    │ Copying files    │ ◄────────┐        │
                    │ SD → SSD         │          │        │
                    └────────┬─────────┘          │        │
                             │                    │        │
                             │ All files copied   │        │
                             │ Checksums saved    │        │
                             │                    │        │
                             ▼                    │        │
                    ┌──────────────────┐          │        │
                    │ WAITING_NETWORK  │          │        │
                    │                  │          │        │
                    │ Polling for safe │          │        │
                    │ network          │ ─────────┘        │
                    └────────┬─────────┘   Power loss:     │
                             │              Resume here     │
                             │                             │
                             │ Event: Safe Network         │
                             │        Detected             │
                             │                             │
                             ▼                             │
                    ┌──────────────────┐                   │
                    │   SSD_TO_NAS     │                   │
                    │                  │                   │
                    │ Copying files    │ ◄────────┐        │
                    │ SSD → NAS        │          │        │
                    └────────┬─────────┘          │        │
                             │                    │        │
                             │ All files copied   │        │
                             │ to NAS             │        │
                             │                    │        │
                             ▼                    │        │
                    ┌──────────────────┐          │        │
                    │   VERIFYING      │          │        │
                    │                  │          │        │
                    │ Checking         │          │        │
                    │ checksums on NAS │ ─────────┘        │
                    └────────┬─────────┘   Network lost:   │
                             │              Retry           │
                             │                             │
                             │ All checksums match         │
                             │                             │
                             ▼                             │
                    ┌──────────────────┐                   │
                    │   DELETING       │                   │
                    │                  │                   │
                    │ Removing files   │                   │
                    │ from SD card     │                   │
                    └────────┬─────────┘                   │
                             │                             │
                             │ All files deleted           │
                             │                             │
                             ▼                             │
                    ┌──────────────────┐                   │
                    │   COMPLETE       │                   │
                    │                  │                   │
                    │ Transfer done    │ ──────────────────┘
                    │ SD card safe to  │    Move to archive
                    │ remove           │    Return to IDLE
                    └──────────────────┘
```

## State Definitions

### IDLE

**Description**: No active transfer in progress. System is monitoring for SD card insertion.

**Entry Conditions**:
- System startup with no incomplete transfers
- Previous transfer completed

**Activities**:
- Monitor USB for new devices
- Display idle status on e-Paper
- Update display every 5 minutes

**Exit Conditions**:
- SD card with valid label inserted

**Transitions**:
- → `SD_TO_SSD`: When valid SD card detected

---

### SD_TO_SSD

**Description**: Copying files from SD card to local SSD storage.

**Entry Conditions**:
- Valid SD card inserted and identified
- SSD has sufficient space

**Activities**:
- Scan SD card for files
- Create destination directory: `/mnt/ssd/{label}/{date}/`
- For each file:
  - Check if already completed (resume support)
  - Copy with 1MB buffer
  - Calculate SHA256 checksum during copy
  - Atomic write (temp file + rename)
  - Save state after each file
- Update display every 45 seconds

**State Data**:
```json
{
  "current_phase": "sd_to_ssd",
  "files_total": 320,
  "files_completed": 145,
  "bytes_total": 4831838208,
  "bytes_completed": 2147483648,
  "checksums": {
    "IMG_0001.JPG": "sha256:abc123...",
    "IMG_0002.JPG": "sha256:def456..."
  }
}
```

**Exit Conditions**:
- All files successfully copied to SSD
- All checksums calculated and saved

**Transitions**:
- → `WAITING_NETWORK`: All files copied successfully
- → `IDLE`: Fatal error or user cancellation

**Error Handling**:
- I/O error on SD card: Retry 3 times, then fail
- I/O error on SSD: Fail immediately (log error)
- SD card removed: Pause, wait for reinsertion
- SSD full: Stop, display error

**Power Loss Recovery**:
- On restart, check state file
- Verify files already copied
- Resume from last completed file
- Revalidate checksums if needed

---

### WAITING_NETWORK

**Description**: Waiting for connection to a safe network where NAS is accessible.

**Entry Conditions**:
- SD → SSD copy completed successfully
- All checksums saved

**Activities**:
- Poll network status every 5 seconds
- Check WiFi SSID against safe list
- Verify NAS reachability (ping + mount check)
- Display waiting status
- Update display every 45 seconds

**State Data**:
```json
{
  "current_phase": "waiting_network",
  "waiting_since": "2025-12-03T14:35:00Z",
  "checks_performed": 120,
  "last_network": "Unknown WiFi"
}
```

**Exit Conditions**:
- Safe network detected and NAS reachable

**Transitions**:
- → `SSD_TO_NAS`: Safe network available
- → `IDLE`: User cancellation

**Display Messages**:
- "Waiting for network..."
- "Wrong network: {ssid}"
- "NAS unreachable"

**Timeout**:
- None - will wait indefinitely
- User can cancel via button (future feature)

---

### SSD_TO_NAS

**Description**: Copying files from SSD to NAS over the network.

**Entry Conditions**:
- Safe network connected
- NAS mount accessible
- SD → SSD copy completed

**Activities**:
- Create destination directory: `/mnt/nas/{label}/{date}/`
- For each file:
  - Check if already copied (resume support)
  - Copy from SSD to NAS
  - Calculate checksum during copy
  - Compare to stored checksum
  - Save state after each file
- Update display every 45 seconds

**State Data**:
```json
{
  "current_phase": "ssd_to_nas",
  "files_total": 320,
  "files_completed": 145,
  "bytes_total": 4831838208,
  "bytes_completed": 2147483648,
  "nas_path": "//nas.local/photos/TrailCam-1/2025-12-03"
}
```

**Exit Conditions**:
- All files successfully copied to NAS

**Transitions**:
- → `VERIFYING`: All files copied
- → `WAITING_NETWORK`: Network lost during transfer

**Error Handling**:
- Network lost: Save state, return to WAITING_NETWORK
- NAS write error: Retry 3 times with backoff
- Checksum mismatch: Retry copy
- NAS full: Stop, display error

**Network Monitoring**:
- Check network every 30 seconds during copy
- If lost, pause immediately and save state
- Resume when network returns

---

### VERIFYING

**Description**: Final verification that all files on NAS match checksums.

**Entry Conditions**:
- All files copied to NAS
- Network still available

**Activities**:
- For each file on NAS:
  - Read file
  - Calculate SHA256
  - Compare to stored checksum
  - Mark as verified
- Update display every 45 seconds

**State Data**:
```json
{
  "current_phase": "verifying",
  "files_total": 320,
  "files_verified": 145,
  "mismatches": []
}
```

**Exit Conditions**:
- All checksums match

**Transitions**:
- → `DELETING`: All checksums verified
- → `SSD_TO_NAS`: Checksum mismatch (recopy file)
- → `IDLE`: Fatal error (display error)

**Error Handling**:
- Checksum mismatch: Log error, recopy file
- File missing: Recopy file
- Network lost: Wait for network, retry
- Multiple failures on same file: Abort, display error

**Critical**:
- DO NOT proceed to deletion if any verification fails
- This is the last safety check before data loss point

---

### DELETING

**Description**: Deleting files from SD card. Point of no return.

**Entry Conditions**:
- All files verified on NAS
- All checksums match
- NAS still accessible (verify before starting)

**Pre-Deletion Checks**:
```
✓ All files exist on SSD
✓ All files exist on NAS
✓ All checksums verified
✓ Network still available
✓ NAS mount still accessible
```

**Activities**:
- Final verification of pre-conditions
- For each file on SD card:
  - Verify NAS file still exists
  - Delete from SD card
  - Mark as deleted in state
  - Save state immediately
- Update display after each deletion

**State Data**:
```json
{
  "current_phase": "deleting",
  "files_total": 320,
  "files_deleted": 145,
  "deletion_started": "2025-12-03T14:45:00Z"
}
```

**Exit Conditions**:
- All files deleted from SD card

**Transitions**:
- → `COMPLETE`: All files deleted
- → `IDLE`: Pre-condition check failed (ABORT)

**Error Handling**:
- File deletion fails: Log error, continue with others
- SD card removed: Mark as complete (files already deleted)
- NAS file disappears: ABORT, do not delete remaining

**Power Loss Recovery**:
- On restart, check which files already deleted
- Verify NAS files still exist before continuing
- Resume deletion from last deleted file

**Critical Safety**:
- This is the ONLY phase where data can be lost
- All pre-conditions must pass
- State saved after EACH file deletion
- If ANY check fails, ABORT entire deletion

---

### COMPLETE

**Description**: Transfer complete. All files safely on NAS and deleted from SD card.

**Entry Conditions**:
- All files deleted from SD card
- Transfer successful

**Activities**:
- Mark transfer as complete in state
- Move transfer record to completed list
- Display completion message
- Clean up temporary state after 7 days

**State Data**:
```json
{
  "current_phase": "complete",
  "completed_at": "2025-12-03T14:50:00Z",
  "files_transferred": 320,
  "bytes_transferred": 4831838208,
  "duration_seconds": 450,
  "card_id": "TrailCam-1",
  "destinations": {
    "ssd": "/mnt/ssd/TrailCam-1/2025-12-03",
    "nas": "//nas.local/photos/TrailCam-1/2025-12-03"
  }
}
```

**Exit Conditions**:
- User removes SD card
- 60 seconds of idle time

**Transitions**:
- → `IDLE`: After timeout or SD card removed

**Display Message**:
- "Transfer Complete!"
- "320 files copied"
- "SD card safe to remove"

---

## State Transitions

### Valid Transitions

| From State       | To State         | Trigger                          |
|------------------|------------------|----------------------------------|
| IDLE             | SD_TO_SSD        | Valid SD card inserted           |
| SD_TO_SSD        | WAITING_NETWORK  | All files copied to SSD          |
| SD_TO_SSD        | IDLE             | Fatal error or cancellation      |
| WAITING_NETWORK  | SSD_TO_NAS       | Safe network detected            |
| WAITING_NETWORK  | IDLE             | User cancellation                |
| SSD_TO_NAS       | VERIFYING        | All files copied to NAS          |
| SSD_TO_NAS       | WAITING_NETWORK  | Network lost                     |
| VERIFYING        | DELETING         | All checksums match              |
| VERIFYING        | SSD_TO_NAS       | Checksum mismatch (recopy)       |
| VERIFYING        | IDLE             | Fatal verification error         |
| DELETING         | COMPLETE         | All files deleted                |
| DELETING         | IDLE             | Pre-condition check failed       |
| COMPLETE         | IDLE             | Timeout or card removed          |

### Invalid Transitions

These transitions should NEVER occur:

- `IDLE` → `VERIFYING` (must copy first)
- `SD_TO_SSD` → `DELETING` (must verify first)
- `WAITING_NETWORK` → `DELETING` (must copy to NAS first)
- `VERIFYING` → `SD_TO_SSD` (wrong direction)

## State Persistence

### State File Location

`/var/lib/sdcard-manager/state/transfer-state.json`

### Save Frequency

- After EVERY file operation
- On phase transitions
- On error occurrences
- Every 30 seconds as heartbeat

### Atomic Writes

```go
func (s *StateManager) Save() error {
    // 1. Write to temp file
    tmpPath := s.statePath + ".tmp"
    file, _ := os.Create(tmpPath)
    json.NewEncoder(file).Encode(s.state)

    // 2. Sync to disk
    file.Sync()
    file.Close()

    // 3. Atomic rename
    os.Rename(tmpPath, s.statePath)

    return nil
}
```

## Recovery Scenarios

### Scenario 1: Power Loss During SD_TO_SSD

```
1. System restarts
2. Load state file
3. Find incomplete transfer in SD_TO_SSD phase
4. Check if SD card still present
   - If yes: Resume from last completed file
   - If no: Display "Waiting for card X"
5. Continue copying remaining files
```

### Scenario 2: Power Loss During DELETING

```
1. System restarts
2. Load state file
3. Find incomplete transfer in DELETING phase
4. Check which files already deleted (from state)
5. Verify NAS files still exist for undeleted files
6. Resume deletion of remaining files
```

### Scenario 3: Network Lost During SSD_TO_NAS

```
1. Detect network disconnection
2. Save current state immediately
3. Transition to WAITING_NETWORK
4. Display "Network lost - waiting..."
5. When network returns, resume from last completed file
```

### Scenario 4: Checksum Mismatch During VERIFYING

```
1. Detect checksum mismatch
2. Log error with file details
3. Recopy file from SSD to NAS
4. Recalculate checksum
5. If still fails after 3 attempts:
   - Abort transfer
   - Display error
   - DO NOT delete from SD card
```

## State Machine Guarantees

### Safety Guarantees

1. **No Data Loss**: Files never deleted until verified on NAS
2. **Atomicity**: Each phase completes fully or not at all
3. **Idempotency**: Operations can be retried safely
4. **Durability**: State persisted with fsync after each operation
5. **Consistency**: State file always represents truth

### Progress Guarantees

1. **Forward Progress**: System always makes progress unless blocked
2. **Resume Capability**: Can resume from any phase after interruption
3. **Eventual Completion**: Will complete if preconditions met
4. **Timeout Handling**: No infinite waits without user notification

## Testing the State Machine

### Unit Tests

Test each state transition:

```go
func TestStateTransition_IdleToSDToSSD(t *testing.T)
func TestStateTransition_SDToSSDToWaiting(t *testing.T)
func TestStateTransition_NetworkLossDuringSSDToNAS(t *testing.T)
func TestStateTransition_PowerLossDuringDeleting(t *testing.T)
```

### Integration Tests

Test complete flows:

```go
func TestCompleteFlow_HappyPath(t *testing.T)
func TestCompleteFlow_WithPowerLoss(t *testing.T)
func TestCompleteFlow_WithNetworkLoss(t *testing.T)
func TestCompleteFlow_WithChecksumMismatch(t *testing.T)
```

### State Invariants

Test these invariants hold at all times:

1. Only one active transfer at a time
2. State file always valid JSON
3. File checksums never change once calculated
4. Completed files never reprocessed
5. Deleted files marked in state
