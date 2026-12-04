#!/bin/bash
set -e
mkdir -p /app
cat > /app/textkit.py <<'PYEOF'
import re


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]", "-", text.lower())
    return s.strip("-")
PYEOF
echo setup-ok
