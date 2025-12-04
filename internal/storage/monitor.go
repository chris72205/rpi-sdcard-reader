package storage

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/fsnotify/fsnotify"
	"go.uber.org/zap"
)

// Monitor watches for new SD cards being mounted
type Monitor struct {
	baseDir            string
	identifier         *Identifier
	logger             *zap.Logger
	cardChan           chan *CardInfo
	seen               map[string]bool        // Track seen mount points
	watcher            *fsnotify.Watcher      // Filesystem watcher for event-driven detection
	stabilizationDelay time.Duration          // Delay before processing new directories (default 500ms)
	pendingEvents      map[string]*time.Timer // Track stabilization timers for each path
}

// NewMonitor creates a new storage monitor
func NewMonitor(baseDir string, identifier *Identifier, logger *zap.Logger) *Monitor {
	watcher, err := fsnotify.NewWatcher()
	if err != nil {
		logger.Fatal("Failed to create fsnotify watcher", zap.Error(err))
	}

	return &Monitor{
		baseDir:            baseDir,
		identifier:         identifier,
		logger:             logger,
		cardChan:           make(chan *CardInfo, 10),
		seen:               make(map[string]bool),
		watcher:            watcher,
		stabilizationDelay: 500 * time.Millisecond,
		pendingEvents:      make(map[string]*time.Timer),
	}
}

// CardChannel returns the channel that receives new card events
func (m *Monitor) CardChannel() <-chan *CardInfo {
	return m.cardChan
}

// Watch starts watching for new SD cards using event-driven monitoring
func (m *Monitor) Watch(ctx context.Context) error {
	m.logger.Info("Starting storage monitor (event-driven)", zap.String("base_dir", m.baseDir))

	defer func() {
		// Cancel all pending timers
		for _, timer := range m.pendingEvents {
			timer.Stop()
		}
		// Close watcher
		if m.watcher != nil {
			m.watcher.Close()
		}
		close(m.cardChan)
		m.logger.Info("Storage monitor stopped")
	}()

	// Perform initial scan for already-mounted cards
	if err := m.scan(); err != nil {
		m.logger.Warn("Initial scan failed", zap.Error(err))
		// Continue anyway - will catch new mounts via events
	}

	// Add watcher to base directory
	if err := m.watcher.Add(m.baseDir); err != nil {
		return fmt.Errorf("failed to watch directory: %w", err)
	}

	// Event loop
	for {
		select {
		case <-ctx.Done():
			return nil

		case event, ok := <-m.watcher.Events:
			if !ok {
				return fmt.Errorf("watcher closed unexpectedly")
			}
			// Only process Create events (new directories appearing)
			if event.Op&fsnotify.Create == fsnotify.Create {
				m.handleDirectoryCreated(event.Name)
			}

		case err, ok := <-m.watcher.Errors:
			if !ok {
				return fmt.Errorf("watcher error channel closed")
			}
			m.logger.Error("Watcher error", zap.Error(err))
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

// CheckMountStillValid verifies a mount point is still accessible
// Use this before critical operations to detect card removal during transfers
func (m *Monitor) CheckMountStillValid(mountPoint string) bool {
	// Check if directory exists
	if _, err := os.Stat(mountPoint); os.IsNotExist(err) {
		return false
	}

	// Check if it's still mounted by reading /proc/mounts
	data, err := os.ReadFile("/proc/mounts")
	if err != nil {
		return false
	}

	return strings.Contains(string(data), " "+mountPoint+" ")
}

// handleDirectoryCreated processes a filesystem Create event with timer-based debouncing
func (m *Monitor) handleDirectoryCreated(path string) {
	// Only process direct children of baseDir (not nested subdirectories)
	if filepath.Dir(path) != m.baseDir {
		return
	}

	// Cancel existing timer if present (coalesces multiple Create events)
	if timer, exists := m.pendingEvents[path]; exists {
		timer.Stop()
	}

	// Schedule processing after stabilization delay to ensure mount is ready
	timer := time.AfterFunc(m.stabilizationDelay, func() {
		delete(m.pendingEvents, path)
		m.processFoundDirectory(path)
	})

	m.pendingEvents[path] = timer
}

// processFoundDirectory validates and processes a newly found directory
func (m *Monitor) processFoundDirectory(mountPoint string) {
	// Skip if already seen
	if m.seen[mountPoint] {
		return
	}

	// Validate mount (check if directory has files)
	if !m.isValidMount(mountPoint) {
		return
	}

	// Identify card using 3-tier strategy
	cardInfo, err := m.identifier.IdentifyCard(mountPoint)
	if err != nil {
		m.logger.Warn("Failed to identify SD card",
			zap.String("mount_point", mountPoint),
			zap.Error(err))
		return
	}

	// Mark as seen to prevent duplicate processing
	m.seen[mountPoint] = true

	m.logger.Info("New SD card detected",
		zap.String("label", cardInfo.Label),
		zap.String("uuid", cardInfo.UUID),
		zap.String("mount_point", cardInfo.MountPoint),
		zap.String("source", cardInfo.Source))

	// Send to channel with timeout
	select {
	case m.cardChan <- cardInfo:
	case <-time.After(5 * time.Second):
		m.logger.Warn("Timeout sending card info to channel")
	}
}
