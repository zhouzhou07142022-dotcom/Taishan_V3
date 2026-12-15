#!/usr/bin/env python3
"""Restore verified D10 local resources without overwriting conflicts."""

from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import stat
import zipfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_target(root, name):

    relative = PurePosixPath(name)

    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not relative.parts
        or relative.parts[0] != "local_resources"
        or relative.as_posix() != name
        or chr(92) in name
    ):
        raise RuntimeError(f"Unsafe archive path: {name}")

    current = root

    for part in relative.parts:

        current = current / part

        if current.is_symlink():
            raise RuntimeError(f"Symlink prohibited: {current}")

    if not current.resolve().is_relative_to(root):
        raise RuntimeError(f"Path escapes project: {name}")

    return current


def restore(archive, project, profile):

    root = Path(project).resolve()

    if not (root / "package.json").is_file():
        raise RuntimeError("Project package.json missing")

    plan = json.loads(
        (
            root / "docs/handover/C/C_D10_RECOVERY_PLAN.json"
        ).read_text(encoding="utf-8")
    )

    expected = {
        item["path"]: item
        for item in plan["resource_profiles"][profile]["files"]
    }

    payload = {}

    with zipfile.ZipFile(archive) as z:

        names = z.namelist()

        if len(names) != len(set(names)):
            raise RuntimeError("Duplicate archive entries")

        required = set(expected) | {"RESOURCE_MANIFEST.json"}

        if set(names) != required:
            raise RuntimeError("Archive file inventory mismatch")

        manifest_info = z.getinfo("RESOURCE_MANIFEST.json")

        if manifest_info.file_size > 1000000:
            raise RuntimeError("Manifest size exceeds limit")

        manifest = json.loads(z.read("RESOURCE_MANIFEST.json"))

        if manifest["profile"] != profile:
            raise RuntimeError("Wrong recovery profile")

        if manifest["files"] != plan["resource_profiles"][profile]["files"]:
            raise RuntimeError("Manifest does not match project recovery plan")

        for name, item in expected.items():

            info = z.getinfo(name)

            mode = info.external_attr >> 16

            if info.is_dir() or stat.S_ISLNK(mode):
                raise RuntimeError(f"Invalid archive entry: {name}")

            if info.file_size != item["bytes"]:
                raise RuntimeError(f"File size mismatch: {name}")

            data = z.read(name)

            if sha(data) != item["sha256"]:
                raise RuntimeError(f"SHA256 mismatch: {name}")

            target = safe_target(root, name)

            if target.exists():

                if not target.is_file():
                    raise RuntimeError(f"Invalid destination: {target}")

                if sha(target.read_bytes()) != item["sha256"]:
                    raise RuntimeError(f"Existing file conflicts: {target}")

            payload[name] = data

    # All resources and destinations are checked before writing.

    for name, data in payload.items():

        target = safe_target(root, name)

        target.parent.mkdir(parents=True, exist_ok=True)

        if not target.exists():

            with target.open("xb") as f:
                f.write(data)

        if sha(target.read_bytes()) != expected[name]["sha256"]:
            raise RuntimeError(f"Restored file verification failed: {name}")

        print("RESTORED/VERIFIED:", name)

    print(f"RESOURCE RESTORE {profile}: PASS")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("archive")

    parser.add_argument("--project", default=".")

    parser.add_argument("--profile", choices=["R1", "R2"], required=True)

    args = parser.parse_args()

    restore(args.archive, args.project, args.profile)
