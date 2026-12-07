#!/bin/sh
# Creates demo keys on first start, then runs the API (default) or the MCP server.
set -e
python -m ska.keys seed-demo
case "$1" in
  api) exec uvicorn ska.api:app_factory --factory --host 0.0.0.0 --port 8000 ;;
  mcp) exec python -m ska.mcp_server --port 8001 ;;
  *)   exec "$@" ;;
esac
