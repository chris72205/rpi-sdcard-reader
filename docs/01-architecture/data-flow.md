# Data Flow Documentation

## Overview

This document describes the complete data flow through the SD Card Manager system, from SD card insertion to final file deletion.

## Transfer Lifecycle

### State Machine

```
┌──────┐
│ IDLE │
└───┬──┘
    │ SD Card Inserted
    ▼
┌─────────────┐
│ SD_TO_SSD   │ ◄──┐ Resume after
└─────┬───────┘    │ power loss
      │            │
      │ All files  │
      │ copied     │
      ▼            │
┌──────────────────┐
│ WAITING_NETWORK  │ ◄──┐ Network lost
└─────┬────────────┘    │ during transfer
      │                 │
      │ Safe network    │
      │ detected        │
      ▼                 │
┌─────────────┐         │
│ SSD_TO_NAS  │ ────────┘
└─────┬───────┘
      │ All files
      │ copied to NAS
      ▼
┌─────────────┐
│ VERIFYING   │
└─────┬───────┘
      │ All checksums
      │ verified
      ▼
┌─────────────┐
│ DELETING    │
└─────┬───────┘
      │ All files
      │ deleted from SD
      ▼
┌──────────┐
│ COMPLETE │
└──────────┘
```

## Detailed Flow Diagrams

### 1. SD Card Insertion Flow

```
┌─────────────────┐
│ SD Card Plugged │
│   into USB3     │
└────────┬────────┘
         │
         ▼
┌─────────────────────┐
│ OS Auto-Mount       │
│ /media/sdcard       │
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Storage Monitor     │
│ Detects New Mount   │
└────────┬────────────┘
         │
         ▼
┌─────────────────────────────┐
│ Identify Card               │
│ 1. Check for .card-label.txt│
│ 2. Fall back to UUID lookup │
└────────┬────────────────────┘
         │
         ├─── Label Found ────────────────┐
         │                                │
         │                                ▼
         │                     ┌──────────────────┐
         │                     │ Create Transfer  │
         │                     │ State            │
         │                     └────────┬─────────┘
         │                              │
         │                              ▼
         │                     ┌──────────────────┐
         │                     │ Notify Transfer  │
         │                     │ Engine           │
         │                     └──────────────────┘
         │
         └─── No Label ─────────────────┐
                                        │
                                        ▼
                              ┌──────────────────┐
                              │ Display Error:   │
                              │ Unknown Card     │
                              └──────────────────┘
```

### 2. File Copy Flow (SD → SSD)

```
┌──────────────────┐
│ Start SD → SSD   │
│ Transfer         │
└────────┬─────────┘
         │
         ▼
┌─────────────────────────────┐
│ Scan SD Card Directory      │
│ Build file list             │
└────────┬────────────────────┘
         │
         ▼
┌─────────────────────────────┐
│ Create Destination Dir      │
│ /mnt/ssd/{label}/{date}/    │
└────────┬────────────────────┘
         │
         ▼
┌─────────────────────────────┐
│ For Each File:              │
│                             │
│  ┌────────────────────────┐ │
│  │ Check if completed     │ │
│  │ (resume support)       │ │
│  └───────┬────────────────┘ │
│          │                  │
│          ▼                  │
│  ┌────────────────────────┐ │
│  │ Open source file       │ │
│  └───────┬────────────────┘ │
│          │                  │
│          ▼                  │
│  ┌────────────────────────┐ │
│  │ Create temp dest file  │ │
│  │ {filename}.tmp         │ │
│  └───────┬────────────────┘ │
│          │                  │
│          ▼                  │
│  ┌────────────────────────┐ │
│  │ Copy with 1MB buffer   │ │
│  │ + SHA256 checksum      │ │
│  └───────┬────────────────┘ │
│          │                  │
│          ▼                  │
│  ┌────────────────────────┐ │
│  │ Sync temp file         │ │
│  │ (fsync)                │ │
│  └───────┬────────────────┘ │
│          │                  │
│          ▼                  │
│  ┌────────────────────────┐ │
│  │ Atomic rename          │ │
│  │ .tmp → final name      │ │
│  └───────┬────────────────┘ │
│          │                  │
│          ▼                  │
│  ┌────────────────────────┐ │
│  │ Update state with      │ │
│  │ checksum & save        │ │
│  └───────┬────────────────┘ │
│          │                  │
│          ▼                  │
│  ┌────────────────────────┐ │
│  │ Update display         │ │
│  │ (if 45s elapsed)       │ │
│  └────────────────────────┘ │
│                             │
└────────┬────────────────────┘
         │
         ▼
┌─────────────────────────────┐
│ All files copied?           │
└────┬───────────────────┬────┘
     │ Yes               │ No
     │                   │
     │                   └──── Error ────┐
     │                                   │
     ▼                                   ▼
┌─────────────────────┐      ┌─────────────────────┐
│ Mark phase complete │      │ Log error, retry    │
│ Move to next phase  │      │ or fail transfer    │
└─────────────────────┘      └─────────────────────┘
```

### 3. Network Detection Flow

```
┌─────────────────────┐
│ Network Detector    │
│ (every 5 seconds)   │
└─────────┬───────────┘
          │
          ▼
┌───────────────────────────┐
│ Check WiFi Connection     │
│ - Read SSID               │
│ - Compare to safe list    │
└─────────┬─────────────────┘
          │
          ├──── Match ──────────────┐
          │                         │
          │                         ▼
          │              ┌──────────────────────┐
          │              │ Verify NAS           │
          │              │ - Ping nas.local     │
          │              │ - Check mount        │
          │              └──────┬───────────────┘
          │                     │
          │                     ├─── OK ────────┐
          │                     │               │
          │                     │               ▼
          │                     │    ┌─────────────────┐
          │                     │    │ Notify Engine:  │
          │                     │    │ Network Ready   │
          │                     │    └─────────────────┘
          │                     │
          │                     └─── Fail ─────┐
          │                                    │
          │                                    ▼
          │                         ┌─────────────────┐
          │                         │ NAS Unreachable │
          │                         │ Keep waiting    │
          │                         └─────────────────┘
          │
          └──── No Match ─────────┐
                                  │
                                  ▼
                       ┌─────────────────────┐
                       │ Check Ethernet      │
                       │ - Link status       │
                       │ - Verify NAS        │
                       └──────┬──────────────┘
                              │
                              └─── (same as WiFi)
```

### 4. Verification Flow

```
┌─────────────────────┐
│ Start Verification  │
│ Phase               │
└─────────┬───────────┘
          │
          ▼
┌──────────────────────────────┐
│ For Each File in State:      │
│                              │
│  ┌─────────────────────────┐ │
│  │ Read file on NAS        │ │
│  └──────┬──────────────────┘ │
│         │                    │
│         ▼                    │
│  ┌─────────────────────────┐ │
│  │ Calculate SHA256        │ │
│  └──────┬──────────────────┘ │
│         │                    │
│         ▼                    │
│  ┌─────────────────────────┐ │
│  │ Compare to stored       │ │
│  │ checksum                │ │
│  └──────┬──────────────────┘ │
│         │                    │
│         ├──── Match ─────────┤
│         │                    │
│         └──── Mismatch ──────┤
│                              │
└─────────┬────────────────────┘
          │
          ├──── All Match ───────────┐
          │                          │
          │                          ▼
          │               ┌─────────────────────┐
          │               │ Mark Verification   │
          │               │ Phase Complete      │
          │               └─────────────────────┘
          │
          └──── Any Mismatch ───────┐
                                    │
                                    ▼
                         ┌──────────────────────┐
                         │ Log Error            │
                         │ DO NOT DELETE from SD│
                         │ Display Error        │
                         └──────────────────────┘
```

### 5. Deletion Flow

```
┌─────────────────────┐
│ Start Deletion      │
│ Phase               │
└─────────┬───────────┘
          │
          ▼
┌─────────────────────────────┐
│ Verify Pre-conditions:      │
│ ✓ All files on SSD          │
│ ✓ All files on NAS          │
│ ✓ All checksums verified    │
└─────────┬───────────────────┘
          │
          ├──── OK ─────────────────┐
          │                         │
          │                         ▼
          │              ┌─────────────────────┐
          │              │ For Each File:      │
          │              │                     │
          │              │  ┌────────────────┐ │
          │              │  │ Delete from SD │ │
          │              │  └──────┬─────────┘ │
          │              │         │           │
          │              │         ▼           │
          │              │  ┌────────────────┐ │
          │              │  │ Mark deleted   │ │
          │              │  │ in state       │ │
          │              │  └──────┬─────────┘ │
          │              │         │           │
          │              │         ▼           │
          │              │  ┌────────────────┐ │
          │              │  │ Save state     │ │
          │              │  │ (fsync)        │ │
          │              │  └────────────────┘ │
          │              │                     │
          │              └──────┬──────────────┘
          │                     │
          │                     ▼
          │          ┌──────────────────────┐
          │          │ Mark Transfer        │
          │          │ Complete             │
          │          └──────────────────────┘
          │
          └──── Pre-condition Failed ──────┐
                                           │
                                           ▼
                                ┌──────────────────┐
                                │ Abort Deletion   │
                                │ Log Error        │
                                └──────────────────┘
```

## Display Update Flow

### Display Update Logic

```
┌─────────────────────────┐
│ Display Update Timer    │
│ (runs in goroutine)     │
└─────────┬───────────────┘
          │
          ▼
┌─────────────────────────────────┐
│ Check Current State             │
└─────────┬───────────────────────┘
          │
          ├──── Transferring Files ──────┐
          │                              │
          │                              ▼
          │                   ┌─────────────────────┐
          │                   │ Wait 45 seconds     │
          │                   │ OR on event         │
          │                   └──────┬──────────────┘
          │                          │
          │                          ▼
          │                   ┌─────────────────────┐
          │                   │ Send status update  │
          │                   │ - Progress          │
          │                   │ - Files copied      │
          │                   │ - Bytes transferred │
          │                   └─────────────────────┘
          │
          └──── Idle ────────────────────┐
                                         │
                                         ▼
                              ┌─────────────────────┐
                              │ Wait 5 minutes      │
                              └──────┬──────────────┘
                                     │
                                     ▼
                              ┌─────────────────────┐
                              │ Send status update  │
                              │ - Current time      │
                              │ - SSD space         │
                              │ - IP address        │
                              └─────────────────────┘
```

### Message Flow

```
┌──────────────────┐
│ Go: Display      │
│ Client           │
└────────┬─────────┘
         │
         │ 1. Format status message (JSON)
         ▼
┌──────────────────────────┐
│ {                        │
│   "type": "status_update"│
│   "data": {              │
│     "operation": "...",  │
│     "progress": {...}    │
│   }                      │
│ }                        │
└────────┬─────────────────┘
         │
         │ 2. Connect to Unix socket
         ▼
┌──────────────────────────┐
│ /var/run/                │
│ epaper-display.sock      │
└────────┬─────────────────┘
         │
         │ 3. Send JSON message
         ▼
┌──────────────────┐
│ Python: E-Paper  │
│ Server           │
└────────┬─────────┘
         │
         │ 4. Parse JSON
         ▼
┌──────────────────┐
│ Update internal  │
│ state            │
└────────┬─────────┘
         │
         │ 5. Render to display
         ▼
┌──────────────────┐
│ Display          │
│ Renderer         │
└────────┬─────────┘
         │
         │ 6. Draw on e-Paper HAT
         ▼
┌──────────────────┐
│ Waveshare        │
│ e-Paper HAT      │
└──────────────────┘
```

## Error Flow

### Error Handling Path

```
┌──────────────────┐
│ Error Occurs     │
│ (any component)  │
└────────┬─────────┘
         │
         ▼
┌─────────────────────────────┐
│ Classify Error              │
└────┬───────────────────┬────┘
     │                   │
     │                   │
     ▼                   ▼
┌─────────────┐  ┌──────────────┐
│ Recoverable │  │ Fatal        │
└──────┬──────┘  └──────┬───────┘
       │                │
       │                │
       ▼                ▼
┌─────────────────┐  ┌──────────────────┐
│ Log to state    │  │ Log to state     │
│ and journal     │  │ and journal      │
└──────┬──────────┘  └──────┬───────────┘
       │                    │
       ▼                    ▼
┌─────────────────┐  ┌──────────────────┐
│ Retry with      │  │ Display error    │
│ backoff         │  │ Stop transfer    │
└──────┬──────────┘  └──────┬───────────┘
       │                    │
       ▼                    ▼
┌─────────────────┐  ┌──────────────────┐
│ Update display  │  │ Wait for user    │
│ "Retrying..."   │  │ intervention     │
└─────────────────┘  └──────────────────┘
```

## Power Loss Recovery Flow

```
┌──────────────────┐
│ System Starts    │
│ After Power Loss │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────┐
│ Load state file          │
│ /var/lib/.../state.json  │
└────────┬─────────────────┘
         │
         ▼
┌──────────────────────────┐
│ Check for active         │
│ transfers                │
└────┬────────────────┬────┘
     │                │
     │                │
     ▼                ▼
┌─────────┐   ┌──────────────┐
│ None    │   │ Found active │
│ found   │   │ transfer     │
└────┬────┘   └──────┬───────┘
     │               │
     │               ▼
     │        ┌──────────────────────┐
     │        │ Check if SD card     │
     │        │ still present        │
     │        └──────┬───────────────┘
     │               │
     │               ├──── Present ────┐
     │               │                 │
     │               │                 ▼
     │               │      ┌─────────────────────┐
     │               │      │ Verify files        │
     │               │      │ already copied      │
     │               │      └──────┬──────────────┘
     │               │             │
     │               │             ▼
     │               │      ┌─────────────────────┐
     │               │      │ Resume from last    │
     │               │      │ completed file      │
     │               │      └─────────────────────┘
     │               │
     │               └──── Not Present ───┐
     │                                    │
     │                                    ▼
     │                         ┌─────────────────────┐
     │                         │ Display:            │
     │                         │ "Waiting for card"  │
     │                         └─────────────────────┘
     │
     ▼
┌──────────────────┐
│ Start normal     │
│ operation        │
└──────────────────┘
```

## Performance Optimization Points

### Buffer Sizes

- **File Copy Buffer**: 1MB (optimal for USB3)
- **Socket Buffer**: 4KB (small messages)
- **State File**: <100KB typical

### Parallel Operations

- **Storage monitoring**: Separate goroutine
- **Network detection**: Separate goroutine
- **Display updates**: Separate goroutine
- **File copies**: Sequential (one at a time for safety)

### Timing

- **Network check**: Every 5 seconds
- **Display update (copy)**: Every 45 seconds or on event
- **Display update (idle)**: Every 5 minutes
- **State save**: After each file operation

## Data Integrity Points

Every file operation includes:

1. **Streaming Checksum**: SHA256 calculated during copy
2. **Atomic Write**: Temp file + rename pattern
3. **Sync to Disk**: Fsync before rename
4. **State Persistence**: Save after each file
5. **Verification**: Checksum comparison before deletion
6. **No Early Deletion**: Only after full NAS verification

This ensures **zero data loss** even with power failures.
