#!/usr/bin/env bash
# Local or Render-compatible launcher for Manuscript Humanizer Web
set -e
cd "$(dirname "$0")"
export STREAMLIT_SERVER_HEADLESS=true
PORT="${PORT:-8501}"
exec streamlit run web_app.py \
  --server.port="$PORT" \
  --server.address=0.0.0.0 \
  --server.headless=true
