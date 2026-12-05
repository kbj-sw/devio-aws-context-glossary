"""claude -p --output-format stream-json の出力から、MCP ツール呼び出しと最終回答を取り出す。"""

import json
import re
import sys
from pathlib import Path

MASKS = [
    (re.compile(r"(?<!\d)\d{12}(?!\d)"), "123456789012"),
    (re.compile(re.escape(str(Path.home()))), "/path/to"),
    # ~/.claude/projects/ のディレクトリ名に入るユーザー名（-Users-<name>-...）
    (re.compile(re.escape(Path.home().name.replace(".", "-"))), "user"),
]


def mask(text: str) -> str:
    for pat, rep in MASKS:
        text = pat.sub(rep, text)
    return text


def short(value, limit: int = 1500) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1)
    return mask(text if len(text) <= limit else text[:limit] + f"...(以下 {len(text) - limit} 文字省略)")


for line in Path(sys.argv[1]).read_text().splitlines():
    ev = json.loads(line)
    if ev.get("type") == "assistant":
        for c in ev["message"]["content"]:
            if c["type"] == "tool_use":
                print(f"### tool_use: {c['name']}\n{short(c['input'])}")
    elif ev.get("type") == "user":
        for c in ev["message"].get("content", []):
            if isinstance(c, dict) and c.get("type") == "tool_result":
                body = c["content"]
                if isinstance(body, list):
                    body = "\n".join(x.get("text", "") for x in body if isinstance(x, dict))
                print("### tool_result" + (" (error)" if c.get("is_error") else ""))
                print(short(body))
    elif ev.get("type") == "result":
        print("### result")
        print(mask(ev.get("result", "")))
        print(
            f"duration_ms={ev.get('duration_ms')} num_turns={ev.get('num_turns')} total_cost_usd={ev.get('total_cost_usd')}"
        )
