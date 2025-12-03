# Troubleshooting Guide

## Service Issues

### Services Won't Start

**Symptom**: Services fail to start or crash immediately

**Check service status**:
```bash
sudo systemctl status sdcard-manager
sudo systemctl status epaper-display
```

**Common causes**:

1. **Missing configuration file**
   ```bash
   # Check file exists
   ls -l /etc/sdcard-manager/config.yaml

   # Copy example if missing
   sudo cp configs/config.yaml.example /etc/sdcard-manager/config.yaml
   ```

2. **Invalid configuration**
   ```bash
   # Validate YAML syntax
   python3 -c "import yaml; yaml.safe_load(open('/etc/sdcard-manager/config.yaml'))"

   # Check for common errors
   sudo journalctl -u sdcard-manager -n 50
   ```

3. **Permission errors**
   ```bash
   # Fix ownership
   sudo chown -R sdcard:sdcard /etc/sdcard-manager
   sudo chown -R sdcard:sdcard /var/lib/sdcard-manager
   sudo chmod 600 /etc/sdcard-manager/*.conf
   ```

4. **Binary not found**
   ```bash
   # Check binary exists
   ls -l /usr/local/bin/sdcard-manager

   # Check executable
   sudo chmod +x /usr/local/bin/sdcard-manager
   ```

### Service Crashes Repeatedly

**Symptom**: Service starts but crashes after a few seconds

**View crash logs**:
```bash
journalctl -u sdcard-manager -n 100
```

**Common causes**:

1. **Mount points not accessible**
   ```bash
   # Check mounts
   df -h | grep -E "ssd|nas"

   # Try mounting manually
   sudo mount /mnt/ssd
   sudo mount /mnt/nas
   ```

2. **State file corrupted**
   ```bash
   # Check state file
   cat /var/lib/sdcard-manager/state/transfer-state.json | jq

   # Move corrupted file
   sudo mv /var/lib/sdcard-manager/state/transfer-state.json /tmp/backup.json

   # Restart service
   sudo systemctl restart sdcard-manager
   ```

3. **Display socket issues**
   ```bash
   # Check socket
   ls -l /var/run/epaper-display.sock

   # Remove stale socket
   sudo rm /var/run/epaper-display.sock

   # Restart both services
   sudo systemctl restart epaper-display sdcard-manager
   ```

## SD Card Detection Issues

### SD Card Not Detected

**Symptom**: Insert SD card, nothing happens

**Check USB connection**:
```bash
# List USB devices
lsusb

# Should see SD card reader

# Check block devices
lsblk

# Should see new device (sdb, sdc, etc.)
```

**Check auto-mount**:
```bash
# Check if mounted
mount | grep sdcard

# Check expected mount point
ls -l /media/sdcard
```

**Check logs**:
```bash
# Watch for USB events
journalctl -f | grep -i usb

# Insert card and watch output

# Check SD Card Manager logs
journalctl -u sdcard-manager -f
```

**Manual mount test**:
```bash
# If not auto-mounting, try manual mount
sudo mount /dev/sdb1 /media/sdcard
ls /media/sdcard
```

### SD Card Shows as Unknown

**Symptom**: Card detected but shows "Unknown SD card" error

**Check label file**:
```bash
cd /media/sdcard
ls -la .card-label.txt
cat .card-label.txt
```

**Check UUID mapping**:
```bash
# Get card UUID
sudo blkid /dev/sdb1

# Check mapping file
cat /etc/sdcard-manager/card-mappings.json | jq
```

**Solution**:
- Add label file to card, or
- Add UUID to mapping file

See [Card Management Guide](../04-configuration/card-management.md)

## Network Issues

### NAS Not Accessible

**Symptom**: Waiting for network indefinitely, or "NAS unreachable"

**Check network connection**:
```bash
# Check WiFi
iwconfig

# Check IP address
ip addr show wlan0

# Check connectivity
ping 8.8.8.8
```

**Check NAS connectivity**:
```bash
# Ping NAS
ping nas.local

# Test SMB connection
smbclient -L //nas.local -N

# Or with credentials
smbclient -L //nas.local -U username
```

**Check NAS mount**:
```bash
# Check if mounted
mount | grep nas

# Try manual mount
sudo mount /mnt/nas

# Check contents
ls -l /mnt/nas
```

**Check credentials**:
```bash
# Verify credentials file exists
ls -l /etc/sdcard-manager/nas-credentials.conf

# Check contents (be careful - contains password)
sudo cat /etc/sdcard-manager/nas-credentials.conf

# Test credentials with smbclient
smbclient //nas.local/photos -U username
```

### Wrong WiFi Network

**Symptom**: Connected to WiFi but not syncing to NAS

**Check current network**:
```bash
# Get current SSID
nmcli -t -f active,ssid dev wifi | grep '^yes'
```

**Check safe networks**:
```bash
# View configuration
cat /etc/sdcard-manager/network-config.json | jq '.safe_networks'
```

**Solution**:
- Connect to correct WiFi, or
- Add current network to safe networks list

## Display Issues

### E-Paper Display Not Updating

**Symptom**: Display shows old information or never updates

**Check Python service**:
```bash
sudo systemctl status epaper-display

# View logs
journalctl -u epaper-display -f
```

**Check socket connection**:
```bash
# Check socket exists
ls -l /var/run/epaper-display.sock

# Test socket manually
echo '{"type":"status_update","data":{"operation":"Test"}}' | nc -U /var/run/epaper-display.sock
```

**Check hardware**:
```bash
# Check SPI enabled
ls /dev/spidev*

# Should see: /dev/spidev0.0  /dev/spidev0.1

# If missing, enable SPI
sudo raspi-config
# Interface Options → SPI → Enable
```

**Restart display service**:
```bash
sudo systemctl restart epaper-display
```

### Display Shows Errors

**Symptom**: Display working but shows error messages

**Check Go application logs**:
```bash
journalctl -u sdcard-manager -n 50
```

Error messages on display correspond to logged errors.

### Display Initialization Failed

**Symptom**: Service logs show "Failed to initialize e-Paper"

**Check wiring**:
- Ensure HAT properly seated on GPIO pins
- Check for bent pins

**Check permissions**:
```bash
# Python service needs GPIO access
groups sdcard | grep -E "gpio|spi"
```

**Reinstall Waveshare library**:
```bash
cd /tmp
git clone https://github.com/waveshare/e-Paper
cd e-Paper/RaspberryPi_JetsonNano/python
sudo python3 setup.py install
```

## File Transfer Issues

### Transfer Stuck

**Symptom**: Transfer starts but never completes

**Check current state**:
```bash
cat /var/lib/sdcard-manager/state/transfer-state.json | jq '.current_phase'
```

**Check logs**:
```bash
journalctl -u sdcard-manager -f
```

**Common causes**:

1. **Waiting for network**
   ```
   Current phase: "waiting_network"
   ```
   - Check network connectivity (see Network Issues above)

2. **I/O errors**
   ```bash
   # Check for I/O errors in logs
   journalctl -u sdcard-manager | grep -i "error"

   # Check dmesg for hardware errors
   dmesg | tail -50
   ```

3. **SSD full**
   ```bash
   df -h /mnt/ssd
   ```

### Files Not Copying

**Symptom**: Transfer starts but no files copy

**Check source**:
```bash
# Verify files on SD card
ls -lR /media/sdcard
```

**Check destination**:
```bash
# Check SSD writable
touch /mnt/ssd/test.txt
rm /mnt/ssd/test.txt

# Check permissions
ls -ld /mnt/ssd
```

**Check logs for specific errors**:
```bash
journalctl -u sdcard-manager | grep -A5 "copy failed"
```

### Checksum Mismatch

**Symptom**: Transfer fails with "checksum mismatch" error

**Possible causes**:
- Disk corruption
- Network issues (for NAS copy)
- Failing hardware

**Solution**:
```bash
# Check disk health
sudo smartctl -a /dev/sda  # SSD
sudo smartctl -a /dev/sdb  # SD card

# Force recopy
# (System should retry automatically)

# If persistent, check hardware
```

## Performance Issues

### Slow Transfers

**Symptom**: Transfers much slower than expected

**Check USB speed**:
```bash
# Verify USB3 devices using 5Gbps
lsusb -t

# Should show "5000M" for USB3 devices
```

**Check network speed** (for NAS):
```bash
# Test network throughput
iperf3 -c nas.local
```

**Check system load**:
```bash
# Check CPU usage
top

# Check I/O wait
iostat -x 1
```

**Optimize**:
- Ensure USB3 devices in USB3 ports (blue ports)
- Use 5GHz WiFi instead of 2.4GHz
- Check NAS not overloaded

### High CPU Usage

**Symptom**: Raspberry Pi running hot, CPU at 100%

**Check processes**:
```bash
top
```

**Possible causes**:
- Too many concurrent operations
- Bug in code (memory leak)

**Solution**:
```bash
# Check resource limits
systemctl show sdcard-manager | grep -E "CPU|Memory"

# Should see:
# CPUQuotaPerSecUSec=500ms  (50% limit)
# MemoryLimit=512M

# Restart service
sudo systemctl restart sdcard-manager
```

## State/Recovery Issues

### Transfer Won't Resume After Power Loss

**Symptom**: Power restored but transfer doesn't resume

**Check state file**:
```bash
# View state
cat /var/lib/sdcard-manager/state/transfer-state.json | jq

# Check for active transfers
cat /var/lib/sdcard-manager/state/transfer-state.json | jq '.active_transfers[]'
```

**Check logs**:
```bash
journalctl -u sdcard-manager | grep -i recover
```

**Force recovery**:
```bash
# Restart service
sudo systemctl restart sdcard-manager

# Watch logs
journalctl -u sdcard-manager -f
```

### State File Corrupted

**Symptom**: Service logs show "invalid state file"

**Backup and reset**:
```bash
# Backup corrupted file
sudo cp /var/lib/sdcard-manager/state/transfer-state.json /tmp/state-backup.json

# Remove corrupted file
sudo rm /var/lib/sdcard-manager/state/transfer-state.json

# Restart service
sudo systemctl restart sdcard-manager
```

**Note**: This will lose in-progress transfer state. Files already copied to SSD are safe but may be recopied.

## Logging and Diagnostics

### Enable Debug Logging

```bash
# Edit config
sudo nano /etc/sdcard-manager/config.yaml

# Change log_level to debug
app:
  log_level: debug

# Restart
sudo systemctl restart sdcard-manager
```

### Collect Diagnostic Information

```bash
#!/bin/bash
# Save diagnostics to file

DIAG_FILE="/tmp/sdcard-manager-diagnostics-$(date +%Y%m%d-%H%M%S).txt"

echo "=== System Info ===" > $DIAG_FILE
uname -a >> $DIAG_FILE
echo "" >> $DIAG_FILE

echo "=== Service Status ===" >> $DIAG_FILE
systemctl status sdcard-manager >> $DIAG_FILE 2>&1
systemctl status epaper-display >> $DIAG_FILE 2>&1
echo "" >> $DIAG_FILE

echo "=== Mounts ===" >> $DIAG_FILE
df -h >> $DIAG_FILE
echo "" >> $DIAG_FILE

echo "=== USB Devices ===" >> $DIAG_FILE
lsusb >> $DIAG_FILE
lsblk >> $DIAG_FILE
echo "" >> $DIAG_FILE

echo "=== Recent Logs ===" >> $DIAG_FILE
journalctl -u sdcard-manager -n 100 >> $DIAG_FILE
journalctl -u epaper-display -n 50 >> $DIAG_FILE

echo "Diagnostics saved to: $DIAG_FILE"
```

## Getting Help

If you can't resolve the issue:

1. Collect diagnostics (script above)
2. Check GitHub issues: https://github.com/chris72205/rpi-sdcard-reader/issues
3. Create new issue with:
   - System info
   - Logs
   - Steps to reproduce
   - Expected vs actual behavior
