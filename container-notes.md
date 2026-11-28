
---

## This session is running inside the OpenCode Docker sandbox

- The project is mounted at its **real host path**, which is also the working
  directory. `pwd` therefore prints the same path the user sees on the Mac, and
  sessions are keyed by that path exactly as with native `opencode`.
- That project is the **only** host directory you can see. Sibling projects and
  the rest of `/Users/greg` are not mounted, so do not try to reach them.
- Paths matched by the workspace's `.gitignore` rules are **masked**: they show
  up as empty files or empty directories and are read-only. That is deliberate,
  not data loss. Do not recreate, delete or install into them; if a task really
  needs one of those paths, ask the user to relaunch with
  `OPENCODE_DOCKER_MASK_IGNORED=0`.
- The workspace may contain several sibling projects (for example when it is
  `~/Documents/Programming`). They are independent: changes to one are not
  changes to another, and there may be no git repository at the root.
- If the workspace contains an `opencode_docker/` directory, it is mounted
  **read-only** on purpose: do not edit that tooling unless the user explicitly
  asked for it in this session. Read it to understand how the sandbox is built.
- Other sandboxes may be running at the same time, in other folders or in this
  one. They share one session store, just like several `opencode` processes on
  the Mac share `~/.local/share/opencode`. Do not assume you are the only
  writer of the project or of session data.
- Create Python or Node dependencies only at the workspace root (`.venv`,
  `node_modules`); those paths are backed by container volumes. An existing
  `.venv` or `node_modules` inside a subproject was built on the Mac — leave it
  alone, do not install into it. If the workspace has no dependency markers at
  all, there is no volume backing `.venv`, so creating one writes Linux binaries
  into the Mac folder; ask the user first.
- The container root filesystem is read-only. Writable locations are the
  project directory, `/home/oc`, and `/tmp`.
- Python is the Miniconda base environment (`python` 3.12, `conda`, `pip`).
  System-wide installs will fail by design. Use a project environment
  (`uv venv`, `python -m venv .venv`, `uv sync`, `npm install`).
- `~/.config/opencode`, `AGENTS.md`, credentials and `.gitconfig` were copied
  in at startup. Config lives on a per-container tmpfs, so changes made to it
  here are discarded on the next launch; ask the user to edit the host copies
  instead. Session history, by contrast, is stored in the shared sandbox volume
  and survives restarts.
- Permissions are relaxed **inside this container**: most commands run without
  approval, because the container is the boundary. Deleting files under the
  workspace is allowed. `git push` and anything targeting `/home/oc` are denied.
  Do not treat the relaxed rules as license to do destructive work; they exist
  so routine commands do not prompt.
- Git commits work. Pushing does not: there are no SSH keys or stored
  credentials inside the sandbox.
- `localhost` refers to this container, not the Mac. If the user mentions a
  service on the host, try `host.docker.internal`.
- Do not attempt `sudo`, do not install package managers, and do not mount or
  access anything outside the mounted project.
