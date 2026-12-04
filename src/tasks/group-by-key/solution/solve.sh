#!/bin/bash
set -e
cat > /app/collkit.py <<'PYEOF'
def group_by(items, key):
    out = {}
    for it in items:
        out.setdefault(key(it), []).append(it)
    return out
PYEOF
