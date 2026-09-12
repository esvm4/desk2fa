#!/usr/bin/env python3
"""Run OTP CLI directly from the repository."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from otp.cli import main

if __name__ == '__main__':
    sys.exit(main())
