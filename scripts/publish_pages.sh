#!/usr/bin/env bash
# Publish site/ to the gh-pages branch (same approach as TailScout).
set -euo pipefail
cd "$(dirname "$0")/.."
REPO_URL="$(git remote get-url origin)"
TMP="$(mktemp -d)"
cp -r site/. "$TMP/"
cd "$TMP"
git init -q -b gh-pages
git config user.name "witty-owl-29"
git config user.email "358704578+witty-owl-29@users.noreply.github.com"
git add -A
git commit -q -m "Publish Long Tail Daily site"
git push -f -q "$REPO_URL" gh-pages
rm -rf "$TMP"
echo "Published: https://witty-owl-29.github.io/longtail-daily/"
