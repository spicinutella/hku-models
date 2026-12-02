#!/bin/bash
set -euo pipefail

project=$(cd "$(dirname "$0")" && pwd -P)
name=$(/usr/bin/plutil -extract CFBundleDisplayName raw -o - "$project/Info.plist")
identifier=$(/usr/bin/plutil -extract CFBundleIdentifier raw -o - "$project/Info.plist")
if [[ -z "$name" || "$name" == */* || -z "$identifier" ]]; then
    echo "Info.plist needs a display name and a bundle identifier." >&2
    exit 1
fi
mkdir -p "$project/build"
output="$project/build/$name.app"
if [[ -e "$output" || -L "$output" ]]; then
    prior=$(/usr/bin/plutil -extract CFBundleIdentifier raw -o - "$output/Contents/Info.plist" 2>/dev/null || true)
    if [[ -L "$output" || "$prior" != "$identifier" ]]; then
        echo "Another item is using the build output path. Move it before building." >&2
        exit 1
    fi
fi
# Assemble and sign the complete bundle before replacing a previous build.
stage=$(/usr/bin/mktemp -d "$project/build/.compile.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
bundle="$stage/Product.app"
mkdir -p "$bundle/Contents/MacOS" "$stage/modules"
cp "$project/Info.plist" "$bundle/Contents/Info.plist"
/usr/bin/xcrun swiftc -parse-as-library -O -target "$(uname -m)-apple-macos14.0" \
    -module-cache-path "$stage/modules" "$project/Sources/App.swift" -o "$bundle/Contents/MacOS/ChatApp"
/usr/bin/codesign --force --sign - --timestamp=none "$bundle"
/usr/bin/codesign --verify --strict "$bundle"
if [[ -e "$output" ]]; then mv "$output" "$stage/previous.app"; fi
if ! mv "$bundle" "$output"; then
    if [[ -d "$stage/previous.app" ]]; then mv "$stage/previous.app" "$output"; fi
    exit 1
fi
echo "$output"
