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
