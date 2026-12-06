"""Capture image IDs of existing containers, preserving exact local rollback images."""
import json
import subprocess
import sys
from pathlib import Path


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def main():
    compose_path, stamp = Path(sys.argv[1]), sys.argv[2]
    model = json.loads(compose_path.read_text())
    for name, service in model["services"].items():
        container = service.get("container_name")
        if name == "bootstrap":
            image_id = docker("inspect", "--type", "container", "--format", "{{.Image}}", "jelly-deluge-init")
        else:
            # Refuse to fabricate a rollback for an uninstalled service.
            image_id = docker("inspect", "--type", "container", "--format", "{{.Image}}", container)
        tag = f"jelly-stack-rollback/{name}:{stamp}"
        subprocess.run(["docker", "image", "tag", image_id, tag], check=True)
        service["image"] = tag
        service["pull_policy"] = "never"
    compose_path.write_text(json.dumps(model, indent=2) + "\n")


if __name__ == "__main__":
    main()
