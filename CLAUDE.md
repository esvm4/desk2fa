Build me a small, security-conscious Python CLI authenticator for Linux that can import an Aegis Authenticator plaintext JSON export, store the OTP secrets in an encrypted local vault, and display/generate current TOTP codes from the terminal.

I do NOT want a GUI. Keep the project small, readable, auditable, and offline-first.

Goal

I currently have an Aegis export in plaintext JSON format.

I want to be able to do:

otp import ~/aegis-export.json


Then:

otp


and get something like:

My OTP Vault

1. GitHub       481293   24s
2. Google       927144   18s
3. AWS          152883   07s

Search/filter: github


Or:

otp github


which should display:

GitHub
481293

Expires in: 24 seconds


The application must NOT require my phone after importing the accounts. TOTP generation should happen completely offline using the stored secret and local system time.

Technology

Use:

Python 3.11+
argparse or another lightweight standard-library CLI parser
pyotp for TOTP generation
cryptography for encryption
Python standard library json, pathlib, getpass, secrets, etc.
pytest for tests

Avoid unnecessary dependencies.

Do NOT use a GUI framework.

Do NOT use Go, Wails, Node.js, Electron, or a database server.

Project structure

Create a clean project such as:

otp-cli/
├── pyproject.toml
├── README.md
├── src/
│   └── otp/
│       ├── __init__.py
│       ├── cli.py
│       ├── aegis.py
│       ├── totp.py
│       ├── vault.py
│       └── models.py
└── tests/
    ├── test_aegis.py
    ├── test_totp.py
    └── test_vault.py


Use type hints throughout.

Aegis import

The application must understand the Aegis export structure rather than assuming every JSON file has the same fields.

For normal TOTP entries, extract fields such as:

name
issuer
secret
algorithm
digits
period


Typical Aegis entries contain information similar to:

{
  "type": "totp",
  "name": "GitHub",
  "issuer": "GitHub",
  "info": {
    "secret": "BASE32SECRET",
    "algo": "SHA1",
    "digits": 6,
    "period": 30
  }
}


However, do not hard-code the example above. Parse the actual Aegis export structure robustly.

Support at minimum:

TOTP
SHA1
SHA256
SHA512
6-digit codes
8-digit codes
configurable TOTP periods

If Aegis supports HOTP entries in the export, design the models so HOTP can be supported cleanly, but do not compromise the simplicity of the initial TOTP implementation.

Ignore unsupported entry types with a clear warning instead of crashing.

Preserve:

account name
issuer
secret
algorithm
digits
period
UUID if available

Do not modify or rewrite the original Aegis export.

Encrypted vault

After importing the Aegis JSON, create an encrypted local vault.

The plaintext Aegis export must NOT become the application's permanent storage.

Use modern authenticated encryption from the cryptography package.

Prefer:

AES-256-GCM


with a password-derived encryption key.

Use a strong password KDF such as:

scrypt


or another well-established memory-hard KDF.

Use a unique random salt for each vault.

Use a unique random nonce/IV for every encryption operation.

The vault format should contain enough metadata to decrypt itself, for example:

version
kdf parameters
salt
cipher
nonce
ciphertext


Do NOT invent cryptographic algorithms.

Do NOT implement AES, GCM, scrypt, PBKDF2, or cryptographic primitives manually.

Use well-tested primitives from cryptography.

Use authenticated encryption so vault tampering results in a failure rather than silently producing corrupted secrets.

Password handling

The vault password must be requested with:

getpass.getpass()


Never:

echo the password
store the password in plaintext
put the password in command-line arguments
put the password in environment variables
write the password to logs

Ask for the password twice when creating a new vault.

If the password is wrong, fail cleanly.

Do not reveal whether a particular secret exists when authentication fails.

Vault location

Use an appropriate Linux user data/config location.

Prefer something like:

~/.local/share/otp-cli/vault


or an XDG-compliant location.

Do not store secrets in:

/tmp


Do not store the vault in the project directory by default.

Set restrictive filesystem permissions where appropriate, e.g. owner-only permissions.

Document the vault location.

CLI

Implement these commands:

otp import FILE


Imports an Aegis plaintext JSON export into the encrypted vault.

otp


Lists all accounts and their current TOTP codes.

otp list


Lists accounts without exposing secrets.

otp NAME


Displays the current code for the matching account.

otp search QUERY


Searches account names and issuers.

otp show NAME


Displays the current OTP and expiration countdown.

otp remove NAME


Removes an account after confirmation.

otp export


Do NOT implement plaintext export initially. Instead, explain that this command should be deliberately omitted because exporting all secrets defeats the purpose of the encrypted vault.

Also implement:

otp --help
otp --version


Use sensible exit codes.

CLI output

Make the output pleasant but simple.

Example:

OTP Vault

GitHub       481293   expires in 24s
Google       927144   expires in 18s
AWS          152883   expires in 07s


The application should update the countdown/code when appropriate.

Avoid continuously refreshing the terminal unnecessarily.

For commands intended for scripting, provide a machine-readable option such as:

otp --plain github


which outputs only:

481293


Be careful that this mode does not accidentally expose secrets such as the underlying TOTP secret.

Clipboard

Do NOT make clipboard functionality a dependency for the initial version.

If implemented, make it optional and clearly documented.

Never put the underlying secret into the clipboard.

Only copy the generated OTP.

Security requirements

Treat OTP secrets as sensitive credentials.

Do not:

log secrets
print secrets
include secrets in exception messages
include secrets in debug output
write secrets to temporary files
send anything over the network
make HTTP requests
use telemetry
use analytics
contact external services

The application should work completely offline.

Be careful with Python tracebacks because exceptions must not contain secret values.

Do not use unsafe serialization such as pickle for vault data.

Use JSON or another simple documented serialization format inside the encrypted payload.

File safety

When writing the vault:

avoid leaving a plaintext temporary copy
use restrictive permissions
write atomically where practical
don't overwrite the existing vault before the new encrypted file is safely written
handle interruption/corruption gracefully

If you need a temporary file during an atomic write, ensure it is created with restrictive permissions and deleted afterward.

TOTP implementation

Use pyotp rather than implementing HOTP/TOTP cryptographic calculations manually.

The implementation must respect:

secret
algorithm
digits
period


from the imported Aegis entry.

For example, don't assume every account uses:

SHA1 / 6 digits / 30 seconds


although those are common defaults.

Display the remaining lifetime of the current TOTP code.

Handle clock/time errors sensibly.

Do not attempt to automatically synchronize the system clock over the network.

Account matching

Names and issuers may not be unique.

Design account lookup so that ambiguous matches are handled safely.

For example:

otp github


could return:

Multiple matching accounts:

1. GitHub — personal
2. GitHub — work

Use:
otp 1


Do not arbitrarily select an account if there are multiple matches.

Consider allowing lookup by UUID.

Import behavior

When importing:

Validate that the JSON is actually an Aegis export.
Parse supported entries.
Validate TOTP secrets.
Show a summary before committing the import.

Example:

Aegis import

Found:
  17 TOTP accounts
  0 HOTP accounts
  2 unsupported entries

Import these accounts into your encrypted vault? [y/N]:


Do not destroy the existing vault during import.

If the vault already exists, make the behavior explicit.

For example, support:

otp import FILE


and merge accounts, while detecting duplicate UUIDs.

Do not silently overwrite existing entries.

Error handling

Errors should be human-readable:

Error: could not decrypt vault. Incorrect password or corrupted vault.


Do not expose internal stack traces by default.

Provide a debug/developer option if necessary, but make sure secrets cannot appear in debug output.

Tests

Write comprehensive tests for:

Aegis parsing
valid Aegis export
multiple accounts
issuer/name handling
SHA1
SHA256
SHA512
6 digits
8 digits
custom periods
unsupported entries
malformed JSON
missing secrets
invalid Base32 secrets
TOTP

Use known RFC 6238 test vectors.

Test SHA1, SHA256, and SHA512.

Test different digit lengths and periods where supported.

Vault

Test:

create vault
encrypt
decrypt
wrong password
corrupted ciphertext
corrupted metadata
unique salts
unique nonces
multiple accounts
empty vault

Never hard-code a real user's OTP secret into tests.

Use fake/test secrets only.

Packaging

Make the application installable with:

pip install .


and runnable as:

otp


Use pyproject.toml.

Also document how to create a standalone Linux executable using PyInstaller.

For example:

pyinstaller --onefile ...


The final executable should not require Python to be installed on the target machine.

Do not claim that a PyInstaller executable is universally portable across all Linux distributions. Explain that Linux binaries may depend on the target system's architecture and libc/runtime compatibility.

README

Write a useful README covering:

what the application does
security model
installation
usage
importing an Aegis backup
vault location
changing/removing the vault
creating a standalone executable
backup recommendations
limitations
supported OTP algorithms
why the plaintext Aegis export should be securely deleted after successful import

Make it very clear that anyone who obtains the plaintext Aegis export can generate the user's OTP codes.

Important design principle

Keep this project intentionally small.

I do NOT want:

a GUI
a web server
cloud synchronization
account registration
remote APIs
telemetry
browser extensions
complicated plugin systems
unnecessary abstractions
a database
a custom cryptographic implementation

The priority is:

small
+
offline
+
auditable
+
secure
+
Aegis-compatible
+
easy to build

Development approach

Before writing the implementation:

Inspect the current Aegis export format and identify the exact fields required for TOTP entries.
Explain the proposed architecture briefly.
Identify any compatibility assumptions.
Then implement the project.

Do not blindly assume that the example JSON structure above represents every Aegis export version.

When you encounter uncertainty about the exact Aegis schema, inspect the Aegis project's current documentation/source or clearly isolate the assumption in the parser.

After implementation:

Run the test suite.
Fix failures.
Review the code specifically for accidental plaintext secret exposure.
Review the encryption/vault design.
Give me the exact commands to install, test, import my Aegis JSON, and run the application.

Do not merely provide pseudocode. Actually implement the complete project.

---

<!-- ADDENDUM: local environment notes added during setup, not part of the original spec. -->

## Local environment notes (this machine)

**Install state**
- Repo: `C:\Users\PC\Documents\desk2fa`, venv at `.venv`, installed editable (`pip install -e .`).
- Entry point: `.venv\Scripts\otp.exe` (console script `otp` → `otp.cli:main`).
- `run.py` at repo root also works without installing (adds `src/` to `sys.path`).

**Global `otp` command**
- Shim: `C:\Users\PC\AppData\Local\Python\bin\otp.cmd` → hardcoded call to `.venv\Scripts\otp.exe %*`.
- That dir is already on the user PATH, so `otp` resolves in new and existing terminals.
- If the repo moves or is renamed, the shim breaks; recreate it or put `.venv\Scripts` on PATH.

**Vault location**
- Default: `C:\Users\PC\.local\share\otp-cli\vault` (respects `XDG_DATA_HOME`).
- Format: JSON envelope with `version`, `kdf` (scrypt n=131072, r=8, p=1, len=32), 16-byte salt, 12-byte nonce, base64 AES-256-GCM ciphertext. Encrypted payload is JSON.
- Contains 11 TOTP accounts imported from the Aegis plaintext export.

**Password prompt cannot be automated (important)**
- `getpass.getpass()` on Windows reads the real console, not piped stdin.
- Piping `y\n<password>\n` into `otp import` / any vault command hangs at the prompt.
- Always run password-prompting commands in an interactive terminal (user types them; e.g. via a `!`-prefixed command). Never try to pass the password via argv, env var, or pipe — the CLI deliberately has no such flag.

**Known gaps**
- Bare `otp <name>` is NOT supported: argparse rejects it. Use `otp show <name>` (or `otp show <name> --plain`).
- No `tests/` directory exists; `.gitignore` lists `tests/`, so the "39 tests passing" claim in `IMPLEMENTATION.md` is unverified. Re-create tests before trusting test counts.
- Code targets Linux. On Windows `os.fchmod`/`os.chmod` are effectively no-ops, so vault file permissions (0600/0700) are NOT enforced here. Run on Linux for the real security model.

**Aegis export shape observed** (Aegis plaintext JSON v1)
- Top level: `{ "version", "header", "db": { "version", "entries", "groups", "icons_optimized" } }`.
- Each entry: `type`, `name`, `issuer`, `uuid`, `info: { secret, algo, digits, period }`.
- Parser reads `data["db"]["entries"]` with a fallback to `data["entries"]`.
- Observed export: 11 entries, all `totp` / `SHA1` / 6 digits / 30s, all with UUIDs; parsed with 0 errors.

**Do not store:** the vault password, OTP secrets, or generated codes in this file or any log.
