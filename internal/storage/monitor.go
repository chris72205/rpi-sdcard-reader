package storage

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"github.com/fsnotify/fsnotify"
	"go.uber.org/zap"
)

// UnknownCardInfo represents information about an unknown SD card
type UnknownCardInfo struct {
	UUID       string
	MountPoint string
	TotalGB    float64
	UsedGB     float64
	DetectedAt time.Time
}

// UnknownCardCallback is called when unknown card state changes
type UnknownCardCallback func()

// MountRemovedCallback is called when a mount point is removed (passes mount point)
type MountRemovedCallback func(mountPoint string)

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
	unknownCard        *UnknownCardInfo       // Currently mounted unknown card
	unknownCardMu      sync.RWMutex           // Protects unknownCard access
	onUnknownCardChange UnknownCardCallback   // Callback for unknown card state changes
	onMountRemoved      MountRemovedCallback  // Callback for any mount removal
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

// GetUnknownCardInfo returns current unknown card info if present
func (m *Monitor) GetUnknownCardInfo() *UnknownCardInfo {
	m.unknownCardMu.RLock()
	defer m.unknownCardMu.RUnlock()

	if m.unknownCard == nil {
		return nil
	}

	// Return a copy to avoid race conditions
	info := *m.unknownCard
	return &info
}

// ClearUnknownCard clears the unknown card state (when card is configured or removed)
func (m *Monitor) ClearUnknownCard() {
	m.unknownCardMu.Lock()
	defer m.unknownCardMu.Unlock()
	m.unknownCard = nil
}

// EjectUnknownCard safely unmounts and removes the current unknown card
func (m *Monitor) EjectUnknownCard() error {
	m.unknownCardMu.Lock()
	defer m.unknownCardMu.Unlock()

	if m.unknownCard == nil {
		return fmt.Errorf("no unknown card to eject")
	}

	mountPoint := m.unknownCard.MountPoint
	uuid := m.unknownCard.UUID

	m.logger.Info("Ejecting unknown card via user request",
		zap.String("uuid", uuid),
		zap.String("mount_point", mountPoint))

	// Perform lazy unmount (reuse existing logic)
	if err := m.lazyUnmount(mountPoint); err != nil {
		m.logger.Error("Failed to eject unknown card",
			zap.String("uuid", uuid),
			zap.Error(err))
		return fmt.Errorf("failed to eject card: %w", err)
	}

	// Remove from tracking
	delete(m.seen, mountPoint)

	// Clear unknown card state
	m.unknownCard = nil

	m.logger.Info("Unknown card ejected successfully", zap.String("uuid", uuid))

	// Trigger callback for display update (called after mutex unlock via defer)
	if m.onUnknownCardChange != nil {
		// Use goroutine to prevent potential deadlock if callback tries to read state
		go m.onUnknownCardChange()
	}

	return nil
}

// EjectKnownCard unmounts and ejects a known card by mount point
func (m *Monitor) EjectKnownCard(mountPoint string) error {
	m.logger.Info("Ejecting known card via user request",
		zap.String("mount_point", mountPoint))

	// Perform lazy unmount
	if err := m.lazyUnmount(mountPoint); err != nil {
		m.logger.Error("Failed to eject known card",
			zap.String("mount_point", mountPoint),
			zap.Error(err))
		return fmt.Errorf("failed to eject card: %w", err)
	}

	// Remove from tracking
	delete(m.seen, mountPoint)

	m.logger.Info("Known card ejected successfully", zap.String("mount_point", mountPoint))

	return nil
}

// SetUnknownCardCallback sets the callback to be called when unknown card state changes
func (m *Monitor) SetUnknownCardCallback(callback UnknownCardCallback) {
	m.onUnknownCardChange = callback
}

// SetMountRemovedCallback sets the callback to be called when any mount is removed
func (m *Monitor) SetMountRemovedCallback(callback MountRemovedCallback) {
	m.onMountRemoved = callback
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

	// Clean up stale mount directories (not actually mounted)
	m.cleanupStaleMounts()

	// Add watcher to base directory
	if err := m.watcher.Add(m.baseDir); err != nil {
		return fmt.Errorf("failed to watch directory: %w", err)
	}

	// Periodic mount validation ticker (check for yanked cards)
	// Check every 10 seconds for faster detection of card removal
	validationTicker := time.NewTicker(10 * time.Second)
	defer validationTicker.Stop()

	// Event loop
	for {
		select {
		case <-ctx.Done():
			return nil

		case <-validationTicker.C:
			// Periodically check if tracked mounts are still valid
			// This detects cards that were yanked out (reader stays plugged in)
			m.validateTrackedMounts()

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

		// Get disk space information (same as unknown cards)
		spaceInfo, spaceErr := GetDiskSpace(mountPoint)
		if spaceErr != nil {
			m.logger.Warn("Could not get space info for known card (will show as unavailable)",
				zap.String("label", cardInfo.Label),
				zap.Error(spaceErr))
			// Leave TotalGB and UsedGB as 0 (default values)
		} else {
			cardInfo.TotalGB = float64(spaceInfo.Total) / (1024 * 1024 * 1024)
			cardInfo.UsedGB = float64(spaceInfo.Used) / (1024 * 1024 * 1024)
		}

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

// cleanupStaleMounts removes directories in baseDir that aren't actually mounted
func (m *Monitor) cleanupStaleMounts() {
	entries, err := os.ReadDir(m.baseDir)
	if err != nil {
		m.logger.Warn("Failed to read base directory for cleanup", zap.Error(err))
		return
	}

	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}

		mountPoint := filepath.Join(m.baseDir, entry.Name())

		// Skip if it's a valid mount
		if isMountPoint(mountPoint) {
			continue
		}

		// Not a mount point - remove it
		m.logger.Info("Removing stale mount directory",
			zap.String("path", mountPoint))

		// Try to remove - will fail if not empty, which is OK
		if err := os.Remove(mountPoint); err != nil {
			m.logger.Warn("Failed to remove stale mount directory",
				zap.String("path", mountPoint),
				zap.Error(err))
		}
	}
}

// validateTrackedMounts checks if tracked mounts are still accessible
// This detects cards that were yanked out while the reader stays plugged in
func (m *Monitor) validateTrackedMounts() {
	// Skip if no mounts are being tracked
	if len(m.seen) == 0 {
		return
	}

	m.logger.Debug("Running periodic mount validation",
		zap.Int("tracked_mounts", len(m.seen)))

	// Check each tracked mount
	for mountPoint := range m.seen {
		// Check if mount is still valid and accessible
		if !m.isMountAccessible(mountPoint) {
			m.logger.Warn("Detected stale/inaccessible mount, cleaning up",
				zap.String("mount_point", mountPoint))

			// Attempt to lazy unmount
			if err := m.lazyUnmount(mountPoint); err != nil {
				m.logger.Error("Failed to lazy unmount stale mount",
					zap.String("mount_point", mountPoint),
					zap.Error(err))
			} else {
				m.logger.Info("Successfully cleaned up stale mount",
					zap.String("mount_point", mountPoint))
			}

			// Remove from tracking so it can be re-detected if reinserted
			delete(m.seen, mountPoint)

			// Check if the removed mount was the unknown card
			m.unknownCardMu.Lock()
			unknownCardRemoved := false
			if m.unknownCard != nil && m.unknownCard.MountPoint == mountPoint {
				m.logger.Info("Unknown card removed", zap.String("uuid", m.unknownCard.UUID))
				m.unknownCard = nil
				unknownCardRemoved = true
			}
			m.unknownCardMu.Unlock()

			// Trigger callback for display update (outside mutex)
			if unknownCardRemoved && m.onUnknownCardChange != nil {
				m.onUnknownCardChange()
			}

			// Trigger mount removed callback for any card (known or unknown)
			if m.onMountRemoved != nil {
				m.onMountRemoved(mountPoint)
			}
		}
	}
}

// isMountAccessible checks if a mount point is accessible (not causing I/O errors)
func (m *Monitor) isMountAccessible(mountPoint string) bool {
	// First check if it's in /proc/mounts
	if !isMountPoint(mountPoint) {
		return false
	}

	// Try to open a temp file for writing to force actual I/O
	// os.Stat() and os.ReadDir() can succeed from cache even when device is yanked
	testFile := filepath.Join(mountPoint, ".mount-check-temp")
	f, err := os.OpenFile(testFile, os.O_WRONLY|os.O_CREATE|os.O_TRUNC, 0600)
	if err != nil {
		// Failed to open - mount is inaccessible
		return false
	}
	defer f.Close()
	defer os.Remove(testFile) // Clean up test file

	// Try to write and sync to force I/O
	if _, err := f.Write([]byte("test")); err != nil {
		return false
	}

	if err := f.Sync(); err != nil {
		return false
	}

	return true
}

// lazyUnmount performs a lazy unmount and cleans up the directory
func (m *Monitor) lazyUnmount(mountPoint string) error {
	// Use lazy unmount (umount -l) via shell command
	// This detaches immediately even if I/O is failing
	cmd := exec.Command("umount", "-l", mountPoint)
	if output, err := cmd.CombinedOutput(); err != nil {
		m.logger.Warn("Lazy unmount command failed (may already be unmounted)",
			zap.String("mount_point", mountPoint),
			zap.String("output", string(output)))
		// Continue to try cleanup even if unmount fails
	}

	// Remove the directory
	if err := os.Remove(mountPoint); err != nil {
		m.logger.Warn("Failed to remove mount directory",
			zap.String("mount_point", mountPoint),
			zap.Error(err))
		return err
	}

	return nil
}

// isValidMount checks if a directory is a valid mount with files
func (m *Monitor) isValidMount(path string) bool {
	// First check if it's actually a mount point
	if !isMountPoint(path) {
		return false
	}

	// Then check if it has any files (not empty)
	entries, err := os.ReadDir(path)
	if err != nil {
		return false
	}

	return len(entries) > 0
}

// isMountPoint checks if a path is a mount point by reading /proc/mounts
func isMountPoint(path string) bool {
	data, err := os.ReadFile("/proc/mounts")
	if err != nil {
		return false
	}
	// Look for exact match of mount point in /proc/mounts
	// Format: "device mountpoint fstype options"
	return strings.Contains(string(data), " "+path+" ")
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

	// Check if it's still mounted
	return isMountPoint(mountPoint)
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
	// Check if any previously tracked mounts are now stale
	// This handles the case where a user swaps cards quickly
	m.validateTrackedMounts()

	// Skip if already seen
	if m.seen[mountPoint] {
		return
	}

	// Validate mount (check if directory has files)
	if !m.isValidMount(mountPoint) {
		return
	}

	// Mark as seen BEFORE identification so periodic validation tracks ALL mounts
	// This ensures unidentified cards are cleaned up when yanked
	m.seen[mountPoint] = true

	// Identify card using 3-tier strategy
	cardInfo, err := m.identifier.IdentifyCard(mountPoint)
	if err != nil {
		m.logger.Warn("Failed to identify SD card (will track for cleanup)",
			zap.String("mount_point", mountPoint),
			zap.Error(err))

		// Get UUID for unknown card (already attempted in IdentifyCard but failed mapping)
		uuid, uuidErr := getBlockDeviceUUID(mountPoint)
		if uuidErr != nil {
			m.logger.Warn("Could not get UUID for unknown card", zap.Error(uuidErr))
			return
		}

		// Get disk space information
		spaceInfo, spaceErr := GetDiskSpace(mountPoint)
		if spaceErr != nil {
			m.logger.Warn("Could not get space info for unknown card", zap.Error(spaceErr))
			return
		}

		// Store unknown card information
		m.unknownCardMu.Lock()
		m.unknownCard = &UnknownCardInfo{
			UUID:       uuid,
			MountPoint: mountPoint,
			TotalGB:    float64(spaceInfo.Total) / (1024 * 1024 * 1024),
			UsedGB:     float64(spaceInfo.Used) / (1024 * 1024 * 1024),
			DetectedAt: time.Now(),
		}
		m.unknownCardMu.Unlock()

		m.logger.Info("Unknown card detected and tracked",
			zap.String("uuid", uuid),
			zap.Float64("total_gb", m.unknownCard.TotalGB),
			zap.Float64("used_gb", m.unknownCard.UsedGB))

		// Trigger callback for display update
		if m.onUnknownCardChange != nil {
			m.onUnknownCardChange()
		}

		return
	}

	// Get disk space information (same as unknown cards)
	spaceInfo, spaceErr := GetDiskSpace(mountPoint)
	if spaceErr != nil {
		m.logger.Warn("Could not get space info for known card (will show as unavailable)",
			zap.String("label", cardInfo.Label),
			zap.Error(spaceErr))
		// Leave TotalGB and UsedGB as 0 (default values)
	} else {
		cardInfo.TotalGB = float64(spaceInfo.Total) / (1024 * 1024 * 1024)
		cardInfo.UsedGB = float64(spaceInfo.Used) / (1024 * 1024 * 1024)
	}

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
