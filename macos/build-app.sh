#!/bin/bash
set -euo pipefail

if [[ $# != 1 || -z "$1" || $(uname -sm) != "Darwin arm64" ]]; then
    echo "Build on Apple Silicon macOS with Xcode Command Line Tools: $0 STAGING_DIRECTORY" >&2
    exit 2
fi
sources=$(cd "$(dirname "$0")" && pwd -P)
project=$(cd "$sources/.." && pwd -P)
port=$(cat "$project/hku6/port.txt")
if ! [[ "$port" =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
    echo "hku6/port.txt must contain a decimal port between 1 and 65535." >&2
    exit 1
fi
mkdir -p "$1"
stage=$(cd "$1" && pwd -P)
target="$stage/HKU Models.app"
identifier=org.hkumodels.workbuddy
if [[ -e "$target" || -L "$target" ]]; then
    old_id=$(/usr/bin/plutil -extract CFBundleIdentifier raw -o - "$target/Contents/Info.plist" 2>/dev/null || true)
    if [[ -L "$target" || "$old_id" != "$identifier" ]]; then
        echo "The destination already contains an unrelated item: $target" >&2
        exit 1
    fi
fi
work=$(/usr/bin/mktemp -d "$stage/.hku-models-build.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
bundle="$work/HKU Models.app"
contents="$bundle/Contents"
mkdir -p "$contents/MacOS" "$contents/Resources" "$work/Modules"
export PYINSTALLER_CONFIG_DIR="$work/pyinstaller-cache"

# The full CPython distribution includes the license text for every compiled-in component.
archive=${HKU_PYTHON_ARCHIVE:-"$work/cpython.tar.zst"}
if [[ -z "${HKU_PYTHON_ARCHIVE:-}" ]]; then
    /usr/bin/curl --fail --location --retry 2 --silent --show-error \
        "https://github.com/astral-sh/python-build-standalone/releases/download/20261201/cpython-3.12.16%2B20261201-aarch64-apple-darwin-pgo%2Blto-full.tar.zst" -o "$archive"
fi
digest=$(/usr/bin/shasum -a 256 "$archive")
if [[ ${digest%% *} != 9ad8dd66508489722a79842cebe9b0997aaee812d4cad57775f7b8f7b9d461a6 ]]; then
    echo "CPython archive failed its SHA-256 integrity check." >&2
    exit 1
fi
/usr/bin/tar -xf "$archive" -C "$work" python/install python/licenses
"$work/python/install/bin/python3.12" -I -m venv "$work/venv"
python="$work/venv/bin/python"
index=(--index-url https://pypi.org/simple)
if [[ -n "${HKU_WHEELHOUSE:-}" ]]; then index=(--no-index --find-links "$HKU_WHEELHOUSE"); fi
"$python" -I -m pip --isolated --disable-pip-version-check install --only-binary=:all: \
    --require-hashes "${index[@]}" -r "$sources/requirements-build.lock"
"$python" -I -m pip --isolated check

# Only the public engine entry point and port data enter PyInstaller's dependency analysis.
"$python" -I -m PyInstaller --noconfirm --clean --onedir --target-architecture arm64 \
    --name hku-engine --distpath "$work/dist" --workpath "$work/freeze" --specpath "$work" \
    --paths "$project/hku6" --add-data "$project/hku6/port.txt:." --copy-metadata mcp \
    --hidden-import uvicorn.lifespan.on --hidden-import uvicorn.loops.asyncio \
    --hidden-import uvicorn.protocols.http.h11_impl --exclude-module tkinter \
    "$project/hku6/engine.py"
mv "$work/dist/hku-engine" "$contents/Resources/engine"
"$python" -I "$sources/package-notices.py" "$contents/Resources/Third-Party Notices" "$work/python/licenses"

app_sources=()
for source in "$sources"/*.swift; do
    if [[ "${source##*/}" != "Icon.swift" ]]; then app_sources+=("$source"); fi
done
minimum=14.0
/usr/bin/xcrun swiftc -parse-as-library -O -target "arm64-apple-macosx$minimum" \
    -module-cache-path "$work/Modules" -file-prefix-map "$project=." -debug-prefix-map "$project=." \
    "${app_sources[@]}" -o "$contents/MacOS/HKUModels"
/usr/bin/xcrun swift -module-cache-path "$work/Modules" "$sources/Icon.swift" "$contents/Resources/HKUModels.icns"

info="$contents/Info.plist"
/usr/bin/plutil -create xml1 "$info"
add_string() { /usr/bin/plutil -insert "$1" -string "$2" "$info"; }
add_string CFBundleIdentifier "$identifier"
add_string CFBundleName "HKU Models"
add_string CFBundleDisplayName "HKU Models"
add_string CFBundleExecutable "HKUModels"
add_string CFBundlePackageType "APPL"
add_string CFBundleInfoDictionaryVersion "6.0"
add_string CFBundleShortVersionString "1.1.0"
add_string CFBundleVersion "1.1.0"
add_string CFBundleIconFile "HKUModels.icns"
add_string LSMinimumSystemVersion "$minimum"
add_string NSPrincipalClass "NSApplication"
/usr/bin/plutil -insert HKUAdapterPort -integer "$port" "$info"

"$python" -I "$sources/check-bundle.py" "$bundle" "$project"
/usr/bin/codesign --force --sign - --timestamp=none "$bundle"
/usr/bin/codesign --verify --deep --strict "$bundle"
"$contents/Resources/engine/hku-engine" --help >/dev/null

# Replace a staged copy only after checking the complete new bundle.
if [[ -e "$target" ]]; then mv "$target" "$work/previous.app"; fi
if ! mv "$bundle" "$target"; then
    if [[ -d "$work/previous.app" ]]; then mv "$work/previous.app" "$target"; fi
    exit 1
fi
echo "$target"
