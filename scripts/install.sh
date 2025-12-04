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
    nfs-common

log_success "System dependencies installed"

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
mkdir -p /opt/epaper-service
mkdir -p /mnt/ssd
mkdir -p /mnt/nas
mkdir -p /media/sdcard

chown -R sdcard:sdcard /var/lib/sdcard-manager
chown -R sdcard:sdcard /var/log/sdcard-manager
chown -R sdcard:sdcard /opt/epaper-service

log_success "Directory structure created"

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
cp -r "$PROJECT_ROOT/epaper-service"/* /opt/epaper-service/
chown -R sdcard:sdcard /opt/epaper-service
chmod +x /opt/epaper-service/*.py

# Install Python dependencies
log_info "Installing Python dependencies..."
pip3 install --break-system-packages -r /opt/epaper-service/requirements.txt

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

# Check if config already exists
if [ -f "/etc/sdcard-manager/config.yaml" ]; then
    log_warning "Config file already exists, creating backup..."
    cp /etc/sdcard-manager/config.yaml /etc/sdcard-manager/config.yaml.backup.$(date +%s)
fi

# Copy example configs
cp "$PROJECT_ROOT/configs/config.yaml.example" /etc/sdcard-manager/config.yaml
cp "$PROJECT_ROOT/configs/network-config.json" /etc/sdcard-manager/network-config.json
cp "$PROJECT_ROOT/configs/card-mappings.json" /etc/sdcard-manager/card-mappings.json

chown -R root:sdcard /etc/sdcard-manager
chmod 640 /etc/sdcard-manager/*.yaml /etc/sdcard-manager/*.json

log_success "Configuration files installed"

# ===== Install Systemd Services =====
log_info "Installing systemd services..."

# Install e-Paper display service
cat > /etc/systemd/system/epaper-display.service << 'EOF'
[Unit]
Description=E-Paper Display Service
After=local-fs.target

[Service]
Type=simple
User=root
Group=root
ExecStart=/usr/bin/python3 /opt/epaper-service/epaper_server.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

# Install SD Card Manager service
cat > /etc/systemd/system/sdcard-manager.service << 'EOF'
[Unit]
Description=SD Card Manager
After=network-online.target epaper-display.service
Wants=network-online.target
Requires=epaper-display.service

[Service]
Type=simple
User=sdcard
Group=sdcard
SupplementaryGroups=plugdev
ExecStart=/usr/local/bin/sdcard-manager --config /etc/sdcard-manager/config.yaml
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

# Resource limits
CPUQuota=50%
MemoryLimit=512M

[Install]
WantedBy=multi-user.target
EOF

# Reload systemd
systemctl daemon-reload

log_success "Systemd services installed"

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
log_info "Start services:"
echo "  sudo systemctl start epaper-display"
echo "  sudo systemctl start sdcard-manager"
echo ""
log_info "Enable services on boot:"
echo "  sudo systemctl enable epaper-display"
echo "  sudo systemctl enable sdcard-manager"
echo ""
log_info "View logs:"
echo "  sudo journalctl -u epaper-display -f"
echo "  sudo journalctl -u sdcard-manager -f"
echo ""

if [ $SPI_ENABLED -eq 0 ]; then
    log_warning "⚠️  Reboot required to enable SPI for e-Paper display"
    log_warning "    Run: sudo reboot"
fi

log_success "Installation complete!"
