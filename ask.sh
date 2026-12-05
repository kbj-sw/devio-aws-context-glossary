#!/usr/bin/env bash
# Claude Code を非対話モードで動かし、MCP ツール呼び出しを stream-json で記録する。
#   ./ask.sh <出力名> "<質問>"   （事前に記事の `claude mcp add agent-context ...` を実行しておく）
set -euo pipefail
name="$1"
raw_dir="${RAW_DIR:-raw}"
mkdir -p "$raw_dir" results

claude -p "$2" \
  --output-format stream-json --verbose \
  --allowedTools "mcp__agent-context" \
  > "$raw_dir/$name.jsonl"

# アカウント ID とホームディレクトリを伏せて、ツール呼び出しと回答だけを残す
python3 "$(dirname "$0")/show_trace.py" "$raw_dir/$name.jsonl" | tee "results/$name.txt"
