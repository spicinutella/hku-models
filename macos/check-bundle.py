"""Check the architecture, deployment target and portability of the staged app."""
import plistlib
import re
import subprocess
import sys
from pathlib import Path


def version(text):
    # macOS load commands can express the same version as 14, 14.0 or 14.0.0.
    return tuple((list(map(int, text.split("."))) + [0, 0])[:3])


def check(bundle, project):
    contents = bundle / "Contents"
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    minimum = version(info["LSMinimumSystemVersion"])
    if "HKUProjectRoot" in info:
        raise SystemExit("App metadata contains a project path.")
    native = 0
    for path in contents.rglob("*"):
        if path.is_symlink():
            if not path.resolve(strict=True).is_relative_to(bundle):
                raise SystemExit(f"External symlink: {path}")
            continue
        if not path.is_file():
            continue
        data = path.read_bytes()
        if project.as_posix().encode() in data:
            raise SystemExit(f"Build source path found in {path}")
        # Darwin Mach-O and universal headers, independent of extension or file mode.
        if data[:4].hex() not in {"feedface", "feedfacf", "cefaedfe", "cffaedfe",
                                 "cafebabe", "cafebabf", "bebafeca", "bfbafeca"}:
            continue
        native += 1
        subprocess.run(["/usr/bin/lipo", "-verify_arch", "arm64", path], check=True)
        commands = subprocess.check_output(["/usr/bin/otool", "-arch", "arm64", "-l", path], text=True)
        for command in commands.split("Load command ")[1:]:
            if "cmd LC_BUILD_VERSION" in command or "cmd LC_VERSION_MIN_MACOSX" in command:
                required = re.search(r"^\s*(?:minos|version) (\d+(?:\.\d+)*)", command, re.MULTILINE)
                if required and version(required[1]) > minimum:
                    raise SystemExit(f"{path.name} requires macOS {required[1]}, above the app minimum.")
            # Check load paths and rpaths, including optional and re-exported libraries.
            dependency = re.search(r"^\s*(?:name|path) (.+?) \(offset \d+\)", command, re.MULTILINE)
            if dependency and not dependency[1].startswith(("/System/Library/", "/usr/lib/", "@rpath/",
                                                            "@loader_path/", "@executable_path/")):
                raise SystemExit(f"Unexpected native load path in {path.name}: {dependency[1]}")
    print(f"Verified {native} Apple Silicon native files for macOS {info['LSMinimumSystemVersion']}+.")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
