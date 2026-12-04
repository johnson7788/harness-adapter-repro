#!/usr/bin/env python3
"""
hrun — 在没有 Docker 的机器上运行 Harbor 格式任务（chroot 后端，proot 可选）。

背景（实测结论，2026-11-27）：
  * 宿主是受限容器：`unshare -U` / `mount` 全部 Operation not permitted → Docker/podman/bwrap 不可用
  * `chroot` ✅ 可用（有 CAP_SYS_CHROOT），且行为完全正常
  * `proot` 能跑（ptrace 可用），但 proot 5.1 在嵌套 seccomp 下 statx 未拦截，
    `ls /app` 会假报 "No such file"，不可用 → 改用 chroot

做法：
  1. 用 `cp -al` 硬链接复制一份 rootfs（秒级、几乎不占盘，写时自动断开硬链接）
  2. 把任务文件拷进沙箱：environment→/task_env, tests→/tests, solution→/solution(仅 oracle)
  3. 按阶段执行: setup → (solve|agent) → tests
  4. 读 <sandbox>/logs/verifier/reward.txt

用法：
  python3 hrun.py run --task tasks/demo-logfix --phase oracle
  python3 hrun.py run --task tasks/demo-logfix --phase floor
  python3 hrun.py run --task tasks/demo-logfix --phase agent --agent-cmd "..."
  python3 hrun.py check --task tasks/demo-logfix      # oracle=1 / floor=0 / 重跑=1
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:  # py>=3.11
    import tomllib as _toml
except ModuleNotFoundError:  # py3.10
    try:
        import tomli as _toml  # type: ignore
    except ModuleNotFoundError:
        _toml = None

DEFAULT_ROOTFS = "/opt/rootfs/jammy"
WORK_ROOT = "/data/hrun_work"
GUEST_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def log(msg):
    print(f"[hrun] {msg}", flush=True)


# ---------------------------------------------------------------- toml
def _mini_toml(text: str) -> dict:
    cfg, cur = {}, ""
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.match(r"^\[(.+)\]$", line)
        if m:
            cur = m.group(1).strip()
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*=\s*(.+)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if v[:1] in "\"'":
            v = v.strip("\"'")
        else:
            try:
                v = float(v) if "." in v else int(v)
            except ValueError:
                pass
        cfg[f"{cur}.{k}" if cur else k] = v
    return cfg


def load_toml(path: Path) -> dict:
    text = path.read_text()
    if _toml is not None:
        return _toml.loads(text)
    flat = _mini_toml(text)
    out: dict = {}
    for k, v in flat.items():
        d = out
        parts = k.split(".")
        for p in parts[:-1]:
            d = d.setdefault(p, {})
        d[parts[-1]] = v
    return out


def load_task(task_dir: Path) -> dict:
    toml_path = task_dir / "task.toml"
    cfg = load_toml(toml_path) if toml_path.exists() else {}
    env = cfg.get("environment", {}) or {}
    return {
        "workdir": env.get("workdir", "/app"),
        "setup_timeout": int((env.get("healthcheck") or {}).get("timeout_sec", 900) or 900),
        "task_timeout": int((cfg.get("agent") or {}).get("timeout_sec", 1800) or 1800),
    }


# ---------------------------------------------------------------- sandbox
def prepare_sandbox(task_dir: Path, phase: str, base: Path, sandbox: Path, workdir: str):
    if sandbox.exists():
        shutil.rmtree(sandbox)
    sandbox.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-al", str(base), str(sandbox)], check=True)

    # 任务文件进沙箱（chroot 没有 bind mount，直接拷）
    for src_name, dst in (("environment", "task_env"), ("tests", "tests")):
        src = task_dir / src_name
        if src.exists():
            shutil.copytree(src, sandbox / dst, dirs_exist_ok=True)
    if phase == "oracle" and (task_dir / "solution").exists():
        shutil.copytree(task_dir / "solution", sandbox / "solution", dirs_exist_ok=True)

    (sandbox / workdir.lstrip("/")).mkdir(parents=True, exist_ok=True)
    (sandbox / "logs").mkdir(exist_ok=True)
    # DNS（任务多半 no-network，但工具链偶尔需要）
    resolv = Path("/etc/resolv.conf")
    if resolv.exists() and not (sandbox / "etc/resolv.conf").exists():
        shutil.copyfile(resolv, sandbox / "etc/resolv.conf")


def exec_in(sandbox: Path, argv: list[str], cwd: str, timeout: int, env_extra=None) -> dict:
    """在 chroot 里执行 bash -c，返回 rc/输出/耗时。"""
    env = {
        "PATH": GUEST_PATH,
        "HOME": "/root",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TERM": "dumb",
    }
    env.update({k: v for k, v in (env_extra or {}).items() if v is not None})
    script = "cd %s && %s" % (cwd, argv[0]) if len(argv) == 1 else "cd %s && exec %s" % (cwd, " ".join(argv))
    t0 = time.time()
    try:
        p = subprocess.run(
            ["chroot", str(sandbox), "/usr/bin/env", "-i", *[f"{k}={v}" for k, v in env.items()],
             "/bin/bash", "-lc", script],
            capture_output=True, text=True, timeout=timeout,
        )
        out, rc = (p.stdout or "") + (p.stderr or ""), p.returncode
    except subprocess.TimeoutExpired as e:
        out, rc = f"TIMEOUT after {timeout}s\n{e}", 124
    return {"rc": rc, "out": out[-8000:], "secs": round(time.time() - t0, 1)}


# ---------------------------------------------------------------- run
def run_task(task_dir: Path, phase: str, agent_cmd=None, rootfs=DEFAULT_ROOTFS, keep=False) -> dict:
    task_dir = task_dir.resolve()
    meta = load_task(task_dir)
    workdir = meta["workdir"]
    name = task_dir.name
    sandbox = Path(WORK_ROOT) / f"{name}-{phase}"

    log(f"task={name} phase={phase} rootfs={rootfs}")
    prepare_sandbox(task_dir, phase, Path(rootfs), sandbox, workdir)

    result = {"task": name, "phase": phase, "steps": []}

    setup_sh = task_dir / "environment" / "setup.sh"
    if setup_sh.exists():
        r = exec_in(sandbox, ["bash /task_env/setup.sh"], workdir, meta["setup_timeout"])
        result["steps"].append({"step": "setup", **r})
        log(f"setup rc={r['rc']} {r['secs']}s")
        if r["rc"] != 0:
            result.update(reward=0, error="setup failed")
            if not keep:
                shutil.rmtree(sandbox, ignore_errors=True)
            return result

    if phase == "oracle":
        if (task_dir / "solution" / "solve.sh").exists():
            r = exec_in(sandbox, ["bash /solution/solve.sh"], workdir, meta["task_timeout"])
            result["steps"].append({"step": "solve", **r})
            log(f"solve rc={r['rc']} {r['secs']}s")
    elif phase == "agent":
        if not agent_cmd:
            raise SystemExit("--phase agent 需要 --agent-cmd")
        instr = (task_dir / "instruction.md").read_text() if (task_dir / "instruction.md").exists() else ""
        r = exec_in(sandbox, [agent_cmd], workdir, meta["task_timeout"],
                    env_extra={"HRUN_INSTRUCTION": instr})
        result["steps"].append({"step": "agent", **r})
        log(f"agent rc={r['rc']} {r['secs']}s")
    elif phase != "floor":
        raise SystemExit(f"unknown phase {phase}")

    if (task_dir / "tests" / "test.sh").exists():
        r = exec_in(sandbox, ["bash /tests/test.sh"], workdir, 1800)
        result["steps"].append({"step": "tests", **r})
        log(f"tests rc={r['rc']} {r['secs']}s")

    reward_file = sandbox / "logs" / "verifier" / "reward.txt"
    reward = None
    if reward_file.exists():
        try:
            reward = float(reward_file.read_text().strip().splitlines()[-1])
        except Exception:
            reward = None
    result["reward"] = reward

    if not keep:
        shutil.rmtree(sandbox, ignore_errors=True)
    return result


def check(task_dir: Path, rootfs=DEFAULT_ROOTFS) -> int:
    oracle = run_task(task_dir, "oracle", rootfs=rootfs)
    floor = run_task(task_dir, "floor", rootfs=rootfs)
    oracle2 = run_task(task_dir, "oracle", rootfs=rootfs)
    ok = (oracle.get("reward") == 1.0) and (floor.get("reward") == 0.0) and (oracle2.get("reward") == 1.0)
    print(json.dumps({"task": task_dir.name, "oracle": oracle.get("reward"),
                      "floor": floor.get("reward"), "oracle_rerun": oracle2.get("reward"),
                      "pass": ok}, ensure_ascii=False))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--task", required=True)
    r.add_argument("--phase", default="oracle", choices=["oracle", "floor", "agent"])
    r.add_argument("--agent-cmd")
    r.add_argument("--rootfs", default=DEFAULT_ROOTFS)
    r.add_argument("--keep", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("--task", required=True)
    c.add_argument("--rootfs", default=DEFAULT_ROOTFS)
    a = ap.parse_args()

    if a.cmd == "run":
        res = run_task(Path(a.task), a.phase, a.agent_cmd, a.rootfs, a.keep)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("reward") == 1.0 else 1
    return check(Path(a.task), a.rootfs)


if __name__ == "__main__":
    sys.exit(main())