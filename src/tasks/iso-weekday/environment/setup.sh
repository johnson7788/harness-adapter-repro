#!/bin/bash
set -e
mkdir -p /app
cat > /app/datekit.py <<'PYEOF'
import datetime

NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def weekday_of(s: str) -> str:
    d = datetime.date.fromisoformat(s)
    return NAMES[d.isoweekday()]
PYEOF
echo setup-ok
