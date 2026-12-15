"""Parser for Aegis Authenticator export files."""

import json
from pathlib import Path
from typing import List, Tuple
from .models import OTPEntry, OTPType, Algorithm


def parse_aegis_export(file_path: Path) -> Tuple[List[OTPEntry], List[dict], List[str]]:
    """
    Parse an Aegis plaintext JSON export file.

    Returns:
        Tuple of (supported_entries, unsupported_entries, errors)
    """
    errors = []
    supported = []
    unsupported = []

    try:
        with open(file_path, 'r') as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        errors.append(f"Invalid JSON: {e}")
        return supported, unsupported, errors
    except Exception as e:
        errors.append(f"Failed to read file: {e}")
        return supported, unsupported, errors

    # Aegis exports have a 'db' or 'entries' field containing the array
    entries = data.get('db', {}).get('entries', [])
    if not entries:
        entries = data.get('entries', [])

    if not entries:
        errors.append("No entries found in export file")
        return supported, unsupported, errors

    for idx, entry in enumerate(entries):
        try:
            parsed = _parse_entry(entry)
            if parsed:
                supported.append(parsed)
            else:
                unsupported.append(entry)
        except Exception as e:
            errors.append(f"Entry {idx}: {e}")

    return supported, unsupported, errors


def _parse_entry(entry: dict) -> OTPEntry:
    """Parse a single Aegis entry."""
    otp_type_str = entry.get('type', '').lower()

    # Only support TOTP for now
    if otp_type_str != 'totp':
        return None

    # Extract fields.
    # In Aegis exports the human-readable service name is stored in 'issuer',
    # while 'name' usually holds the account email address. Prefer the issuer
    # as the account identity, falling back to the account name when no issuer
    # is set (e.g. personal or self-hosted entries).
    name = entry.get('name') or ''
    issuer = entry.get('issuer') or ''
    info = entry.get('info', {})

    identity = (issuer.strip() or name.strip())
    if not identity:
        raise ValueError("Missing account name")

    secret = info.get('secret')
    if not secret:
        raise ValueError("Missing secret")

    # Validate and normalize secret (remove spaces)
    secret = secret.replace(' ', '')

    # Parse algorithm
    algo_str = info.get('algo', 'SHA1').upper()
    try:
        algorithm = Algorithm(algo_str)
    except ValueError:
        raise ValueError(f"Unsupported algorithm: {algo_str}")

    # Parse digits
    digits = info.get('digits', 6)
    if digits not in (6, 8):
        raise ValueError(f"Unsupported digit count: {digits}")

    # Parse period
    period = info.get('period', 30)
    if period < 1:
        raise ValueError(f"Invalid period: {period}")

    # Extract UUID if present
    entry_uuid = entry.get('uuid')

    return OTPEntry(
        name=identity,
        issuer=issuer or None,
        secret=secret,
        otp_type=OTPType.TOTP,
        algorithm=algorithm,
        digits=digits,
        period=period,
        uuid=entry_uuid
    )


def validate_import(entries: List[OTPEntry]) -> Tuple[int, int, int]:
    """
    Validate entries for import.

    Returns:
        Tuple of (totp_count, hotp_count, unsupported_count)
    """
    totp_count = sum(1 for e in entries if e.otp_type == OTPType.TOTP)
    hotp_count = sum(1 for e in entries if e.otp_type == OTPType.HOTP)
    # Unsupported entries are already filtered out
    return totp_count, hotp_count, 0
