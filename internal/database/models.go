package database

import (
	"database/sql"
	"fmt"
	"time"
)

// Card represents an SD card mapping
type Card struct {
	ID               int64
	UUID             string
	Label            string
	AddedDate        time.Time
	LastSeen         *time.Time
	TimesUsed        int
	TotalFilesCopied int
	TotalBytesCopied int64
	Notes            string
}

// Transfer represents a file transfer operation
type Transfer struct {
	ID              int64
	CardID          int64
	StartedAt       time.Time
	CompletedAt     *time.Time
	Phase           string
	TotalFiles      int
	FilesCopied     int
	BytesTotal      int64
	BytesCopied     int64
	SSDPath         string
	NASPath         string
	ErrorMessage    string
	SDComplete      bool
	NASComplete     bool
	SDCompletedAt   *time.Time
	NASStartedAt    *time.Time
}

// File represents a single file in a transfer
type File struct {
	ID             int64
	TransferID     int64
	SourcePath     string
	SSDPath        string
	NASPath        string
	Checksum       string
	SizeBytes      int64
	CopiedToSSD    bool
	DeletedFromSD  bool
	CopiedToNAS    bool
	VerifiedOnNAS  bool
	ErrorMessage   string
}

// Event represents a log event
type Event struct {
	ID         int64
	Timestamp  time.Time
	Level      string
	Category   string
	Message    string
	TransferID *int64
	CardID     *int64
	Details    string
}

// Stat represents daily aggregated statistics
type Stat struct {
	ID                  int64
	Date                time.Time
	CardsProcessed      int
	TotalFiles          int
	TotalBytes          int64
	AvgTransferSpeedMbps float64
	ErrorsCount         int
}

// GetCardByUUID retrieves a card by its UUID
func (db *DB) GetCardByUUID(uuid string) (*Card, error) {
	card := &Card{}
	var lastSeenStr sql.NullString
	var addedDateStr string

	err := db.QueryRow(`
		SELECT id, uuid, label, added_date, last_seen, times_used,
		       total_files_copied, total_bytes_copied, notes
		FROM cards WHERE uuid = ?
	`, uuid).Scan(
		&card.ID, &card.UUID, &card.Label, &addedDateStr, &lastSeenStr,
		&card.TimesUsed, &card.TotalFilesCopied, &card.TotalBytesCopied, &card.Notes,
	)

	if err == sql.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, fmt.Errorf("failed to get card by UUID: %w", err)
	}

	// Parse added_date string into time.Time
	// Try multiple formats to handle different SQLite timestamp formats
	var addedDate time.Time
	formats := []string{
		"2006-01-02 15:04:05.999999999-07:00", // With microseconds and timezone
		"2006-01-02 15:04:05.999999999",       // With microseconds, no timezone
		"2006-01-02 15:04:05",                 // Basic format
	}

	parsed := false
	for _, format := range formats {
		if t, err := time.Parse(format, addedDateStr); err == nil {
			addedDate = t
			parsed = true
			break
		}
	}

	if !parsed {
		return nil, fmt.Errorf("failed to parse added_date '%s': none of the expected formats matched", addedDateStr)
	}
	card.AddedDate = addedDate

	// Parse last_seen if it's not NULL
	if lastSeenStr.Valid {
		var lastSeenTime time.Time
		parsed := false
		for _, format := range formats {
			if t, err := time.Parse(format, lastSeenStr.String); err == nil {
				lastSeenTime = t
				parsed = true
				break
			}
		}
		if !parsed {
			return nil, fmt.Errorf("failed to parse last_seen '%s': none of the expected formats matched", lastSeenStr.String)
		}
		card.LastSeen = &lastSeenTime
	}

	return card, nil
}

// GetCardByLabel retrieves a card by its label
func (db *DB) GetCardByLabel(label string) (*Card, error) {
	card := &Card{}
	var lastSeenStr sql.NullString
	var addedDateStr string

	err := db.QueryRow(`
		SELECT id, uuid, label, added_date, last_seen, times_used,
		       total_files_copied, total_bytes_copied, notes
		FROM cards WHERE label = ?
	`, label).Scan(
		&card.ID, &card.UUID, &card.Label, &addedDateStr, &lastSeenStr,
		&card.TimesUsed, &card.TotalFilesCopied, &card.TotalBytesCopied, &card.Notes,
	)

	if err == sql.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, fmt.Errorf("failed to get card by label: %w", err)
	}

	// Parse added_date string into time.Time
	// Try multiple formats to handle different SQLite timestamp formats
	var addedDate time.Time
	formats := []string{
		"2006-01-02 15:04:05.999999999-07:00", // With microseconds and timezone
		"2006-01-02 15:04:05.999999999",       // With microseconds, no timezone
		"2006-01-02 15:04:05",                 // Basic format
	}

	parsed := false
	for _, format := range formats {
		if t, err := time.Parse(format, addedDateStr); err == nil {
			addedDate = t
			parsed = true
			break
		}
	}

	if !parsed {
		return nil, fmt.Errorf("failed to parse added_date '%s': none of the expected formats matched", addedDateStr)
	}
	card.AddedDate = addedDate

	// Parse last_seen if it's not NULL
	if lastSeenStr.Valid {
		var lastSeenTime time.Time
		parsed := false
		for _, format := range formats {
			if t, err := time.Parse(format, lastSeenStr.String); err == nil {
				lastSeenTime = t
				parsed = true
				break
			}
		}
		if !parsed {
			return nil, fmt.Errorf("failed to parse last_seen '%s': none of the expected formats matched", lastSeenStr.String)
		}
		card.LastSeen = &lastSeenTime
	}

	return card, nil
}

// CreateCard creates a new card entry
func (db *DB) CreateCard(card *Card) error {
	result, err := db.Exec(`
		INSERT INTO cards (uuid, label, added_date, notes)
		VALUES (?, ?, ?, ?)
	`, card.UUID, card.Label, card.AddedDate, card.Notes)

	if err != nil {
		return fmt.Errorf("failed to create card: %w", err)
	}

	id, err := result.LastInsertId()
	if err != nil {
		return fmt.Errorf("failed to get last insert ID: %w", err)
	}

	card.ID = id
	return nil
}

// UpdateCardLastSeen updates the last seen timestamp for a card
func (db *DB) UpdateCardLastSeen(cardID int64) error {
	_, err := db.Exec(`
		UPDATE cards SET last_seen = datetime('now') WHERE id = ?
	`, cardID)

	if err != nil {
		return fmt.Errorf("failed to update card last seen: %w", err)
	}

	return nil
}

// CreateTransfer creates a new transfer record
func (db *DB) CreateTransfer(transfer *Transfer) error {
	result, err := db.Exec(`
		INSERT INTO transfers (card_id, started_at, phase, total_files, bytes_total, ssd_path)
		VALUES (?, ?, ?, ?, ?, ?)
	`, transfer.CardID, transfer.StartedAt, transfer.Phase, transfer.TotalFiles, transfer.BytesTotal, transfer.SSDPath)

	if err != nil {
		return fmt.Errorf("failed to create transfer: %w", err)
	}

	id, err := result.LastInsertId()
	if err != nil {
		return fmt.Errorf("failed to get last insert ID: %w", err)
	}

	transfer.ID = id
	return nil
}

// UpdateTransferPhase updates the phase of a transfer
func (db *DB) UpdateTransferPhase(transferID int64, phase string) error {
	_, err := db.Exec(`
		UPDATE transfers SET phase = ? WHERE id = ?
	`, phase, transferID)

	if err != nil {
		return fmt.Errorf("failed to update transfer phase: %w", err)
	}

	return nil
}

// UpdateTransferProgress updates the progress of a transfer
func (db *DB) UpdateTransferProgress(transferID int64, filesCopied int, bytesCopied int64) error {
	_, err := db.Exec(`
		UPDATE transfers SET files_copied = ?, bytes_copied = ? WHERE id = ?
	`, filesCopied, bytesCopied, transferID)

	if err != nil {
		return fmt.Errorf("failed to update transfer progress: %w", err)
	}

	return nil
}

// CompleteTransfer marks a transfer as completed
func (db *DB) CompleteTransfer(transferID int64) error {
	_, err := db.Exec(`
		UPDATE transfers SET completed_at = datetime('now'), phase = 'complete' WHERE id = ?
	`, transferID)

	if err != nil {
		return fmt.Errorf("failed to complete transfer: %w", err)
	}

	return nil
}

// MarkTransferSDComplete marks the SD portion of a transfer as complete
func (db *DB) MarkTransferSDComplete(transferID int64) error {
	_, err := db.Exec(`
		UPDATE transfers
		SET sd_complete = 1, sd_completed_at = datetime('now')
		WHERE id = ?
	`, transferID)

	if err != nil {
		return fmt.Errorf("failed to mark transfer SD complete: %w", err)
	}

	return nil
}

// MarkTransferNASStarted marks when NAS sync begins for a transfer
func (db *DB) MarkTransferNASStarted(transferID int64) error {
	_, err := db.Exec(`
		UPDATE transfers
		SET nas_started_at = datetime('now')
		WHERE id = ?
	`, transferID)

	if err != nil {
		return fmt.Errorf("failed to mark transfer NAS started: %w", err)
	}

	return nil
}

// MarkTransferNASComplete marks the NAS portion of a transfer as complete
func (db *DB) MarkTransferNASComplete(transferID int64) error {
	_, err := db.Exec(`
		UPDATE transfers
		SET nas_complete = 1, completed_at = datetime('now'), phase = 'complete'
		WHERE id = ?
	`, transferID)

	if err != nil {
		return fmt.Errorf("failed to mark transfer NAS complete: %w", err)
	}

	return nil
}

// GetTransfersAwaitingNAS retrieves all transfers with SD complete but NAS pending
func (db *DB) GetTransfersAwaitingNAS() ([]*Transfer, error) {
	rows, err := db.Query(`
		SELECT id, card_id, started_at, phase, total_files, files_copied,
		       bytes_total, bytes_copied, ssd_path, nas_path, error_message,
		       sd_complete, nas_complete, sd_completed_at, nas_started_at
		FROM transfers
		WHERE sd_complete = 1 AND nas_complete = 0
		ORDER BY sd_completed_at ASC
	`)
	if err != nil {
		return nil, fmt.Errorf("failed to query transfers awaiting NAS: %w", err)
	}
	defer rows.Close()

	// Timestamp formats to try when parsing
	formats := []string{
		"2006-01-02 15:04:05.999999999-07:00",
		"2006-01-02 15:04:05.999999999",
		"2006-01-02 15:04:05",
	}

	var transfers []*Transfer
	for rows.Next() {
		t := &Transfer{}
		var nasPath sql.NullString
		var errorMsg sql.NullString
		var startedAtStr string
		var sdComplete int
		var nasComplete int
		var sdCompletedAtStr sql.NullString
		var nasStartedAtStr sql.NullString

		err := rows.Scan(
			&t.ID, &t.CardID, &startedAtStr, &t.Phase, &t.TotalFiles,
			&t.FilesCopied, &t.BytesTotal, &t.BytesCopied, &t.SSDPath,
			&nasPath, &errorMsg,
			&sdComplete, &nasComplete, &sdCompletedAtStr, &nasStartedAtStr,
		)
		if err != nil {
			return nil, fmt.Errorf("failed to scan transfer row: %w", err)
		}

		// Parse started_at
		var startedAt time.Time
		parsed := false
		for _, format := range formats {
			if parsedTime, err := time.Parse(format, startedAtStr); err == nil {
				startedAt = parsedTime
				parsed = true
				break
			}
		}
		if !parsed {
			return nil, fmt.Errorf("failed to parse started_at '%s'", startedAtStr)
		}
		t.StartedAt = startedAt

		if nasPath.Valid {
			t.NASPath = nasPath.String
		}
		if errorMsg.Valid {
			t.ErrorMessage = errorMsg.String
		}

		t.SDComplete = sdComplete == 1
		t.NASComplete = nasComplete == 1

		if sdCompletedAtStr.Valid {
			for _, format := range formats {
				if parsedTime, err := time.Parse(format, sdCompletedAtStr.String); err == nil {
					t.SDCompletedAt = &parsedTime
					break
				}
			}
		}
		if nasStartedAtStr.Valid {
			for _, format := range formats {
				if parsedTime, err := time.Parse(format, nasStartedAtStr.String); err == nil {
					t.NASStartedAt = &parsedTime
					break
				}
			}
		}

		transfers = append(transfers, t)
	}

	return transfers, nil
}

// GetIncompleteTransfers retrieves all incomplete transfers
func (db *DB) GetIncompleteTransfers() ([]*Transfer, error) {
	rows, err := db.Query(`
		SELECT id, card_id, started_at, phase, total_files, files_copied,
		       bytes_total, bytes_copied, ssd_path, nas_path, error_message,
		       sd_complete, nas_complete, sd_completed_at, nas_started_at
		FROM transfers
		WHERE nas_complete = 0
		ORDER BY started_at DESC
	`)
	if err != nil {
		return nil, fmt.Errorf("failed to query incomplete transfers: %w", err)
	}
	defer rows.Close()

	// Timestamp formats to try when parsing
	formats := []string{
		"2006-01-02 15:04:05.999999999-07:00", // With microseconds and timezone
		"2006-01-02 15:04:05.999999999",       // With microseconds, no timezone
		"2006-01-02 15:04:05",                 // Basic format
	}

	var transfers []*Transfer
	for rows.Next() {
		t := &Transfer{}
		var nasPath sql.NullString
		var errorMsg sql.NullString
		var startedAtStr string
		var sdComplete int
		var nasComplete int
		var sdCompletedAtStr sql.NullString
		var nasStartedAtStr sql.NullString

		err := rows.Scan(
			&t.ID, &t.CardID, &startedAtStr, &t.Phase, &t.TotalFiles,
			&t.FilesCopied, &t.BytesTotal, &t.BytesCopied, &t.SSDPath,
			&nasPath, &errorMsg,
			&sdComplete, &nasComplete, &sdCompletedAtStr, &nasStartedAtStr,
		)
		if err != nil {
			return nil, fmt.Errorf("failed to scan transfer row: %w", err)
		}

		// Parse started_at string into time.Time
		var startedAt time.Time
		parsed := false
		for _, format := range formats {
			if parsedTime, err := time.Parse(format, startedAtStr); err == nil {
				startedAt = parsedTime
				parsed = true
				break
			}
		}
		if !parsed {
			return nil, fmt.Errorf("failed to parse started_at '%s': none of the expected formats matched", startedAtStr)
		}
		t.StartedAt = startedAt

		if nasPath.Valid {
			t.NASPath = nasPath.String
		}
		if errorMsg.Valid {
			t.ErrorMessage = errorMsg.String
		}

		// Parse boolean flags
		t.SDComplete = sdComplete == 1
		t.NASComplete = nasComplete == 1

		// Parse optional timestamps
		if sdCompletedAtStr.Valid {
			for _, format := range formats {
				if parsedTime, err := time.Parse(format, sdCompletedAtStr.String); err == nil {
					t.SDCompletedAt = &parsedTime
					break
				}
			}
		}
		if nasStartedAtStr.Valid {
			for _, format := range formats {
				if parsedTime, err := time.Parse(format, nasStartedAtStr.String); err == nil {
					t.NASStartedAt = &parsedTime
					break
				}
			}
		}

		transfers = append(transfers, t)
	}

	return transfers, nil
}

// CreateFile creates a new file record
func (db *DB) CreateFile(file *File) error {
	result, err := db.Exec(`
		INSERT INTO files (transfer_id, source_path, size_bytes)
		VALUES (?, ?, ?)
	`, file.TransferID, file.SourcePath, file.SizeBytes)

	if err != nil {
		return fmt.Errorf("failed to create file: %w", err)
	}

	id, err := result.LastInsertId()
	if err != nil {
		return fmt.Errorf("failed to get last insert ID: %w", err)
	}

	file.ID = id
	return nil
}

// MarkFileCopiedToSSD marks a file as copied to SSD with checksum
func (db *DB) MarkFileCopiedToSSD(fileID int64, ssdPath, checksum string) error {
	_, err := db.Exec(`
		UPDATE files SET copied_to_ssd = 1, ssd_path = ?, checksum = ? WHERE id = ?
	`, ssdPath, checksum, fileID)

	if err != nil {
		return fmt.Errorf("failed to mark file copied to SSD: %w", err)
	}

	return nil
}

// MarkFileDeletedFromSD marks a file as deleted from SD card
func (db *DB) MarkFileDeletedFromSD(fileID int64) error {
	_, err := db.Exec(`
		UPDATE files SET deleted_from_sd = 1 WHERE id = ?
	`, fileID)

	if err != nil {
		return fmt.Errorf("failed to mark file deleted from SD: %w", err)
	}

	return nil
}

// MarkFileCopiedToNAS marks a file as copied to NAS
func (db *DB) MarkFileCopiedToNAS(fileID int64, nasPath string) error {
	_, err := db.Exec(`
		UPDATE files SET copied_to_nas = 1, nas_path = ? WHERE id = ?
	`, nasPath, fileID)

	if err != nil {
		return fmt.Errorf("failed to mark file copied to NAS: %w", err)
	}

	return nil
}

// GetFilesByTransfer retrieves all files for a transfer
func (db *DB) GetFilesByTransfer(transferID int64) ([]*File, error) {
	rows, err := db.Query(`
		SELECT id, transfer_id, source_path, ssd_path, nas_path, checksum,
		       size_bytes, copied_to_ssd, deleted_from_sd, copied_to_nas,
		       verified_on_nas, error_message
		FROM files WHERE transfer_id = ?
		ORDER BY id
	`, transferID)
	if err != nil {
		return nil, fmt.Errorf("failed to query files: %w", err)
	}
	defer rows.Close()

	var files []*File
	for rows.Next() {
		f := &File{}
		var ssdPath, nasPath, checksum, errorMsg sql.NullString
		var copiedToSSD, deletedFromSD, copiedToNAS, verifiedOnNAS int

		err := rows.Scan(
			&f.ID, &f.TransferID, &f.SourcePath, &ssdPath, &nasPath, &checksum,
			&f.SizeBytes, &copiedToSSD, &deletedFromSD, &copiedToNAS,
			&verifiedOnNAS, &errorMsg,
		)
		if err != nil {
			return nil, fmt.Errorf("failed to scan file row: %w", err)
		}

		if ssdPath.Valid {
			f.SSDPath = ssdPath.String
		}
		if nasPath.Valid {
			f.NASPath = nasPath.String
		}
		if checksum.Valid {
			f.Checksum = checksum.String
		}
		if errorMsg.Valid {
			f.ErrorMessage = errorMsg.String
		}

		f.CopiedToSSD = copiedToSSD == 1
		f.DeletedFromSD = deletedFromSD == 1
		f.CopiedToNAS = copiedToNAS == 1
		f.VerifiedOnNAS = verifiedOnNAS == 1

		files = append(files, f)
	}

	return files, nil
}

// LogEvent creates a new event log entry
func (db *DB) LogEvent(level, category, message string, transferID, cardID *int64, details string) error {
	_, err := db.Exec(`
		INSERT INTO events (timestamp, level, category, message, transfer_id, card_id, details)
		VALUES (datetime('now'), ?, ?, ?, ?, ?, ?)
	`, level, category, message, transferID, cardID, details)

	if err != nil {
		return fmt.Errorf("failed to log event: %w", err)
	}

	return nil
}
