#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

python3 -c "import flask, requests" 2>/dev/null || python3 -m pip install -r requirements.txt

if [ ! -f .env ] && [ -f keys.bat ]; then
    # Convert legacy Windows keys.bat into .env
    grep -E '^set "' keys.bat | sed -E 's/^set "([^=]+)=(.*)"$/\1=\2/' > .env
fi

if [ ! -f .env ]; then
    echo "No .env found. Copy .env.example to .env and fill in YT_KEY."
    echo "YouTube Data API v3 key (required for search):"
    read -r YT_KEY
    echo "Facebook App ID (Enter to skip):"
    read -r FB_APP_ID
    echo "Facebook App Secret (Enter to skip):"
    read -r FB_APP_SECRET
    {
        echo "YT_KEY=$YT_KEY"
        echo "FB_APP_ID=$FB_APP_ID"
        echo "FB_APP_SECRET=$FB_APP_SECRET"
    } > .env
fi

python3 app.py "$@"
