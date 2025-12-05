package database

import (
	"database/sql"
	"fmt"
	"time"
)

// Setting represents a user preference or configuration value
type Setting struct {
	Key         string
	Value       string
	Type        string
	UpdatedAt   time.Time
	Description string
}

// GetSetting retrieves a setting by key
func (db *DB) GetSetting(key string) (*Setting, error) {
	setting := &Setting{}
	var updatedAtStr string

	err := db.QueryRow(`
		SELECT key, value, type, updated_at, description
		FROM settings
		WHERE key = ?
	`, key).Scan(&setting.Key, &setting.Value, &setting.Type, &updatedAtStr, &setting.Description)

	if err == sql.ErrNoRows {
		return nil, fmt.Errorf("setting not found: %s", key)
	}
	if err != nil {
		return nil, fmt.Errorf("failed to get setting: %w", err)
	}

	// Parse updated_at from SQLite datetime string format
	// Try multiple formats to handle different SQLite timestamp formats
	if updatedAtStr != "" {
		formats := []string{
			"2006-01-02 15:04:05.999999999-07:00", // With microseconds and timezone
			"2006-01-02 15:04:05.999999999",       // With microseconds, no timezone
			"2006-01-02 15:04:05",                 // Basic format from datetime('now')
		}

		parsed := false
		for _, format := range formats {
			if parsedTime, err := time.Parse(format, updatedAtStr); err == nil {
				setting.UpdatedAt = parsedTime
				parsed = true
				break
			}
		}

		if !parsed {
			// If parsing fails, leave UpdatedAt as zero value
			// This is non-critical for functionality
		}
	}

	return setting, nil
}

// GetAllSettings returns all settings as a key-value map
func (db *DB) GetAllSettings() (map[string]string, error) {
	rows, err := db.Query(`
		SELECT key, value
		FROM settings
	`)
	if err != nil {
		return nil, fmt.Errorf("failed to query settings: %w", err)
	}
	defer rows.Close()

	settings := make(map[string]string)
	for rows.Next() {
		var key, value string
		if err := rows.Scan(&key, &value); err != nil {
			return nil, fmt.Errorf("failed to scan setting: %w", err)
		}
		settings[key] = value
	}

	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("error iterating settings: %w", err)
	}

	return settings, nil
}

// SetSetting updates or inserts a setting
func (db *DB) SetSetting(key, value, settingType, description string) error {
	_, err := db.Exec(`
		INSERT INTO settings (key, value, type, updated_at, description)
		VALUES (?, ?, ?, datetime('now'), ?)
		ON CONFLICT(key) DO UPDATE SET
			value = excluded.value,
			updated_at = datetime('now')
	`, key, value, settingType, description)

	if err != nil {
		return fmt.Errorf("failed to set setting: %w", err)
	}

	return nil
}

// DeleteSetting removes a setting by key
func (db *DB) DeleteSetting(key string) error {
	result, err := db.Exec(`
		DELETE FROM settings WHERE key = ?
	`, key)

	if err != nil {
		return fmt.Errorf("failed to delete setting: %w", err)
	}

	rowsAffected, err := result.RowsAffected()
	if err != nil {
		return fmt.Errorf("failed to get rows affected: %w", err)
	}

	if rowsAffected == 0 {
		return fmt.Errorf("setting not found: %s", key)
	}

	return nil
}

// ResetAllData clears all database state and reinitializes defaults
// This includes all cards, transfers, files, events, stats, and settings
func (db *DB) ResetAllData() error {
	tx, err := db.Begin()
	if err != nil {
		return fmt.Errorf("failed to begin transaction: %w", err)
	}
	defer tx.Rollback() // Rollback if not committed

	// Delete in correct order: children first, then parents
	// This respects FK constraints (transfers→cards, files→transfers, events→transfers/cards)
	tables := []string{
		"files",     // No FKs pointing to it
		"events",    // No FKs pointing to it
		"stats",     // No FKs (if exists)
		"transfers", // Safe now (files/events deleted)
		"cards",     // Safe now (transfers deleted)
		"settings",  // No FKs
	}

	for _, table := range tables {
		if _, err := tx.Exec(fmt.Sprintf("DELETE FROM %s", table)); err != nil {
			return fmt.Errorf("failed to delete from %s: %w", table, err)
		}
	}

	// Re-initialize default settings WITHIN the transaction
	if err := db.initializeDefaultSettings(tx); err != nil {
		return fmt.Errorf("failed to reinitialize settings: %w", err)
	}

	return tx.Commit()
}
