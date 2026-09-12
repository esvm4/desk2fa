"""Data models for OTP entries."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional
import uuid


class OTPType(Enum):
    """Supported OTP types."""
    TOTP = "totp"
    HOTP = "hotp"


class Algorithm(Enum):
    """Supported hash algorithms."""
    SHA1 = "SHA1"
    SHA256 = "SHA256"
    SHA512 = "SHA512"


@dataclass
class OTPEntry:
    """Represents a single OTP entry."""
    name: str
    issuer: Optional[str]
    secret: str
    otp_type: OTPType
    algorithm: Algorithm
    digits: int
    period: int
    uuid: Optional[str] = None

    def __post_init__(self):
        """Validate entry after initialization."""
        if self.digits not in (6, 8):
            raise ValueError(f"Unsupported digit count: {self.digits}")
        if self.period < 1:
            raise ValueError(f"Period must be positive: {self.period}")
        if not self.secret:
            raise ValueError("Secret cannot be empty")
        if self.uuid is None:
            self.uuid = str(uuid.uuid4())
