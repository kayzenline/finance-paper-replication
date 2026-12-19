#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
args=()
if [[ ! -f data/指数身份.zip || ! -f data/原始数据.zip ]]; then
  echo "缺少商业原始文件，将运行公开汇总复核。"
  args=(--replay)
fi
if [[ -x .venv/bin/python ]] && .venv/bin/python -c 'import numpy,pandas,pyarrow,rdrobust,reportlab,pymupdf,openpyxl' 2>/dev/null; then
  .venv/bin/python run.py "${args[@]}"
elif command -v uv >/dev/null 2>&1; then
  uv run --no-project --python 3.12 --with-requirements requirements.txt python run.py "${args[@]}"
else
  python3 -m venv .venv-repro
  .venv-repro/bin/python -m pip install -r requirements.txt
  .venv-repro/bin/python run.py "${args[@]}"
fi
open 'output/pdf/图1与表1_复现报告.pdf'
