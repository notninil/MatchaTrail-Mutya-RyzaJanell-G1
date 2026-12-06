#!/usr/bin/env bash
# Render build command: bash build.sh
set -euo pipefail

# Apply Render's PostgreSQL and security requirements even when invoked manually.
export RENDER=true
python -m pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
