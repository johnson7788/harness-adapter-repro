#!/bin/bash
set -e
mkdir -p /app
cat > /app/textkit.py <<'PYEOF'
def truncate(text: str, n: int) -> str:
    if n <= 0:
        return ""
    if len(text) <= n:
        return text
    if n <= 3:
        return text[:n]
    return text[:n] + "..."
PYEOF
echo setup-ok
