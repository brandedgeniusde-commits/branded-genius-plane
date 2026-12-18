# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Store Plane's production credentials in apps/api/.env.production without showing them.

    cd apps/api
    uv run python bin/setup_credentials.py            # or: --env-file path/to/file

Asks, with hidden input, for:
  - the application database password   (role plane_app)       -> DB_PASSWORD
  - the migration database password     (role plane_migrator)  -> MIGRATION_DB_PASSWORD
  - Supabase Storage S3 access key ID and secret (optional)    -> AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY
  - a Supabase secret key (optional; Plane does not need one)  -> SUPABASE_SECRET_KEY

Press Enter to keep the current value. Generates SECRET_KEY, LIVE_SERVER_SECRET_KEY and
TASK_QUEUE_SECRET (64 random bytes each) only if they are empty. Nothing secret is
printed; the file is written atomically and readable by the owner only where the
filesystem supports it. The file is git-ignored.
"""

import argparse
import getpass
import os
import secrets
import sys

API_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, API_DIR)

from plane.utils.env_file import read_env_file, update_env_file  # noqa: E402

PROMPTS = (
    ("DB_PASSWORD", "Application database password (plane_app)", True),
    ("MIGRATION_DB_PASSWORD", "Migration database password (plane_migrator)", True),
    ("AWS_ACCESS_KEY_ID", "Supabase Storage S3 access key ID (optional)", False),
    ("AWS_SECRET_ACCESS_KEY", "Supabase Storage S3 secret access key (optional)", False),
    ("SUPABASE_SECRET_KEY", "Supabase secret key (optional, not used by Plane)", False),
)
GENERATED = ("SECRET_KEY", "LIVE_SERVER_SECRET_KEY", "TASK_QUEUE_SECRET")


def ask(label, current, required):
    state = "set" if current else "empty"
    hint = "Enter keeps it" if current else ("required" if required else "Enter skips")
    while True:
        value = getpass.getpass(f"{label} [currently {state}; {hint}]: ")
        if value:
            confirm = getpass.getpass("  Repeat to confirm: ")
            if value != confirm:
                print("  The two entries differ; try again.")
                continue
            if value != value.strip():
                print("  Leading or trailing spaces are not allowed; try again.")
                continue
            return value
        if current or not required:
            return None
        print("  This value is required.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--env-file", default=os.path.join(API_DIR, ".env.production"))
    args = parser.parse_args()

    if not sys.stdin.isatty():
        sys.exit("Run this in an interactive terminal: it reads passwords with hidden input.")

    path = os.path.abspath(args.env_file)
    current = read_env_file(path)
    print(f"Updating {path}")

    updates = {}
    for key, label, required in PROMPTS:
        value = ask(label, current.get(key, ""), required)
        if value is not None:
            updates[key] = value

    for key in GENERATED:
        if not current.get(key) and key not in updates:
            updates[key] = secrets.token_urlsafe(64)

    if updates:
        update_env_file(path, updates)
    for key, *_ in PROMPTS:
        status = "updated" if key in updates else ("unchanged" if current.get(key) else "empty")
        print(f"  {key}: {status}")
    for key in GENERATED:
        print(f"  {key}: {'generated' if key in updates else 'kept'}")
    print("Done. Next: uv run python bin/check_database.py")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled; nothing was written.")
