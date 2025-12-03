# Field Operation Guide

## Overview

This system is designed for collecting photos from multiple trail cameras in the field using a limited number of SD cards.

## Typical Field Day

### Equipment Needed

- Raspberry Pi 5 with SD Card Manager
- Waveshare e-Paper HAT (for status display)
- External SSD (USB3, 500GB+ recommended)
- 2-3 SD cards for swapping
- External battery pack
- Backpack/case

### Morning: Preparation

1. **Charge battery pack** (full charge)
2. **Check SSD space**:
   ```bash
   df -h /mnt/ssd
   # Should have plenty of space (400GB+ free)
   ```
3. **Clear any old transfers** (if needed):
   ```bash
   # Only if SSD wasn't synced from last trip
   ls /mnt/ssd
   ```
4. **Pack equipment** in weatherproof case
5. **Power on** Raspberry Pi
6. **Verify display** shows "Ready" or "Idle"

### In Field: Camera Visits

**At each trail camera**:

1. **Remove SD card from trail camera**
2. **Insert SD card into Raspberry Pi reader**
3. **Watch e-Paper display**:
   ```
   Status: Copying files
   SD: TrailCam-North → SSD
   145/320 files (45%)
   2.0 GB / 4.5 GB
   ```
4. **Wait for completion** (~2-5 minutes typical):
   ```
   Status: Complete
   320 files copied
   Card ready to reuse
   ```
5. **Remove SD card from Pi**
6. **Insert SD card back into trail camera**
7. **Move to next camera**

**Repeat for all cameras!**

### Example Timeline

| Time  | Action | Display | SSD Contents |
|-------|--------|---------|--------------|
| 9:00 AM | Start at HQ | "Ready" | Empty |
| 9:30 AM | Camera 1 (North) | Copying 320 files | TrailCam-North/ |
| 9:35 AM | Complete | "Ready to reuse" | 320 files (2GB) |
| 10:00 AM | Camera 2 (South) | Copying 180 files | North + South |
| 10:03 AM | Complete | "Ready to reuse" | 500 files (3.2GB) |
| 10:30 AM | Camera 3 (East) | Copying 240 files | North + South + East |
| 10:35 AM | Complete | "Ready to reuse" | 740 files (4.8GB) |
| ... | Continue | ... | ... |
| 3:00 PM | Camera 10 (West) | Copying 195 files | All 10 cameras |
| 3:05 PM | Complete | "Ready to reuse" | 2,180 files (14GB) |

### Back at HQ: Sync to NAS

1. **Connect to HQ WiFi** (or plug in ethernet)
2. **Watch display automatically start sync**:
   ```
   Status: Syncing to NAS
   Network: HQ-WiFi-5G
   450/2180 files (20%)
   SSD: 350 GB free
   ```
3. **Wait for completion** (30-60 minutes for large batches)
4. **Verify completion**:
   ```
   Status: Complete
   All files backed up
   SSD: 498 GB free
   ```
5. **Check NAS** to verify files:
   ```bash
   ls /mnt/nas/
   # Should see all camera directories
   ```

## Tips for Field Use

### Battery Life

**Expected runtime**:
- Idle: 12+ hours
- Active copying: 8-10 hours
- With e-Paper updates: 6-8 hours (depends on frequency)

**Extend battery**:
- Turn off between camera visits if time allows
- Use larger battery pack (20,000+ mAh)
- Reduce e-Paper update frequency in config

### SD Card Management

**Best practice**:
- Use 2-3 SD cards total
- Rotate: Use Card A for cameras 1-3, Card B for 4-6, Card A for 7-9, etc.
- Label physical cards to match digital labels
- Keep one card as backup

**If card fails**:
- Use backup card
- Create new label file on backup
- Continue operation

### Weather Protection

- Keep Raspberry Pi in waterproof case
- Only expose during SD card swaps
- Avoid moisture on e-Paper display
- Battery pack should be weatherproof

### Troubleshooting in Field

**Display shows "Unknown card"**:
- Card not labeled or not in mapping
- **Quick fix**: Create label file on card
  ```bash
  echo "TrailCam-NewLocation" > /media/sdcard/.card-label.txt
  ```
- Remove and reinsert card

**Transfer seems stuck**:
- Check logs on Pi (if you brought keyboard/monitor)
- Or: Power cycle and try again
- Files should resume from last completed

**SSD getting full**:
- Check space on display
- If <50GB remaining, consider:
  - Return to HQ to sync
  - Or bring second SSD
  - Or skip some cameras and return later

## SSD Capacity Planning

### Calculate Space Needed

**Formula**:
```
Cameras × Photos per camera × Avg photo size = Total space

Example:
10 cameras × 200 photos × 2MB = 4,000MB = 4GB
```

**Recommended SSD sizes**:
- **250GB**: ~60 cameras (typical)
- **500GB**: ~120 cameras (recommended)
- **1TB**: ~240 cameras (large operations)

### Per-Camera Storage

Typical trail cam photos:
- Resolution: 12-20 megapixels
- Size: 1-3 MB per photo
- 200 photos = 200-600 MB per camera

Videos take more space:
- 1080p video: ~100-200 MB/minute
- Plan accordingly if cameras capture video

## Multi-Day Trips

### If camping/multi-day field work:

**Option 1: Bring laptop**
- Copy SSD to laptop each evening
- Frees up SSD for next day
- Laptop has much more storage

**Option 2: Multiple SSDs**
- Use one SSD per day
- Swap SSDs each morning
- Sync all SSDs when back at HQ

**Option 3: Satellite internet**
- If available, sync to NAS nightly
- Requires network connection in field
- Empties SSD for next day

## Safety Reminders

### Data Safety

- **Never format SSD** until synced to NAS
- **Verify NAS sync** before clearing SSD
- **Keep SD cards** until after NAS sync (just in case)
- **Backup NAS** regularly (separate concern)

### Physical Safety

- **Wildlife**: Make noise, be aware
- **Weather**: Check forecast, pack rain gear
- **Communication**: Tell someone your route
- **Emergency**: Bring first aid, charged phone

## Maintenance

### After Each Field Trip

1. **Sync to NAS** completely
2. **Verify all files transferred**
3. **Clear SSD** (automatic after sync)
4. **Recharge battery**
5. **Check SD cards** for wear/damage
6. **Review logs** for any errors

### Monthly

1. **Update firmware** (if available)
2. **Check SSD health**:
   ```bash
   sudo smartctl -a /dev/sda
   ```
3. **Clean e-Paper display** (gently with soft cloth)
4. **Verify all SD cards** still recognized
5. **Test complete workflow**

## Advanced: Multiple Photographers

If multiple people collecting cameras:

**Option 1: Multiple Raspberry Pi units**
- Each person has their own unit
- Different SSDs
- Combine at HQ for NAS sync

**Option 2: Shared Raspberry Pi**
- One person carries it
- Others bring SD cards to that person
- Centralized collection

**Option 3: Relay system**
- Person A collects cameras 1-5
- Passes Pi to Person B
- Person B collects cameras 6-10
- Meet back at HQ to sync

## Cost Analysis

**Investment**:
- Raspberry Pi 5: $60
- e-Paper HAT: $25
- SSD 500GB: $50
- Battery pack: $30
- SD cards (×3): $45
- Case/cables: $20
**Total**: ~$230

**Alternative** (without this system):
- Individual SD card per camera: $15 × 10 = $150
- Need to return to HQ after each SD card full
- Can't reuse cards
- More SD cards as operation grows

**Break-even**: After ~2 cameras worth of SD cards saved
