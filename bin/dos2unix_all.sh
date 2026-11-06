#!/usr/bin/env bash

function yell () { >&2 echo "$*";  }
function die () { yell "$*"; exit 1; }
function try () { "$@" || die "Command failed: $*"; }

SCRIPT_PATH="$( realpath "$0" )"
SCRIPT_DIR="$( dirname "$SCRIPT_PATH" )"

# Exit immediately if dos2unix is not installed
if ! command -v dos2unix &> /dev/null; then
    echo "Error: dos2unix is not installed." >&2
    exit 1
fi

echo "Converting plaintext files recursively in $(pwd)..."

# 1. Finds all files recursively (-type f)
# 2. Prunes/ignores the .git directory to avoid index corruption
# 3. Filters for files that contain "text" in their MIME type
# 4. Safely passes the matching paths to dos2unix using null-delimiters (-print0 / -0)
find . -type d -name ".git" -prune -o -type f -print0 | while IFS= read -r -d '' file; do
    if file --mime-type "$file" | grep -q "text/"; then
        dos2unix "$file"
    fi
done

echo "Done!"
