#!/usr/bin/env python3
"""
评测 / 采样脚本：用一个"最小 harness"跑任务——工具是 chroot 沙箱里的 bash。

为什么不用 OpenCode：OpenCode 期望的是一个完整的 shell 会话和 workspace 语义，
在本机上还要额外装 node 依赖；而这个 loop 已经包含 harness 的全部要素
（工具定义 → 模型调用 → 工具执行 → 观察回填 → 停止），并且和训练时一致。

指标：pass@1（0/1）、工具调用次数、token 用量（来自代理 jsonl）。
"""
import argparse
import concurrent.futures as cf
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOTFS = "/opt/rootfs/jammy"
WORK = "/data/eval_work"

TOOLS = [{
    "type": "function",
    "function": {
        "name": "bash",
        "description": "在任务沙箱里执行一条 shell 命令，返回 stdout 与 stderr。",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string", "description": "要执行的 shell 命令"}},
            "required": ["command"],
        },
    },
}]


def prepare(task_dir: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-al", ROOTFS, str(dest)], check=True)
    shutil.copytree(task_dir / "environment", dest / "task_env", dirs_exist_ok=True)
    shutil.copytree(task_dir / "tests", dest / "tests", dirs_exist_ok=True)
    (dest / "app").mkdir(exist_ok=True)
    (dest / "logs").mkdir(exist_ok=True)
    run(dest, "bash /task_env/setup.sh", 120)
    return dest


def run(sandbox: Path, script: str, timeout=60):
    env = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
           "HOME": "/root", "LANG": "C.UTF-8"}
    try:
        p = subprocess.run(
            ["chroot", str(sandbox), "/usr/bin/env", "-i", *[f"{k}={v}" for k, v in env.items()],
             "/bin/bash", "-lc", f"cd /app && {script}"],
            capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"


def reward_of(sandbox: Path) -> float:
    run(sandbox, "bash /tests/test.sh", 120)
    f = sandbox / "logs" / "verifier" / "reward.txt"
    if f.exists():
        try:
            return float(f.read_text().strip().splitlines()[-1])
        except Exception:
            return 0.0
    return 0.0


MODEL_NAME = "mc2b"


def call_llm(url, messages, max_tokens=512, temperature=0.8):
    body = {"model": MODEL_NAME, "messages": messages, "tools": TOOLS,
            "max_tokens": max_tokens, "temperature": temperature}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def episode(task_dir: Path, url: str, max_turns: int, temp: float) -> dict:
    sd = prepare(task_dir, Path(WORK) / f"{task_dir.name}-{random.randint(0, 10**9)}")
    instr = (task_dir / "instruction.md").read_text()
    msgs = [{
        "role": "system",
        "content": "你是一个会使用 shell 的软件工程助手。先用 bash 工具查看代码，改好后运行测试自测，确认通过后直接输出 DONE。",
    }, {"role": "user", "content": instr + "\n\n用 bash 工具完成任务；完成后输出 DONE。"}]

    n_calls, n_tok = 0, 0
    t0 = time.time()
    for _ in range(max_turns):
        try:
            d = call_llm(url, msgs, temperature=temp)
        except Exception as e:  # noqa: BLE001
            return {"task": task_dir.name, "reward": 0.0, "calls": n_calls, "error": str(e)[:200]}
        n_tok += (d.get("usage") or {}).get("completion_tokens", 0)
        m = d["choices"][0]["message"]
        calls = m.get("tool_calls") or []
        msgs.append({"role": "assistant", "content": m.get("content") or "",
                     **({"tool_calls": calls} if calls else {})})
        if not calls:
            break
        for tc in calls:
            n_calls += 1
            args = tc["function"].get("arguments") or "{}"
            try:
                cmd = json.loads(args).get("command", "")
            except json.JSONDecodeError:
                cmd = ""
            rc, out = run(sd, cmd, 60)
            msgs.append({"role": "tool", "tool_call_id": tc.get("id"),
                         "content": f"[rc={rc}]\n{out[:2500]}"})

    r = reward_of(sd)
    shutil.rmtree(sd, ignore_errors=True)
    return {"task": task_dir.name, "reward": r, "calls": n_calls,
            "completion_tokens": n_tok, "secs": round(time.time() - t0, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="/opt/hrl_src/tasks")
    ap.add_argument("--url", default="http://127.0.0.1:8010/v1/chat/completions")
    ap.add_argument("--n", type=int, default=4, help="每个任务采样次数")
    ap.add_argument("--turns", type=int, default=6)
    ap.add_argument("--temp", type=float, default=0.8)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default="/data/eval/base.jsonl")
    ap.add_argument("--model", default="mc2b")
    a = ap.parse_args()

    global MODEL_NAME
    MODEL_NAME = a.model
    tasks = sorted(Path(a.tasks).glob("*/"))
    jobs = [(t, a.url, a.turns, a.temp) for t in tasks for _ in range(a.n)]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    results = []
    t0 = time.time()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(lambda x: episode(*x), jobs), 1):
            results.append(r)
            if i % 8 == 0:
                print(f"{i}/{len(jobs)} done, {time.time()-t0:.0f}s", flush=True)
    with open(a.out, "w") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    by = {}
    for r in results:
        by.setdefault(r["task"], []).append(r["reward"])
    solved = {k: sum(v) / len(v) for k, v in by.items()}
    overall = sum(solved.values()) / len(solved)
    learnable = [k for k, v in solved.items() if 0 < v < 1]
    print(json.dumps({
        "tasks": len(tasks), "episodes": len(results),
        "macro_pass@1": round(overall, 3),
        "learnable_tasks": len(learnable),
        "learnable_ids": learnable,
        "solved_all": [k for k, v in solved.items() if v == 1][:10],
        "solved_none": len([k for k, v in solved.items() if v == 0]),
        "avg_calls": round(sum(r["calls"] for r in results) / len(results), 2),
        "minutes": round((time.time() - t0) / 60, 1),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()