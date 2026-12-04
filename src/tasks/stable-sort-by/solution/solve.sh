#!/bin/bash
set -e
cat > /app/sortkit.py <<'PYEOF'
def sort_by(xs, key):
    return sorted(xs, key=key)
PYEOF
