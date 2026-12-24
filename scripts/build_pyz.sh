#!/usr/bin/env bash
set -euo pipefail

rm -rf dist
mkdir dist

uv build --wheel
uv export --locked --no-dev --no-emit-project --no-hashes --output-file dist/requirements.txt
uv run --no-sync shiv \
  --console-script gym-backend \
  --output-file dist/gym-backend.pyz \
  --python "/usr/bin/env python3" \
  --no-deps \
  -r dist/requirements.txt \
  dist/*.whl

ls -lh dist
