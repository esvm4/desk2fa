# OTP CLI

Offline TOTP (Time-based One-Time Password) authenticator with encrypted vault for Linux.

A secure, auditable command-line alternative to mobile authenticator apps. Import your Aegis Authenticator export and generate OTP codes directly from your terminal.

## Quick Start

```bash
# Run directly from repo (no installation needed)
python run.py

# Enter your vault password when prompted
# See all OTP codes with live refresh (color-coded by time remaining)
# Press Ctrl+C to exit
```

## Features

- **Offline-first**: No network connections, no telemetry, no cloud sync
- **Encrypted vault**: AES-256-GCM with scrypt key derivation
- **Aegis compatible**: Import from Aegis Authenticator plaintext JSON exports
- **Multiple algorithms**: Supports SHA1, SHA256, SHA512
- **Flexible configuration**: 6 or 8 digit codes, custom periods
- **Simple and auditable**: Small codebase, easy to review
- **Secure by design**: Secrets never logged, printed, or exposed in errors

## Security Model

### Encryption

- **Algorithm**: AES-256-GCM (authenticated encryption)
- **Key derivation**: scrypt (memory-hard, resistant to GPU attacks)
  - N=131072 (~128MB memory)
  - r=8, p=1
- **Salt**: Unique 128-bit random salt per vault
- **Nonce**: Unique 96-bit random nonce per encryption operation

### What's Protected

- OTP secrets are encrypted at rest
- Vault file has restrictive permissions (0600)
- Vault directory has restrictive permissions (0700)
- Password is never stored, logged, or echoed
- Secrets never appear in error messages or debug output

### What's NOT Protected

- The plaintext Aegis export file (delete it securely after import!)
- Your system's memory while the application is running
- Your terminal output (be aware of shoulder surfing)
- The vault password (you must remember it)

### Threat Model

This tool protects against:
- Casual theft of your encrypted vault file
- Accidental exposure of secrets in logs or error messages
- Network-based attacks (it's completely offline)

This tool does NOT protect against:
- Compromised operating system
- Malware running on your machine
- Someone observing your terminal
- Someone who obtains both your vault file AND your password
- Someone who obtains your plaintext Aegis export

## Installation

### Run Directly (No Installation)

```bash
# Clone or download this repository
cd otp-cli

# Run directly from the repository
python run.py
```

This enters live mode by default - shows all OTP codes with automatic refresh every second.

### From Source (with pip)

```bash
# Clone or download this repository
cd otp-cli

# Install in development mode
pip install -e .

# Or install normally
pip install .
```

### Requirements

- Python 3.11 or higher
- pip

### Dependencies

- `pyotp` - TOTP generation
- `cryptography` - Encryption primitives

## Usage

### Import Aegis Export

First, export your accounts from Aegis Authenticator (Settings → Export → Plaintext JSON).

```bash
otp import ~/aegis-export.json
```

You'll see a summary:

```
Aegis import

Found:
  17 TOTP accounts
  0 HOTP accounts
  2 unsupported entries

Import these accounts into a new encrypted vault? [y/N]: y
Enter new vault password: 
Confirm password: 

Imported 17 accounts

Vault created at: ~/.local/share/otp-cli/vault

Important: Securely delete the plaintext Aegis export file.
Anyone with access to it can generate your OTP codes.
```

**SECURITY WARNING**: Delete the plaintext Aegis export immediately after successful import!

```bash
# Secure deletion (overwrites before deleting)
shred -u ~/aegis-export.json

# Or regular deletion
rm ~/aegis-export.json
```

### Add Account Manually

Add a single account without an Aegis export:

```bash
otp add
```

You'll be prompted for:
- **Name**: Account name (required)
- **Issuer**: Service name (optional)
- **Secret**: Base32-encoded TOTP secret (required)
- **Algorithm**: SHA1, SHA256, or SHA512 (default: SHA1)
- **Digits**: 6 or 8 (default: 6)
- **Period**: Seconds per code (default: 30)

Example:

```
Add new account:

Name: GitHub
Issuer (optional, press Enter to skip): GitHub
Secret (base32): JBSWY3DPEHPK3PXP
Algorithm (SHA1/SHA256/SHA512) [SHA1]: 
Digits (6/8) [6]: 
Period in seconds [30]: 

Add account 'GitHub'?
  Issuer: GitHub
  Algorithm: SHA1
  Digits: 6
  Period: 30s

Confirm [y/N]: y
Added 'GitHub'
```

**Note**: You must have a vault before using `otp add`. Run `otp import FILE` first to create one.

### List All Accounts

```bash
# Live mode with automatic refresh (default when running `otp` or `python run.py`)
otp
```

Output (refreshes every second with color coding):

```
OTP Vault (live) - Press Ctrl+C to exit

1. GitHub                       481293   24s  (green)
2. Google                       927144   18s  (green)
3. AWS                          152883    7s  (yellow)
4. AWS - Production             847291    3s  (red)
```

Colors:
- Green: >10 seconds remaining
- Yellow: 6-10 seconds remaining
- Red: ≤5 seconds remaining

Press Ctrl+C to exit live mode.

```bash
# Explicit live mode
otp list --live
otp list -l

# Static mode (no refresh)
otp list --no-live
```

### Show Code for Specific Account

```bash
otp github
```

Output:

```
GitHub
481293

Expires in: 24 seconds
```

### Search Accounts

```bash
otp search aws
```

Output:

```
Found 2 account(s):

1. AWS - Personal    152883   07s
2. AWS - Work        847291   22s
```

### Remove an Account

```bash
otp remove github
```

You'll be prompted for confirmation.

### Change Vault Password

```bash
otp passwd
```

You'll be prompted for:
1. Your current password
2. Your new password (twice, for confirmation)

The vault is decrypted and re-encrypted with the new password. All accounts are preserved.

### Machine-Readable Output

For scripting, use the `--plain` flag:

```bash
otp show github --plain
```

Output:

```
481293
```

**Note**: This only outputs the OTP code, never the underlying secret.

## Vault Location

By default, the vault is stored at:

```
~/.local/share/otp-cli/vault
```

You can override this by setting `XDG_DATA_HOME`:

```bash
export XDG_DATA_HOME=/custom/path
otp import ~/aegis-export.json
```

## Changing or Removing the Vault

### Change Password

```bash
otp passwd
```

You'll be prompted for your current password, then your new password (twice).

### Delete the Vault

```bash
rm ~/.local/share/otp-cli/vault
```

Then import again to create a new vault with a new password.

## Supported OTP Algorithms

- **SHA1** (most common, default)
- **SHA256**
- **SHA512**

Both 6-digit and 8-digit codes are supported.
Custom periods (not just 30 seconds) are supported.

## Command Reference

| Command | Description |
|---------|-------------|
| `otp import FILE` | Import from Aegis export |
| `otp add` | Add account manually |
| `otp` / `otp list` | List all accounts with codes |
| `otp show NAME` | Show code for specific account |
| `otp search QUERY` | Search accounts |
| `otp remove NAME` | Remove an account |
| `otp passwd` | Change vault password |
| `otp --help` | Show help |
| `otp --version` | Show version |

## Creating a Standalone Executable

You can create a standalone executable using PyInstaller:

```bash
# Install PyInstaller
pip install pyinstaller

# Create executable
pyinstaller --onefile --name otp src/otp/cli.py
```

The executable will be in `dist/otp`.

### Important Notes

- The executable is **not universally portable** across all Linux distributions
- It depends on the target system's:
  - CPU architecture (x86_64, ARM, etc.)
  - glibc version
  - Python runtime libraries
- Build on the oldest system you need to support for maximum compatibility
- Consider using `--strip` to reduce size
- Test the executable on target systems before deployment

## Backup Recommendations

### What to Back Up

1. **Your encrypted vault file**: `~/.local/share/otp-cli/vault`
2. **Your vault password**: Store it in a password manager or memorize it
3. **Your Aegis export**: Keep a secure backup until you're confident the vault works

### What NOT to Back Up in Plain Text

- The plaintext Aegis export (encrypt it or delete it)
- Your vault password
- OTP secrets in any form

### Backup Strategy

```bash
# Create encrypted backup of vault
gpg -c ~/.local/share/otp-cli/vault
# Store vault.gpg securely (USB drive, cloud storage, etc.)

# To restore
gpg vault.gpg
mv vault ~/.local/share/otp-cli/
```

## Limitations

- **No HOTP support**: Currently only TOTP (time-based) is implemented
- **No clipboard integration**: You must type codes manually
- **No export functionality**: Deliberately omitted for security (exporting all secrets defeats the vault's purpose)
- **No GUI**: Command-line only by design
- **No cloud sync**: Offline-only by design
- **No multi-factor authentication**: The vault password is the only protection

## Why No Export Command?

The `otp export` command is intentionally not implemented. Here's why:

1. **Security risk**: Exporting all secrets to plaintext defeats the purpose of the encrypted vault
2. **Limited use case**: You already have your Aegis export (hopefully encrypted)
3. **Attack surface**: A bug in export code could leak secrets
4. **Backup alternative**: Back up the encrypted vault file instead

If you need to migrate to another tool, re-export from Aegis or manually re-enter accounts.

## Troubleshooting

### "Vault not found"

The vault doesn't exist yet. Import an Aegis export first:

```bash
otp import ~/aegis-export.json
```

### "Could not decrypt vault"

Either:
- You entered the wrong password
- The vault file is corrupted

Try restoring from backup if available.

### "No account matching 'X'"

The search term doesn't match any account name or issuer. Try:

```bash
otp search <partial-name>
```

### "Multiple matching accounts"

Several accounts match your search. The tool will list them with numbers:

```
Multiple matching accounts:

1. GitHub — personal
2. GitHub — work

Use: otp 1
```

## Security Best Practices

1. **Delete plaintext exports immediately** after successful import
2. **Use a strong vault password** (12+ characters, mixed case, numbers, symbols)
3. **Don't reuse the vault password** elsewhere
4. **Keep your system secure** (updates, antivirus, firewall)
5. **Be aware of shoulder surfing** when using the tool
6. **Lock your terminal** when stepping away
7. **Back up the encrypted vault** securely
8. **Test restoration** from backup periodically

## Development

### Running Tests

```bash
# Install dev dependencies
pip install -e .[dev]

# Run tests
pytest

# Run with coverage
pytest --cov=otp
```

### Project Structure

```
otp-cli/
├── pyproject.toml          # Package configuration
├── README.md               # This file
├── src/
│   └── otp/
│       ├── __init__.py     # Version
│       ├── cli.py          # Command-line interface
│       ├── aegis.py        # Aegis parser
│       ├── totp.py         # TOTP generation
│       ├── vault.py        # Encryption/decryption
│       └── models.py       # Data structures
└── tests/
    ├── test_aegis.py       # Parser tests
    ├── test_totp.py        # TOTP tests
    └── test_vault.py       # Vault tests
```

## License

This is a personal security tool. Review the code yourself before using it with real secrets.

## Disclaimer

This software is provided "as is" without warranty. The authors are not responsible for:
- Lost OTP codes
- Corrupted vaults
- Forgotten passwords
- Security breaches due to misuse
- Any damages arising from use of this software

**Use at your own risk. Always keep secure backups.**

## Contributing

This is intentionally a small, auditable project. Major feature additions are unlikely, as they increase attack surface and maintenance burden.

Bug fixes and security improvements are welcome.

## Comparison with Other Tools

| Feature | otp-cli | pass-otp | oathtool |
|---------|---------|----------|----------|
| Encrypted storage | ✓ | ✓ | ✗ |
| Aegis import | ✓ | ✗ | ✗ |
| Multiple algorithms | ✓ | ✓ | ✓ |
| GUI | ✗ | ✗ | ✗ |
| Network access | ✗ | ✗ | ✗ |
| Auditability | High | Medium | High |

## References

- [RFC 6238 - TOTP](https://tools.ietf.org/html/rfc6238)
- [RFC 4226 - HOTP](https://tools.ietf.org/html/rfc4226)
- [Aegis Authenticator](https://getaegis.app/)
- [pyotp documentation](https://pyotp.readthedocs.io/)
