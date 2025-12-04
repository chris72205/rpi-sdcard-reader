package storage

import (
	"fmt"

	"github.com/shirou/gopsutil/v3/disk"
)

// SpaceInfo represents disk space information
type SpaceInfo struct {
	Total     uint64
	Used      uint64
	Free      uint64
	UsedPercent float64
}

// GetDiskSpace returns disk space information for a path
func GetDiskSpace(path string) (*SpaceInfo, error) {
	usage, err := disk.Usage(path)
	if err != nil {
		return nil, fmt.Errorf("failed to get disk usage: %w", err)
	}

	return &SpaceInfo{
		Total:       usage.Total,
		Used:        usage.Used,
		Free:        usage.Free,
		UsedPercent: usage.UsedPercent,
	}, nil
}

// GetFreeSpaceGB returns free space in gigabytes
func GetFreeSpaceGB(path string) (float64, error) {
	info, err := GetDiskSpace(path)
	if err != nil {
		return 0, err
	}

	return float64(info.Free) / (1024 * 1024 * 1024), nil
}

// HasEnoughSpace checks if there's enough free space for the given size
func HasEnoughSpace(path string, requiredBytes uint64, minFreeGB float64) (bool, error) {
	info, err := GetDiskSpace(path)
	if err != nil {
		return false, err
	}

	// Check if there's enough space for the required bytes plus minimum free space
	minFreeBytes := uint64(minFreeGB * 1024 * 1024 * 1024)
	return info.Free >= (requiredBytes + minFreeBytes), nil
}

// FormatBytes formats bytes to human-readable string
func FormatBytes(bytes uint64) string {
	const unit = 1024
	if bytes < unit {
		return fmt.Sprintf("%d B", bytes)
	}

	div, exp := uint64(unit), 0
	for n := bytes / unit; n >= unit; n /= unit {
		div *= unit
		exp++
	}

	return fmt.Sprintf("%.1f %cB", float64(bytes)/float64(div), "KMGTPE"[exp])
}

// FormatBytesInt64 formats int64 bytes to human-readable string
func FormatBytesInt64(bytes int64) string {
	if bytes < 0 {
		return "0 B"
	}
	return FormatBytes(uint64(bytes))
}
