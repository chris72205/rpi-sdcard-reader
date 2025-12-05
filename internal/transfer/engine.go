package transfer

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/chris72205/rpi-sdcard-reader/internal/config"
	"github.com/chris72205/rpi-sdcard-reader/internal/database"
	"github.com/chris72205/rpi-sdcard-reader/internal/state"
	"github.com/chris72205/rpi-sdcard-reader/internal/storage"
	"go.uber.org/zap"
)

// Engine orchestrates file transfer operations
type Engine struct {
	cfg           *config.Config
	stateMgr      *state.Manager
	copier        *Copier
	logger        *zap.Logger
	networkReady  bool
	currentPhase  string
}

// NewEngine creates a new transfer engine
func NewEngine(cfg *config.Config, stateMgr *state.Manager, logger *zap.Logger) *Engine {
	return &Engine{
		cfg:          cfg,
		stateMgr:     stateMgr,
		copier:       NewCopier(cfg.GetBufferSize(), logger),
		logger:       logger,
		networkReady: false,
		currentPhase: "idle",
	}
}

// SetNetworkReady updates the network ready status
func (e *Engine) SetNetworkReady(ready bool) {
	e.networkReady = ready
	e.logger.Info("Network status changed", zap.Bool("ready", ready))
}

// IsTransferring returns true if currently transferring files
func (e *Engine) IsTransferring() bool {
	return e.currentPhase != "idle" && e.currentPhase != "complete"
}

// GetCurrentPhase returns the current transfer phase
func (e *Engine) GetCurrentPhase() string {
	return e.currentPhase
}

// ProcessCard handles a new SD card insertion
func (e *Engine) ProcessCard(ctx context.Context, cardInfo *storage.CardInfo) error {
	e.logger.Info("Processing SD card",
		zap.String("label", cardInfo.Label),
		zap.String("uuid", cardInfo.UUID),
		zap.String("mount_point", cardInfo.MountPoint))

	// Get or create card in database
	card, err := e.stateMgr.GetOrCreateCard(cardInfo.UUID, cardInfo.Label)
	if err != nil {
		return fmt.Errorf("failed to get/create card: %w", err)
	}

	// Build destination path: {label}/{YYYY-MM-DD-UnixTimestamp}
	now := time.Now()
	dateStr := now.Format(e.cfg.Paths.DateFormat)
	unixTimestamp := now.Unix()
	dateWithTimestamp := fmt.Sprintf("%s-%d", dateStr, unixTimestamp)
	destPath := strings.ReplaceAll(e.cfg.Paths.SSDPattern, "{label}", cardInfo.Label)
	destPath = strings.ReplaceAll(destPath, "{date}", dateWithTimestamp)
	ssdDestPath := filepath.Join(e.cfg.Storage.SSDMount, destPath)

	// Scan files on SD card
	files, totalBytes, err := e.scanFiles(cardInfo.MountPoint)
	if err != nil {
		return fmt.Errorf("failed to scan files: %w", err)
	}

	if len(files) == 0 {
		e.logger.Info("No files found on SD card")
		return nil
	}

	e.logger.Info("Found files on SD card",
		zap.Int("count", len(files)),
		zap.String("total_size", storage.FormatBytesInt64(totalBytes)))

	// Check if enough space on SSD
	hasSpace, err := storage.HasEnoughSpace(e.cfg.Storage.SSDMount, uint64(totalBytes), e.cfg.Storage.MinSSDSpaceGB)
	if err != nil {
		return fmt.Errorf("failed to check disk space: %w", err)
	}
	if !hasSpace {
		return fmt.Errorf("insufficient space on SSD for %s", storage.FormatBytesInt64(totalBytes))
	}

	// Create transfer record
	transfer, err := e.stateMgr.StartTransfer(card.ID, ssdDestPath, len(files), totalBytes)
	if err != nil {
		return fmt.Errorf("failed to start transfer: %w", err)
	}

	// Add files to transfer
	fileRecords := make([]*database.File, 0, len(files))
	for _, filePath := range files {
		info, err := os.Stat(filePath)
		if err != nil {
			e.logger.Warn("Failed to stat file", zap.String("path", filePath), zap.Error(err))
			continue
		}

		fileRecord, err := e.stateMgr.AddFile(transfer.ID, filePath, info.Size())
		if err != nil {
			return fmt.Errorf("failed to add file to transfer: %w", err)
		}
		fileRecords = append(fileRecords, fileRecord)
	}

	// Phase 1: Copy SD → SSD
	e.currentPhase = "sd_to_ssd"
	if err := e.copyToSSD(ctx, transfer, fileRecords, cardInfo.MountPoint, ssdDestPath); err != nil {
		e.currentPhase = "error"
		return fmt.Errorf("failed to copy to SSD: %w", err)
	}

	// Phase 2: Delete from SD
	e.currentPhase = "deleting_from_sd"
	if err := e.deleteFromSD(ctx, transfer, fileRecords); err != nil {
		e.currentPhase = "error"
		return fmt.Errorf("failed to delete from SD: %w", err)
	}

	e.logger.Info("SD card processing complete - card can be removed",
		zap.String("label", cardInfo.Label))

	// Phase 3: Wait for network (if not already ready)
	if !e.networkReady {
		e.currentPhase = "waiting_network"
		e.logger.Info("Waiting for safe network to sync to NAS")
		// This will be handled by the main loop when network becomes available
		return nil
	}

	// Phase 4: Copy SSD → NAS
	e.currentPhase = "ssd_to_nas"
	if err := e.copyToNAS(ctx, transfer, fileRecords, ssdDestPath); err != nil {
		e.currentPhase = "error"
		return fmt.Errorf("failed to copy to NAS: %w", err)
	}

	// Complete transfer
	if err := e.stateMgr.CompleteTransfer(transfer.ID, card.ID); err != nil {
		return fmt.Errorf("failed to complete transfer: %w", err)
	}

	e.currentPhase = "complete"
	e.logger.Info("Transfer completed successfully",
		zap.Int64("transfer_id", transfer.ID),
		zap.String("label", cardInfo.Label))

	return nil
}

// scanFiles scans all files in a directory recursively
func (e *Engine) scanFiles(root string) ([]string, int64, error) {
	var files []string
	var totalBytes int64

	err := filepath.Walk(root, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}

		// Skip directories and hidden files
		if info.IsDir() || strings.HasPrefix(filepath.Base(path), ".") {
			return nil
		}

		files = append(files, path)
		totalBytes += info.Size()
		return nil
	})

	return files, totalBytes, err
}

// copyToSSD copies files from SD to SSD
func (e *Engine) copyToSSD(ctx context.Context, transfer *database.Transfer, files []*database.File, srcRoot, dstRoot string) error {
	e.logger.Info("Starting SD → SSD copy",
		zap.Int("file_count", len(files)),
		zap.String("destination", dstRoot))

	for i, file := range files {
		select {
		case <-ctx.Done():
			return ctx.Err()
		default:
		}

		// Skip if already copied
		if file.CopiedToSSD {
			continue
		}

		// Build destination path (preserve relative path)
		relPath, err := filepath.Rel(srcRoot, file.SourcePath)
		if err != nil {
			return fmt.Errorf("failed to get relative path: %w", err)
		}
		dstPath := filepath.Join(dstRoot, relPath)

		// Copy file
		result, err := e.copier.CopyFile(file.SourcePath, dstPath)
		if err != nil {
			e.stateMgr.LogError("transfer", fmt.Sprintf("Failed to copy file: %s", file.SourcePath), &transfer.ID, nil, err.Error())
			return fmt.Errorf("failed to copy file %s: %w", file.SourcePath, err)
		}

		// Mark as copied with checksum
		if err := e.stateMgr.MarkFileCopiedToSSD(file.ID, dstPath, result.Checksum); err != nil {
			return fmt.Errorf("failed to mark file copied: %w", err)
		}

		// Update progress
		if err := e.stateMgr.UpdateTransferProgress(transfer.ID, i+1, result.BytesCopied); err != nil {
			return fmt.Errorf("failed to update progress: %w", err)
		}

		e.logger.Debug("File copied to SSD",
			zap.String("src", file.SourcePath),
			zap.String("dst", dstPath),
			zap.Int("progress", i+1),
			zap.Int("total", len(files)))
	}

	if err := e.stateMgr.UpdateTransferPhase(transfer.ID, "sd_to_ssd_complete"); err != nil {
		return err
	}

	e.logger.Info("SD → SSD copy complete", zap.Int("files", len(files)))
	return nil
}

// deleteFromSD deletes files from SD card after successful copy
func (e *Engine) deleteFromSD(ctx context.Context, transfer *database.Transfer, files []*database.File) error {
	// Get SD card mount point from first file's source path
	if len(files) == 0 {
		e.logger.Warn("No files to delete from SD")
		return nil
	}

	// Extract SD card mount point (e.g., /mnt/sdcards/CAMERA-001)
	// Assume all files are from same card
	firstFile := files[0]
	// Source path format: /mnt/sdcards/CAMERA-001/DCIM/100CANON/IMG_1234.JPG
	// We want: /mnt/sdcards/CAMERA-001
	parts := strings.Split(firstFile.SourcePath, string(filepath.Separator))
	if len(parts) < 4 {
		return fmt.Errorf("invalid source path format: %s", firstFile.SourcePath)
	}
	sdCardRoot := filepath.Join("/", parts[1], parts[2], parts[3])

	e.logger.Info("Deleting image files from SD card",
		zap.String("root", sdCardRoot))

	// Delete only image files, preserve camera-specific files
	deletedCount, err := e.copier.DeleteImageFiles(sdCardRoot)
	if err != nil {
		return fmt.Errorf("failed to delete image files: %w", err)
	}

	e.logger.Info("Image files deleted from SD card",
		zap.Int("count", deletedCount),
		zap.String("root", sdCardRoot))

	// Mark all files as deleted in database
	for _, file := range files {
		if !file.DeletedFromSD {
			if err := e.stateMgr.MarkFileDeletedFromSD(file.ID); err != nil {
				return fmt.Errorf("failed to mark file deleted: %w", err)
			}
		}
	}

	// Update phase
	if err := e.stateMgr.UpdateTransferPhase(transfer.ID, "deleting_complete"); err != nil {
		return err
	}

	return nil
}

// copyToNAS copies files from SSD to NAS
func (e *Engine) copyToNAS(ctx context.Context, transfer *database.Transfer, files []*database.File, ssdRoot string) error {
	e.logger.Info("Starting SSD → NAS copy", zap.Int("file_count", len(files)))

	// Build NAS destination path
	nasDestPath := strings.Replace(transfer.SSDPath, e.cfg.Storage.SSDMount, e.cfg.Storage.NASMount, 1)

	for _, file := range files {
		select {
		case <-ctx.Done():
			return ctx.Err()
		default:
		}

		// Skip if already copied to NAS
		if file.CopiedToNAS {
			continue
		}

		// Only copy if on SSD
		if !file.CopiedToSSD {
			e.logger.Warn("Skipping NAS copy - file not on SSD", zap.String("path", file.SourcePath))
			continue
		}

		// Build NAS path
		relPath, err := filepath.Rel(transfer.SSDPath, file.SSDPath)
		if err != nil {
			return fmt.Errorf("failed to get relative path: %w", err)
		}
		nasPath := filepath.Join(nasDestPath, relPath)

		// Copy file to NAS
		result, err := e.copier.CopyFile(file.SSDPath, nasPath)
		if err != nil {
			e.stateMgr.LogError("transfer", fmt.Sprintf("Failed to copy file to NAS: %s", file.SSDPath), &transfer.ID, nil, err.Error())
			return fmt.Errorf("failed to copy file to NAS %s: %w", file.SSDPath, err)
		}

		// Verify checksum if enabled
		if e.cfg.Transfer.VerifyChecksums {
			match, err := e.copier.VerifyChecksum(nasPath, file.Checksum)
			if err != nil {
				return fmt.Errorf("failed to verify checksum: %w", err)
			}
			if !match {
				return fmt.Errorf("checksum mismatch for file: %s", nasPath)
			}
		}

		// Mark as copied to NAS
		if err := e.stateMgr.MarkFileCopiedToNAS(file.ID, nasPath); err != nil {
			return fmt.Errorf("failed to mark file copied to NAS: %w", err)
		}

		// Delete from SSD immediately after successful NAS copy
		if err := e.copier.DeleteFile(file.SSDPath); err != nil {
			e.logger.Warn("Failed to delete file from SSD after NAS copy",
				zap.String("path", file.SSDPath),
				zap.Error(err))
		}

		e.logger.Debug("File copied to NAS",
			zap.String("src", file.SSDPath),
			zap.String("dst", nasPath),
			zap.Int64("bytes", result.BytesCopied))
	}

	if err := e.stateMgr.UpdateTransferPhase(transfer.ID, "ssd_to_nas_complete"); err != nil {
		return err
	}

	e.logger.Info("SSD → NAS copy complete", zap.Int("files", len(files)))
	return nil
}
