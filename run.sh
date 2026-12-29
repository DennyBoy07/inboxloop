#!/bin/bash
# InboxLoop — free Akiflow clone. Run: ./run.sh  (http://127.0.0.1:5000)
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
.venv/bin/python app.py
