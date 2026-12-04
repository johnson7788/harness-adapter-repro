#!/bin/bash
set -e
cat > /app/textkit.py <<'PYEOF'
def wrap_words(text: str, max_width: int) -> list:
    lines, cur = [], ""
    for w in text.split():
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= max_width:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines
PYEOF
