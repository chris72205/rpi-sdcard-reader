# Why SQLite?

## The Decision

We use SQLite instead of JSON files for state management, card mappings, and logging.

## Benefits

### 1. Power-Loss Safety

**SQLite**:
- ACID transactions built-in
- Atomic commits
- Write-Ahead Logging (WAL) mode
- Battle-tested crash recovery

**JSON**:
- Manual atomic writes needed
- Must implement fsync carefully
- More error-prone

### 2. Query Capability

**SQLite**:
```sql
-- Find all transfers for a specific camera
SELECT * FROM transfers t
JOIN cards c ON t.card_id = c.id
WHERE c.label = 'TrailCam-North'
ORDER BY t.started_at DESC;

-- Get daily statistics
SELECT stat_date, files_transferred, bytes_transferred
FROM stats
WHERE stat_date >= date('now', '-30 days');
```

**JSON**:
- Load entire file into memory
- Manual filtering in code
- No indexing
- Slow for large datasets

### 3. Data Integrity

**SQLite**:
- Foreign key constraints
- Unique constraints
- Type checking
- Schema enforcement

**JSON**:
- No constraints
- Must validate manually
- Easy to corrupt
- No relationships

### 4. Concurrent Access

**SQLite**:
- Multiple readers supported
- WAL mode allows concurrent read/write
- Built-in locking

**JSON**:
- Manual file locking required
- Risk of corruption with concurrent access
- More complex to implement

### 5. Size and Performance

**SQLite**:
- Efficient storage
- Indexes for fast lookups
- Only loads needed data
- Handles millions of rows

**JSON**:
- Must load entire file
- No indexing
- Slow for large files
- Memory intensive

### 6. Historical Data

**SQLite**:
```sql
-- Keep complete transfer history
SELECT COUNT(*), SUM(bytes_transferred)
FROM transfers
WHERE started_at > '2025-01-01';

-- Audit trail
SELECT * FROM events
WHERE level = 'error'
ORDER BY timestamp DESC;
```

**JSON**:
- Manual archiving needed
- Single file gets huge
- Must implement rotation
- Difficult to query history

## Real-World Example

### Scenario: 6 months of field use
- 100 field trips
- 10 cameras per trip
- 200 photos per camera
- Total: 200,000 files transferred

**SQLite**:
- Database size: ~50 MB
- Query any statistic instantly
- Complete audit trail
- Fast card lookups
- No performance degradation

**JSON**:
- state.json: 10+ MB (must load all)
- Slow to parse
- Must archive old transfers
- Card mapping file grows
- Performance degrades over time

## What We Store in SQLite

### 1. Card Mappings
```sql
cards (uuid, label, description, stats)
```
- Fast UUID lookups
- Track card usage statistics
- Update last_seen timestamp

### 2. Transfer State
```sql
transfers (card_id, phase, progress, timing)
files (transfer_id, paths, checksum, status)
```
- Complete transfer state
- Per-file tracking
- Power-loss recovery
- Resume capability

### 3. Transfer History
```sql
-- All past transfers
SELECT * FROM transfers WHERE status = 'completed'
```
- Never lose history
- Query by date, card, status
- Performance metrics

### 4. Event Logs
```sql
events (timestamp, level, component, message)
```
- Structured logging
- Query by component
- Filter by level
- Debugging aid

### 5. Statistics
```sql
stats (date, transfers, files, bytes, timing)
```
- Daily aggregates
- Trend analysis
- Capacity planning
- Performance monitoring

## What We Keep in YAML

### config.yaml
User-editable configuration:
- Network settings
- Mount points
- Buffer sizes
- Update intervals

**Why YAML?**:
- Easy to edit by hand
- Human-readable
- Comments supported
- Standard format

## Implementation

### Go Database Access

```go
import (
    "database/sql"
    _ "github.com/mattn/go-sqlite3"
)

func OpenDB() (*sql.DB, error) {
    db, err := sql.Open("sqlite3", "/var/lib/sdcard-manager/sdcard-manager.db")
    if err != nil {
        return nil, err
    }

    // Enable WAL mode for better concurrency
    db.Exec("PRAGMA journal_mode=WAL")

    // Enable foreign keys
    db.Exec("PRAGMA foreign_keys=ON")

    return db, nil
}
```

### Transaction Example

```go
func RecordTransfer(db *sql.DB, transfer *Transfer) error {
    tx, err := db.Begin()
    if err != nil {
        return err
    }
    defer tx.Rollback()  // Rollback if not committed

    // Insert transfer
    result, err := tx.Exec(`
        INSERT INTO transfers (card_id, started_at, current_phase, ssd_path, status)
        VALUES (?, ?, ?, ?, ?)
    `, transfer.CardID, transfer.StartedAt, transfer.CurrentPhase, transfer.SSDPath, "active")

    transferID, _ := result.LastInsertId()

    // Insert files
    for _, file := range transfer.Files {
        tx.Exec(`
            INSERT INTO files (transfer_id, source_path, ssd_path, nas_path, filename, size_bytes)
            VALUES (?, ?, ?, ?, ?, ?)
        `, transferID, file.SourcePath, file.SSDPath, file.NASPath, file.Filename, file.Size)
    }

    // Atomic commit
    return tx.Commit()
}
```

## Alternatives Considered

### PostgreSQL
- ❌ Overkill for Raspberry Pi
- ❌ Requires server process
- ❌ More complex setup
- ❌ Higher resource usage

### JSON Files
- ❌ No ACID guarantees
- ❌ No query capability
- ❌ Manual index management
- ❌ Difficult to extend

### Plain Text Logs
- ❌ No structure
- ❌ Difficult to parse
- ❌ No relationships
- ❌ Manual correlation

### Redis
- ❌ In-memory (data loss risk)
- ❌ Requires server
- ❌ Persistence is async
- ❌ More complex

## Performance Characteristics

### Read Performance
```
Card lookup by UUID: <1ms (indexed)
Get active transfer: <1ms
Get 1000 incomplete files: <10ms
Query 10,000 events: <100ms
```

### Write Performance
```
Insert transfer + 200 files: <50ms (transaction)
Update file status: <1ms
Log event: <1ms
Update stats: <5ms
```

### Database Size Growth
```
Per transfer: ~50KB (200 files)
Per file: ~200 bytes
Per event: ~100 bytes
Per day (10 cameras): ~500KB
Per year: ~180MB
```

**Conclusion**: SQLite will handle years of data efficiently.

## Migration Path

### From JSON (if needed)

```bash
# One-time migration script
./scripts/migrate-json-to-sqlite.sh

# Backs up JSON files
# Creates database
# Imports data
# Verifies integrity
```

### Future Schema Changes

```go
// Migration system
func MigrateSchema(db *sql.DB, fromVersion, toVersion int) error {
    migrations := map[int]string{
        2: `ALTER TABLE cards ADD COLUMN notes TEXT`,
        3: `CREATE TABLE camera_locations (...)`,
    }

    for v := fromVersion + 1; v <= toVersion; v++ {
        sql := migrations[v]
        if sql != "" {
            db.Exec(sql)
        }
    }
    return nil
}
```

## Backup Strategy

### Automatic Backups
- Daily backup to `/var/lib/sdcard-manager/backups/`
- Keep last 30 days
- Copy to NAS during sync
- Compressed with gzip

### Manual Backup
```bash
# Simple file copy (safe with SQLite)
cp /var/lib/sdcard-manager/sdcard-manager.db backup.db

# Or use SQLite backup API
sqlite3 sdcard-manager.db ".backup backup.db"
```

### Restore
```bash
# Stop service
sudo systemctl stop sdcard-manager

# Restore backup
cp backup.db /var/lib/sdcard-manager/sdcard-manager.db

# Start service
sudo systemctl start sdcard-manager
```

## Summary

**SQLite is the right choice because**:
1. ✅ Power-loss safe (ACID)
2. ✅ Query capability
3. ✅ Data integrity
4. ✅ Historical tracking
5. ✅ Performance at scale
6. ✅ Single file (easy backup)
7. ✅ No server needed
8. ✅ Mature and stable
9. ✅ Excellent Go support
10. ✅ Perfect for embedded systems

**It enables features like**:
- Dashboard with statistics
- Transfer history
- Performance metrics
- Audit trail
- Debugging tools
- Capacity planning
- Trend analysis
