# Raspberry Pi System Setup

## Hardware Setup

### Required Components

1. **Raspberry Pi 5**
2. **Waveshare 2.7" e-Paper HAT V2** (264x176 pixels)
3. **MicroSD card** (16GB+ for OS)
4. **USB3 SD card reader**
5. **USB3 External SSD** (1TB recommended, will be formatted as ext4)
6. **External battery pack** (optional, for portable operation)
7. **Power supply** (5V/3A USB-C for Pi 5)

### Hardware Assembly

1. **Install e-Paper HAT on Raspberry Pi**:
   - Align HAT with GPIO pins
   - Press down firmly until fully seated
   - Secure with standoffs if provided

2. **Connect USB Devices**:
   - SSD → USB3 port (blue port)
   - SD card reader → USB3 port
   - Use USB3 ports for best performance

3. **Power**:
   - Connect USB-C power supply
   - Or connect external battery pack

## Operating System Installation

### Download Raspberry Pi OS

Use **Raspberry Pi OS Lite** (64-bit) for headless operation:

```bash
# Download from official site
https://www.raspberrypi.com/software/operating-systems/

# Or use Raspberry Pi Imager
# Select: "Raspberry Pi OS Lite (64-bit)"
```

### Flash OS to MicroSD

```bash
# Using Raspberry Pi Imager (recommended)
1. Select "Raspberry Pi OS Lite (64-bit)"
2. Choose your MicroSD card
3. Click gear icon for advanced options:
   - Set hostname: raspberrypi
   - Enable SSH
   - Set username/password
   - Configure WiFi (optional)
4. Write

# Or using dd (Linux/Mac)
sudo dd if=raspberry-pi-os.img of=/dev/sdX bs=4M status=progress
sync
```

### Initial Boot

1. Insert MicroSD into Raspberry Pi
2. Connect power
3. Wait 2-3 minutes for first boot
4. Find Pi on network: `ping raspberrypi.local`
5. SSH in: `ssh pi@raspberrypi.local`

## System Configuration

### Update System

```bash
sudo apt-get update
sudo apt-get upgrade -y
sudo apt-get dist-upgrade -y
sudo reboot
```

### Enable SPI for e-Paper HAT

```bash
sudo raspi-config
# Navigate to: Interface Options → SPI → Enable
```

Or directly:

```bash
# Add to /boot/config.txt
echo "dtparam=spi=on" | sudo tee -a /boot/config.txt
sudo reboot
```

### Install Dependencies

```bash
sudo apt-get install -y \
    python3-pip \
    python3-pil \
    python3-numpy \
    python3-rpi.gpio \
    python3-spidev \
    libopenjp2-7 \
    libtiff5 \
    cifs-utils \
    udev \
    jq \
    git
```

### Install Waveshare e-Paper Library

**Note**: The PyPI package is incomplete. Use manual installation:

```bash
# Clone Waveshare library
cd /tmp
git clone https://github.com/waveshare/e-Paper
cd e-Paper/RaspberryPi_JetsonNano/python

# Manual installation (setup.py has Python 3.13 compatibility issues)
sudo cp -r lib/waveshare_epd /usr/local/lib/python3.13/dist-packages/

# Install fonts for display
sudo apt-get install -y fonts-dejavu fonts-dejavu-core

# Test V2 display (for 2.7" V2 HAT)
cd examples
sudo python3 epd_2in7_V2_test.py
```

**Important**: Use `epd_2in7_V2_test.py` for V2 displays, not `epd_2in7_test.py`.

## Storage Setup

### Format SSD

**Note**: Most SSDs come pre-formatted. Check first before formatting.

```bash
# Find SSD device
lsblk -o NAME,SIZE,TYPE,MOUNTPOINT,FSTYPE,UUID

# If SSD has existing partitions with exfat/vfat, reformat the main partition
# Example: /dev/sda2 is the main data partition

# Unmount if already mounted
sudo umount /mnt/ssd

# Format main partition as ext4 (this will ERASE all data)
sudo mkfs.ext4 -L "SD-Transfer-SSD" /dev/sda2

# Get UUID for fstab
sudo blkid /dev/sda2
# Note the UUID

# Reduce reserved space (default 5% is too much for 1TB)
sudo tune2fs -m 1 /dev/sda2  # Reduces to 1%, freeing ~37GB
```

### Mount Points

```bash
# Create mount directories
sudo mkdir -p /mnt/ssd
sudo mkdir -p /mnt/nas
sudo mkdir -p /media/sdcard
```

### Configure Auto-Mount

Edit `/etc/fstab`:

```bash
sudo nano /etc/fstab
```

Add:

```
# SSD (replace UUID with your SSD's UUID from blkid)
UUID=your-ssd-uuid-here /mnt/ssd ext4 defaults,nofail 0 2

# NAS (CIFS/SMB) - adjust uid/gid to match sdcard user
//nas.local/photos /mnt/nas cifs credentials=/etc/sdcard-manager/nas-credentials.conf,uid=sdcard,gid=sdcard,nofail,_netdev 0 0
```

### Test Mounts

```bash
# Test mount all from fstab
sudo mount -a

# Check SSD mounted
df -h | grep ssd

# Set ownership to sdcard user (check uid with: id sdcard)
sudo chown -R sdcard:sdcard /mnt/ssd

# Verify write access
sudo -u sdcard touch /mnt/ssd/test.txt
sudo -u sdcard rm /mnt/ssd/test.txt
```

## Network Configuration

### WiFi Setup

```bash
sudo raspi-config
# System Options → Wireless LAN
# Enter SSID and password
```

Or edit manually:

```bash
sudo nano /etc/wpa_supplicant/wpa_supplicant.conf
```

Add:

```
network={
    ssid="YourNetworkSSID"
    psk="YourPassword"
    priority=10
}
```

### Static IP (Optional)

For reliable SSH access:

```bash
sudo nano /etc/dhcpcd.conf
```

Add:

```
interface wlan0
static ip_address=192.168.1.100/24
static routers=192.168.1.1
static domain_name_servers=192.168.1.1 8.8.8.8
```

### Configure NAS Access

Create credentials file:

```bash
sudo mkdir -p /etc/sdcard-manager
sudo nano /etc/sdcard-manager/nas-credentials.conf
```

Add:

```
username=your-nas-username
password=your-nas-password
domain=WORKGROUP
```

Secure file:

```bash
sudo chmod 600 /etc/sdcard-manager/nas-credentials.conf
```

Test NAS connection:

```bash
# Test mount
sudo mount /mnt/nas

# Check
ls /mnt/nas

# Test write
touch /mnt/nas/test.txt
rm /mnt/nas/test.txt
```

## User and Permissions

### Create Service User

```bash
# Create sdcard user
sudo useradd -r -s /bin/false sdcard

# Add to required groups
sudo usermod -a -G gpio,spi,plugdev sdcard

# Create directories
sudo mkdir -p /var/lib/sdcard-manager/state
sudo mkdir -p /var/log/sdcard-manager

# Set ownership
sudo chown -R sdcard:sdcard /var/lib/sdcard-manager
sudo chown -R sdcard:sdcard /var/log/sdcard-manager
sudo chown -R sdcard:sdcard /etc/sdcard-manager
```

## Security Hardening (Optional)

### SSH Configuration

```bash
sudo nano /etc/ssh/sshd_config
```

Recommended settings:

```
PermitRootLogin no
PasswordAuthentication yes
PubkeyAuthentication yes
```

### Firewall

```bash
# Install ufw
sudo apt-get install ufw

# Allow SSH
sudo ufw allow 22/tcp

# Enable
sudo ufw enable
```

### Automatic Updates (Optional)

```bash
sudo apt-get install unattended-upgrades

sudo dpkg-reconfigure -plow unattended-upgrades
```

## Performance Tuning

### Disable Unnecessary Services

```bash
# Disable Bluetooth (if not needed)
sudo systemctl disable bluetooth

# Disable audio (headless)
echo "dtparam=audio=off" | sudo tee -a /boot/config.txt
```

### USB Performance

Ensure USB3 is enabled:

```bash
# Check USB speed
lsusb -t

# Should show "5000M" for USB3 devices
```

## Verification

### Check All Mounts

```bash
df -h
# Should see /mnt/ssd and /mnt/nas
```

### Check Services Can Start

```bash
# Test SPI
ls /dev/spidev*
# Should see: /dev/spidev0.0  /dev/spidev0.1

# Test GPIO
sudo python3 -c "import RPi.GPIO as GPIO; print('GPIO OK')"
```

### Check Network

```bash
# Check WiFi
iwconfig

# Check IP
ip addr show wlan0

# Check NAS
ping nas.local
```

## Next Steps

After system setup is complete:

1. Deploy SD Card Manager application (see [Installation Guide](../05-deployment/installation.md))
2. Configure application settings (see [Config Reference](config-reference.md))
3. Set up SD card mappings (see [Card Management](card-management.md))

## Troubleshooting

### SPI Not Available

```bash
# Check if enabled
ls /dev/spidev*

# Enable via raspi-config
sudo raspi-config
```

### NAS Mount Fails

```bash
# Test credentials
smbclient -L //nas.local -U username

# Check network
ping nas.local

# Try manual mount
sudo mount -t cifs //nas.local/photos /mnt/nas -o credentials=/etc/sdcard-manager/nas-credentials.conf
```

### USB Devices Not Detected

```bash
# Check USB devices
lsusb

# Check block devices
lsblk

# Check dmesg for errors
dmesg | tail -50
```
