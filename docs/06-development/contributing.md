# Contributing Guide

## Getting Started

Thank you for considering contributing to the SD Card Manager project!

### Prerequisites

- Go 1.21 or later
- Python 3.9 or later
- Git
- (Optional) Raspberry Pi 5 for hardware testing

### Development Setup

1. **Fork and clone**:
   ```bash
   git clone https://github.com/yourusername/rpi-sdcard-reader.git
   cd rpi-sdcard-reader
   ```

2. **Install dependencies**:
   ```bash
   make deps
   ```

3. **Run tests**:
   ```bash
   make test
   ```

4. **Build**:
   ```bash
   make build
   ```

## Code Style

### Go Code

Follow standard Go conventions:

- Run `gofmt` before committing
- Follow [Effective Go](https://golang.org/doc/effective_go.html)
- Use meaningful variable names
- Write comments for exported functions
- Keep functions focused and small

**Format code**:
```bash
gofmt -w .
```

**Lint code**:
```bash
golangci-lint run
```

### Python Code

Follow PEP 8:

- Use 4 spaces for indentation
- Maximum line length: 100 characters
- Use docstrings for functions

**Format code**:
```bash
black epaper-service/
```

## Making Changes

### Branch Naming

- `feature/your-feature-name` - New features
- `fix/issue-description` - Bug fixes
- `docs/what-you-changed` - Documentation updates
- `refactor/what-you-refactored` - Code refactoring

### Commit Messages

Write clear, descriptive commit messages:

```
Short summary (50 chars or less)

More detailed explanation if needed. Wrap at 72 characters.
Explain the problem this commit solves and why this approach
was chosen.

Fixes #123
```

**Good examples**:
```
Add checksum verification before SD card deletion

Prevent data loss by verifying all checksums on NAS before
deleting files from SD card. Adds triple verification check
in deletion phase.

Fixes #45
```

```
Fix network detection for ethernet connections

Ethernet connections were not properly detected due to
incorrect interface name check. Now checks all active
interfaces.

Fixes #67
```

### Testing Requirements

All changes must include tests:

1. **Unit tests** for new functions
2. **Integration tests** for new workflows
3. **Documentation** for new features

Run tests before submitting:

```bash
make test
```

## Pull Request Process

### Before Submitting

1. **Update documentation** if needed
2. **Run all tests**: `make test`
3. **Format code**: `gofmt -w .`
4. **Update README** if adding features
5. **Rebase on main**: `git rebase origin/main`

### Submitting PR

1. **Push to your fork**:
   ```bash
   git push origin feature/your-feature
   ```

2. **Create pull request** on GitHub

3. **Fill out PR template**:
   ```markdown
   ## Description
   Brief description of changes

   ## Type of Change
   - [ ] Bug fix
   - [ ] New feature
   - [ ] Documentation update
   - [ ] Refactoring

   ## Testing
   - [ ] Unit tests added/updated
   - [ ] Integration tests added/updated
   - [ ] Tested on Raspberry Pi

   ## Checklist
   - [ ] Code follows style guidelines
   - [ ] Self-review completed
   - [ ] Documentation updated
   - [ ] Tests pass

   ## Related Issues
   Fixes #123
   ```

4. **Address review feedback**

### PR Guidelines

- Keep PRs focused (one feature/fix per PR)
- Update tests for code changes
- Ensure CI passes
- Respond to review comments
- Squash commits if requested

## Code Review

### What We Look For

- **Correctness**: Does it work?
- **Safety**: Power-loss safe? Data integrity?
- **Performance**: Efficient? No bottlenecks?
- **Maintainability**: Clear code? Good tests?
- **Documentation**: Updated? Clear?

### Review Process

1. Maintainer reviews PR
2. Automated tests run (CI)
3. Feedback provided
4. Changes requested or approved
5. Merged when approved

## Project Structure

```
rpi-sdcard-reader/
├── cmd/                 # Application entry points
├── internal/            # Private application code
│   ├── config/         # Configuration
│   ├── storage/        # Storage operations
│   ├── transfer/       # File transfer logic
│   ├── network/        # Network detection
│   ├── display/        # Display client
│   └── state/          # State management
├── pkg/                # Public packages
├── epaper-service/     # Python display service
├── configs/            # Config examples
├── docs/               # Documentation
└── test/               # Integration tests
```

## Adding Features

### New Feature Checklist

- [ ] Design document (for large features)
- [ ] Implementation
- [ ] Unit tests
- [ ] Integration tests
- [ ] Documentation
- [ ] Config examples (if needed)
- [ ] Update README

### Example: Adding New Storage Backend

1. **Create interface** in `internal/storage/backend.go`
2. **Implement interface** for new backend
3. **Add configuration** options
4. **Write tests**
5. **Document** in `docs/`
6. **Update** config examples

## Bug Reports

### Reporting Bugs

Use GitHub Issues with:

1. **Description**: What happened?
2. **Expected**: What should happen?
3. **Steps to reproduce**: How to trigger bug?
4. **Environment**: OS, version, hardware?
5. **Logs**: Relevant log output?

### Bug Fix Process

1. Write test that reproduces bug
2. Fix bug
3. Verify test passes
4. Submit PR with test + fix

## Development Tips

### Local Testing

```bash
# Run with local config
go run ./cmd/sdcard-manager -config ./configs/config.yaml.example

# Build and test quickly
make build && ./bin/sdcard-manager
```

### Debugging

```bash
# Enable debug logging
# Edit config.yaml:
app:
  log_level: debug

# Run with verbose output
go run -v ./cmd/sdcard-manager
```

### Testing on Raspberry Pi

```bash
# Build for ARM64
make build-arm

# Copy to Pi
scp bin/sdcard-manager-arm64 pi@raspberrypi.local:/tmp/

# SSH and test
ssh pi@raspberrypi.local
sudo /tmp/sdcard-manager-arm64 -config /etc/sdcard-manager/config.yaml
```

## Documentation

### When to Update Docs

- Adding new features
- Changing behavior
- Fixing bugs (if docs wrong)
- Adding examples

### Documentation Style

- Clear, concise writing
- Code examples where helpful
- Step-by-step instructions
- Troubleshooting tips

### Building Docs

Documentation is in Markdown (`docs/` directory).

## Community

### Getting Help

- GitHub Issues for bugs
- GitHub Discussions for questions
- Read existing docs first

### Code of Conduct

- Be respectful
- Be constructive
- Be patient
- Help others

## Release Process

(For maintainers)

1. Update version in code
2. Update CHANGELOG
3. Create git tag
4. Build release binaries
5. Create GitHub release
6. Update documentation

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
