#!/usr/bin/env python3
"""Plan migration of existing local media directories without copying or changing ownership."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import os

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("downloads", "movies", "tv"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--apply", action="store_true", help="Write a new .env only; never overwrite an existing one")
    args = p.parse_args()
    paths = {key: getattr(args, key).resolve(strict=True) for key in ("downloads", "movies", "tv")}
    if not all(path.is_dir() for path in paths.values()):
        p.error("Each media path must be an existing directory.")
    for i, first in enumerate(paths.values()):
        for second in list(paths.values())[i+1:]:
            if first == second or first in second.parents or second in first.parents:
                p.error("Media directories must not overlap.")
    updates = {"STORAGE_MODE":"split", **{key.upper()+"_PATH":str(value) for key,value in paths.items()}}
    for key, value in updates.items():
        print(f"{key}={value}")
    print("This plan does not move media, import third-party databases, or modify existing ownership.")
    if not args.apply:
        return
    target = ROOT / ".env"
    if target.exists() or target.is_symlink():
        raise SystemExit("Existing .env preserved. Back up your existing installation and edit it manually.")
    import secrets
    updates["STACK_ADMIN_PASSWORD"] = secrets.token_hex(32)
    data = "\n".join(f"{line.split('=', 1)[0]}={updates[line.split('=', 1)[0]]}"
                     if line.split('=', 1)[0] in updates else line
                     for line in (ROOT / ".env.example").read_text().splitlines()) + "\n"
    fd, name = tempfile.mkstemp(prefix=".migration-", dir=ROOT)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(data)
        subprocess.run(["bash", str(ROOT/"scripts/validate-env.sh"), name], check=True)
        os.link(name, target)
    finally:
        Path(name).unlink(missing_ok=True)
    print("New private .env created. Review PUID/PGID and run deploy when ready.")


if __name__ == "__main__":
    main()
