"""stream-json の中から AgenticRetrieve の応答を探し、出典（citations）と取得したコンテキストの種類を数える。"""

import json
import re
import sys
from collections import Counter
from pathlib import Path


def mask(text: str) -> str:
    return re.sub(r"(?<!\d)\d{12}(?!\d)", "123456789012", text)


for line in Path(sys.argv[1]).read_text().splitlines():
    ev = json.loads(line)
    if ev.get("type") != "user":
        continue
    for c in ev["message"].get("content", []):
        if not (isinstance(c, dict) and c.get("type") == "tool_result"):
            continue
        body = c["content"]
        if isinstance(body, list):
            body = "".join(x.get("text", "") for x in body if isinstance(x, dict))
        if not body.startswith('{"answer"'):
            continue
        try:
            res = json.loads(body, strict=False)
        except json.JSONDecodeError:
            continue  # 上限超過で切り詰められた応答は読めない
        print("keys:", list(res))
        if "--answer" in sys.argv:
            print("answer:\n" + mask(res["answer"]))
        refs = Counter(
            r["documentId"] or r["nodeId"].split(":")[0] for cit in res["citations"] for r in cit["references"]
        )
        print("citations:")
        for k, v in refs.most_common():
            print(f"  {mask(k)}: {v}")
        print("retrievedContext:")
        for rc in res["retrievedContext"]:
            props = rc.get("properties") or {}
            label = rc.get("documentId") or (props.get("name") or {}).get("stringValue") or rc.get("nodeId")
            node_type = (props.get("nodeType") or {}).get("stringValue", "")
            print(f"  {rc['entityType']:<9} {node_type:<22} {mask(str(label))}")
