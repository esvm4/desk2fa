"""Encrypted vault for OTP secrets."""

import base64
import json
import os
import tempfile
from pathlib import Path
from typing import List, Optional
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.backends import default_backend

from .models import OTPEntry, OTPType, Algorithm


# Vault format version
VAULT_VERSION = 1

# Default vault location
DEFAULT_VAULT_DIR = Path.home() / ".local" / "share" / "otp-cli"
DEFAULT_VAULT_PATH = DEFAULT_VAULT_DIR / "vault"

# Scrypt parameters (N=2^17 for ~128MB memory, r=8, p=1)
SCRYPT_N = 131072
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_LENGTH = 32  # 256 bits for AES-256


def get_vault_path() -> Path:
    """Get the vault file path, respecting XDG_DATA_HOME if set."""
    xdg_data = os.environ.get('XDG_DATA_HOME')
    if xdg_data:
        base = Path(xdg_data) / "otp-cli"
    else:
        base = DEFAULT_VAULT_DIR

    return base / "vault"


def _derive_key(password: str, salt: bytes) -> bytes:
    """Derive encryption key from password using scrypt."""
    kdf = Scrypt(
        salt=salt,
        length=SCRYPT_LENGTH,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        backend=default_backend()
    )
    return kdf.derive(password.encode('utf-8'))


def encrypt_vault(entries: List[OTPEntry], password: str) -> bytes:
    """
    Encrypt OTP entries into a vault format.

    Returns:
        JSON bytes representing the encrypted vault
    """
    # Generate unique salt and nonce
    salt = os.urandom(16)
    nonce = os.urandom(12)  # 96-bit nonce for AES-GCM

    # Derive key
    key = _derive_key(password, salt)

    # Serialize entries to JSON
    plaintext = _serialize_entries(entries)

    # Encrypt with AES-256-GCM
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext, None)

    # Build vault structure
    vault = {
        "version": VAULT_VERSION,
        "kdf": {
            "algorithm": "scrypt",
            "n": SCRYPT_N,
            "r": SCRYPT_R,
            "p": SCRYPT_P,
            "length": SCRYPT_LENGTH
        },
        "salt": base64.b64encode(salt).decode('ascii'),
        "nonce": base64.b64encode(nonce).decode('ascii'),
        "ciphertext": base64.b64encode(ciphertext).decode('ascii')
    }

    return json.dumps(vault, indent=2).encode('utf-8')


def decrypt_vault(vault_data: bytes, password: str) -> List[OTPEntry]:
    """
    Decrypt a vault and return OTP entries.

    Raises:
        ValueError: If password is wrong or vault is corrupted
    """
    try:
        vault = json.loads(vault_data)
    except json.JSONDecodeError:
        raise ValueError("Could not decrypt vault. Incorrect password or corrupted vault.")

    # Validate version
    version = vault.get('version')
    if version != VAULT_VERSION:
        raise ValueError(f"Unsupported vault version: {version}")

    try:
        # Extract components
        salt = base64.b64decode(vault['salt'])
        nonce = base64.b64decode(vault['nonce'])
        ciphertext = base64.b64decode(vault['ciphertext'])

        # Get KDF parameters
        kdf = vault.get('kdf', {})
        n = kdf.get('n', SCRYPT_N)
        r = kdf.get('r', SCRYPT_R)
        p = kdf.get('p', SCRYPT_P)
        length = kdf.get('length', SCRYPT_LENGTH)

        # Derive key
        kdf_instance = Scrypt(
            salt=salt,
            length=length,
            n=n,
            r=r,
            p=p,
            backend=default_backend()
        )
        key = kdf_instance.derive(password.encode('utf-8'))

        # Decrypt
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)

        return _deserialize_entries(plaintext)

    except Exception as e:
        # Don't expose internal details or secrets in error
        raise ValueError("Could not decrypt vault. Incorrect password or corrupted vault.")


def _serialize_entries(entries: List[OTPEntry]) -> bytes:
    """Serialize OTP entries to JSON bytes."""
    data = []
    for entry in entries:
        data.append({
            "name": entry.name,
            "issuer": entry.issuer,
            "secret": entry.secret,
            "otp_type": entry.otp_type.value,
            "algorithm": entry.algorithm.value,
            "digits": entry.digits,
            "period": entry.period,
            "uuid": entry.uuid
        })
    return json.dumps(data).encode('utf-8')


def _deserialize_entries(data: bytes) -> List[OTPEntry]:
    """Deserialize JSON bytes to OTP entries."""
    entries_data = json.loads(data)
    entries = []

    for item in entries_data:
        entry = OTPEntry(
            name=item['name'],
            issuer=item.get('issuer'),
            secret=item['secret'],
            otp_type=OTPType(item['otp_type']),
            algorithm=Algorithm(item['algorithm']),
            digits=item['digits'],
            period=item['period'],
            uuid=item.get('uuid')
        )
        entries.append(entry)

    return entries


def save_vault(entries: List[OTPEntry], password: str, path: Optional[Path] = None) -> Path:
    """
    Save encrypted vault to disk with atomic write.

    Args:
        entries: OTP entries to save
        password: Vault password
        path: Optional custom path (uses default if None)

    Returns:
        Path where vault was saved
    """
    if path is None:
        path = get_vault_path()

    # Ensure directory exists with restrictive permissions
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)

    # Encrypt data
    vault_data = encrypt_vault(entries, password)

    # Atomic write using temporary file
    temp_fd, temp_path = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        # Set restrictive permissions before writing
        os.fchmod(temp_fd, 0o600)

        with os.fdopen(temp_fd, 'wb') as f:
            f.write(vault_data)

        # Atomic rename
        os.replace(temp_path, path)

    except Exception:
        # Clean up temp file on error
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise

    return path


def load_vault(password: str, path: Optional[Path] = None) -> List[OTPEntry]:
    """
    Load and decrypt vault from disk.

    Args:
        password: Vault password
        path: Optional custom path (uses default if None)

    Returns:
        List of OTP entries

    Raises:
        FileNotFoundError: If vault doesn't exist
        ValueError: If password is wrong or vault is corrupted
    """
    if path is None:
        path = get_vault_path()

    if not path.exists():
        raise FileNotFoundError(f"Vault not found at {path}")

    with open(path, 'rb') as f:
        vault_data = f.read()

    return decrypt_vault(vault_data, password)


def vault_exists(path: Optional[Path] = None) -> bool:
    """Check if vault file exists."""
    if path is None:
        path = get_vault_path()
    return path.exists()
