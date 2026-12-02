#!/bin/bash
# Publish the built website (default: the folder `site`) as the `gh-pages` branch for GitHub Pages:
# one new commit holding exactly the folder's files, force-pushed. Used by the update workflow, also in
# the middle of the run that follows a YouTube premiere (tracker/publish.py, LiveSite).
#   scripts/push-site.sh [folder]
set -euo pipefail
dir="${1:-site}"
export GIT_INDEX_FILE="${RUNNER_TEMP:-/tmp}/site.index"
rm -f "$GIT_INDEX_FILE"
git -C "$dir" --work-tree=. add --all .
tree=$(git -C "$dir" write-tree)
commit=$(git -C "$dir" commit-tree "$tree" -m "Website lúc $(date '+%H:%M:%S %d/%m/%Y')")
git -C "$dir" push --force origin "$commit:refs/heads/gh-pages"
