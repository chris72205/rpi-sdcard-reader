# Configuration Reference

## Configuration Files

### Main Configuration

**Location**: `/etc/sdcard-manager/config.yaml`

**Format**: YAML

**Example**: See [configs/config.yaml.example](../../configs/config.yaml.example)

### Network Configuration

**Location**: `/etc/sdcard-manager/network-config.json`

**Format**: JSON

**Example**: See [configs/network-config.json](../../configs/network-config.json)

### Card Mappings

**Location**: `/etc/sdcard-manager/card-mappings.json`

**Format**: JSON

**Example**: See [configs/card-mappings.json](../../configs/card-mappings.json)

## Main Configuration (config.yaml)

### app

Application-level settings.

```yaml
app:
  state_dir: /var/lib/sdcard-manager/state
  log_level: info
  log_file: /var/log/sdcard-manager/app.log
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `state_dir` | string | `/var/lib/sdcard-manager/state` | Directory for state files |
| `log_level` | string | `info` | Log level: `debug`, `info`, `warn`, `error` |
| `log_file` | string | `/var/log/sdcard-manager/app.log` | Log file path |

### storage

Storage-related settings.

```yaml
storage:
  ssd_mount: /mnt/ssd
  nas_mount: /mnt/nas
  sd_card_base: /media/sdcard
  min_ssd_space_gb: 20
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `ssd_mount` | string | `/mnt/ssd` | SSD mount point |
| `nas_mount` | string | `/mnt/nas` | NAS mount point |
| `sd_card_base` | string | `/media/sdcard` | SD card auto-mount base |
| `min_ssd_space_gb` | number | `20` | Minimum free space warning threshold (GB) |

### transfer

File transfer settings.

```yaml
transfer:
  buffer_size_mb: 1
  concurrent_files: 1
  verify_checksums: true
  retry_count: 3
  retry_delay_seconds: 30
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `buffer_size_mb` | number | `1` | File copy buffer size (MB) |
| `concurrent_files` | number | `1` | Number of concurrent file copies (keep at 1) |
| `verify_checksums` | boolean | `true` | Enable checksum verification |
| `retry_count` | number | `3` | Number of retries on failure |
| `retry_delay_seconds` | number | `30` | Delay between retries (seconds) |

### network

Network detection settings.

```yaml
network:
  config_file: /etc/sdcard-manager/network-config.json
  check_interval_seconds: 5
  nas_timeout_seconds: 10
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `config_file` | string | `/etc/sdcard-manager/network-config.json` | Network config file path |
| `check_interval_seconds` | number | `5` | Network status check interval |
| `nas_timeout_seconds` | number | `10` | NAS verification timeout |

### display

E-Paper display settings.

```yaml
display:
  socket_path: /var/run/epaper-display.sock
  update_during_copy_seconds: 45
  update_idle_seconds: 300
  connection_timeout_seconds: 2
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `socket_path` | string | `/var/run/epaper-display.sock` | Unix socket path |
| `update_during_copy_seconds` | number | `45` | Update interval during file copy |
| `update_idle_seconds` | number | `300` | Update interval when idle |
| `connection_timeout_seconds` | number | `2` | Socket connection timeout |

### cards

SD card identification settings.

```yaml
cards:
  label_file: .card-label.txt
  mapping_file: /etc/sdcard-manager/card-mappings.json
  require_label: true
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `label_file` | string | `.card-label.txt` | Label file name on SD card |
| `mapping_file` | string | `/etc/sdcard-manager/card-mappings.json` | UUID mapping file |
| `require_label` | boolean | `true` | Require labeled cards (reject unlabeled) |

### paths

Directory path patterns.

```yaml
paths:
  ssd_pattern: "{label}/{date}"
  nas_pattern: "{label}/{date}"
  date_format: "2006-01-02"
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `ssd_pattern` | string | `{label}/{date}` | SSD directory pattern |
| `nas_pattern` | string | `{label}/{date}` | NAS directory pattern |
| `date_format` | string | `2006-01-02` | Go date format string |

**Available placeholders**:
- `{label}`: SD card label
- `{date}`: Current date in specified format
- `{uuid}`: SD card UUID

**Date format**: Uses Go's reference time layout (`2006-01-02 15:04:05`)

## Network Configuration (network-config.json)

### Structure

```json
{
  "safe_networks": [
    {
      "type": "wifi",
      "ssid": "HomeNetwork-5G",
      "priority": 1
    },
    {
      "type": "ethernet",
      "interface": "eth0",
      "priority": 2
    }
  ],
  "nas": {
    "hostname": "nas.local",
    "share": "//nas.local/photos",
    "mount_point": "/mnt/nas",
    "credentials_file": "/etc/sdcard-manager/nas-credentials.conf",
    "verify_commands": [
      "ping -c 1 nas.local",
      "test -d /mnt/nas"
    ]
  }
}
```

### safe_networks

Array of trusted networks where NAS sync is allowed.

**WiFi Network**:
```json
{
  "type": "wifi",
  "ssid": "MyNetwork",
  "priority": 1
}
```

| Field | Type | Description |
|-------|------|-------------|
| `type` | string | Must be `"wifi"` |
| `ssid` | string | WiFi network SSID (case-sensitive) |
| `priority` | number | Priority (lower = higher priority) |

**Ethernet Network**:
```json
{
  "type": "ethernet",
  "interface": "eth0",
  "priority": 2
}
```

| Field | Type | Description |
|-------|------|-------------|
| `type` | string | Must be `"ethernet"` |
| `interface` | string | Interface name (`eth0`, `eth1`, etc.) |
| `priority` | number | Priority (lower = higher priority) |

### nas

NAS server configuration.

| Field | Type | Description |
|-------|------|-------------|
| `hostname` | string | NAS hostname or IP |
| `share` | string | SMB/CIFS share path |
| `mount_point` | string | Local mount point |
| `credentials_file` | string | Path to credentials file |
| `verify_commands` | array | Commands to verify NAS accessibility |

## Card Mappings (card-mappings.json)

### Structure

```json
{
  "version": 1,
  "mappings": [
    {
      "uuid": "1234-5678-ABCD-EFGH",
      "serial": "0x1a2b3c4d",
      "label": "TrailCam-North",
      "description": "North field trail camera",
      "added_date": "2025-11-01T00:00:00Z"
    }
  ]
}
```

### Mapping Entry

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `uuid` | string | Yes | SD card UUID (from `blkid`) |
| `serial` | string | No | SD card serial number |
| `label` | string | Yes | Friendly label for the card |
| `description` | string | No | Human-readable description |
| `added_date` | string | No | ISO 8601 timestamp when added |

### Finding SD Card UUID

```bash
# Insert SD card
# Find device
lsblk

# Get UUID (assuming /dev/sdb1)
sudo blkid /dev/sdb1

# Output example:
# /dev/sdb1: UUID="1234-5678" TYPE="vfat"
```

Use the UUID value in mappings.

## NAS Credentials (nas-credentials.conf)

### Structure

```
username=your-username
password=your-password
domain=WORKGROUP
```

### Fields

| Field | Description |
|-------|-------------|
| `username` | NAS username |
| `password` | NAS password |
| `domain` | Windows domain (usually `WORKGROUP`) |

### Security

```bash
# Set proper permissions
sudo chmod 600 /etc/sdcard-manager/nas-credentials.conf
sudo chown sdcard:sdcard /etc/sdcard-manager/nas-credentials.conf
```

## Configuration Validation

### Test Configuration

```bash
# Test YAML syntax
python3 -c "import yaml; yaml.safe_load(open('/etc/sdcard-manager/config.yaml'))"

# Test JSON syntax
jq empty /etc/sdcard-manager/network-config.json
jq empty /etc/sdcard-manager/card-mappings.json
```

### Verify Paths

```bash
# Check directories exist
ls -ld /mnt/ssd
ls -ld /mnt/nas
ls -ld /var/lib/sdcard-manager/state

# Check permissions
ls -la /etc/sdcard-manager/
```

## Environment-Specific Configurations

### Development

```yaml
app:
  log_level: debug
  state_dir: ./state

storage:
  ssd_mount: ./test/ssd
  nas_mount: ./test/nas
```

### Production

```yaml
app:
  log_level: info
  state_dir: /var/lib/sdcard-manager/state

storage:
  ssd_mount: /mnt/ssd
  nas_mount: /mnt/nas
```

## Reloading Configuration

### Restart Services

```bash
# Restart both services
sudo systemctl restart sdcard-manager epaper-display

# Or restart individually
sudo systemctl restart sdcard-manager
```

### Check Service Status

```bash
sudo systemctl status sdcard-manager
sudo systemctl status epaper-display
```

### View Logs

```bash
# Watch logs
journalctl -u sdcard-manager -f

# Recent errors
journalctl -u sdcard-manager -p err -n 50
```
