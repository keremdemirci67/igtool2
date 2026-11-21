#!/bin/bash
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed. Get it from https://www.python.org/downloads/ then run this again."
  read -p "Press Enter to close"; exit 1
fi
if [ ! -d venv ]; then
  echo "First-time setup..."
  python3 -m venv venv && ./venv/bin/pip install -q requests
fi
caffeinate -i ./venv/bin/python finder.py
echo
read -p "Press Enter to close"
