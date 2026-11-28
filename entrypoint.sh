#!/usr/bin/env bash
# Prepare the sandbox home from read-only host seeds, then exec the command.
#
# Session data lives in the shared home volume, exactly like
# ~/.local/share/opencode on the Mac. Config, state and cache deliberately do
# not: they are per-container (tmpfs), so several sandboxes can start at the
# same time without rewriting each other's config or inheriting a dead service
# registration.
set -euo pipefail

: "${HOME:=/home/oc}"
: "${XDG_CONFIG_HOME:=$HOME/.config}"
: "${XDG_DATA_HOME:=$HOME/.local/share}"
: "${XDG_STATE_HOME:=$HOME/.local/state}"
: "${XDG_CACHE_HOME:=$HOME/.cache}"

mkdir -p \
  "$XDG_CONFIG_HOME/opencode" \
  "$XDG_DATA_HOME/opencode" \
  "$XDG_STATE_HOME" \
  "$XDG_CACHE_HOME" 2>/dev/null || true

# Host OpenCode config (read-only seed) -> this container's config copy.
# Runtime artifacts (plugin node_modules, service registration) are excluded:
# they are per-container and would only be stale.
if [ -d /seed/config ]; then
  rsync -a --delete \
    --exclude node_modules \
    --exclude service.json \
    --exclude '*.pty-handoff' \
    /seed/config/ "$XDG_CONFIG_HOME/opencode/"
fi

# Sandbox-only permission overlay. The host config above stays restrictive on
# the Mac; only this container copy gets the relaxed rules. A failed merge
# leaves the restrictive config in place, which is the safe direction.
if [ -f /seed/sandbox.jsonc ]; then
  python3 /opt/opencode_docker/merge-config.py \
    || printf 'opencode_docker: overlay merge failed; keeping seeded config\n' >&2
fi

# Sandbox-only CLI settings overlay (theme). Merged into cli.json after the
# host copy, so the sandbox theme differs without editing the host file. The
# target is created when the host has no cli.json.
if [ -f /seed/cli-overlay.jsonc ]; then
  OPENCODE_DOCKER_OVERLAY=/seed/cli-overlay.jsonc \
  OPENCODE_DOCKER_TARGETS=cli.json \
  OPENCODE_DOCKER_CREATE=1 \
    python3 /opt/opencode_docker/merge-config.py \
    || printf 'opencode_docker: CLI overlay merge failed; keeping seeded cli.json\n' >&2
fi

# Sandbox-specific instructions live alongside the user's global AGENTS.md.
if [ -f /opt/opencode_docker/container-notes.md ]; then
  cat /opt/opencode_docker/container-notes.md >> "$XDG_CONFIG_HOME/opencode/AGENTS.md"
fi

# Credentials and git identity: copied, never mounted writable. Written to a
# temporary file and renamed so a concurrent launch never observes a partial
# file in the shared volume.
install_seed() {
  local src="$1" dest="$2" mode="$3" tmp
  mkdir -p "$(dirname "$dest")"
  tmp="$(mktemp "${dest}.XXXXXX")"
  cp "$src" "$tmp"
  chmod "$mode" "$tmp"
  mv -f "$tmp" "$dest"
}

if [ -f /seed/auth.json ]; then
  install_seed /seed/auth.json "$XDG_DATA_HOME/opencode/auth.json" 600
fi

if [ -f /seed/gitconfig ]; then
  install_seed /seed/gitconfig "$HOME/.gitconfig" 644
fi

exec "$@"
