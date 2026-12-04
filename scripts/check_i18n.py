"""Check that every UI text used in the panel has a translation.

Run: python3 scripts/check_i18n.py [--fix]
--fix adds missing keys to en.json (English = key) and reports what is missing in other languages.
"""

import json
import re
import sys
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "custom_components" / "notification_subscription" / "frontend"
source = (FRONTEND / "panel.js").read_text()
# t("..."), plus texts passed as labels/titles that the panel translates via t() internally


def t_arguments(src: str):
    """Yield the source text of every t(...) call, honouring nested parentheses and string literals."""
    for match in re.finditer(r"\bt\(", src):
        i, depth, quote = match.end(), 1, None
        while i < len(src) and depth:
            ch = src[i]
            if quote:
                if ch == "\\":
                    i += 1
                elif ch == quote:
                    quote = None
            elif ch in "\"'`":
                quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            i += 1
        yield src[match.end() : i - 1]


keys = set()
for expr in t_arguments(source):
    # string literals used as text; skip those compared against (e.g. k === "critical")
    keys |= {m for m in re.findall(r'(?<![=!]== )"((?:[^"\\]|\\.)+)"', expr)}
keys |= set(re.findall(r'(?:label|title|text|helper): "((?:[^"\\]|\\.)+)"', source))
keys |= set(re.findall(r'(?:iconButton|fab)\("[^"]*", "((?:[^"\\]|\\.)+)"', source))
keys |= set(re.findall(r'\bfab\("((?:[^"\\]|\\.)+)"', source))
group_names = re.search(r"const GROUP_NAMES = \{(.*?)\};", source, re.S)
if group_names:
    keys |= set(re.findall(r': "((?:[^"\\]|\\.)+)"', group_names.group(1)))
keys = {k for k in keys if re.search(r"[A-Za-z]", k) and not k.startswith("mdi:")}

ok = True
for path in sorted((FRONTEND / "i18n").glob("*.json")):
    data = json.loads(path.read_text())
    ui = data.setdefault("ui", {})
    missing = sorted(keys - set(ui))
    unused = sorted(set(ui) - keys)
    if path.stem == "en" and "--fix" in sys.argv:
        data["ui"] = ui = {k: k for k in sorted(keys)}
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        missing, unused = [], []
    for k in missing:
        ok = False
        print(f"{path.name}: missing {k!r}")
    for k in unused:
        print(f"{path.name}: unused {k!r}")
sys.exit(0 if ok else 1)
