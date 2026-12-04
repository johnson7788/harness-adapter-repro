#!/bin/bash
set -e
mkdir -p /app
cat > /app/collkit.py <<'PYEOF'
def dedupe(xs):
    seen = set()
    out = []
    for x in xs:
        if x in seen:
            seen.add(x)
            out.append(x)
    return out
PYEOF
echo setup-ok
