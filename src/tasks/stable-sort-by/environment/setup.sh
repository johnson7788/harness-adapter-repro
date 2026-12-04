#!/bin/bash
set -e
mkdir -p /app
cat > /app/sortkit.py <<'PYEOF'
def sort_by(xs, key):
    xs.sort(key=key); return xs
PYEOF
echo setup-ok
