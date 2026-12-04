#!/bin/bash
set -e
mkdir -p /app
cat > /app/collkit.py <<'PYEOF'
def group_by(items, key):
    out = {}
    for it in items:
        out.setdefault(it, []).append(key(it))
    return out
PYEOF
echo setup-ok
