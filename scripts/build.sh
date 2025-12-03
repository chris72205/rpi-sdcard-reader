#!/bin/bash
set -e

VERSION=$(git describe --tags --always --dirty 2>/dev/null || echo "dev")
BUILD_TIME=$(date -u '+%Y-%m-%d_%H:%M:%S')

echo "Building SD Card Manager..."
echo "Version: $VERSION"
echo "Build Time: $BUILD_TIME"
echo ""

# Build for current platform
echo "Building for current platform..."
go build \
    -ldflags "-X main.Version=$VERSION -X main.BuildTime=$BUILD_TIME" \
    -o bin/sdcard-manager \
    ./cmd/sdcard-manager
echo "✓ Built: bin/sdcard-manager"

# Build for ARM64 (Raspberry Pi)
echo "Building for ARM64 (Raspberry Pi)..."
GOOS=linux GOARCH=arm64 go build \
    -ldflags "-X main.Version=$VERSION -X main.BuildTime=$BUILD_TIME" \
    -o bin/sdcard-manager-arm64 \
    ./cmd/sdcard-manager
echo "✓ Built: bin/sdcard-manager-arm64"

echo ""
echo "Build complete!"
echo ""
echo "Binaries:"
ls -lh bin/
