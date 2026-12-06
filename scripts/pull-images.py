#!/usr/bin/env python3
"""Pull each unique image, reusing exact local pins and retrying transient registry errors."""
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PINNED = re.compile(r"@sha256:[0-9a-f]{64}$")
TRANSIENT = re.compile(
    r"retry-after|too many requests|toomanyrequests|rate[ -]?limit|\b429\b|"
    r"timeout|timed out|connection (?:reset|refused)|unexpected eof|"
    r"temporary failure in name resolution|no such host|request canceled|"
    r"context deadline exceeded|\b50[234]\b",
    re.I,
)


def run(args):
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True)


def pull(image, runner=run, sleep=time.sleep, attempts=6):
    # Only immutable references may use the local cache. Mutable tags always pull.
    if PINNED.search(image) and runner(["docker", "image", "inspect", image]).returncode == 0:
        return
    for attempt in range(attempts):
        result = runner(["docker", "pull", image])
        if result.returncode == 0:
            return
        diagnostic = result.stderr + "\n" + result.stdout
        if not TRANSIENT.search(diagnostic) or attempt + 1 == attempts:
            # Docker pull diagnostics contain registry errors, not .env content.
            print(diagnostic.strip(), file=sys.stderr)
            raise RuntimeError(f"Could not pull image: {image}")
        delay = min(120, 10 * 2 ** attempt)
        print(f"Temporary registry failure for {image}; retry in {delay}s.", file=sys.stderr)
        sleep(delay)


def main():
    model = run(["bash", "scripts/compose.sh", "--profile", "bootstrap", "config", "--images"])
    if model.returncode:
        print("Could not resolve Compose images.", file=sys.stderr)
        return 1
    images = sorted(set(model.stdout.split()))
    if not images:
        print("Compose returned no images.", file=sys.stderr)
        return 1
    try:
        for image in images:
            pull(image)
    except (OSError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
