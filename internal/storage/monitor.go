package storage

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"time"

	"go.uber.org/zap"
)

// Monitor watches for new SD cards being mounted
type Monitor struct {
	baseDir    string
	identifier *Identifier
	logger     *zap.Logger
	cardChan   chan *CardInfo
	seen       map[string]bool // Track seen mount points
}

// NewMonitor creates a new storage monitor
func NewMonitor(baseDir string, identifier *Identifier, logger *zap.Logger) *Monitor {
	return &Monitor{
		baseDir:    baseDir,
		identifier: identifier,
		logger:     logger,
		cardChan:   make(chan *CardInfo, 10),
		seen:       make(map[string]bool),
	}
}

// CardChannel returns the channel that receives new card events
func (m *Monitor) CardChannel() <-chan *CardInfo {
	return m.cardChan
}

// Watch starts watching for new SD cards
func (m *Monitor) Watch(ctx context.Context) error {
	m.logger.Info("Starting storage monitor", zap.String("base_dir", m.baseDir))

	ticker := time.NewTicker(2 * time.Second)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			m.logger.Info("Storage monitor stopped")
			close(m.cardChan)
			return nil

		case <-ticker.C:
			if err := m.scan(); err != nil {
				m.logger.Error("Failed to scan for SD cards", zap.Error(err))
			}
		}
	}
}

// scan checks for new SD card mounts
func (m *Monitor) scan() error {
	// Check if base directory exists
	if _, err := os.Stat(m.baseDir); os.IsNotExist(err) {
		return nil // Base directory doesn't exist yet
	}

	// Read all entries in base directory
	entries, err := os.ReadDir(m.baseDir)
	if err != nil {
		return fmt.Errorf("failed to read directory %s: %w", m.baseDir, err)
	}

	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}

		mountPoint := filepath.Join(m.baseDir, entry.Name())

		// Skip if already seen
		if m.seen[mountPoint] {
			continue
		}

		// Check if this is a valid mount (has files)
		if !m.isValidMount(mountPoint) {
			continue
		}

		// Try to identify the card
		cardInfo, err := m.identifier.IdentifyCard(mountPoint)
		if err != nil {
			m.logger.Warn("Failed to identify SD card",
				zap.String("mount_point", mountPoint),
				zap.Error(err))
			continue
		}

		// Mark as seen
		m.seen[mountPoint] = true

		m.logger.Info("New SD card detected",
			zap.String("label", cardInfo.Label),
			zap.String("uuid", cardInfo.UUID),
			zap.String("mount_point", cardInfo.MountPoint),
			zap.String("source", cardInfo.Source))

		// Send to channel
		select {
		case m.cardChan <- cardInfo:
		case <-time.After(5 * time.Second):
			m.logger.Warn("Timeout sending card info to channel")
		}
	}

	return nil
}

// isValidMount checks if a directory is a valid mount with files
func (m *Monitor) isValidMount(path string) bool {
	// Try to read the directory
	entries, err := os.ReadDir(path)
	if err != nil {
		return false
	}

	// Check if it has any files or directories
	return len(entries) > 0
}

// RemoveFromSeen removes a mount point from the seen list (for testing or unmount handling)
func (m *Monitor) RemoveFromSeen(mountPoint string) {
	delete(m.seen, mountPoint)
}
