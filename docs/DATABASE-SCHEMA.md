# Database Schema

## Overview

The SD Card Manager uses SQLite for persistent storage of:
- Card mappings (UUID → label)
- Transfer state (for power-loss recovery)
- Transfer history
- Event logs
- Statistics and metrics

**Database Location**: `/var/lib/sdcard-manager/sdcard-manager.db`

## Why SQLite?

- **Single file** - Easy backup and portability
- **No server** - Embedded, perfect for Raspberry Pi
- **ACID transactions** - Atomic state updates
- **Query power** - Complex queries for stats
- **Indexing** - Fast UUID lookups
- **Mature** - Battle-tested, reliable
- **Go support** - Excellent Go database/sql support

## Schema

### Table: cards

Stores SD card identification mappings.

```sql
CREATE TABLE cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uuid TEXT NOT NULL UNIQUE,           -- SD card UUID from blkid
    label TEXT NOT NULL,                  -- Human-readable label
    description TEXT,                     -- Optional description
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP,                  -- Last time this card was inserted
    total_transfers INTEGER DEFAULT 0,    -- How many times this card used
    total_files INTEGER DEFAULT 0,        -- Total files copied from this card
    total_bytes INTEGER DEFAULT 0,        -- Total bytes copied from this card
    UNIQUE(label)                         -- Labels must be unique too
);

CREATE INDEX idx_cards_uuid ON cards(uuid);
CREATE INDEX idx_cards_label ON cards(label);
```

**Example rows**:
```sql
INSERT INTO cards (uuid, label, description) VALUES
    ('1234-5678-ABCD', 'TrailCam-North', 'North field camera'),
    ('5678-9012-EFGH', 'TrailCam-South', 'South field camera');
```

### Table: transfers

Records of each transfer operation (one per SD card insertion).

```sql
CREATE TABLE transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL,             -- FK to cards.id
    started_at TIMESTAMP NOT NULL,
    completed_at TIMESTAMP,
    current_phase TEXT NOT NULL,          -- sd_to_ssd, deleting_from_sd, etc.

    -- Paths
    sd_mount_point TEXT,
    ssd_path TEXT NOT NULL,
    nas_path TEXT,

    -- Progress
    files_total INTEGER DEFAULT 0,
    files_copied_to_ssd INTEGER DEFAULT 0,
    files_deleted_from_sd INTEGER DEFAULT 0,
    files_moved_to_nas INTEGER DEFAULT 0,
    bytes_total INTEGER DEFAULT 0,
    bytes_transferred INTEGER DEFAULT 0,

    -- Timing
    sd_to_ssd_started TIMESTAMP,
    sd_to_ssd_completed TIMESTAMP,
    deleting_from_sd_started TIMESTAMP,
    deleting_from_sd_completed TIMESTAMP,
    ssd_to_nas_started TIMESTAMP,
    ssd_to_nas_completed TIMESTAMP,

    -- Status
    status TEXT NOT NULL,                 -- active, completed, failed
    error_message TEXT,

    FOREIGN KEY (card_id) REFERENCES cards(id)
);

CREATE INDEX idx_transfers_card ON transfers(card_id);
CREATE INDEX idx_transfers_status ON transfers(status);
CREATE INDEX idx_transfers_started ON transfers(started_at);
```

**Example row**:
```sql
INSERT INTO transfers (card_id, started_at, current_phase, ssd_path, status) VALUES
    (1, '2025-12-03 14:30:00', 'sd_to_ssd', '/mnt/ssd/TrailCam-North/2025-12-03', 'active');
```

### Table: files

Individual file tracking for each transfer (for power-loss recovery).

```sql
CREATE TABLE files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transfer_id INTEGER NOT NULL,        -- FK to transfers.id

    -- Paths
    source_path TEXT NOT NULL,           -- Original path on SD card
    ssd_path TEXT NOT NULL,              -- Path on SSD
    nas_path TEXT NOT NULL,              -- Path on NAS

    -- File info
    filename TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    checksum TEXT NOT NULL,              -- SHA256 hex

    -- Status flags
    copied_to_ssd BOOLEAN DEFAULT 0,
    deleted_from_sd BOOLEAN DEFAULT 0,
    moved_to_nas BOOLEAN DEFAULT 0,      -- Copied to NAS AND deleted from SSD

    -- Timing
    copied_to_ssd_at TIMESTAMP,
    deleted_from_sd_at TIMESTAMP,
    moved_to_nas_at TIMESTAMP,

    FOREIGN KEY (transfer_id) REFERENCES transfers(id) ON DELETE CASCADE
);

CREATE INDEX idx_files_transfer ON files(transfer_id);
CREATE INDEX idx_files_checksum ON files(checksum);
```

**Example rows**:
```sql
INSERT INTO files (transfer_id, source_path, ssd_path, nas_path, filename, size_bytes, checksum, copied_to_ssd) VALUES
    (1, '/media/sdcard/IMG_0001.JPG', '/mnt/ssd/TrailCam-North/2025-12-03/IMG_0001.JPG',
     '/mnt/nas/TrailCam-North/2025-12-03/IMG_0001.JPG', 'IMG_0001.JPG', 2048576,
     'a1b2c3...', 1);
```

### Table: events

System event log for debugging and audit trail.

```sql
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    level TEXT NOT NULL,                 -- debug, info, warn, error
    component TEXT NOT NULL,             -- storage, transfer, network, display
    event_type TEXT NOT NULL,            -- card_inserted, transfer_started, etc.
    message TEXT NOT NULL,
    transfer_id INTEGER,                 -- Optional FK to transfers.id
    details TEXT,                        -- JSON for additional data

    FOREIGN KEY (transfer_id) REFERENCES transfers(id) ON DELETE SET NULL
);

CREATE INDEX idx_events_timestamp ON events(timestamp);
CREATE INDEX idx_events_level ON events(level);
CREATE INDEX idx_events_type ON events(event_type);
CREATE INDEX idx_events_transfer ON events(transfer_id);
```

**Example rows**:
```sql
INSERT INTO events (level, component, event_type, message, transfer_id) VALUES
    ('info', 'storage', 'card_inserted', 'SD card detected: TrailCam-North', 1),
    ('info', 'transfer', 'transfer_started', 'Starting transfer for TrailCam-North', 1),
    ('error', 'network', 'nas_unreachable', 'Failed to ping nas.local', NULL);
```

### Table: stats

Aggregated statistics for dashboard/monitoring.

```sql
CREATE TABLE stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stat_date DATE NOT NULL UNIQUE,      -- Daily stats

    -- Transfer counts
    transfers_completed INTEGER DEFAULT 0,
    transfers_failed INTEGER DEFAULT 0,

    -- File counts
    files_transferred INTEGER DEFAULT 0,
    bytes_transferred INTEGER DEFAULT 0,

    -- Timing
    avg_transfer_duration_seconds INTEGER,
    total_sd_to_ssd_seconds INTEGER,
    total_ssd_to_nas_seconds INTEGER,

    -- Cards
    unique_cards_seen INTEGER DEFAULT 0,

    -- Errors
    error_count INTEGER DEFAULT 0,

    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_stats_date ON stats(stat_date);
```

**Example row**:
```sql
INSERT INTO stats (stat_date, transfers_completed, files_transferred, bytes_transferred) VALUES
    ('2025-12-03', 10, 2180, 14680064000);  -- 10 cameras, 2180 files, 14GB
```

### Table: config (optional)

Runtime configuration that might change (alternative to config file).

```sql
CREATE TABLE config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    description TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Example: Could store dynamic config here
INSERT INTO config (key, value, description) VALUES
    ('last_sync_at', '2025-12-03 16:30:00', 'Last NAS sync completion time'),
    ('safe_network_ssid', 'HQ-WiFi-5G', 'Currently configured safe network');
```

## Database Initialization

### Schema Migration Script

```go
// internal/database/schema.go
package database

const schemaVersion = 1

const initSQL = `
-- Schema version tracking
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Cards table
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uuid TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL,
    description TEXT,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP,
    total_transfers INTEGER DEFAULT 0,
    total_files INTEGER DEFAULT 0,
    total_bytes INTEGER DEFAULT 0,
    UNIQUE(label)
);

-- [... rest of tables ...]

-- Insert schema version
INSERT OR IGNORE INTO schema_version (version) VALUES (?);
`

func InitDB(dbPath string) (*sql.DB, error) {
    db, err := sql.Open("sqlite3", dbPath)
    if err != nil {
        return nil, err
    }

    // Enable foreign keys
    _, err = db.Exec("PRAGMA foreign_keys = ON")
    if err != nil {
        return nil, err
    }

    // Initialize schema
    _, err = db.Exec(initSQL, schemaVersion)
    if err != nil {
        return nil, err
    }

    return db, nil
}
```

## Common Queries

### Find card by UUID

```go
func FindCardByUUID(db *sql.DB, uuid string) (*Card, error) {
    var card Card
    err := db.QueryRow(`
        SELECT id, uuid, label, description, last_seen,
               total_transfers, total_files, total_bytes
        FROM cards
        WHERE uuid = ?
    `, uuid).Scan(&card.ID, &card.UUID, &card.Label,
                   &card.Description, &card.LastSeen,
                   &card.TotalTransfers, &card.TotalFiles, &card.TotalBytes)

    if err == sql.ErrNoRows {
        return nil, ErrCardNotFound
    }
    return &card, err
}
```

### Get active transfer (for recovery)

```go
func GetActiveTransfer(db *sql.DB) (*Transfer, error) {
    var transfer Transfer
    err := db.QueryRow(`
        SELECT id, card_id, started_at, current_phase,
               ssd_path, files_total, files_copied_to_ssd
        FROM transfers
        WHERE status = 'active'
        ORDER BY started_at DESC
        LIMIT 1
    `).Scan(&transfer.ID, &transfer.CardID, &transfer.StartedAt,
            &transfer.CurrentPhase, &transfer.SSDPath,
            &transfer.FilesTotal, &transfer.FilesCopiedToSSD)

    if err == sql.ErrNoRows {
        return nil, nil  // No active transfer
    }
    return &transfer, err
}
```

### Get incomplete files for transfer

```go
func GetIncompleteFiles(db *sql.DB, transferID int) ([]File, error) {
    rows, err := db.Query(`
        SELECT id, source_path, ssd_path, nas_path,
               filename, size_bytes, checksum,
               copied_to_ssd, deleted_from_sd, moved_to_nas
        FROM files
        WHERE transfer_id = ?
          AND (copied_to_ssd = 0 OR deleted_from_sd = 0 OR moved_to_nas = 0)
        ORDER BY id
    `, transferID)

    if err != nil {
        return nil, err
    }
    defer rows.Close()

    var files []File
    for rows.Next() {
        var f File
        err := rows.Scan(&f.ID, &f.SourcePath, &f.SSDPath, &f.NASPath,
                        &f.Filename, &f.SizeBytes, &f.Checksum,
                        &f.CopiedToSSD, &f.DeletedFromSD, &f.MovedToNAS)
        if err != nil {
            return nil, err
        }
        files = append(files, f)
    }

    return files, nil
}
```

### Update file status

```go
func MarkFileCopiedToSSD(db *sql.DB, fileID int, checksum string) error {
    _, err := db.Exec(`
        UPDATE files
        SET copied_to_ssd = 1,
            checksum = ?,
            copied_to_ssd_at = CURRENT_TIMESTAMP
        WHERE id = ?
    `, checksum, fileID)
    return err
}
```

### Log event

```go
func LogEvent(db *sql.DB, level, component, eventType, message string, transferID *int) error {
    _, err := db.Exec(`
        INSERT INTO events (level, component, event_type, message, transfer_id)
        VALUES (?, ?, ?, ?, ?)
    `, level, component, eventType, message, transferID)
    return err
}
```

### Update daily stats

```go
func UpdateDailyStats(db *sql.DB, date string) error {
    _, err := db.Exec(`
        INSERT INTO stats (stat_date, transfers_completed, files_transferred, bytes_transferred)
        SELECT
            DATE(?),
            COUNT(*),
            SUM(files_moved_to_nas),
            SUM(bytes_transferred)
        FROM transfers
        WHERE DATE(completed_at) = DATE(?)
          AND status = 'completed'
        ON CONFLICT(stat_date) DO UPDATE SET
            transfers_completed = excluded.transfers_completed,
            files_transferred = excluded.files_transferred,
            bytes_transferred = excluded.bytes_transferred,
            updated_at = CURRENT_TIMESTAMP
    `, date, date)
    return err
}
```

## Query Examples for Stats

### Total files transferred by card

```sql
SELECT
    c.label,
    c.total_files,
    c.total_bytes / 1024.0 / 1024.0 / 1024.0 AS total_gb
FROM cards c
ORDER BY c.total_files DESC;
```

### Average files per camera

```sql
SELECT
    AVG(files_total) as avg_files_per_transfer,
    AVG(bytes_total) / 1024.0 / 1024.0 AS avg_mb_per_transfer
FROM transfers
WHERE status = 'completed';
```

### Transfer history for a card

```sql
SELECT
    t.started_at,
    t.completed_at,
    t.files_total,
    t.bytes_total / 1024.0 / 1024.0 AS mb_total,
    (JULIANDAY(t.completed_at) - JULIANDAY(t.started_at)) * 86400 AS duration_seconds
FROM transfers t
JOIN cards c ON t.card_id = c.id
WHERE c.label = 'TrailCam-North'
ORDER BY t.started_at DESC
LIMIT 10;
```

### Recent errors

```sql
SELECT
    timestamp,
    component,
    event_type,
    message
FROM events
WHERE level = 'error'
ORDER BY timestamp DESC
LIMIT 20;
```

## Database Backup

### Automatic Backup

```go
func BackupDatabase(dbPath, backupPath string) error {
    // SQLite backup
    srcDB, err := sql.Open("sqlite3", dbPath)
    if err != nil {
        return err
    }
    defer srcDB.Close()

    dstDB, err := sql.Open("sqlite3", backupPath)
    if err != nil {
        return err
    }
    defer dstDB.Close()

    // Use SQLite backup API
    // (Implementation depends on sqlite3 driver)

    return nil
}
```

### Backup Schedule

- **Daily**: Automatic backup to `/var/lib/sdcard-manager/backups/`
- **On NAS sync**: Copy backup to NAS
- **Keep**: Last 30 days of backups

## Migration from JSON (if needed)

```go
func MigrateFromJSON(jsonPath, dbPath string) error {
    // Read old card-mappings.json
    data, _ := os.ReadFile(jsonPath)
    var oldMappings struct {
        Mappings []struct {
            UUID        string `json:"uuid"`
            Label       string `json:"label"`
            Description string `json:"description"`
        } `json:"mappings"`
    }
    json.Unmarshal(data, &oldMappings)

    // Insert into database
    db, _ := sql.Open("sqlite3", dbPath)
    defer db.Close()

    for _, m := range oldMappings.Mappings {
        db.Exec(`
            INSERT INTO cards (uuid, label, description)
            VALUES (?, ?, ?)
        `, m.UUID, m.Label, m.Description)
    }

    return nil
}
```

## Performance Considerations

### Indexes

All critical lookups have indexes:
- Card UUID lookups (frequent)
- Transfer status queries
- Event log queries by time
- File queries by transfer

### Transactions

Use transactions for multi-statement operations:

```go
tx, _ := db.Begin()

// Multiple operations
tx.Exec("INSERT INTO transfers ...")
tx.Exec("INSERT INTO files ...")
tx.Exec("UPDATE cards ...")

tx.Commit()  // Atomic
```

### WAL Mode

Enable Write-Ahead Logging for better concurrency:

```go
db.Exec("PRAGMA journal_mode=WAL")
```

## Database Tools

### Inspect database

```bash
# Open database
sqlite3 /var/lib/sdcard-manager/sdcard-manager.db

# List tables
.tables

# Show schema
.schema cards

# Query
SELECT * FROM cards;

# Export to CSV
.mode csv
.output cards.csv
SELECT * FROM cards;
```

### Analyze database

```bash
# Database size
ls -lh /var/lib/sdcard-manager/sdcard-manager.db

# Table sizes
sqlite3 sdcard-manager.db "SELECT name, SUM(pgsize) FROM dbstat GROUP BY name;"

# Vacuum (compact)
sqlite3 sdcard-manager.db "VACUUM;"
```
