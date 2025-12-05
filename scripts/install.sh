#!/bin/bash
set -e

# SD Card Manager Installation Script
# For Raspberry Pi 5 with Waveshare 2.7" e-Paper HAT

COLOR_RESET='\033[0m'
COLOR_GREEN='\033[0;32m'
COLOR_BLUE='\033[0;34m'
COLOR_YELLOW='\033[1;33m'
COLOR_RED='\033[0;31m'

log_info() {
    echo -e "${COLOR_BLUE}[INFO]${COLOR_RESET} $1"
}

log_success() {
    echo -e "${COLOR_GREEN}[SUCCESS]${COLOR_RESET} $1"
}

log_warning() {
    echo -e "${COLOR_YELLOW}[WARNING]${COLOR_RESET} $1"
}

log_error() {
    echo -e "${COLOR_RED}[ERROR]${COLOR_RESET} $1"
}

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    log_error "Please run as root (use sudo)"
    exit 1
fi

log_info "Starting SD Card Manager installation..."

# Get the directory where the script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"

log_info "Project root: $PROJECT_ROOT"

# ===== System Dependencies =====
log_info "Installing system dependencies..."

apt-get update
apt-get install -y \
    golang-go \
    python3 \
    python3-pip \
    python3-pil \
    python3-numpy \
    python3-dev \
    git \
    rsync \
    cifs-utils \
    nfs-common \
    udev \
    util-linux \
    exfat-fuse \
    exfatprogs \
    dosfstools \
    libzmq5 \
    libzmq3-dev \
    pkg-config

log_success "System dependencies installed (including ZeroMQ)"

# ===== Create System User =====
log_info "Creating system user 'sdcard'..."

if id "sdcard" &>/dev/null; then
    log_warning "User 'sdcard' already exists"
else
    useradd -r -s /bin/bash -d /var/lib/sdcard-manager -m sdcard
    usermod -aG gpio,spi,plugdev sdcard
    log_success "User 'sdcard' created"
fi

# ===== Create Directory Structure =====
log_info "Creating directory structure..."

mkdir -p /etc/sdcard-manager
mkdir -p /var/lib/sdcard-manager/state
mkdir -p /var/log/sdcard-manager
mkdir -p /opt/rpi-sdcard-reader/epaper-service
mkdir -p /mnt/ssd
mkdir -p /mnt/nas
mkdir -p /media/sdcard

chown -R sdcard:sdcard /var/lib/sdcard-manager
chown -R sdcard:sdcard /var/log/sdcard-manager
chown -R root:root /opt/rpi-sdcard-reader

log_success "Directory structure created"

# ===== Configure journald for Log Management =====
log_info "Configuring journald size limits..."

mkdir -p /etc/systemd/journald.conf.d

cat > /etc/systemd/journald.conf.d/sdcard-manager.conf << 'EOF'
[Journal]
# Limit total journal size to 500MB
SystemMaxUse=500M

# Individual log file size limit
SystemMaxFileSize=50M

# Sync interval for safety
SyncIntervalSec=30s

# No syslog forwarding
ForwardToSyslog=no
EOF

# Restart journald to apply changes
systemctl restart systemd-journald
log_success "journald configured with size limits (500MB max, no time-based retention)"

# ===== Build Go Application =====
log_info "Building Go application..."

cd "$PROJECT_ROOT"

# Check Go version
GO_VERSION=$(go version | awk '{print $3}' | sed 's/go//')
log_info "Go version: $GO_VERSION"

# Download dependencies
log_info "Downloading Go dependencies..."
sudo -u "$SUDO_USER" go mod download

# Build for ARM64 (Raspberry Pi 5)
log_info "Compiling Go binary..."
sudo -u "$SUDO_USER" GOOS=linux GOARCH=arm64 go build \
    -ldflags "-X main.version=1.0.0 -X main.buildDate=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    -o bin/sdcard-manager \
    ./cmd/sdcard-manager

if [ ! -f "bin/sdcard-manager" ]; then
    log_error "Failed to build Go binary"
    exit 1
fi

# Install binary
install -m 755 bin/sdcard-manager /usr/local/bin/sdcard-manager
log_success "Go application installed to /usr/local/bin/sdcard-manager"

# ===== Install Python Service =====
log_info "Installing Python e-Paper service..."

# Copy Python files
cp -r "$PROJECT_ROOT/epaper-service"/* /opt/rpi-sdcard-reader/epaper-service/
chown -R root:root /opt/rpi-sdcard-reader/epaper-service
chmod +x /opt/rpi-sdcard-reader/epaper-service/*.py

# Install Python dependencies
log_info "Installing Python dependencies..."
pip3 install --break-system-packages pyzmq
pip3 install --break-system-packages -r /opt/rpi-sdcard-reader/epaper-service/requirements.txt

# Install Waveshare e-Paper library manually (PyPI package is incomplete)
log_info "Installing Waveshare e-Paper library..."
if [ ! -d "/tmp/e-Paper" ]; then
    cd /tmp
    git clone https://github.com/waveshare/e-Paper
fi
cp -r /tmp/e-Paper/RaspberryPi_JetsonNano/python/lib/waveshare_epd /usr/local/lib/python3.*/dist-packages/ 2>/dev/null || \
    cp -r /tmp/e-Paper/RaspberryPi_JetsonNano/python/lib/waveshare_epd /usr/local/lib/python*/site-packages/ 2>/dev/null

# Install fonts for display
apt-get install -y fonts-dejavu fonts-dejavu-core

log_success "Python service installed"

# ===== Install Configuration Files =====
log_info "Installing configuration files..."

# Only copy config if it doesn't exist (preserve user customizations)
if [ -f "/etc/sdcard-manager/config.yaml" ]; then
    log_info "Config file already exists, preserving existing configuration"
else
    log_info "Creating new config file from example"
    cp "$PROJECT_ROOT/configs/config.yaml.example" /etc/sdcard-manager/config.yaml
fi
cp "$PROJECT_ROOT/configs/network-config.json" /etc/sdcard-manager/network-config.json
cp "$PROJECT_ROOT/configs/card-mappings.json" /etc/sdcard-manager/card-mappings.json

chown -R root:sdcard /etc/sdcard-manager
chmod 640 /etc/sdcard-manager/*.yaml /etc/sdcard-manager/*.json

log_success "Configuration files installed"

# ===== Install Systemd Services =====
log_info "Installing systemd services..."

# Copy service files from systemd directory
if [ -f "$PROJECT_ROOT/systemd/epaper-display.service" ]; then
    cp "$PROJECT_ROOT/systemd/epaper-display.service" /etc/systemd/system/
    log_success "Installed epaper-display.service"
else
    log_error "Could not find systemd/epaper-display.service"
    exit 1
fi

if [ -f "$PROJECT_ROOT/systemd/sdcard-manager.service" ]; then
    cp "$PROJECT_ROOT/systemd/sdcard-manager.service" /etc/systemd/system/
    log_success "Installed sdcard-manager.service"
else
    log_error "Could not find systemd/sdcard-manager.service"
    exit 1
fi

# Reload systemd to pick up new/changed service files
systemctl daemon-reload
log_success "Systemd daemon reloaded"

# ===== Install udev Rules for SD Card Auto-Mount =====
log_info "Installing udev rules for SD card auto-mount..."

# Install mount helper scripts
if [ -f "$PROJECT_ROOT/scripts/mount-sdcard.sh" ]; then
    install -m 755 "$PROJECT_ROOT/scripts/mount-sdcard.sh" /usr/local/bin/mount-sdcard.sh
    log_success "Installed mount-sdcard.sh helper script"
else
    log_error "Could not find scripts/mount-sdcard.sh"
    exit 1
fi

if [ -f "$PROJECT_ROOT/scripts/umount-sdcard.sh" ]; then
    install -m 755 "$PROJECT_ROOT/scripts/umount-sdcard.sh" /usr/local/bin/umount-sdcard.sh
    log_success "Installed umount-sdcard.sh helper script"
else
    log_error "Could not find scripts/umount-sdcard.sh"
    exit 1
fi

# Copy udev rules
if [ -f "$PROJECT_ROOT/udev/90-sdcard-automount.rules" ]; then
    cp "$PROJECT_ROOT/udev/90-sdcard-automount.rules" /etc/udev/rules.d/
    log_success "Installed udev rules"
else
    log_error "Could not find udev/90-sdcard-automount.rules"
    exit 1
fi

# Reload udev rules
log_info "Reloading udev rules..."
udevadm control --reload-rules
udevadm trigger --subsystem-match=block
log_success "udev rules reloaded and triggered"

# Enable services to start on boot
log_info "Enabling services to start on boot..."
systemctl enable epaper-display
systemctl enable sdcard-manager
log_success "Services enabled for boot"

# Stop services if running (for updates)
log_info "Stopping services if running..."
systemctl stop sdcard-manager 2>/dev/null || true
systemctl stop epaper-display 2>/dev/null || true
log_info "Services stopped"

# Start services
log_info "Starting services..."
systemctl start epaper-display
sleep 2  # Give ePaper service time to create socket
systemctl start sdcard-manager
log_success "Services started"

# Check service status
log_info "Checking service status..."
if systemctl is-active --quiet epaper-display; then
    log_success "epaper-display.service is running"
else
    log_error "epaper-display.service failed to start"
    log_info "Check logs: sudo journalctl -u epaper-display -n 50"
fi

if systemctl is-active --quiet sdcard-manager; then
    log_success "sdcard-manager.service is running"
else
    log_error "sdcard-manager.service failed to start"
    log_info "Check logs: sudo journalctl -u sdcard-manager -n 50"
fi

# ===== Enable SPI =====
log_info "Checking SPI configuration..."

SPI_ENABLED=0
if [ -f /boot/firmware/config.txt ]; then
    if grep -q "^dtparam=spi=on" /boot/firmware/config.txt; then
        log_info "SPI is already enabled"
        SPI_ENABLED=1
    else
        log_warning "SPI is not enabled. Enabling SPI..."
        echo "dtparam=spi=on" >> /boot/firmware/config.txt
        log_warning "SPI enabled - reboot required!"
    fi
elif [ -f /boot/config.txt ]; then
    if grep -q "^dtparam=spi=on" /boot/config.txt; then
        log_info "SPI is already enabled"
        SPI_ENABLED=1
    else
        log_warning "SPI is not enabled. Enabling SPI..."
        echo "dtparam=spi=on" >> /boot/config.txt
        log_warning "SPI enabled - reboot required!"
    fi
else
    log_error "Could not find /boot/firmware/config.txt or /boot/config.txt"
fi

# ===== Summary =====
echo ""
log_success "============================================"
log_success "Installation Complete!"
log_success "============================================"
echo ""
log_info "Next steps:"
echo "  1. Set up SSD storage:"
echo "     # Find SSD device"
echo "     lsblk -o NAME,SIZE,TYPE,MOUNTPOINT,FSTYPE,UUID"
echo "     # Format main partition as ext4 (ERASES DATA!)"
echo "     sudo mkfs.ext4 -L \"SD-Transfer-SSD\" /dev/sda2"
echo "     sudo tune2fs -m 1 /dev/sda2  # Reduce reserved space"
echo "     # Get UUID and add to /etc/fstab"
echo "     sudo blkid /dev/sda2"
echo "     # Add: UUID=<uuid> /mnt/ssd ext4 defaults,nofail 0 2"
echo "     # Mount and set ownership"
echo "     sudo mount -a && sudo chown -R sdcard:sdcard /mnt/ssd"
echo ""
echo "  2. Edit configuration: /etc/sdcard-manager/config.yaml"
echo "  3. Configure networks: /etc/sdcard-manager/network-config.json"
echo "  4. Set up NAS credentials (if using CIFS): /etc/sdcard-manager/nas-credentials.conf"
echo ""
log_info "Services are now running and enabled to start on boot!"
echo ""
log_info "View service status:"
echo "  sudo systemctl status epaper-display"
echo "  sudo systemctl status sdcard-manager"
echo ""
log_info "View logs:"
echo "  sudo journalctl -u epaper-display -f"
echo "  sudo journalctl -u sdcard-manager -f"
echo "  sudo journalctl -u epaper-display -u sdcard-manager -f  # Both together"
echo ""
log_info "Restart services (after config changes):"
echo "  sudo systemctl restart epaper-display sdcard-manager"
echo ""

if [ $SPI_ENABLED -eq 0 ]; then
    log_warning "⚠️  Reboot required to enable SPI for e-Paper display"
    log_warning "    Run: sudo reboot"
fi

log_success "Installation complete!"
