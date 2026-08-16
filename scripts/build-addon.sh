#!/bin/sh
set -eu

repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
source_dir="$repo_dir/src/plugin.video.megastreamer"
output_dir="$repo_dir/dist"
output_file="$output_dir/plugin.video.megastreamer_0.6.3-sidecar-subs.zip"

mkdir -p "$output_dir"
rm -f "$output_file"
cd "$repo_dir/src"
if command -v zip >/dev/null 2>&1; then
    zip -qr "$output_file" plugin.video.megastreamer \
        -x '*/__pycache__/*' '*.pyc' '*.pyo'
else
    jar --create --no-manifest --file "$output_file" plugin.video.megastreamer
fi
printf '%s\n' "$output_file"
