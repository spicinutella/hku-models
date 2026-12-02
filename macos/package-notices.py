"""Collect original CPython and wheel license texts alongside the frozen engine."""
import importlib.metadata
import platform
import shutil
import sys
from pathlib import Path


def collect(destination, runtime_licenses):
    # Astral's full CPython archive supplies notices for its statically linked dependencies.
    shutil.copytree(runtime_licenses, destination / "CPython")
    index = [f"CPython {platform.python_version()} (python-build-standalone 20261201)",
             "See CPython/ for Python and its compiled library notices.", "",
             "Python dependency and packaging tool licenses:", ""]
    for package in sorted(importlib.metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = package.metadata["Name"]
        if name.lower() == "pip":
            continue  # The installer manages the build environment and is excluded from the app.
        notices = []
        for file in package.files or ():
            # Both legacy .dist-info/LICENSE and modern .dist-info/licenses trees are in use.
            if not file.parts[0].endswith(".dist-info"):
                continue
            relative = Path(*file.parts[1:])
            if relative.parts[0] == "licenses":
                relative = Path(*relative.parts[1:])
            elif not file.name.lower().startswith(("license", "copying", "notice", "copyright")):
                continue
            target = destination / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(package.locate_file(file), target)
            notices.append(target)
        if not notices:
            raise SystemExit(f"No upstream license files found for {name}")
        index.append(f"{name} {package.version} — {name}/")
    (destination / "INDEX.txt").write_text("\n".join(index) + "\n", encoding="utf-8")


if __name__ == "__main__":
    collect(Path(sys.argv[1]), Path(sys.argv[2]))
