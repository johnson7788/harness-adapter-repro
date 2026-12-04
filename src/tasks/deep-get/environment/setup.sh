#!/bin/bash
set -e
mkdir -p /app
cat > /app/parsekit.py <<'PYEOF'
def deep_get(obj, path: str, default=None):
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            if part not in cur:
                return default
            cur = cur[part]
        elif isinstance(cur, list):
            if not part.isdigit():
                return default
            i = int(part)
            if i > len(cur):
                return default
            cur = cur[i]
        else:
            return default
    return cur
PYEOF
echo setup-ok
