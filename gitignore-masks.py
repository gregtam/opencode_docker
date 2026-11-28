#!/usr/bin/env python3
"""Report the paths inside a project directory that git ignores.

Usage: gitignore-masks.py PROJECT_DIR

Writes NUL-separated records to stdout, two fields per ignored path:

    "d" NUL "rel/path" NUL        a directory git ignores
    "f" NUL "rel/path" NUL        a file (or symlink) git ignores

Paths are relative to PROJECT_DIR, carry no leading "./" and no trailing
slash, and only the top-most ignored entry of a subtree is reported: if a
directory is ignored, its children are omitted.

Ignore rules are read the way git reads them, so nested .gitignore files,
negations and excludes files all behave as they do for the repository. A
directory that is not inside a work tree is checked against the same rules
using a throwaway git directory, and each repository nested below it is asked
separately, so a folder holding several projects masks all of their ignored
files. Files tracked by a repository are never reported: they are part of the
commit even if a pattern matches them.

Nothing is printed when there is no git binary, the directory holds no ignore
rules, or git cannot read it. Exit status is always 0 so the launcher can keep
going with the project mounted as-is.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

# One shared shape for every `git ls-files` call. `--directory` collapses an
# ignored subtree to a single entry, so masking it also hides its contents.
LS_IGNORED = (
    "ls-files",
    "-z",
    "--others",
    "--ignored",
    "--exclude-standard",
    "--directory",
    "--",
    ".",
)


def run_git(*args: str, cwd: str | None = None) -> tuple[int, bytes]:
    """Run git and return its exit status and raw stdout."""
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return 1, b""
    return proc.returncode, proc.stdout


def split_nul(data: bytes) -> list[str]:
    """Split NUL-terminated git path output into decoded paths."""
    return [os.fsdecode(item) for item in data.split(b"\0") if item]


def inside_work_tree(project: str) -> bool:
    """Whether project is inside a git work tree."""
    status, out = run_git("-C", project, "rev-parse", "--is-inside-work-tree")
    return status == 0 and out.strip() == b"true"


def ignored_untracked(project: str) -> list[str]:
    """Ignored, untracked paths of the repository containing project."""
    status, out = run_git("-C", project, *LS_IGNORED)
    return split_nul(out) if status == 0 else []


def ignored_without_repo(project: str) -> list[str]:
    """Ignored paths of a directory that is not a work tree.

    A bare, empty git directory borrowed as GIT_DIR plus --work-tree makes git
    apply the folder's .gitignore files without needing a repository of its
    own.
    """
    git_dir = tempfile.mkdtemp(prefix="opencode_docker-git.")
    try:
        status, _ = run_git("init", "-q", "--bare", git_dir)
        if status != 0:
            return []
        status, out = run_git(
            f"--git-dir={git_dir}",
            f"--work-tree={project}",
            *LS_IGNORED,
            cwd=project,
        )
        return split_nul(out) if status == 0 else []
    finally:
        shutil.rmtree(git_dir, ignore_errors=True)


def nested_repo_roots(project: str) -> list[str]:
    """Work tree roots of the repositories nested inside project."""
    roots: list[str] = []
    for dirpath, dirnames, filenames in os.walk(project):
        if ".git" in dirnames or ".git" in filenames:
            roots.append(dirpath)
            dirnames[:] = []  # one root per repository is enough
    return roots


def ignored_in_nested_repos(project: str) -> list[str]:
    """Ignored paths of every repository nested inside project.

    The borrowed-git-dir pass stops at a nested repository, so each one is
    asked separately; paths come back relative to project.
    """
    found: list[str] = []
    for root in nested_repo_roots(project):
        prefix = os.path.relpath(root, project)
        for path in ignored_untracked(root):
            rel = path if prefix == "." else os.path.join(prefix, path)
            found.append(rel)
    return found


def top_most(paths: list[str]) -> list[str]:
    """Drop paths that live inside another path of the same list."""
    kept: list[str] = []
    seen: set[str] = set()
    for path in sorted(paths, key=lambda item: item.count(os.sep)):
        rel = os.path.normpath(path.rstrip("/"))
        if rel in ("", "."):
            continue
        parent = os.path.dirname(rel)
        covered = False
        while parent not in ("", "."):
            if parent in seen:
                covered = True
                break
            parent = os.path.dirname(parent)
        if covered or rel in seen:
            continue
        seen.add(rel)
        kept.append(rel)
    return kept


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: gitignore-masks.py PROJECT_DIR\n")
        return 2
    if not shutil.which("git"):
        return 0

    project = os.path.abspath(argv[1])
    if not os.path.isdir(project):
        return 0

    if inside_work_tree(project):
        candidates = ignored_untracked(project)
    else:
        # Neither a repository: apply the folder's own ignore rules, then the
        # rules of each repository nested below it.
        candidates = ignored_without_repo(project)
        candidates += ignored_in_nested_repos(project)

    records: list[tuple[str, str]] = []
    for rel in top_most(candidates):
        full = os.path.join(project, rel)
        kind = "d" if os.path.isdir(full) else "f"
        records.append((kind, rel))

    out = sys.stdout
    for kind, rel in records:
        out.write(f"{kind}\0{rel}\0")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
