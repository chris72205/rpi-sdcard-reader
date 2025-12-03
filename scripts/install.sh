#!/bin/bash
set -e

echo "========================================="
echo "Installing SD Card Manager..."
echo "========================================="

# Create user and groups
echo "Creating sdcard user and groups..."
if ! id -u sdcard > /dev/null 2>&1; then
    sudo useradd -r -s /bin/false sdcard
    sudo usermod -a -G gpio,spi,plugdev sdcard
    echo "  ✓ User 'sdcard' created"
else
    echo "  ℹ User 'sdcard' already exists"
fi

# Create directories
echo "Creating directories..."
sudo mkdir -p /usr/local/bin
sudo mkdir -p /opt/epaper-service
sudo mkdir -p /etc/sdcard-manager
sudo mkdir -p /var/lib/sdcard-manager/state
sudo mkdir -p /var/log/sdcard-manager
sudo mkdir -p /mnt/ssd
sudo mkdir -p /mnt/nas
echo "  ✓ Directories created"

# Install Go binary
echo "Installing Go binary..."
if [ -f /tmp/sdcard-manager ]; then
    sudo mv /tmp/sdcard-manager /usr/local/bin/
    sudo chmod +x /usr/local/bin/sdcard-manager
    sudo chown sdcard:sdcard /usr/local/bin/sdcard-manager
    echo "  ✓ Binary installed to /usr/local/bin/sdcard-manager"
else
    echo "  ⚠ No binary found at /tmp/sdcard-manager - skipping"
fi

# Install Python service
echo "Installing Python service..."
if [ -d /tmp/epaper-service ]; then
    sudo cp -r /tmp/epaper-service/* /opt/epaper-service/
    sudo chown -R sdcard:sdcard /opt/epaper-service
    sudo chmod +x /opt/epaper-service/epaper_server.py
    echo "  ✓ Python service installed to /opt/epaper-service/"
else
    echo "  ⚠ No epaper-service found at /tmp/ - skipping"
fi

# Install systemd services
echo "Installing systemd services..."
if [ -f /tmp/sdcard-manager.service ]; then
    sudo cp /tmp/*.service /etc/systemd/system/
    sudo systemctl daemon-reload
    echo "  ✓ Systemd services installed"
else
    echo "  ⚠ No systemd services found at /tmp/ - skipping"
fi

# Set permissions
echo "Setting permissions..."
sudo chown -R sdcard:sdcard /var/lib/sdcard-manager
sudo chown -R sdcard:sdcard /var/log/sdcard-manager
sudo chown -R sdcard:sdcard /etc/sdcard-manager
echo "  ✓ Permissions set"

# Copy example configs if they don't exist
echo "Setting up configuration files..."
if [ ! -f /etc/sdcard-manager/config.yaml ]; then
    if [ -f configs/config.yaml.example ]; then
        sudo cp configs/config.yaml.example /etc/sdcard-manager/config.yaml
        sudo chown sdcard:sdcard /etc/sdcard-manager/config.yaml
        sudo chmod 600 /etc/sdcard-manager/config.yaml
        echo "  ✓ Example config copied to /etc/sdcard-manager/config.yaml"
    else
        echo "  ⚠ Example config not found - you'll need to create it manually"
    fi
else
    echo "  ℹ Config already exists at /etc/sdcard-manager/config.yaml"
fi

# Enable and start services
echo "Enabling and starting services..."
sudo systemctl enable epaper-display.service
sudo systemctl enable sdcard-manager.service
sudo systemctl start epaper-display.service
sudo systemctl start sdcard-manager.service
echo "  ✓ Services enabled and started"

echo ""
echo "========================================="
echo "Installation complete!"
echo "========================================="
echo ""
echo "Check status with: systemctl status sdcard-manager epaper-display"
echo "View logs with: journalctl -u sdcard-manager -f"
echo ""
