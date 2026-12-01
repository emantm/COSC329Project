#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo 'Follow README.md to install and train the project first.'
  exit 1
fi
exec .venv/bin/python editor.py --open
