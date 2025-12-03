# SD Card Management

## Overview

SD cards must be identified so the system knows where to store their files. This guide explains how to label cards and manage card mappings.

## Card Identification Methods

The system uses two methods to identify SD cards:

1. **Label File** (Primary): `.card-label.txt` in card root
2. **UUID Mapping** (Fallback): UUID lookup in mapping file

## Method 1: Label File (Recommended)

### Creating Label Files

**On the SD card root**, create a file named `.card-label.txt` containing the card's label.

#### Using Computer

```bash
# Mount SD card (it appears at /media/user/SDCARD or similar)
cd /media/user/SDCARD

# Create label file
echo "TrailCam-North" > .card-label.txt

# Verify
cat .card-label.txt

# Unmount
cd ~
umount /media/user/SDCARD
```

#### Using Raspberry Pi

```bash
# Insert SD card (auto-mounts to /media/sdcard)
cd /media/sdcard

# Create label file
echo "TrailCam-North" > .card-label.txt

# Verify
cat .card-label.txt
```

### Label Naming Rules

**Valid labels**:
- Alphanumeric characters
- Hyphens and underscores
- No spaces

**Examples**:
- `TrailCam-North` ✓
- `Spring-Camera-1` ✓
- `Northwest_Cam` ✓
- `Trail Cam North` ✗ (spaces)
- `Cam#1` ✗ (special characters)

### Why Label Files?

**Advantages**:
- Survives SD card reformatting (if you preserve the file)
- Easy to create and verify
- No system configuration needed
- Portable between different readers

**Disadvantages**:
- Trail cams may delete "unknown" files
- Must recreate if card is reformatted

## Method 2: UUID Mapping (Fallback)

If the label file is missing or deleted, the system looks up the SD card's UUID in the mapping file.

### Finding SD Card UUID

```bash
# Insert SD card
lsblk

# Find the device (e.g., /dev/sdb1)

# Get UUID
sudo blkid /dev/sdb1

# Output example:
# /dev/sdb1: UUID="1234-5678-ABCD-EFGH" TYPE="vfat"
```

Copy the UUID value.

### Adding to Mapping File

Edit `/etc/sdcard-manager/card-mappings.json`:

```bash
sudo nano /etc/sdcard-manager/card-mappings.json
```

Add entry:

```json
{
  "version": 1,
  "mappings": [
    {
      "uuid": "1234-5678-ABCD-EFGH",
      "serial": "",
      "label": "TrailCam-North",
      "description": "North field trail camera",
      "added_date": "2025-12-03T00:00:00Z"
    }
  ]
}
```

Save and restart service:

```bash
sudo systemctl restart sdcard-manager
```

### UUID Mapping Advantages

**Advantages**:
- Survives file deletion by trail cam
- Survives label file removal
- Permanent identification

**Disadvantages**:
- Doesn't survive reformatting
- Requires system configuration
- Must update mapping file for each card

## Best Practice: Use Both

### Recommended Setup

1. **Create label file** on each SD card
2. **Add UUID mapping** as backup

This ensures:
- Label file used if present (faster, simpler)
- UUID mapping used if file deleted
- Maximum reliability

### Setup Process

```bash
# 1. Insert SD card
cd /media/sdcard

# 2. Create label file
echo "TrailCam-North" > .card-label.txt

# 3. Get UUID
UUID=$(sudo blkid /dev/sdb1 | grep -o 'UUID="[^"]*"' | cut -d'"' -f2)
echo "UUID: $UUID"

# 4. Add to mapping file (manually)
sudo nano /etc/sdcard-manager/card-mappings.json
```

## Managing Multiple Cards

### Card Inventory

Keep a list of all your SD cards:

| Label | UUID | Location | Notes |
|-------|------|----------|-------|
| TrailCam-North | 1234-5678 | North field | 32GB |
| TrailCam-South | 5678-9012 | South field | 64GB |
| TrailCam-East | 9012-3456 | East field | 32GB |

### Batch Labeling

For multiple cards:

```bash
#!/bin/bash
# Label multiple cards

LABELS=(
    "TrailCam-North"
    "TrailCam-South"
    "TrailCam-East"
)

for label in "${LABELS[@]}"; do
    echo "Insert card for: $label"
    read -p "Press enter when ready..."

    cd /media/sdcard
    echo "$label" > .card-label.txt

    UUID=$(sudo blkid /dev/sdb1 | grep -o 'UUID="[^"]*"' | cut -d'"' -f2)
    echo "  Created label: $label"
    echo "  UUID: $UUID"
    echo "  Add this UUID to mapping file"
    echo ""
done
```

## Directory Structure

Files from labeled cards are organized by label and date:

```
/mnt/ssd/
├── TrailCam-North/
│   ├── 2025-12-01/
│   │   ├── IMG_0001.JPG
│   │   └── IMG_0002.JPG
│   └── 2025-12-03/
│       └── IMG_0003.JPG
│
├── TrailCam-South/
│   └── 2025-12-02/
│       └── IMG_0001.JPG
│
└── TrailCam-East/
    └── 2025-12-03/
        └── IMG_0001.JPG
```

Same structure on NAS at `/mnt/nas/`.

## Unknown Cards

### What Happens

If a card has no label file and no UUID mapping:

1. System detects insertion
2. Attempts to identify card
3. No label file found
4. No UUID match found
5. **Error displayed**: "Unknown SD card"
6. Card is NOT processed

### Display Message

```
Status: Error
Unknown SD card

Insert labeled card
or add UUID mapping
```

### Resolution

**Option 1**: Add label file to the card

```bash
cd /media/sdcard
echo "New-Camera" > .card-label.txt
# Remove and reinsert card
```

**Option 2**: Add UUID to mapping file

```bash
# Get UUID
sudo blkid /dev/sdb1

# Add to /etc/sdcard-manager/card-mappings.json
# Restart service
sudo systemctl restart sdcard-manager
```

## Replacing Cards

### Failed Card

If an SD card fails:

1. Note the card's label (e.g., "TrailCam-North")
2. Get new SD card
3. Format as FAT32
4. Create label file with same label
5. **Do not** add UUID to mapping (new UUID)

The new card will use the same label, storing files in the same location.

### Upgrading Card Size

Same process as replacing failed card.

## Relabeling Cards

### Changing a Card's Label

**Not recommended** - causes confusion in file organization.

If necessary:

1. **Option 1**: Update label file on card
   ```bash
   cd /media/sdcard
   echo "New-Label" > .card-label.txt
   ```

2. **Option 2**: Update UUID mapping
   ```bash
   # Edit mapping file
   sudo nano /etc/sdcard-manager/card-mappings.json
   # Change "label" field
   # Restart service
   ```

**Impact**:
- New files stored under new label
- Old files remain under old label
- Two separate directories

## Testing Card Identification

### Verify Label File

```bash
# Insert card
cd /media/sdcard

# Check file exists
ls -la .card-label.txt

# Check contents
cat .card-label.txt
```

### Test System Recognition

```bash
# Watch logs
journalctl -u sdcard-manager -f

# Insert card

# Should see:
# "New SD card detected, label: TrailCam-North"
```

## Troubleshooting

### Label File Not Found

**Symptom**: System shows "Unknown card" despite label file

**Possible causes**:
1. File named incorrectly (must be `.card-label.txt`)
2. File in wrong location (must be in root)
3. File encoding issue

**Solution**:
```bash
# Check exact filename
cd /media/sdcard
ls -la | grep card-label

# Recreate file
rm .card-label.txt
echo "TrailCam-North" > .card-label.txt

# Check it's plain text
file .card-label.txt
# Should show: ASCII text
```

### UUID Not Matching

**Symptom**: UUID mapping doesn't work

**Possible causes**:
1. Wrong UUID in mapping file
2. Card reformatted (new UUID)
3. JSON syntax error

**Solution**:
```bash
# Get current UUID
sudo blkid /dev/sdb1

# Compare with mapping file
sudo cat /etc/sdcard-manager/card-mappings.json | jq '.mappings[] | select(.label=="TrailCam-North")'

# Validate JSON syntax
jq empty /etc/sdcard-manager/card-mappings.json
```

### Trail Cam Deletes Label File

**Problem**: Trail camera deletes `.card-label.txt` when card reinserted

**Solution**: Use UUID mapping as backup

1. Add UUID to mapping file (one-time)
2. Label file used when present
3. UUID mapping used when deleted
4. System works either way

## Best Practices

1. **Label all cards** before first use
2. **Document UUID mappings** for all cards
3. **Use consistent naming** (e.g., TrailCam-Location)
4. **Test each card** before field deployment
5. **Keep backup** of mapping file
6. **Physical labels** on cards matching digital labels
