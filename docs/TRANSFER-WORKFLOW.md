# Transfer Workflow - Correct Behavior

## Overview

This document clarifies the correct file transfer and deletion behavior for the SD Card Manager system.

## Use Case: Field Operation

**Critical context**: This system is designed for field use where:
- You visit multiple trail cameras in the field
- Each camera has an SD card with photos
- You swap SD cards multiple times, copying to SSD
- **You won't have network access in the field**
- Only when back at HQ will you sync to NAS

**Typical workflow**:
1. **In field**: Visit camera #1, swap SD card → copy to SSD → SD card freed → reuse for camera
2. **In field**: Visit camera #2, swap SD card → copy to SSD → SD card freed → reuse for camera
3. **In field**: Visit camera #3, swap SD card → copy to SSD → SD card freed → reuse for camera
4. (Repeat for many cameras...)
5. **Back at HQ**: Connect to safe network → SSD syncs all accumulated files to NAS

**Why delete from SD immediately**:
- Limited SD cards, need to reuse them for the next camera
- SSD accumulates photos from ALL cameras throughout the day
- When back at HQ, one big sync from SSD → NAS

## Complete Transfer Flow

### Per SD Card (Repeated Many Times in Field)

```
1. SD Card Inserted
   ↓
2. SD → SSD (Copy all files to: /mnt/ssd/{card-label}/{date}/)
   ↓
3. Verify all files on SSD
   ↓
4. Delete ALL files from SD card ← SD card now empty, reuse for next camera!
   ↓
5. Display "Complete - Card ready to reuse"

(Remove SD card, use it for next trail camera, repeat...)
```

### Back at HQ (Once Per Field Trip)

```
1. Raspberry Pi detects safe network (HQ WiFi)
   ↓
2. SSD → NAS (Move ALL accumulated files from all cameras)
   - For each file from each camera:
     • Copy SSD → NAS
     • Verify checksum on NAS
     • Delete from SSD immediately
   ↓
3. Complete (SSD cleaned up, ready for next field trip)
```

## Key Behaviors

### Phase 1: SD → SSD (Batch Copy)

**Actions**:
- Copy ALL files from SD card to SSD
- Calculate SHA256 checksum for each file during copy
- Save state after each file
- Verify all files copied successfully

**Do NOT**:
- Delete anything from SD card yet
- Wait for network
- Copy to NAS

### Phase 2: Delete from SD (Batch Delete)

**Actions**:
- Verify all files exist on SSD
- Delete ALL files from SD card
- Save state after each deletion
- Mark SD transfer complete

**Why delete now?**:
- **Limited SD cards** - You need to reuse them for the next camera
- Trail cams reset filenames based on SD card contents
- Partial deletion would cause filename conflicts
- Once on SSD, files are safe (SSD is reliable storage)
- SD card can be reused immediately for next trail camera
- You might visit 10+ cameras in one field trip with only 2-3 SD cards

### Phase 3: Wait for Network

**Actions**:
- Monitor for safe WiFi/Ethernet connection
- Check NAS accessibility
- Display "Waiting for network" status
- **Continue accepting new SD cards** (can copy more cameras while waiting)

**Field operation**:
- SSD accumulates files from multiple cameras
- Each camera's files in separate directory: `/mnt/ssd/{card-label}/{date}/`
- Example after 3 cameras:
  ```
  /mnt/ssd/
  ├── TrailCam-North/2025-12-03/  (320 files)
  ├── TrailCam-South/2025-12-03/  (180 files)
  └── TrailCam-East/2025-12-03/   (240 files)
  ```

**Do NOT**:
- Start NAS transfer without network
- Delete files from SSD
- Block new SD card transfers (SSD has plenty of space)

### Phase 4: SSD → NAS (Incremental Move)

**Actions - For EACH file from ALL cameras**:
1. Copy file from SSD to NAS
2. Calculate checksum during copy
3. Verify checksum matches stored value
4. **Delete from SSD immediately** (file now only on NAS)
5. Save state
6. Repeat for next file

**Example**: If you visited 10 cameras with average 200 files each:
- 2,000 total files to transfer
- Each file: copy, verify, delete from SSD
- Could take 30-60 minutes depending on network speed
- SSD gradually empties as files move to NAS

**Why delete incrementally?**:
- Frees up SSD space as we go (important for large batches)
- Network transfer is slower, could take time
- Files verified before deletion (checksum match)
- SSD acts as intermediate queue for the entire field trip

**What if network is lost?**:
- Files remaining on SSD are safe
- Resume from last completed file when network returns
- Already-transferred files are on NAS
- Can take Raspberry Pi back to field, collect more cameras

## State Machine Phases

```
IDLE
  ↓ (SD card inserted)
SD_TO_SSD
  ↓ (all files copied)
DELETING_FROM_SD
  ↓ (all files deleted from SD)
WAITING_NETWORK
  ↓ (safe network detected)
SSD_TO_NAS
  ↓ (all files moved to NAS)
COMPLETE
  ↓
IDLE
```

## Safety Guarantees

### SD Card Deletion Safety

**Safe because**:
- All files verified on SSD before deletion
- SSD is reliable intermediate storage
- Power loss = files still on SSD
- No data loss possible

**Risk if we waited**:
- **Can't reuse SD card for next camera** - Field work would halt!
- Would need separate SD card for each camera (expensive, impractical)
- Trail cam might malfunction with full card
- Can't visit multiple cameras in one trip

### SSD Deletion Safety

**Safe because**:
- Each file verified on NAS before deletion from SSD
- Checksum must match
- Incremental = only verified files deleted
- Power loss = remaining files still on SSD

**Risk if we batched**:
- **SSD could fill up** - After a full day collecting from 10+ cameras
- All-or-nothing approach less flexible
- 2,000 files × 2MB average = 4GB+ needs to clear incrementally

## Power Loss Recovery

### During SD → SSD Copy
- **State**: Some files on SSD, some only on SD
- **Recovery**: Resume copying remaining files
- **Safe**: SD card still has all original files

### During SD Deletion
- **State**: Some files deleted from SD, all files on SSD
- **Recovery**: Resume deleting remaining files
- **Safe**: All files on SSD, can re-delete

### During WAITING_NETWORK
- **State**: SD empty, all files on SSD
- **Recovery**: Continue waiting for network
- **Safe**: All files on SSD

### During SSD → NAS Move
- **State**: Some files on NAS, some still on SSD
- **Recovery**: Resume moving remaining files
- **Safe**: Files on NAS stay there, files on SSD get moved

## Comparison to Original (Incorrect) Flow

### ❌ Incorrect Flow (What I Initially Documented)
```
SD → SSD → NAS → Verify Everything → Delete from SD
```

**Problems**:
- SD card tied up until NAS transfer complete
- Can't reuse SD card
- Trail cam issues with full card
- Unnecessary wait

### ✅ Correct Flow
```
SD → SSD → Delete SD → Wait Network → Move SSD to NAS
```

**Benefits**:
- SD card freed up quickly
- SSD acts as reliable queue
- Network independence
- Trail cam can reuse card

## Implementation Notes

### File Status Tracking

Each file needs these status flags:

```go
type FileStatus struct {
    SourcePath      string  // SD card path
    SSDPath         string  // SSD path
    NASPath         string  // NAS path
    Checksum        string  // SHA256

    // Status flags
    CopiedToSSD     bool    // Copied from SD to SSD
    DeletedFromSD   bool    // Deleted from SD card
    MovedToNAS      bool    // Copied to NAS AND deleted from SSD
}
```

### State Transitions

```go
func (e *Engine) runTransferStateMachine(ts *TransferState) error {
    switch ts.CurrentPhase {
    case PhaseSDToSSD:
        e.copyAllToSSD(ts)
        ts.TransitionTo(PhaseDeletingFromSD)

    case PhaseDeletingFromSD:
        e.deleteAllFromSD(ts)
        ts.TransitionTo(PhaseWaitingNetwork)

    case PhaseWaitingNetwork:
        e.waitForNetwork(ts)
        ts.TransitionTo(PhaseSSDToNAS)

    case PhaseSSDToNAS:
        e.moveIncrementallyToNAS(ts)  // Copy + Delete each file
        ts.TransitionTo(PhaseComplete)
    }
}
```

## Testing Checklist

- [ ] SD → SSD copies all files
- [ ] All files verified on SSD
- [ ] ALL files deleted from SD (not partial)
- [ ] Can reuse SD card immediately
- [ ] Network wait doesn't block SD reuse
- [ ] SSD → NAS moves files incrementally
- [ ] Each file deleted from SSD after NAS verify
- [ ] Power loss at any point = safe recovery
- [ ] No data loss in any scenario

## Documentation Updates Needed

Files that need updating:
- ✅ `docs/TRANSFER-WORKFLOW.md` (this file)
- ⏳ `docs/01-architecture/state-machine.md`
- ⏳ `docs/01-architecture/data-flow.md`
- ⏳ `docs/03-operations/file-transfer.md`
- ⏳ `docs/03-operations/power-loss-safety.md`
