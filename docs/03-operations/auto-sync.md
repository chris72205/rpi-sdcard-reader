# Auto-Sync Settings

## Overview

Auto-sync controls automatic file transfer when SD cards are inserted. Three independent settings determine system behavior for known cards, unknown cards, and auto-configuration.

**All settings default to disabled** for safety and user control.

## Settings

### Auto-sync known cards

**Setting**: `sync_auto_known_cards`
**Default**: Disabled

**When enabled**:
1. Known card inserted
2. Files automatically copied SD→SSD
3. Image files deleted from SD card
4. System waits for safe network
5. Files synced SSD→NAS
6. Transfer complete

**When disabled**:
- Card detected
- Display shows: "Card detected: {label}"
- Waits for manual sync (future button press)

### Auto-sync unknown cards

**Setting**: `sync_auto_unknown_cards`
**Default**: Disabled

**When enabled**:
1. Unknown card inserted (no label, no UUID mapping)
2. Files automatically copied to `/mnt/ssd/UNKNOWN-{UUID}/`
3. Image files deleted from SD card
4. System waits for safe network
5. Files synced to NAS under same path
6. Card remains unknown (not added to database)

**When disabled**:
- Unknown card detected
- Display shows: "Unknown card - insert labeled card"
- No sync performed

**Note**: If "Auto-configure unknown cards" is enabled, this setting is not used (card gets configured first).

### Auto-configure unknown cards

**Setting**: `sync_auto_configure_unknown`
**Default**: Disabled

**When enabled**:
1. Unknown card inserted
2. System generates label: `CAMERA-{random}-{uuid[:8]}`
3. Creates `.card-label.txt` on SD card
4. Adds UUID→label mapping to database
5. Card becomes "known"
6. **Then checks "Auto-sync known cards"**:
   - If enabled: proceeds with automatic sync
   - If disabled: waits for manual sync

**When disabled**:
- Unknown cards remain unconfigured
- Falls back to "Auto-sync unknown cards" behavior

## Workflow Examples

### Scenario 1: All Disabled (Default)

**Settings**:
- Auto-sync known cards: ☐
- Auto-sync unknown cards: ☐
- Auto-configure unknown cards: ☐

**Known card inserted**:
1. System detects card
2. Display shows: "Card detected: TrailCam-North"
3. Waits for manual sync

**Unknown card inserted**:
1. System detects card
2. Display shows: "Unknown card - insert labeled card"
3. No action taken

### Scenario 2: Auto-sync Known Only

**Settings**:
- Auto-sync known cards: ☑
- Auto-sync unknown cards: ☐
- Auto-configure unknown cards: ☐

**Known card inserted**:
1. System detects card
2. Automatically syncs SD→SSD→NAS
3. Deletes image files from SD
4. Card ready for reuse

**Unknown card inserted**:
1. System detects card
2. Display shows: "Unknown card"
3. No sync performed

### Scenario 3: Auto-configure + Manual Sync

**Settings**:
- Auto-sync known cards: ☐
- Auto-sync unknown cards: ☐
- Auto-configure unknown cards: ☑

**Unknown card inserted**:
1. System generates label: `CAMERA-x7k9-a1b2c3d4`
2. Creates `.card-label.txt` on card
3. Adds to database
4. Display shows: "Card detected: CAMERA-x7k9-a1b2c3d4"
5. Waits for manual sync

**Next insertion of same card**:
1. Recognized as known card (has label file)
2. Display shows detection
3. Waits for manual sync (auto-sync known is disabled)

### Scenario 4: Fully Automatic

**Settings**:
- Auto-sync known cards: ☑
- Auto-sync unknown cards: ☐
- Auto-configure unknown cards: ☑

**Known card inserted**:
1. System detects card
2. Automatically syncs SD→SSD→NAS
3. Deletes image files
4. Card ready for reuse

**Unknown card inserted**:
1. System generates label: `CAMERA-j3m8-5a7e1d9f`
2. Creates `.card-label.txt`
3. Adds to database
4. **Immediately syncs** (card is now "known" + auto-sync known enabled)
5. Deletes image files
6. Card ready for reuse

**Next insertion**:
- Recognized as known card
- Automatically syncs (same as any known card)

### Scenario 5: Auto-sync Unknown Only

**Settings**:
- Auto-sync known cards: ☐
- Auto-sync unknown cards: ☑
- Auto-configure unknown cards: ☐

**Known card inserted**:
1. System detects card
2. Display shows detection
3. Waits for manual sync

**Unknown card inserted**:
1. System detects card
2. Syncs to `/mnt/ssd/UNKNOWN-{UUID}/`
3. Deletes image files
4. Card remains unknown (not configured)

**Next insertion of same card**:
- Still recognized as unknown (no label file)
- Syncs to same `UNKNOWN-{UUID}` path
- Not ideal - consider using auto-configure instead

## Configuration

### Via e-Paper Display (Recommended)

1. Press Settings button (Button 4)
2. Navigate to "Synchronization"
3. Press Select to enter submenu
4. Use ↑/↓ to navigate options
5. Press Select to toggle checkboxes (☐ ↔ ☑)
6. Press Back to save

**Changes take effect immediately** - no restart needed.

### Via Database (Advanced)

```bash
# Enable auto-sync for known cards
sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db \
  "UPDATE settings SET value='true' WHERE key='sync_auto_known_cards'"

# Enable auto-sync for unknown cards
sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db \
  "UPDATE settings SET value='true' WHERE key='sync_auto_unknown_cards'"

# Enable auto-configure unknown cards
sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db \
  "UPDATE settings SET value='true' WHERE key='sync_auto_configure_unknown'"

# View current settings
sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db \
  "SELECT key, value FROM settings WHERE key LIKE 'sync_%'"
```

No restart needed - settings read on each card insertion.

## File Deletion Behavior

When auto-sync is enabled, **only image and video files** are deleted from SD cards after successful SSD copy.

### Deleted Formats

**Images**:
- JPG, JPEG
- RAW
- CR2, CR3 (Canon)
- NEF (Nikon)
- ARW (Sony)
- DNG (Adobe/generic)
- ORF (Olympus)
- RW2 (Panasonic)
- PEF (Pentax)
- RAF (Fujifilm)

**Videos**:
- MP4, MOV
- AVI, MTS

### Preserved Files

- `.card-label.txt` (card identification)
- Camera configuration files
- Firmware update files
- Hidden system files (`.Trashes`, `.fseventsd`, etc.)
- Non-image files in DCIM directories
- Camera-specific metadata

**This ensures SD cards can be reused immediately while maintaining camera settings.**

## Safety Mechanisms

### Network Safety

Auto-sync respects network safety settings:

1. SD→SSD transfer happens immediately
2. Image files deleted from SD (enables card reuse)
3. **SSD→NAS waits for safe network**
4. System detects WiFi SSID or ethernet
5. Verifies NAS reachability
6. Only then syncs to NAS

Files remain safely on SSD until safe network available.

### Power Loss Safety

Every file operation persisted to database:

1. File copied to SSD
2. State saved with fsync
3. If power lost: resume on next boot
4. Already-copied files skipped
5. Transfer continues from last checkpoint

### Verification

Before deletion:

1. All files copied to SSD ✓
2. All files copied to NAS ✓
3. All checksums verified ✓
4. NAS still accessible ✓
5. Then delete from SD

## Manual Sync vs Auto-Sync

**Auto-sync settings do NOT affect manual sync operations.**

When manual sync is triggered (future feature):
- Works regardless of settings
- Always syncs detected card
- Uses same transfer pipeline
- Same safety mechanisms

Auto-sync settings only control **automatic behavior on card insertion**.

## Monitoring

### Logs

Auto-sync decisions logged:

```bash
# Watch auto-sync in action
journalctl -u sdcard-manager -f

# Example output:
# Known SD card detected, label: TrailCam-North
# Auto-sync enabled for known cards, starting sync
# Card processing started
```

### Display Updates

E-Paper display shows:

**During auto-sync**:
```
Copying to SSD...
Progress: 45/120 files
Speed: 95 MB/s
```

**When waiting**:
```
Card: TrailCam-North
Press SYNC to start
```

### Database State

Check current settings:

```bash
sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db << EOF
SELECT
  key,
  value,
  CASE value
    WHEN 'true' THEN '☑'
    ELSE '☐'
  END as enabled
FROM settings
WHERE key LIKE 'sync_%'
ORDER BY key;
EOF
```

Output:
```
sync_auto_configure_unknown|false|☐
sync_auto_known_cards|true|☑
sync_auto_unknown_cards|false|☐
```

## Recommendations

### For Most Users

**Recommended**:
- Auto-sync known cards: ☑ Enabled
- Auto-sync unknown cards: ☐ Disabled
- Auto-configure unknown cards: ☑ Enabled

**Why**:
- Known cards sync automatically (zero effort)
- Unknown cards get configured automatically
- Human can verify auto-generated labels later
- Maximum convenience with safety

### For Controlled Environments

**Recommended**:
- Auto-sync known cards: ☐ Disabled
- Auto-sync unknown cards: ☐ Disabled
- Auto-configure unknown cards: ☐ Disabled

**Why**:
- Full manual control
- Review files before sync
- Explicit approval for each operation
- Maximum safety for critical data

### For High-Volume Operations

**Recommended**:
- Auto-sync known cards: ☑ Enabled
- Auto-sync unknown cards: ☑ Enabled
- Auto-configure unknown cards: ☑ Enabled

**Why**:
- Zero manual intervention
- Unknown cards still synced (no data loss)
- Can be configured later if needed
- Maximum throughput

### For Field Operations

**Recommended**:
- Auto-sync known cards: ☑ Enabled
- Auto-sync unknown cards: ☐ Disabled
- Auto-configure unknown cards: ☐ Disabled

**Why**:
- Known cards sync automatically in field
- Unknown cards flagged for attention
- Prevents auto-labeling unexpected cards
- Balance of automation and control

## Troubleshooting

### Auto-sync Not Working

**Symptom**: Card detected but no automatic sync

**Check**:
1. Verify setting enabled:
   ```bash
   sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db \
     "SELECT value FROM settings WHERE key='sync_auto_known_cards'"
   ```

2. Check card is recognized as "known":
   ```bash
   journalctl -u sdcard-manager -n 20 | grep "SD card detected"
   ```

3. Look for errors in logs:
   ```bash
   journalctl -u sdcard-manager -n 50 | grep -i error
   ```

### Auto-configure Not Creating Label

**Symptom**: Unknown card not auto-configured

**Check**:
1. Verify setting enabled:
   ```bash
   sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db \
     "SELECT value FROM settings WHERE key='sync_auto_configure_unknown'"
   ```

2. Check SD card is writable:
   ```bash
   touch /media/sdcard/test.txt && rm /media/sdcard/test.txt
   ```

3. Check logs for permission errors:
   ```bash
   journalctl -u sdcard-manager -n 50 | grep "Failed to create label"
   ```

### Files Not Deleted from SD

**Symptom**: Image files remain after sync

**Possible causes**:
1. Sync failed (files not on NAS)
2. Verification failed
3. Network lost before NAS sync

**Check**:
```bash
# View transfer status
sqlite3 /var/lib/sdcard-manager/state/sdcard-manager.db \
  "SELECT id, label, phase, files_total, files_completed FROM transfers ORDER BY created_at DESC LIMIT 1"

# Check for errors
journalctl -u sdcard-manager -n 100 | grep -E "(error|failed|Failed)"
```

**Resolution**:
- If network issue: wait for safe network, sync will resume
- If verification issue: files will be recopied
- Deletion only happens after full verification

## Technical Details

### Setting Storage

Settings stored in SQLite `settings` table:

```sql
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    type TEXT DEFAULT 'string',
    updated_at TEXT NOT NULL,
    description TEXT
);
```

Values stored as strings: `"true"` or `"false"`

### Decision Flow

```go
// Pseudo-code for card insertion
func OnCardInserted(card CardInfo) {
    if card.IsKnown {
        if GetSetting("sync_auto_known_cards") == "true" {
            StartSync(card)
        } else {
            DisplayCardDetected(card)
        }
    } else {
        // Unknown card
        if GetSetting("sync_auto_configure_unknown") == "true" {
            label := ConfigureCard(card)
            if GetSetting("sync_auto_known_cards") == "true" {
                StartSync(card)
            } else {
                DisplayCardDetected(card)
            }
        } else if GetSetting("sync_auto_unknown_cards") == "true" {
            StartSyncAsUnknown(card)
        } else {
            DisplayUnknownCard()
        }
    }
}
```

### ZeroMQ Communication

Python display service sends settings to Go service:

```python
# When user saves settings
self.navigator.server.send_command('update_sync_settings', {
    'auto_sync_known': True,
    'auto_sync_unknown': False,
    'auto_configure_unknown': True
})
```

Go service receives and persists:

```go
case "update_sync_settings":
    autoSyncKnown := cmd.Params["auto_sync_known"].(bool)
    stateMgr.SetSetting("sync_auto_known_cards", fmt.Sprintf("%t", autoSyncKnown))
```

## See Also

- [File Transfer Operations](file-transfer.md) - Complete transfer workflow
- [Card Management](../04-configuration/card-management.md) - Manual labeling and UUID mapping
- [Network Detection](network-detection.md) - Safe network configuration
