#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ -x .venv/bin/python ]] && .venv/bin/python -c 'import numpy,pandas,pyarrow,rdrobust,reportlab,pymupdf' 2>/dev/null; then
  .venv/bin/python run.py
elif command -v uv >/dev/null 2>&1; then
  uv run --no-project --python 3.12 --with-requirements requirements.txt python run.py
else
  python3 -m venv .venv-repro
  .venv-repro/bin/python -m pip install -r requirements.txt
  .venv-repro/bin/python run.py
fi
open output
