#!/bin/bash
set -e
mkdir -p /app
cat > /app/pathkit.py <<'PYEOF'
def normalize(p: str) -> str:
    prefix = ""
    if "://" in p:
        i = p.index("://") + 3
        prefix, p = p[:i], p[i:]
    absolute = p.startswith("/")
    stack = []
    for part in p.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if stack and stack[-1] != "..":
                stack.append(part)
            elif not absolute:
                stack.append("..")
            continue
        stack.append(part)
    out = "/".join(stack)
    if absolute:
        out = "/" + out
    return prefix + (out or ("/" if absolute else "."))
PYEOF
echo setup-ok
