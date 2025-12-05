package transfer

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"path/filepath"

	"go.uber.org/zap"
)

// Copier handles file copy operations with checksums
type Copier struct {
	bufferSize int
	logger     *zap.Logger
}

// NewCopier creates a new file copier
func NewCopier(bufferSize int, logger *zap.Logger) *Copier {
	return &Copier{
		bufferSize: bufferSize,
		logger:     logger,
	}
}

// CopyResult contains the result of a copy operation
type CopyResult struct {
	BytesCopied int64
	Checksum    string
}

// CopyFile copies a file from source to destination with checksum calculation
func (c *Copier) CopyFile(src, dst string) (*CopyResult, error) {
	// Open source file
	srcFile, err := os.Open(src)
	if err != nil {
		return nil, fmt.Errorf("failed to open source file: %w", err)
	}
	defer srcFile.Close()

	// Ensure destination directory exists
	dstDir := filepath.Dir(dst)
	if err := os.MkdirAll(dstDir, 0755); err != nil {
		return nil, fmt.Errorf("failed to create destination directory: %w", err)
	}

	// Create temp file
	tmpPath := dst + ".tmp"
	tmpFile, err := os.Create(tmpPath)
	if err != nil {
		return nil, fmt.Errorf("failed to create temp file: %w", err)
	}
	defer func() {
		tmpFile.Close()
		// Clean up temp file if it still exists
		os.Remove(tmpPath)
	}()

	// Copy with checksum
	hasher := sha256.New()
	writer := io.MultiWriter(tmpFile, hasher)

	buffer := make([]byte, c.bufferSize)
	bytesCopied, err := io.CopyBuffer(writer, srcFile, buffer)
	if err != nil {
		return nil, fmt.Errorf("failed to copy file: %w", err)
	}

	// Sync to disk
	if err := tmpFile.Sync(); err != nil {
		return nil, fmt.Errorf("failed to sync temp file: %w", err)
	}

	tmpFile.Close()

	// Atomic rename
	if err := os.Rename(tmpPath, dst); err != nil {
		return nil, fmt.Errorf("failed to rename temp file: %w", err)
	}

	checksum := hex.EncodeToString(hasher.Sum(nil))

	c.logger.Debug("File copied successfully",
		zap.String("src", src),
		zap.String("dst", dst),
		zap.Int64("bytes", bytesCopied),
		zap.String("checksum", checksum))

	return &CopyResult{
		BytesCopied: bytesCopied,
		Checksum:    checksum,
	}, nil
}

// VerifyChecksum verifies the checksum of a file
func (c *Copier) VerifyChecksum(path, expectedChecksum string) (bool, error) {
	file, err := os.Open(path)
	if err != nil {
		return false, fmt.Errorf("failed to open file: %w", err)
	}
	defer file.Close()

	hasher := sha256.New()
	buffer := make([]byte, c.bufferSize)

	if _, err := io.CopyBuffer(hasher, file, buffer); err != nil {
		return false, fmt.Errorf("failed to read file: %w", err)
	}

	actualChecksum := hex.EncodeToString(hasher.Sum(nil))

	return actualChecksum == expectedChecksum, nil
}

// DeleteFile safely deletes a file
func (c *Copier) DeleteFile(path string) error {
	if err := os.Remove(path); err != nil {
		return fmt.Errorf("failed to delete file: %w", err)
	}

	c.logger.Debug("File deleted successfully", zap.String("path", path))

	return nil
}

// ImageFileExtensions defines file extensions to delete from SD cards
var ImageFileExtensions = []string{
	".jpg", ".jpeg", ".JPG", ".JPEG",
	".raw", ".RAW",
	".cr2", ".CR2", ".cr3", ".CR3", // Canon
	".nef", ".NEF",                  // Nikon
	".arw", ".ARW",                  // Sony
	".dng", ".DNG",                  // Adobe/generic
	".orf", ".ORF",                  // Olympus
	".rw2", ".RW2",                  // Panasonic
	".pef", ".PEF",                  // Pentax
	".raf", ".RAF",                  // Fujifilm
	".mp4", ".MP4", ".mov", ".MOV", // Video
	".avi", ".AVI", ".mts", ".MTS", // Video
}

// IsImageFile returns true if the file extension matches known image/video formats
func IsImageFile(path string) bool {
	ext := filepath.Ext(path)
	for _, imgExt := range ImageFileExtensions {
		if ext == imgExt {
			return true
		}
	}
	return false
}

// DeleteImageFiles recursively deletes only image/video files from a directory
// Preserves camera-specific files (config, firmware, hidden files, etc.)
func (c *Copier) DeleteImageFiles(rootPath string) (int, error) {
	deletedCount := 0

	err := filepath.Walk(rootPath, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}

		// Skip directories
		if info.IsDir() {
			return nil
		}

		// Only delete image files
		if IsImageFile(path) {
			if err := os.Remove(path); err != nil {
				c.logger.Warn("Failed to delete image file",
					zap.String("path", path),
					zap.Error(err))
				// Continue with other files
				return nil
			}
			deletedCount++
			c.logger.Debug("Deleted image file", zap.String("path", path))
		} else {
			c.logger.Debug("Preserved non-image file", zap.String("path", path))
		}

		return nil
	})

	if err != nil {
		return deletedCount, fmt.Errorf("failed to walk directory: %w", err)
	}

	return deletedCount, nil
}
