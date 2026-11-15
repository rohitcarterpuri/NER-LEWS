#!/usr/bin/env bash
# usage: scripts/shot.sh <out.png> <url> [WxH]   -- headless Chrome screenshot (throwaway profile)
S="${SHOT_DIR:-/tmp}"; mkdir -p "$S/prof"
"/c/Program Files/Google/Chrome/Application/chrome.exe" --headless=new --use-angle=swiftshader --enable-unsafe-swiftshader \
  --user-data-dir="$S/prof" --window-size="${3:-1440,900}" --virtual-time-budget=60000 --hide-scrollbars \
  --screenshot="$1" "$2" >/dev/null 2>&1
echo "wrote $1"
