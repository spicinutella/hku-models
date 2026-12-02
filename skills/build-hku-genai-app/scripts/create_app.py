#!/usr/bin/env python3
"""Generate an independent SwiftUI chat app from the templates shipped with this skill."""
import argparse
from pathlib import Path
import plistlib
import re
import sys


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # An accidental pasted key or unknown flag must not be echoed into a terminal log.
        self.print_usage(sys.stderr)
        self.exit(2, "Check the three required options with --help. Never supply a subscription key here.\n")


def looks_sensitive(value):
    # Reject common credential formats, including the 32-hex-character HKU subscription keys.
    return re.search(
        r"[A-Fa-f0-9]{32}|\b(?:sk-|gh[pousr]_|github_pat_|AIza|Bearer\s)"
        r"|-----BEGIN|(?:api[_-]?key|token|password|secret|authorization)\s*[:=]",
        value, re.IGNORECASE,
    ) is not None


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", required=True, help="Display name, e.g. Campus Notes")
    parser.add_argument("--bundle-id", required=True, help="Unique reverse-DNS identifier, e.g. org.example.campusnotes")
    parser.add_argument("--output", required=True, help="A new directory inside an existing parent folder")
    args = parser.parse_args()

    if any(looks_sensitive(value) for value in vars(args).values()):
        parser.exit(2, "A value resembles a credential. Choose a project name, identifier and destination only.\n")
    name = args.name
    if not (1 <= len(name) <= 60 and name[0].isalnum() and name[-1].isalnum()
            and all(c.isalnum() or c in " -" for c in name)):
        parser.exit(2, "Use a display name up to 60 characters long containing letters, numbers, spaces or hyphens.\n")
    # Restrict identifiers to valid DNS-style labels. The identifier also scopes this app's Keychain item.
    label = r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*"
    if len(args.bundle_id) > 200 or not re.fullmatch(label + r"(?:\." + label + r")+", args.bundle_id):
        parser.exit(2, "Use a unique reverse-DNS bundle identifier with at least two letter-led components.\n")

    destination = Path(args.output).expanduser()
    if not args.output.strip() or not destination.parent.is_dir():
        parser.exit(2, "Choose a new output folder inside an existing directory.\n")
    starter = Path(__file__).resolve().parents[1] / "assets" / "macos-starter"
    info = {
        "CFBundleDevelopmentRegion": "en", "CFBundleExecutable": "ChatApp",
        "CFBundleIdentifier": args.bundle_id, "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleDisplayName": name, "CFBundleName": name, "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0.0", "CFBundleVersion": "1",
        "LSMinimumSystemVersion": "14.0", "NSPrincipalClass": "NSApplication",
    }
    try:
        # Read all inputs before reserving the destination to avoid leaving a partial scaffold.
        files = {"Sources/App.swift": (starter / "App.swift").read_bytes(),
                 "build.sh": (starter / "build.sh").read_bytes(),
                 "README.md": (starter / "README.md.in").read_text(encoding="utf-8")
                             .replace("{{APP_NAME}}", name).encode("utf-8"),
                 "Info.plist": plistlib.dumps(info)}
    except OSError:
        parser.exit(1, "The skill templates could not be read. Reinstall the full skill directory.\n")

    created = []
    try:
        # mkdir and exclusive file creation reject preexisting paths, including dangling symlinks.
        destination.mkdir()
        created.append(destination)
        sources = destination / "Sources"
        sources.mkdir()
        created.append(sources)
        for relative, content in files.items():
            path = destination / relative
            with path.open("xb") as stream:
                created.append(path)
                stream.write(content)
        (destination / "build.sh").chmod(0o755)
    except OSError as exc:
        # Remove only files or empty folders this invocation created.
        for item in reversed(created):
            try:
                if item.is_dir():
                    item.rmdir()
                else:
                    item.unlink()
            except OSError:
                pass
        if isinstance(exc, FileExistsError):
            parser.exit(1, "The output path already exists. Choose a new folder.\n")
        parser.exit(1, "Could not create the project. Check the output folder and its permissions.\n")
    print("Generated the app project. In the new folder, run ./build.sh and open the app inside build/.")


if __name__ == "__main__":
    main()
