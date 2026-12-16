"""TOTP generation and time tracking."""

import time
import warnings
from typing import Optional
import pyotp
from .models import OTPEntry, Algorithm


def generate_totp(entry: OTPEntry, timestamp: Optional[float] = None) -> str:
    """
    Generate a TOTP code for the given entry.

    Args:
        entry: The OTP entry containing secret and configuration
        timestamp: Optional timestamp (uses current time if None)

    Returns:
        The generated TOTP code as a string
    """
    if entry.otp_type.value != 'totp':
        raise ValueError(f"Entry is not TOTP type: {entry.otp_type}")

    # Map our Algorithm enum to pyotp's digest function names
    algo_map = {
        Algorithm.SHA1: 'sha1',
        Algorithm.SHA256: 'sha256',
        Algorithm.SHA512: 'sha512',
    }

    digest = algo_map.get(entry.algorithm)
    if not digest:
        raise ValueError(f"Unsupported algorithm: {entry.algorithm}")

    # Some pyotp versions warn for secrets under 128 bits; many services
    # (GitHub, some banks) issue shorter secrets which are still valid for
    # TOTP. The warning class is not present in every pyotp version, so
    # suppress it only when it exists (getattr guard keeps this compatible).
    with warnings.catch_warnings():
        insecure_warning = getattr(pyotp, "InsecureSecretWarning", None)
        if insecure_warning is not None:
            warnings.simplefilter("ignore", insecure_warning)
        totp = pyotp.TOTP(
            entry.secret,
            digits=entry.digits,
            interval=entry.period,
            digest=digest
        )

    if timestamp is None:
        return totp.now()
    else:
        return totp.at(timestamp)


def get_remaining_time(entry: OTPEntry, timestamp: Optional[float] = None) -> int:
    """
    Calculate remaining seconds until the current TOTP code expires.

    Args:
        entry: The OTP entry
        timestamp: Optional timestamp (uses current time if None)

    Returns:
        Seconds remaining (0 to period-1)
    """
    if timestamp is None:
        timestamp = time.time()

    elapsed = timestamp % entry.period
    remaining = entry.period - int(elapsed)

    # When exactly at boundary (elapsed = 0), show full period
    if remaining > entry.period:
        remaining = entry.period

    return remaining
