# opencode_docker

Run OpenCode inside a Docker sandbox. The directory you launch it from is
mounted at its **real host path** and is the only host path the container can
see. Because the working directory matches the Mac, OpenCode keys sessions by
folder exactly as the native binary does.

```
~/Documents/Programming/opencode_docker/
├── Dockerfile          image: Debian + Miniconda + Node 22 + OpenCode 2.1.4
├── environment.yml     Python packages baked into the base conda env
├── entrypoint.sh       copies config, credentials and git identity in
├── gitignore-masks.py  lists the paths your .gitignore rules hide
├── container-notes.md  sandbox instructions appended to the copied AGENTS.md
├── opencode_docker     launcher (symlinked into ~/.local/bin)
└── README.md
```

## Usage

```sh
cd ~/Documents/Programming/<project>
opencode_docker                    # TUI
opencode_docker -c                 # continue the last session in this folder
opencode_docker run "..."          # one-shot
OPENCODE_DOCKER_READONLY=1 opencode_docker
opencode_docker shell              # bash in this folder's sandbox
opencode_docker rebuild            # after editing Dockerfile/environment.yml
```

`opencode_docker shell` attaches to the container already running for this
folder if there is one, so you get a shell in the same sandbox instead of a
second container editing the same files.

Published ports are opt-in:

```sh
OPENCODE_DOCKER_PORTS=8000 opencode_docker
# then: python manage.py runserver 0.0.0.0:8000
```

## Ignored files

Whatever your `.gitignore` rules hide is hidden from the sandbox too. Before
mounting, the launcher asks git which paths it ignores — `.gitignore` files at
every level, negations, `.git/info/exclude` and your global excludes — and
covers each top-most ignored file or directory with an empty read-only
placeholder. Inside the sandbox:

```sh
cat .env            # empty, the real file never reaches the container
ls node_modules     # empty
echo hi > new.py    # still works, and the file lands on the Mac
```

The project itself is mounted whole, so every directory stays writable and new
files persist. Mounting *only* the non-ignored files is not an option: a
directory that also contains an ignored file would then exist only in the
container's read-only root, and creating a file next to it would fail.

Consequences worth knowing:

- ignored paths still appear in `ls`, but as empty files or empty directories;
- `node_modules` and `.venv` are the exception: their dependency volumes are
  mounted at those paths, so a Linux install there stays usable;
- files that are tracked in git are never hidden, even if a pattern matches
  them;
- a workspace that is not a repository itself (the umbrella folder) still gets
  the rules of each repository nested inside it.

Turn the masking off when you need the ignored files in the sandbox:

```sh
OPENCODE_DOCKER_MASK_IGNORED=0 opencode_docker
```

The same paths are listed, without mounting anything, by:

```sh
python3 ~/Documents/Programming/opencode_docker/gitignore-masks.py .
```

## Several folders at once

Nothing stops you from running a second sandbox while the first is open:

```sh
cd ~/Documents/Programming/business_mining && opencode_docker   # terminal 1
cd ~/Documents/Programming/django_test      && opencode_docker   # terminal 2
```

Both use the same session volume, the same way several `opencode` processes
share `~/.local/share/opencode` on the Mac:

- sessions are keyed by the real folder, so `-c` in one window never resumes
  the other folder's session;
- the session list can show sessions from other folders, as it does natively;
- two windows on the *same* folder share one session store, as they would
  natively;
- each container keeps its config, state and cache on its own tmpfs, so
  simultaneous launches cannot rewrite each other's config.

Session history lives in the `opencode_docker-home` volume and is separate from
the Mac's `~/.local/share/opencode`. The two histories do not merge.

## Running from an umbrella folder

`~/Documents/Programming` (and only that exact path) can be used as a
workspace, which exposes all 26 projects beneath it:

```sh
cd ~/Documents/Programming
opencode_docker
```

`~/Documents` itself is still refused. Things that differ from a single
project:

- **Slower.** The folder holds roughly 2.5 GB and 38k files, including 7
  nested git repositories. Startup and code search are noticeably heavier.
- **No undo at the root.** OpenCode snapshots need a git repository and
  `Programming` is not one; the nested repositories keep working normally.
  Run `git init` there if you want undo for the root.
- **The tooling is read-only.** `opencode_docker/` lives inside the workspace,
  so it is overlaid read-only inside the sandbox; a session cannot rewrite the
  Dockerfile or this launcher. Start with `OPENCODE_DOCKER_EXPOSE_TOOLING=1`
  when you deliberately want to edit the tooling from inside a session.
- **Root-level dependencies are safe.** `.venv` and `node_modules` at the
  workspace root are backed by container volumes, so Linux installs never land
  in the host folder. Docker creates both directories at the root on the first
  launch; on the Mac they stay empty.
- **Subproject environments are hidden.** A macOS `.venv` or `node_modules`
  inside a subproject matches that project's `.gitignore`, so it is masked
  read-only and empty in the sandbox rather than exposed. Root-level ones are
  backed by container volumes.
- **Bigger blast radius.** One stray `rm -rf` at the root can hit every
  project. `OPENCODE_DOCKER_READONLY=1` mounts everything read-only.

## What is isolated

| Path | Access |
|---|---|
| current project | read-write at its real host path (read-only with `OPENCODE_DOCKER_READONLY=1`) |
| paths your `.gitignore` rules hide | empty read-only placeholders (`OPENCODE_DOCKER_MASK_IGNORED=0` disables) |
| `opencode_docker/` inside that project | read-only (writable with `OPENCODE_DOCKER_EXPOSE_TOOLING=1`) |
| `~/.config/opencode` | read-only seed, copied into per-container tmpfs |
| `~/.local/share/opencode/auth.json` | read-only seed, copied inside |
| `~/.gitconfig` | read-only seed, copied inside |
| everything else on the Mac | not mounted |

The container runs read-only (`--read-only` root, `--cap-drop ALL`,
`no-new-privileges`, no Docker socket, no SSH keys). Sessions, undo snapshots
and the sandbox home live in the `opencode_docker-home` volume.

## Good to know

- Files inside the project are real; use git, `/undo`, and the read-only mode.
- Add Python packages to `environment.yml`, then `opencode_docker rebuild`.
  Runtime `pip install` is not persistent.
- `.venv` and `node_modules` are per-project volumes: Linux dependencies never
  touch the macOS copies. A project with no dependency markers gets no volume,
  so a `.venv` created there would land on the Mac.
- Commits work; pushes do not (no credentials/SSH keys in the sandbox).
- Config edits made inside a sandbox are discarded when it exits; edit the host
  copies instead.

## Cleanup

```sh
docker volume rm opencode_docker-home
docker volume ls --filter name=opencode_docker- -q | while read -r v; do docker volume rm "$v"; done
docker rmi opencode_docker
rm -f ~/.local/bin/opencode_docker
```
