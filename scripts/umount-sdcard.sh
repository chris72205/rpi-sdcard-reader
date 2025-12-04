#!/bin/bash
# SD Card Auto-Unmount Helper Script
# Called by udev when SD card is removed
# Usage: umount-sdcard.sh <uuid>

UUID="$1"

# Validate input
if [ -z "$UUID" ]; then
    echo "Error: Missing UUID argument" >&2
    echo "Usage: $0 <uuid>" >&2
    exit 1
fi

MOUNT_POINT="/media/sdcard/$UUID"

# Check if mount point exists
if [ ! -d "$MOUNT_POINT" ]; then
    # Already cleaned up, exit silently
    exit 0
fi

# Unmount if mounted
if mountpoint -q "$MOUNT_POINT" 2>/dev/null; then
    umount "$MOUNT_POINT" 2>/dev/null || true
fi

# Remove directory
rmdir --ignore-fail-on-non-empty "$MOUNT_POINT" 2>/dev/null || true

exit 0
