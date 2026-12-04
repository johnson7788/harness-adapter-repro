#!/bin/bash
set -e
mkdir -p /app
cat > /app/datekit.py <<'PYEOF'
def humanize(sec: int) -> str:
    sec = int(sec)
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    out = ""
    if h:
        out += f"{h}h"
    if m:
        out += f"{m}m"
    out += f"{s}s"
    return sign + out
PYEOF
echo setup-ok
