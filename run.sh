#!/usr/bin/env bash
cd "$(dirname "$0")"
if [ ! -d ".venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv || { echo "Python 3.9+ is required."; exit 1; }
fi
source .venv/bin/activate
echo "Installing requirements..."
python -m pip install -q -r requirements.txt
python app.py
