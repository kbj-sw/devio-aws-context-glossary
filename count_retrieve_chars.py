"""stream-json から AgenticRetrieve の tool_result の文字数を数える。"""

import json
import sys
from pathlib import Path

for f in sys.argv[1:]:
    names = {}
    for line in Path(f).read_text(encoding="utf-8").splitlines():
        ev = json.loads(line)
        if ev.get("type") == "assistant":
            for c in ev["message"].get("content", []):
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    names[c["id"]] = c["name"]
        if ev.get("type") == "user":
            for c in ev["message"].get("content", []):
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    n = names.get(c["tool_use_id"], "")
                    if "AgenticRetrieve" in n:
                        b = c["content"]
                        if isinstance(b, list):
                            b = "".join(x.get("text", "") for x in b if isinstance(x, dict))
                        print(f"{f.split('/')[-1]}\t{n}\t{len(b):,} characters\t{b[:40]!r}")
