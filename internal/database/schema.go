package database

import (
	"database/sql"
	"fmt"

	_ "github.com/mattn/go-sqlite3"
)

const (
	// CurrentSchemaVersion tracks the latest schema version
	CurrentSchemaVersion = 1
)

// Schema contains all table creation statements
var Schema = []string{
	// Cards table - SD card mappings with usage stats
	`CREATE TABLE IF NOT EXISTS cards (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		uuid TEXT NOT NULL UNIQUE,
		label TEXT NOT NULL,
		added_date TEXT NOT NULL,
		last_seen TEXT,
		times_used INTEGER DEFAULT 0,
		total_files_copied INTEGER DEFAULT 0,
		total_bytes_copied INTEGER DEFAULT 0,
		notes TEXT
	)`,

	// Transfers table - Transfer records with progress
	`CREATE TABLE IF NOT EXISTS transfers (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		card_id INTEGER NOT NULL,
		started_at TEXT NOT NULL,
		completed_at TEXT,
		phase TEXT NOT NULL, -- sd_to_ssd, deleting_from_sd, waiting_network, ssd_to_nas, complete, error
		total_files INTEGER DEFAULT 0,
		files_copied INTEGER DEFAULT 0,
		bytes_total INTEGER DEFAULT 0,
		bytes_copied INTEGER DEFAULT 0,
		ssd_path TEXT NOT NULL,
		nas_path TEXT,
		error_message TEXT,
		FOREIGN KEY (card_id) REFERENCES cards(id)
	)`,

	// Files table - Per-file tracking for recovery
	`CREATE TABLE IF NOT EXISTS files (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		transfer_id INTEGER NOT NULL,
		source_path TEXT NOT NULL,
		ssd_path TEXT,
		nas_path TEXT,
		checksum TEXT,
		size_bytes INTEGER NOT NULL,
		copied_to_ssd INTEGER DEFAULT 0, -- boolean: 0 or 1
		deleted_from_sd INTEGER DEFAULT 0,
		copied_to_nas INTEGER DEFAULT 0,
		verified_on_nas INTEGER DEFAULT 0,
		error_message TEXT,
		FOREIGN KEY (transfer_id) REFERENCES transfers(id)
	)`,

	// Events table - Structured event log
	`CREATE TABLE IF NOT EXISTS events (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		timestamp TEXT NOT NULL,
		level TEXT NOT NULL, -- info, warning, error
		category TEXT NOT NULL, -- transfer, network, display, system
		message TEXT NOT NULL,
		transfer_id INTEGER,
		card_id INTEGER,
		details TEXT, -- JSON for additional context
		FOREIGN KEY (transfer_id) REFERENCES transfers(id),
		FOREIGN KEY (card_id) REFERENCES cards(id)
	)`,

	// Stats table - Daily aggregated statistics
	`CREATE TABLE IF NOT EXISTS stats (
		id INTEGER PRIMARY KEY AUTOINCREMENT,
		date TEXT NOT NULL UNIQUE,
		cards_processed INTEGER DEFAULT 0,
		total_files INTEGER DEFAULT 0,
		total_bytes INTEGER DEFAULT 0,
		avg_transfer_speed_mbps REAL DEFAULT 0.0,
		errors_count INTEGER DEFAULT 0
	)`,

	// Schema version table
	`CREATE TABLE IF NOT EXISTS schema_version (
		version INTEGER PRIMARY KEY,
		applied_at TEXT NOT NULL
	)`,

	// Create indexes for common queries
	`CREATE INDEX IF NOT EXISTS idx_cards_uuid ON cards(uuid)`,
	`CREATE INDEX IF NOT EXISTS idx_cards_label ON cards(label)`,
	`CREATE INDEX IF NOT EXISTS idx_transfers_card_id ON transfers(card_id)`,
	`CREATE INDEX IF NOT EXISTS idx_transfers_phase ON transfers(phase)`,
	`CREATE INDEX IF NOT EXISTS idx_files_transfer_id ON files(transfer_id)`,
	`CREATE INDEX IF NOT EXISTS idx_files_copied_to_ssd ON files(copied_to_ssd)`,
	`CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp)`,
	`CREATE INDEX IF NOT EXISTS idx_events_level ON events(level)`,
	`CREATE INDEX IF NOT EXISTS idx_events_category ON events(category)`,
	`CREATE INDEX IF NOT EXISTS idx_stats_date ON stats(date)`,
}

// DB wraps a sql.DB connection
type DB struct {
	*sql.DB
}

// Open opens a SQLite database connection and initializes the schema
func Open(path string) (*DB, error) {
	db, err := sql.Open("sqlite3", path)
	if err != nil {
		return nil, fmt.Errorf("failed to open database: %w", err)
	}

	// Enable foreign keys
	if _, err := db.Exec("PRAGMA foreign_keys = ON"); err != nil {
		db.Close()
		return nil, fmt.Errorf("failed to enable foreign keys: %w", err)
	}

	// Enable WAL mode for better concurrency
	if _, err := db.Exec("PRAGMA journal_mode = WAL"); err != nil {
		db.Close()
		return nil, fmt.Errorf("failed to enable WAL mode: %w", err)
	}

	wrapper := &DB{DB: db}

	// Initialize schema
	if err := wrapper.initSchema(); err != nil {
		db.Close()
		return nil, fmt.Errorf("failed to initialize schema: %w", err)
	}

	return wrapper, nil
}

// initSchema creates all tables and indexes
func (db *DB) initSchema() error {
	// Start transaction
	tx, err := db.Begin()
	if err != nil {
		return fmt.Errorf("failed to begin transaction: %w", err)
	}
	defer tx.Rollback()

	// Execute all schema statements
	for _, stmt := range Schema {
		if _, err := tx.Exec(stmt); err != nil {
			return fmt.Errorf("failed to execute schema statement: %w", err)
		}
	}

	// Check current schema version
	var version int
	err = tx.QueryRow("SELECT version FROM schema_version ORDER BY version DESC LIMIT 1").Scan(&version)
	if err == sql.ErrNoRows {
		// First time initialization - insert current version
		_, err = tx.Exec(
			"INSERT INTO schema_version (version, applied_at) VALUES (?, datetime('now'))",
			CurrentSchemaVersion,
		)
		if err != nil {
			return fmt.Errorf("failed to insert schema version: %w", err)
		}
	} else if err != nil {
		return fmt.Errorf("failed to query schema version: %w", err)
	}

	// Commit transaction
	if err := tx.Commit(); err != nil {
		return fmt.Errorf("failed to commit schema initialization: %w", err)
	}

	return nil
}

// GetSchemaVersion returns the current schema version
func (db *DB) GetSchemaVersion() (int, error) {
	var version int
	err := db.QueryRow("SELECT version FROM schema_version ORDER BY version DESC LIMIT 1").Scan(&version)
	if err != nil {
		return 0, fmt.Errorf("failed to get schema version: %w", err)
	}
	return version, nil
}
