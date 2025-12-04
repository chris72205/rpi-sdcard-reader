#!/bin/bash
# SD Card Auto-Mount Helper Script
# Called by udev when SD card is inserted
# Usage: mount-sdcard.sh <device> <uuid> <fstype>

DEVICE="$1"
UUID="$2"
FSTYPE="$3"
LOGFILE="/var/log/sdcard-manager/automount.log"

# Log function
log() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] $*" >> "$LOGFILE"
}

log "=== Mount attempt started ==="
log "Device: $DEVICE, UUID: $UUID, Type: $FSTYPE"

# Validate inputs
if [ -z "$DEVICE" ] || [ -z "$UUID" ] || [ -z "$FSTYPE" ]; then
    log "ERROR: Missing required arguments"
    echo "Error: Missing required arguments" >&2
    echo "Usage: $0 <device> <uuid> <fstype>" >&2
    exit 1
fi

# Create mount point (UUID may contain dashes, use as-is for directory name)
MOUNT_POINT="/media/sdcard/$UUID"
mkdir -p "$MOUNT_POINT"
log "Created mount point: $MOUNT_POINT"

# Wait for device to be ready (udev may call us before device is fully initialized)
MAX_WAIT=5
WAIT_COUNT=0
log "Waiting for device to be ready..."
while [ $WAIT_COUNT -lt $MAX_WAIT ]; do
    if [ -b "$DEVICE" ] && blockdev --getsize64 "$DEVICE" > /dev/null 2>&1; then
        log "Device ready after ${WAIT_COUNT} iterations"
        break
    fi
    sleep 0.5
    WAIT_COUNT=$((WAIT_COUNT + 1))
done

# Check if device is ready
if [ ! -b "$DEVICE" ]; then
    log "ERROR: Device $DEVICE not ready after ${MAX_WAIT}s"
    echo "Error: Device $DEVICE not ready after ${MAX_WAIT}s" >&2
    rmdir --ignore-fail-on-non-empty "$MOUNT_POINT"
    exit 1
fi

# Mount with appropriate options based on filesystem type
# Retry up to 3 times with delay (device might still be initializing)
MAX_RETRIES=3
RETRY_COUNT=0
MOUNT_SUCCESS=0

log "Starting mount attempts (max $MAX_RETRIES retries)..."

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
    log "Mount attempt $((RETRY_COUNT + 1))/$MAX_RETRIES"

    MOUNT_ERROR=""
    case "$FSTYPE" in
        exfat|vfat)
            # Use systemd-run to get full privileges and proper context
            MOUNT_ERROR=$(systemd-run --wait --pipe mount -t "$FSTYPE" -o noatime "$DEVICE" "$MOUNT_POINT" 2>&1)
            if [ $? -eq 0 ]; then
                MOUNT_SUCCESS=1
                log "Mount successful on attempt $((RETRY_COUNT + 1))"
                break
            else
                log "Mount failed: $MOUNT_ERROR"
            fi
            ;;
        ext4)
            # Use systemd-run to get full privileges and proper context
            MOUNT_ERROR=$(systemd-run --wait --pipe mount -t ext4 -o defaults,noatime "$DEVICE" "$MOUNT_POINT" 2>&1)
            if [ $? -eq 0 ]; then
                MOUNT_SUCCESS=1
                log "Mount successful on attempt $((RETRY_COUNT + 1))"
                break
            else
                log "Mount failed: $MOUNT_ERROR"
            fi
            ;;
        *)
            log "ERROR: Unsupported filesystem type: $FSTYPE"
            echo "Error: Unsupported filesystem type: $FSTYPE" >&2
            rmdir --ignore-fail-on-non-empty "$MOUNT_POINT"
            exit 1
            ;;
    esac

    RETRY_COUNT=$((RETRY_COUNT + 1))
    if [ $RETRY_COUNT -lt $MAX_RETRIES ]; then
        log "Waiting 1s before retry..."
        sleep 1
    fi
done

if [ $MOUNT_SUCCESS -eq 1 ]; then
    log "SUCCESS: Mounted $DEVICE ($FSTYPE) to $MOUNT_POINT"
    echo "Mounted $DEVICE ($FSTYPE) to $MOUNT_POINT"
    exit 0
else
    log "ERROR: Failed to mount $DEVICE after $MAX_RETRIES attempts. Last error: $MOUNT_ERROR"
    echo "Error: Failed to mount $DEVICE after $MAX_RETRIES attempts" >&2
    rmdir --ignore-fail-on-non-empty "$MOUNT_POINT"
    exit 32
fi
