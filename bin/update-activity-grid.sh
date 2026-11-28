#!/bin/sh
# Rebuilds data/activity-data.json, then uploads it to Supabase Storage
# (bucket "site-data") with the Supabase CLI, using your existing CLI login.
# Pass --no-upload to only build locally. Other args go to the build script.
set -eu

repo_dir=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
python="$repo_dir/venv/bin/python"
if [ ! -x "$python" ]; then
    python=python3
fi

upload=1
output="$repo_dir/data/activity-data.json"
prev=""
for arg in "$@"; do
    [ "$prev" = "--output" ] && output=$arg
    case $arg in
        --no-upload) upload=0 ;;
        --output=*) output=${arg#--output=} ;;
    esac
    prev=$arg
done

# Drop --no-upload before forwarding the rest to the build script.
for arg in "$@"; do
    shift
    [ "$arg" = "--no-upload" ] || set -- "$@" "$arg"
done

"$python" "$repo_dir/scripts/build_activity_data.py" "$@"

[ "$upload" = 1 ] || exit 0

supabase() {
    npx --yes supabase@3.1.0 "$@" --remote --experimental --yes --workdir "$repo_dir/../db"
}

# storage cp can't overwrite an existing object (409 KeyAlreadyExists),
# so remove the old copy first. rm fails harmlessly if it isn't there yet.
supabase storage rm ss:///site-data/activity-data.json || true
supabase storage cp \
    --content-type application/json \
    --cache-control "max-age=300" \
    "$output" ss:///site-data/activity-data.json
echo "uploaded to https://hiuucmyoscyiihufckwi.supabase.co/storage/v1/object/public/site-data/activity-data.json"
