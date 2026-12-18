# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Read and update KEY=VALUE env files (the format Docker Compose and python-dotenv read)
without Django, for the credential setup and database check scripts.

Updates keep every other line, comment and the order of the file. Values that are not
plain words are written in single quotes (or double quotes with escapes when they contain
a single quote), so passwords with any characters round-trip.
"""

import os
import re
import tempfile

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
_PLAIN = re.compile(r"^[A-Za-z0-9_./:@,+=-]*$")


def _unquote(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1]
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), raw[1:-1])
    # Unquoted: an inline comment starts at " #".
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def quote_value(value):
    if _PLAIN.match(value):
        return value
    if "'" not in value and "\n" not in value:
        return f"'{value}'"
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def read_env_file(path):
    """The file's variables as a dict ({} if the file does not exist)."""
    values = {}
    if not os.path.exists(path):
        return values
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            match = _LINE.match(line.rstrip("\n"))
            if match and not line.lstrip().startswith("#"):
                values[match.group(1)] = _unquote(match.group(2))
    return values


def update_env_file(path, updates):
    """Set the given variables in place (appending missing ones) and write atomically."""
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    remaining = dict(updates)
    for index, line in enumerate(lines):
        match = _LINE.match(line)
        if match and not line.lstrip().startswith("#") and match.group(1) in remaining:
            key = match.group(1)
            lines[index] = f"{key}={quote_value(remaining.pop(key))}"
    if remaining:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(f"{key}={quote_value(value)}" for key, value in remaining.items())

    directory = os.path.dirname(os.path.abspath(path))
    fd, temporary = tempfile.mkstemp(prefix=".env.", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.remove(temporary)
        raise
