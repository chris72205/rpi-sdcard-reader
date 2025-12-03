# File Transfer Operations

## Overview

File transfers are the core operation of the SD Card Manager. This document details the algorithms, optimizations, and safety mechanisms used during file transfers.

## Transfer Workflow

### Complete Transfer Pipeline

```
SD Card → SSD → NAS → Verification → Deletion
```

Each stage must complete successfully before proceeding to the next.

## SD → SSD Transfer

### Algorithm

1. **Scan Source**: Walk SD card directory tree
2. **Build File List**: Create list of all files with full paths
3. **Create Destination**: Make destination directory on SSD
4. **Copy Files**: Transfer each file with checksum
5. **Save State**: Persist state after each file

### Implementation

```go
func (e *Engine) copySDToSSD(ctx context.Context, ts *TransferState) error {
    // 1. Scan SD card
    files, err := e.scanDirectory(ts.CardMountPoint)
    if err != nil {
        return fmt.Errorf("scan failed: %w", err)
    }

    ts.SetFileList(files)
    ts.Save()

    // 2. Create destination directory
    destDir := filepath.Join(e.cfg.Storage.SSDMount, ts.CardID, ts.Date)
    if err := os.MkdirAll(destDir, 0755); err != nil {
        return fmt.Errorf("mkdir failed: %w", err)
    }

    // 3. Copy each file
    for i, file := range ts.Files {
        // Check if already completed (resume support)
        if file.SSDCopied {
            continue
        }

        // Copy with checksum
        checksum, err := e.copier.CopyWithChecksum(
            file.SourcePath,
            file.SSDPath,
        )
        if err != nil {
            return fmt.Errorf("copy failed: %w", err)
        }

        // Update state
        ts.Files[i].Checksum = checksum
        ts.Files[i].SSDCopied = true
        ts.FilesCompleted++
        ts.Save()

        // Update display
        if time.Since(ts.LastDisplayUpdate) > 45*time.Second {
            e.displayClient.SendUpdate(ts.GetDisplayStatus())
            ts.LastDisplayUpdate = time.Now()
        }
    }

    return nil
}
```

### Directory Structure Preservation

**Source** (SD Card):
```
/media/sdcard/
├── DCIM/
│   ├── IMG_0001.JPG
│   ├── IMG_0002.JPG
│   └── VIDEO_0001.MP4
└── .card-label.txt
```

**Destination** (SSD):
```
/mnt/ssd/TrailCam-1/2025-12-03/
├── DCIM/
│   ├── IMG_0001.JPG
│   ├── IMG_0002.JPG
│   └── VIDEO_0001.MP4
```

**Note**: `.card-label.txt` is NOT copied (metadata file).

## SSD → NAS Transfer

### Algorithm

1. **Verify Network**: Check NAS is reachable
2. **Create Destination**: Make directory on NAS
3. **Copy Files**: Transfer each file from SSD
4. **Verify Checksum**: Compare against stored checksum
5. **Save State**: Persist state after each file

### Implementation

```go
func (e *Engine) copySSDToNAS(ctx context.Context, ts *TransferState) error {
    // 1. Verify NAS is accessible
    if !e.isNASAccessible() {
        return fmt.Errorf("NAS not accessible")
    }

    // 2. Create destination directory
    destDir := filepath.Join(e.cfg.Storage.NASMount, ts.CardID, ts.Date)
    if err := os.MkdirAll(destDir, 0755); err != nil {
        return fmt.Errorf("mkdir on NAS failed: %w", err)
    }

    // 3. Copy each file
    for i, file := range ts.Files {
        if file.NASCopied {
            continue
        }

        // Copy from SSD to NAS
        checksum, err := e.copier.CopyWithChecksum(
            file.SSDPath,
            file.NASPath,
        )
        if err != nil {
            return fmt.Errorf("copy to NAS failed: %w", err)
        }

        // Verify checksum matches
        if checksum != file.Checksum {
            return fmt.Errorf("checksum mismatch: %s", file.SourcePath)
        }

        // Update state
        ts.Files[i].NASCopied = true
        ts.Save()

        // Update display
        if time.Since(ts.LastDisplayUpdate) > 45*time.Second {
            e.displayClient.SendUpdate(ts.GetDisplayStatus())
            ts.LastDisplayUpdate = time.Now()
        }
    }

    return nil
}
```

### Network Error Handling

**Network Lost During Transfer**:
1. Detect network disconnection
2. Save current state immediately
3. Transition to WAITING_NETWORK phase
4. Display "Network lost - waiting..."
5. Resume when network returns

## File Copy Implementation

### Optimized Copying

```go
func (c *Copier) CopyWithChecksum(src, dst string) (string, error) {
    // Ensure destination directory exists
    os.MkdirAll(filepath.Dir(dst), 0755)

    // Open source
    srcFile, err := os.Open(src)
    if err != nil {
        return "", err
    }
    defer srcFile.Close()

    // Create temp destination
    tmpDst := dst + ".tmp"
    dstFile, err := os.Create(tmpDst)
    if err != nil {
        return "", err
    }
    defer func() {
        dstFile.Close()
        if err != nil {
            os.Remove(tmpDst)
        }
    }()

    // Setup checksum
    hasher := sha256.New()
    multiWriter := io.MultiWriter(dstFile, hasher)

    // Copy with buffer
    buffer := make([]byte, 1024*1024) // 1MB
    _, err = io.CopyBuffer(multiWriter, srcFile, buffer)
    if err != nil {
        return "", err
    }

    // Sync to disk
    dstFile.Sync()
    dstFile.Close()

    // Atomic rename
    if err = os.Rename(tmpDst, dst); err != nil {
        return "", err
    }

    // Return checksum
    return hex.EncodeToString(hasher.Sum(nil)), nil
}
```

### Key Optimizations

1. **1MB Buffer**: Optimal for USB3 transfers
2. **Streaming Checksum**: Calculate during copy (no extra read)
3. **MultiWriter**: Single pass for copy + checksum
4. **Atomic Rename**: Prevents partial file visibility
5. **Fsync**: Ensures data on disk before rename

## Verification

### Checksum Verification

```go
func (v *Verifier) VerifyFile(path, expectedChecksum string) error {
    file, err := os.Open(path)
    if err != nil {
        return err
    }
    defer file.Close()

    hasher := sha256.New()
    buffer := make([]byte, 1024*1024)

    if _, err := io.CopyBuffer(hasher, file, buffer); err != nil {
        return err
    }

    actualChecksum := hex.EncodeToString(hasher.Sum(nil))

    if actualChecksum != expectedChecksum {
        return fmt.Errorf("checksum mismatch: expected %s, got %s",
            expectedChecksum, actualChecksum)
    }

    return nil
}
```

### Verification Phase

Before deletion, verify ALL files on NAS:

```go
func (e *Engine) verifyNASFiles(ctx context.Context, ts *TransferState) error {
    for i, file := range ts.Files {
        if file.Verified {
            continue
        }

        if err := e.verifier.VerifyFile(file.NASPath, file.Checksum); err != nil {
            // Verification failed - recopy file
            e.logger.Error("Verification failed, recopying",
                zap.String("file", file.SourcePath))

            // Mark as not copied
            ts.Files[i].NASCopied = false
            ts.Save()

            // Transition back to SSD_TO_NAS
            return fmt.Errorf("verification failed: %w", err)
        }

        ts.Files[i].Verified = true
        ts.Save()
    }

    return nil
}
```

## Deletion

### Safe Deletion Algorithm

```go
func (e *Engine) deleteFromSD(ctx context.Context, ts *TransferState) error {
    // Final safety checks
    if !e.preDeleteionChecks(ts) {
        return fmt.Errorf("pre-deletion checks failed")
    }

    // Delete each file
    for i, file := range ts.Files {
        if file.Deleted {
            continue
        }

        // Verify NAS file still exists
        if _, err := os.Stat(file.NASPath); err != nil {
            return fmt.Errorf("NAS file disappeared: %s", file.NASPath)
        }

        // Delete from SD
        if err := os.Remove(file.SourcePath); err != nil {
            // Log but continue
            e.logger.Error("Failed to delete file",
                zap.String("file", file.SourcePath),
                zap.Error(err))
        }

        // Mark deleted
        ts.Files[i].Deleted = true
        ts.Save() // Save after EACH deletion
    }

    return nil
}
```

### Pre-Deletion Checks

```go
func (e *Engine) preDeleteionChecks(ts *TransferState) bool {
    // 1. All files copied to SSD
    for _, file := range ts.Files {
        if !file.SSDCopied {
            return false
        }
    }

    // 2. All files copied to NAS
    for _, file := range ts.Files {
        if !file.NASCopied {
            return false
        }
    }

    // 3. All files verified
    for _, file := range ts.Files {
        if !file.Verified {
            return false
        }
    }

    // 4. NAS still accessible
    if !e.isNASAccessible() {
        return false
    }

    return true
}
```

## Performance Tuning

### Buffer Sizes

**File Copy Buffer**: 1MB
- Larger: May increase memory usage
- Smaller: May reduce throughput
- 1MB: Good balance for USB3

### Concurrency

**Sequential Copying**: One file at a time
- Simpler state management
- More reliable for battery power
- Easier to resume after interruption
- Still fast enough for typical use

**Potential Parallel Copying**:
- Could copy multiple files simultaneously
- Increases complexity
- Higher memory usage
- Marginal speed improvement for our use case

### Expected Performance

| Operation | Speed | Time for 4GB |
|-----------|-------|--------------|
| SD → SSD | ~100 MB/s | ~40s |
| SSD → NAS | ~50 MB/s | ~80s |
| Verification | ~100 MB/s | ~40s |
| Deletion | <1s | <1s |
| **Total** | | **~3 minutes** |

Actual speeds depend on:
- SD card speed
- Network speed (for NAS)
- File count (overhead per file)
- File sizes

## Error Scenarios

### I/O Errors

**Read Error on SD Card**:
- Retry 3 times
- If still fails, mark file as failed
- Continue with other files
- Display error

**Write Error on SSD**:
- Critical error
- Stop transfer
- Display error
- Do not proceed to NAS transfer

**Write Error on NAS**:
- Retry 3 times with backoff
- If network lost, wait for network
- If persistent, fail transfer
- Do not proceed to deletion

### Checksum Mismatches

**Mismatch on SSD**:
- Should never happen (streaming checksum)
- If detected, recopy file

**Mismatch on NAS**:
- Network corruption likely
- Recopy file
- Reverify
- If still fails after 3 attempts, abort

### Space Issues

**SSD Full**:
- Check before each file
- If full, stop transfer
- Display error
- Wait for user intervention

**NAS Full**:
- Check before starting NAS transfer
- If full during transfer, stop
- Do not proceed to deletion
- Files remain on SSD

## Monitoring

### Progress Tracking

```go
type TransferProgress struct {
    Phase           string
    FilesTotal      int
    FilesCompleted  int
    BytesTotal      int64
    BytesCompleted  int64
    CurrentFile     string
    Speed           float64  // MB/s
    EstimatedRemain time.Duration
}
```

### Logging

Every file operation logged:
- File path
- Operation (copy/verify/delete)
- Duration
- Success/failure
- Error details (if failed)

### Display Updates

- During copy: Every 45 seconds
- On events: File complete, phase change, errors
- Shows: Progress, speed, ETA
