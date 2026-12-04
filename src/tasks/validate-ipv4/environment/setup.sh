#!/bin/bash
set -e
mkdir -p /app
cat > /app/validkit.py <<'PYEOF'
def is_ipv4(s: str) -> bool:
    parts = s.split(".")
    if len(parts) != 4:
        return False
    for p in parts:
        if not p.isdigit() or len(p) > 3:
            return False
        if len(p) > 1 and p[-1] == "0":
            return False
        if int(p) > 255:
            return False
    return True
PYEOF
echo setup-ok
