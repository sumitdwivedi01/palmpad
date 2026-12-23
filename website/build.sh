#!/bin/sh
# Puts the website together in dist/: the about page at /, the phone app at /app/.
set -eu
cd "$(dirname "$0")/.."
rm -rf dist
mkdir dist
cp website/*.html website/*.css website/*.js website/*.png website/*.xml website/*.txt dist/
cp website/install.sh website/install.ps1 dist/
cp -r palmpad/web dist/app
# The offline copy gets a version made from its contents, so phones update exactly
# when something changed.
version=$(cat palmpad/web/* | sha256sum | cut -c1-12)
sed "s/const VERSION = \"development\"/const VERSION = \"$version\"/" palmpad/web/sw.js >dist/app/sw.js
grep -q "$version" dist/app/sw.js
