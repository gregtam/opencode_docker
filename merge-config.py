#!/usr/bin/env python3
"""Merge a sandbox overlay into the seeded OpenCode config.

The container receives a read-only copy of the host config at /seed/config and
rsyncs it into the per-container config directory. This script then layers an
overlay on top of that copy so the sandbox runs with relaxed rules (and its own
CLI settings) while the host files stay untouched.

Invoked twice by the entrypoint:
  * sandbox.jsonc      -> opencode.jsonc / opencode.json (permissions, model)
  * cli-overlay.jsonc  -> cli.json (theme; created when the host has none)

Selection is by environment variable:
  OPENCODE_DOCKER_OVERLAY   overlay path
  OPENCODE_DOCKER_TARGETS   comma-separated target filenames
  OPENCODE_DOCKER_CREATE    "1" to create the first target when none exists

Merge semantics: top-level keys are replaced, not deep-merged. The permission
overlay only defines `permissions` and `policies`, but may also define `model`,
so the host's model setting will be overridden in the container.

Exit status is non-zero when a merge was attempted and failed; the caller can
decide whether to continue with the unmerged (restrictive) config.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "opencode"
)
OVERLAY = os.environ.get("OPENCODE_DOCKER_OVERLAY", "/seed/sandbox.jsonc")
TARGETS = tuple(
    name.strip()
    for name in os.environ.get(
        "OPENCODE_DOCKER_TARGETS", "opencode.jsonc,opencode.json"
    ).split(",")
    if name.strip()
)
CREATE = os.environ.get("OPENCODE_DOCKER_CREATE", "0") == "1"


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments while leaving string contents intact."""
    out: list[str] = []
    i, length = 0, len(text)
    in_string = False
    while i < length:
        char = text[i]
        if in_string:
            out.append(char)
            if char == "\\" and i + 1 < length:
                out.append(text[i + 1])
                i += 2
                continue
            if char == '"':
                in_string = False
            i += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            i += 1
            continue
        if char == "/" and i + 1 < length and text[i + 1] == "/":
            while i < length and text[i] != "\n":
                i += 1
            continue
        if char == "/" and i + 1 < length and text[i + 1] == "*":
            i += 2
            while i + 1 < length and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(char)
        i += 1
    return "".join(out)


def load_jsonc(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.loads(strip_jsonc(handle.read()))


def write_atomic(path: str, payload: dict) -> None:
    directory = os.path.dirname(path)
    handle = tempfile.NamedTemporaryFile(
        "w", dir=directory, delete=False, encoding="utf-8", prefix=".opencode-merge-"
    )
    try:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    finally:
        handle.close()
    os.chmod(handle.name, 0o644)
    os.replace(handle.name, path)


def main() -> int:
    if not os.path.exists(OVERLAY):
        return 0
    try:
        overlay = load_jsonc(OVERLAY)
    except (OSError, json.JSONDecodeError) as error:
        print(f"merge-config: cannot read overlay: {error}", file=sys.stderr)
        return 1

    merged_any = False
    for index, name in enumerate(TARGETS):
        target = os.path.join(CONFIG_DIR, name)
        if not os.path.exists(target):
            if not (CREATE and index == 0):
                continue
            base: dict = {}
        else:
            try:
                base = load_jsonc(target)
            except (OSError, json.JSONDecodeError) as error:
                print(f"merge-config: cannot read {name}: {error}", file=sys.stderr)
                return 1
        base.update(overlay)
        try:
            write_atomic(target, base)
        except OSError as error:
            print(f"merge-config: cannot write {name}: {error}", file=sys.stderr)
            return 1
        print(f"merge-config: applied overlay to {name}", file=sys.stderr)
        merged_any = True

    if not merged_any:
        print("merge-config: no base config found; nothing to merge", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
