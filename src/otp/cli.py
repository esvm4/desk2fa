"""Command-line interface for OTP CLI."""

import argparse
import getpass
import sys
import time
from pathlib import Path
from typing import List, Optional

from . import __version__
from .aegis import parse_aegis_export, validate_import
from .totp import generate_totp, get_remaining_time
from .vault import (
    save_vault,
    load_vault,
    vault_exists,
    get_vault_path,
)
from .models import OTPEntry, OTPType, Algorithm


def clear_screen():
    """Clear terminal screen."""
    print("\033[2J\033[H", end='')


def prompt_password(new_vault: bool = False) -> str:
    """Prompt for vault password."""
    if new_vault:
        password = getpass.getpass("Enter new vault password: ")
        if not password:
            print("Error: password cannot be empty", file=sys.stderr)
            sys.exit(1)

        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Error: passwords do not match", file=sys.stderr)
            sys.exit(1)

        return password
    else:
        return getpass.getpass("Vault password: ")


def print_ambiguous(matches: List[OTPEntry], entries: List[OTPEntry], command: str) -> None:
    """List ambiguous matches using their vault position numbers.

    Identities are not unique (two accounts may share the same issuer), so the
    selectable number is the account's position in the vault listing.
    """
    match_ids = {id(entry) for entry in matches}
    print("Multiple matching accounts:\n")
    for idx, entry in enumerate(entries, 1):
        if id(entry) in match_ids:
            issuer_str = f" ({entry.issuer})" if entry.issuer and entry.issuer != entry.name else ""
            print(f"{idx}. {entry.name}{issuer_str}")
    print(f"\nUse: otp {command} <number>   (numbers as shown by 'otp list')")


def cmd_import(args):
    """Import entries from Aegis export file."""
    file_path = Path(args.file)

    if not file_path.exists():
        print(f"Error: file not found: {file_path}", file=sys.stderr)
        return 1

    # Parse Aegis export
    entries, unsupported, errors = parse_aegis_export(file_path)

    if errors:
        for error in errors:
            print(f"Error: {error}", file=sys.stderr)
        return 1

    if not entries:
        print("No supported entries found in export file", file=sys.stderr)
        return 1

    # Show import summary
    totp_count, hotp_count, _ = validate_import(entries)

    print("\nAegis import\n")
    print("Found:")
    print(f"  {totp_count} TOTP accounts")
    print(f"  {hotp_count} HOTP accounts")
    if unsupported:
        print(f"  {len(unsupported)} unsupported entries")
    print()

    # Check if vault exists
    vault_path = get_vault_path()
    is_new_vault = not vault_exists(vault_path)

    if is_new_vault:
        print("Import these accounts into a new encrypted vault? [y/N]: ", end='')
    else:
        print("Merge these accounts into your existing encrypted vault? [y/N]: ", end='')

    response = input().strip().lower()
    if response != 'y':
        print("Import cancelled")
        return 0

    # Get password
    password = prompt_password(new_vault=is_new_vault)

    # Load existing entries if vault exists
    existing_entries = []
    if not is_new_vault:
        try:
            existing_entries = load_vault(password, vault_path)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    # Merge entries, detecting duplicates by UUID
    by_uuid = {e.uuid: e for e in existing_entries if e.uuid}
    added = []
    updated = []
    skipped = []

    for entry in entries:
        existing = by_uuid.get(entry.uuid) if entry.uuid else None

        if existing is None:
            added.append(entry)
            existing_entries.append(entry)
            if entry.uuid:
                by_uuid[entry.uuid] = entry
        elif args.update:
            # Labels and token parameters may have changed since the last
            # import (e.g. the identity switched from account name to issuer).
            existing.name = entry.name
            existing.issuer = entry.issuer
            existing.algorithm = entry.algorithm
            existing.digits = entry.digits
            existing.period = entry.period
            updated.append(entry)
        else:
            skipped.append(entry)

    # Save vault
    try:
        save_vault(existing_entries, password, vault_path)
    except Exception:
        # Don't expose exception details that might contain secrets
        print("Error: failed to save vault", file=sys.stderr)
        return 1

    # Report results
    if added:
        print(f"\nImported {len(added)} accounts")
    if updated:
        print(f"Updated {len(updated)} existing accounts")
    if skipped:
        print(f"Skipped {len(skipped)} duplicate accounts (use --update to refresh)")

    if is_new_vault:
        print(f"\nVault created at: {vault_path}")
        print("\nImportant: Securely delete the plaintext Aegis export file.")
        print("Anyone with access to it can generate your OTP codes.")

    return 0


def cmd_list(args):
    """List all accounts with current TOTP codes."""
    if not vault_exists():
        print(f"Error: vault not found at {get_vault_path()}", file=sys.stderr)
        print("Run 'otp import FILE' to create a vault", file=sys.stderr)
        return 1

    password = prompt_password()

    try:
        entries = load_vault(password)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if not entries:
        print("Vault is empty")
        return 0

    # Column widths sized to the vault itself so short names don't leave a
    # gaping hole, and numbers stay aligned once the list reaches double digits.
    idx_width = len(str(len(entries)))
    name_width = min(max(len(e.name) for e in entries), 40)
    code_width = max(e.digits for e in entries)

    def render(idx: int, entry: OTPEntry, code: str, remaining: int,
               color: str = "", reset: str = "") -> str:
        name = entry.name
        if len(name) > name_width:
            name = name[:name_width - 3] + "..."
        code_field = " " * (code_width - len(code)) + color + code + reset
        return f"{idx:>{idx_width}}. {name:<{name_width}}  {code_field}   {remaining:2d}s"

    def render_error(idx: int, entry: OTPEntry) -> str:
        return f"{idx:>{idx_width}}. {entry.name:<{name_width}}  {'[error]':>{code_width}}"

    # Live mode: refresh every second
    if args.live and not getattr(args, 'no_live', False):
        try:
            while True:
                clear_screen()
                print("\nOTP Vault (live) - Press Ctrl+C to exit\n")

                for idx, entry in enumerate(entries, 1):
                    try:
                        code = generate_totp(entry)
                        remaining = get_remaining_time(entry)
                        # Color code based on time remaining
                        if remaining <= 5:
                            color = "\033[91m"  # Red
                        elif remaining <= 10:
                            color = "\033[93m"  # Yellow
                        else:
                            color = "\033[92m"  # Green
                        reset = "\033[0m"

                        print(render(idx, entry, code, remaining, color, reset))
                    except Exception:
                        print(render_error(idx, entry))

                print()
                sys.stdout.flush()
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nExiting live mode")
            return 0

    # Static mode: show once
    print("\nOTP Vault\n")

    for idx, entry in enumerate(entries, 1):
        try:
            code = generate_totp(entry)
            remaining = get_remaining_time(entry)
            print(render(idx, entry, code, remaining))
        except Exception:
            print(render_error(idx, entry))

    print()
    return 0


def cmd_show(args):
    """Show current OTP for a specific account."""
    if not vault_exists():
        print(f"Error: vault not found at {get_vault_path()}", file=sys.stderr)
        return 1

    password = prompt_password()

    try:
        entries = load_vault(password)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # Find matching entry
    query = args.name.lower()

    # Check if query is a number (for disambiguation)
    if query.isdigit():
        num = int(query)
        if 1 <= num <= len(entries):
            entry = entries[num - 1]
        else:
            print(f"Error: invalid number {num}. Use 1-{len(entries)}", file=sys.stderr)
            return 1
    else:
        matches = [
            e for e in entries
            if query in e.name.lower() or (e.issuer and query in e.issuer.lower())
        ]

        if not matches:
            print(f"Error: no account matching '{args.name}'", file=sys.stderr)
            return 1

        if len(matches) > 1:
            print_ambiguous(matches, entries, "show")
            return 1

        entry = matches[0]

    try:
        code = generate_totp(entry)
        remaining = get_remaining_time(entry)

        if args.plain:
            print(code)
        else:
            print(f"\n{entry.name}")
            print(code)
            print(f"\nExpires in: {remaining} seconds\n")

    except Exception:
        print("Error generating OTP", file=sys.stderr)
        return 1

    return 0


def cmd_search(args):
    """Search accounts by name or issuer."""
    if not vault_exists():
        print(f"Error: vault not found at {get_vault_path()}", file=sys.stderr)
        return 1

    password = prompt_password()

    try:
        entries = load_vault(password)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    query = args.query.lower()
    matches = [
        e for e in entries
        if query in e.name.lower() or (e.issuer and query in e.issuer.lower())
    ]

    if not matches:
        print(f"No accounts matching '{args.query}'")
        return 0

    print(f"\nFound {len(matches)} account(s):\n")
    for idx, entry in enumerate(matches, 1):
        try:
            code = generate_totp(entry)
            remaining = get_remaining_time(entry)
            print(f"{idx}. {entry.name:<12} {code}   {remaining}s")
        except Exception:
            print(f"{idx}. {entry.name:<12} [error]")

    print()
    return 0


def cmd_remove(args):
    """Remove an account from the vault."""
    if not vault_exists():
        print(f"Error: vault not found at {get_vault_path()}", file=sys.stderr)
        return 1

    password = prompt_password()

    try:
        entries = load_vault(password)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # Find matching entry
    query = args.name.lower()

    # A number selects the account by its position in 'otp list'
    if query.isdigit():
        num = int(query)
        if not 1 <= num <= len(entries):
            print(f"Error: invalid number {num}. Use 1-{len(entries)}", file=sys.stderr)
            return 1
        entry = entries[num - 1]
    else:
        matches = [
            e for e in entries
            if query in e.name.lower() or (e.issuer and query in e.issuer.lower())
        ]

        if not matches:
            print(f"Error: no account matching '{args.name}'", file=sys.stderr)
            return 1

        if len(matches) > 1:
            print_ambiguous(matches, entries, "remove")
            return 1

        entry = matches[0]

    print(f"Remove account '{entry.name}'? [y/N]: ", end='')
    response = input().strip().lower()
    if response != 'y':
        print("Removal cancelled")
        return 0

    entries.remove(entry)

    try:
        save_vault(entries, password)
    except Exception:
        # Don't expose exception details that might contain secrets
        print("Error: failed to save vault", file=sys.stderr)
        return 1

    print(f"Removed '{entry.name}'")
    return 0


def cmd_passwd(args):
    """Change vault password."""
    if not vault_exists():
        print(f"Error: vault not found at {get_vault_path()}", file=sys.stderr)
        return 1

    # Get current password
    current_password = prompt_password()

    try:
        entries = load_vault(current_password)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # Get new password
    new_password = prompt_password(new_vault=True)

    # Save with new password
    try:
        save_vault(entries, new_password)
    except Exception:
        print("Error: failed to save vault", file=sys.stderr)
        return 1

    print("Password changed successfully")
    return 0


def cmd_add(args):
    """Add an account manually."""
    if not vault_exists():
        print(f"Error: vault not found at {get_vault_path()}", file=sys.stderr)
        print("Run 'otp import FILE' first to create a vault", file=sys.stderr)
        return 1

    password = prompt_password()

    try:
        entries = load_vault(password)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # Prompt for account details
    print("\nAdd new account:\n")

    name = input("Name: ").strip()
    if not name:
        print("Error: name cannot be empty", file=sys.stderr)
        return 1

    issuer = input("Issuer (optional, press Enter to skip): ").strip()
    if not issuer:
        issuer = None

    secret = input("Secret (base32): ").strip()
    if not secret:
        print("Error: secret cannot be empty", file=sys.stderr)
        return 1

    # Remove spaces from secret
    secret = secret.replace(' ', '')

    # Validate base32
    import base64
    try:
        base64.b32decode(secret)
    except Exception:
        print("Error: invalid base32 secret", file=sys.stderr)
        return 1

    # Algorithm
    algo_input = input("Algorithm (SHA1/SHA256/SHA512) [SHA1]: ").strip().upper()
    if not algo_input:
        algorithm = Algorithm.SHA1
    else:
        try:
            algorithm = Algorithm(algo_input)
        except ValueError:
            print(f"Error: unsupported algorithm {algo_input}", file=sys.stderr)
            return 1

    # Digits
    digits_input = input("Digits (6/8) [6]: ").strip()
    if not digits_input:
        digits = 6
    else:
        try:
            digits = int(digits_input)
            if digits not in (6, 8):
                print("Error: digits must be 6 or 8", file=sys.stderr)
                return 1
        except ValueError:
            print("Error: digits must be a number", file=sys.stderr)
            return 1

    # Period
    period_input = input("Period in seconds [30]: ").strip()
    if not period_input:
        period = 30
    else:
        try:
            period = int(period_input)
            if period < 1:
                print("Error: period must be positive", file=sys.stderr)
                return 1
        except ValueError:
            print("Error: period must be a number", file=sys.stderr)
            return 1

    # Create entry
    entry = OTPEntry(
        name=name,
        issuer=issuer,
        secret=secret,
        otp_type=OTPType.TOTP,
        algorithm=algorithm,
        digits=digits,
        period=period
    )

    # Show summary
    print(f"\nAdd account '{name}'?")
    print(f"  Issuer: {issuer or '(none)'}")
    print(f"  Algorithm: {algorithm.value}")
    print(f"  Digits: {digits}")
    print(f"  Period: {period}s")
    print()

    response = input("Confirm [y/N]: ").strip().lower()
    if response != 'y':
        print("Add cancelled")
        return 0

    # Add to vault
    entries.append(entry)

    try:
        save_vault(entries, password)
    except Exception:
        print("Error: failed to save vault", file=sys.stderr)
        return 1

    print(f"Added '{name}'")
    return 0


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        prog='otp',
        description='Offline TOTP authenticator with encrypted vault'
    )
    parser.add_argument(
        '--version',
        action='version',
        version=f'%(prog)s {__version__}'
    )

    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # Import command
    import_parser = subparsers.add_parser('import', help='Import from Aegis export')
    import_parser.add_argument('file', help='Path to Aegis JSON export file')
    import_parser.add_argument(
        '--update',
        action='store_true',
        help='Refresh identity/parameters of existing accounts (matched by UUID)'
    )

    # List command
    list_parser = subparsers.add_parser('list', help='List all accounts')
    list_parser.add_argument('--live', '-l', action='store_true', help='Live refresh mode (default)')
    list_parser.add_argument('--no-live', action='store_true', help='Static mode (no refresh)')

    # Show command (also default when NAME is provided)
    show_parser = subparsers.add_parser('show', help='Show OTP for account')
    show_parser.add_argument('name', help='Account name or search term')
    show_parser.add_argument('--plain', action='store_true', help='Output code only')

    # Search command
    search_parser = subparsers.add_parser('search', help='Search accounts')
    search_parser.add_argument('query', help='Search query')

    # Remove command
    remove_parser = subparsers.add_parser('remove', help='Remove an account')
    remove_parser.add_argument('name', help='Account name')

    # Passwd command
    passwd_parser = subparsers.add_parser('passwd', help='Change vault password')

    # Add command
    add_parser = subparsers.add_parser('add', help='Add an account manually')

    # Parse arguments
    args = parser.parse_args()

    # Handle commands
    if args.command == 'import':
        return cmd_import(args)
    elif args.command == 'list':
        return cmd_list(args)
    elif args.command == 'show':
        return cmd_show(args)
    elif args.command == 'search':
        return cmd_search(args)
    elif args.command == 'remove':
        return cmd_remove(args)
    elif args.command == 'passwd':
        return cmd_passwd(args)
    elif args.command == 'add':
        return cmd_add(args)
    else:
        # Default: list all accounts in live mode
        return cmd_list(argparse.Namespace(live=True))


if __name__ == '__main__':
    sys.exit(main())
