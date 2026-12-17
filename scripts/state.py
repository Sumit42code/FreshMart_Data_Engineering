"""Persist only synthetic demo state on an isolated Git branch, using fast-forward pushes."""
import argparse
import io
import os
import subprocess
import tarfile
import tempfile
from pathlib import Path

BRANCH = "freshmart-demo-state"
ALLOWED = {"raw", "raw_api", "api_manifests", "incoming", "source_verified", "corrections",
           "approved_corrections", "policies", "reports", "exports", "warehouse.sqlite"}


def git(*args, data=None, env=None):
    result = subprocess.run(["git", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    if result.returncode:
        raise RuntimeError("Git state operation failed: " + args[0])
    return result.stdout


def restore(workspace, marker):
    if workspace.exists() and any(workspace.iterdir()):
        raise RuntimeError("Restore requires an empty workspace")
    workspace.mkdir(parents=True, exist_ok=True)
    found = git("ls-remote", "--heads", "origin", "refs/heads/" + BRANCH).decode().strip()
    if not found:
        marker.write_text("")
        print("No prior demo state; starting the synthetic baseline")
        return
    git("fetch", "--no-tags", "origin", "refs/heads/" + BRANCH)
    head = git("rev-parse", "FETCH_HEAD").decode().strip()
    archive = git("archive", "--format=tar", head, "state/")
    total = 0
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for item in tar:
            parts = Path(item.name).parts
            if not parts or parts[0] != "state" or ".." in parts or item.issym() or item.islnk():
                raise RuntimeError("Unsafe state archive entry")
            if len(parts) == 1:
                continue
            if parts[1] not in ALLOWED or not (item.isdir() or item.isfile()):
                raise RuntimeError("Unexpected state archive content")
            path = workspace.joinpath(*parts[1:])
            if item.isdir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            total += item.size
            if item.size > 100_000_000 or total > 500_000_000:
                raise RuntimeError("Demo state exceeds size limit; migrate to hosted PostgreSQL")
            path.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(item) as source, path.open("wb") as target:
                target.write(source.read())
    marker.write_text(head)
    print("Restored synthetic state")


def save(workspace, marker):
    if not marker.is_file():
        raise RuntimeError("State marker missing; restore must run before save")
    parent = marker.read_text().strip()
    with tempfile.TemporaryDirectory() as temp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(temp) / "index"),
                   GIT_AUTHOR_NAME="FreshMart demo", GIT_AUTHOR_EMAIL="freshmart@users.noreply.github.com",
                   GIT_COMMITTER_NAME="FreshMart demo", GIT_COMMITTER_EMAIL="freshmart@users.noreply.github.com")
        git("read-tree", "--empty", env=env)
        entries = []
        for path in sorted(workspace.rglob("*")):
            relative = path.relative_to(workspace)
            if path.is_symlink():
                raise RuntimeError("State contains a symbolic link")
            if not path.is_file() or relative.parts[0] not in ALLOWED:
                continue
            digest = git("hash-object", "-w", "--stdin", data=path.read_bytes()).decode().strip()
            entries.append(f"100644 {digest}\tstate/{relative.as_posix()}\0".encode())
        if not entries:
            print("No state to save")
            return
        git("update-index", "-z", "--index-info", data=b"".join(entries), env=env)
        tree = git("write-tree", env=env).decode().strip()
        if parent and git("rev-parse", parent + "^{tree}").decode().strip() == tree:
            print("State unchanged")
            return
        args = ["commit-tree", tree] + (["-p", parent] if parent else [])
        commit = git(*args, data=b"Persist synthetic FreshMart run state\n", env=env).decode().strip()
        # Normal push refuses a concurrent update; no force, no rewrite of user branches.
        git("push", "origin", commit + ":refs/heads/" + BRANCH)
        marker.write_text(commit)
        print("Saved synthetic state")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["restore", "save"])
    p.add_argument("--workspace", type=Path, default=Path("workspace"))
    p.add_argument("--marker", type=Path, default=Path(".state-head"))
    a = p.parse_args()
    try:
        (restore if a.action == "restore" else save)(a.workspace.resolve(), a.marker.resolve())
    except RuntimeError as error:
        p.exit(1, str(error) + "\n")
