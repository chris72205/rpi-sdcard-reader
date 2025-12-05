#!/bin/bash
# SD Card Auto-Unmount Helper Script
# Called by udev when SD card is removed
# Usage: umount-sdcard.sh <uuid>
#    OR: umount-sdcard.sh --device <device>

LOGFILE="/var/log/sdcard-manager/automount.log"

# Log function
log() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] UNMOUNT: $*" >> "$LOGFILE"
}

log "=== Unmount requested with args: $* ==="

# Parse arguments
if [ "$1" = "--device" ]; then
    # Called with device name (e.g., --device /dev/sdb1)
    DEVICE="$2"
    if [ -z "$DEVICE" ]; then
        log "ERROR: Missing device argument"
        echo "Error: Missing device argument" >&2
        exit 1
    fi

    log "Looking for mount point for device: $DEVICE"

    # Find mount point using findmnt
    MOUNT_POINT=$(/usr/bin/findmnt -n -o TARGET --source "$DEVICE" 2>/dev/null | grep "^/media/sdcard/")

    if [ -z "$MOUNT_POINT" ]; then
        log "No mount point found for device $DEVICE under /media/sdcard/"
        # Still try to clean up any stale directories
        for dir in /media/sdcard/*; do
            if [ -d "$dir" ] && ! mountpoint -q "$dir" 2>/dev/null; then
                log "Found stale directory: $dir"
                rmdir "$dir" 2>/dev/null && log "Removed stale directory: $dir"
            fi
        done
        exit 0
    fi

    log "Found mount point: $MOUNT_POINT"
else
    # Called with UUID (backward compatibility)
    UUID="$1"
    if [ -z "$UUID" ]; then
        log "ERROR: Missing UUID argument"
        echo "Error: Missing UUID argument" >&2
        echo "Usage: $0 <uuid> OR $0 --device <device>" >&2
        exit 1
    fi

    MOUNT_POINT="/media/sdcard/$UUID"
    log "Mount point (by UUID): $MOUNT_POINT"
fi

# Check if mount point exists
if [ ! -d "$MOUNT_POINT" ]; then
    log "Mount point does not exist, nothing to clean up"
    exit 0
fi

# Check if it's actually mounted
if mountpoint -q "$MOUNT_POINT" 2>/dev/null; then
    log "Mount point is active, attempting unmount"

    # Try normal unmount first
    if umount "$MOUNT_POINT" 2>/dev/null; then
        log "Normal unmount successful"
    else
        log "Normal unmount failed, trying lazy unmount"
        # Lazy unmount - detaches filesystem immediately, cleans up when no longer busy
        if umount -l "$MOUNT_POINT" 2>/dev/null; then
            log "Lazy unmount successful"
        else
            log "ERROR: Lazy unmount also failed"
            # Don't exit - still try to clean up directory
        fi
    fi
else
    log "Mount point exists but is not mounted (stale directory)"
fi

# Remove directory (will only succeed if empty or not in use)
if rmdir "$MOUNT_POINT" 2>/dev/null; then
    log "Removed mount point directory"
else
    log "Could not remove directory (might be in use or not empty)"
fi

log "=== Unmount complete ==="
exit 0
