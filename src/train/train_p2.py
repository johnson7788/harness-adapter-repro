#!/usr/bin/env python3
"""
P1 训练脚本：在 chroot 任务沙箱里做 agentic GRPO。

结构（对齐原文的"训练环境=部署环境"思路，但用 chroot 代替 Docker）：
  * 环境 = 一个 bash 工具 + 一个任务沙箱，reset() 铺任务、get_reward() 跑测试
  * 训练器 = TRL AsyncGRPOTrainer（外部 vLLM server 模式）
  * 解析 = 自定义 parse_response，处理 MiniCPM5 的 <function ...> XML

注意：MiniCPM5 的 chat template 原生支持 tools / tool_calls / tool role，
只有"从生成文本里解析 tool_calls"这一步 transformers 推不出来，所以这里补一个。
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import types
from pathlib import Path

from datasets import Dataset
from peft import LoraConfig
from transformers import TrainerCallback
from transformers import AutoTokenizer
from trl import GRPOConfig, GRPOTrainer

MODEL = "/data/models/MiniCPM5-2B"
TASKS = Path("/opt/hrl_src/tasks")
ROOTFS = "/opt/rootfs/jammy"
WORK = Path("/data/grpo_work")
# 对齐 TRL 官方示例 examples/async_grpo_harbor/async_grpo_harbor.py：
#   W_TOOL_EFFICIENCY = 0.3（原文实验用 0.1）
#   TOOL_BUDGET = 15
#   tool_efficiency(n) = clip(1 - n/TOOL_BUDGET, 0, 1)
#   reward = correctness + w * eff   （仅当 correctness >= 1）
W_TOOL_EFFICIENCY = 0.1   # 原文《Harness adapters at scale》用的是 0.1
TOOL_BUDGET = 15.0        # 官方示例的预算
LOOP_MAX = 12             # 单个 episode 最多工具调用次数（原文最多 50 agent steps，受 90 分钟窗口限制折中 12）

FUNC_RE = re.compile(r"<function\s+name=\"([^\"]+)\"\s*>(.*?)</function>", re.S)
PARAM_RE = re.compile(r"<param\s+name=\"([^\"]+)\"\s*>(.*?)</param>", re.S)


# --------------------------------------------------------------------- 沙箱
def prepare_sandbox(task_dir: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-al", ROOTFS, str(dest)], check=True)
    for src, dst in ((task_dir / "environment", "task_env"), (task_dir / "tests", "tests")):
        if src.exists():
            shutil.copytree(src, dest / dst, dirs_exist_ok=True)
    (dest / "app").mkdir(exist_ok=True)
    (dest / "logs").mkdir(exist_ok=True)
    return dest


def chroot_run(sandbox: Path, script: str, timeout: int = 120) -> tuple[int, str]:
    env = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
           "HOME": "/root", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    try:
        p = subprocess.run(
            ["chroot", str(sandbox), "/usr/bin/env", "-i",
             *[f"{k}={v}" for k, v in env.items()], "/bin/bash", "-lc", script],
            capture_output=True, text=True, timeout=timeout,
        )
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"TIMEOUT after {timeout}s"


class TaskEnv:
    """一个 reset() = 抽一个任务、铺一个沙箱；bash() = 在沙箱里执行命令。"""

    def __init__(self, task_dirs, rootfs=ROOTFS, work=WORK, max_steps=LOOP_MAX):
        self.task_dirs = [str(p) for p in task_dirs]
        self.rootfs = str(rootfs)
        self.work = str(work)
        self.max_steps = max_steps
        self.sandbox = None
        self.task_id = None
        self.n_steps = 0
        self.finished = False
        self.instruction = ""

    # --- TRL 调这个拿初始 observation
    def reset(self, **kwargs):
        self.task_id = random.choice(self.task_dirs)
        td = Path(self.task_id)
        self.sandbox = prepare_sandbox(td, Path(self.work) / f"sb-{os.getpid()}-{random.randint(0, 10**9)}")
        self.n_steps = 0
        self.finished = False
        self.instruction = (td / "instruction.md").read_text()
        rc, out = chroot_run(self.sandbox, "bash /task_env/setup.sh", timeout=120)
        if rc != 0:
            print(f"[env] setup failed rc={rc}: {out[:300]}", flush=True)
        return (
            self.instruction
            + "\n\n你可以用 bash 工具执行命令。建议先 `ls /app` 看看代码，改完用 "
              "`cd /app && python3 /tests/test_solution.py` 自测。做完直接说 DONE。"
        )

    # --- 工具
    def bash(self, command: str) -> str:
        """在任务沙箱里执行一条 shell 命令，返回 stdout 与 stderr。

        Args:
            command: 要执行的 shell 命令，例如 `ls /app` 或 `python3 /tests/test_solution.py`。
        """
        if self.sandbox is None:
            return "no sandbox"
        self.n_steps += 1
        if self.n_steps > self.max_steps:
            return "step budget exhausted, please finish now"
        rc, out = chroot_run(self.sandbox, f"cd /app && {command}", timeout=60)
        return f"[rc={rc}]\n{out[:3000]}"

    # --- 奖励
    def get_reward(self) -> float:
        if self.sandbox is None:
            return 0.0
        rc, out = chroot_run(self.sandbox, "cd /app && bash /tests/test.sh", timeout=120)
        reward_file = self.sandbox / "logs" / "verifier" / "reward.txt"
        passed = 0.0
        if reward_file.exists():
            try:
                passed = float(reward_file.read_text().strip().splitlines()[-1])
            except Exception:
                passed = 0.0
        try:
            shutil.rmtree(self.sandbox, ignore_errors=True)
        except Exception:
            pass
        if passed:
            eff = max(0.0, min(1.0, 1.0 - self.n_steps / TOOL_BUDGET))
            return 1.0 + W_TOOL_EFFICIENCY * eff
        return 0.0

    def _cleanup(self):
        if self.sandbox and Path(self.sandbox).exists():
            shutil.rmtree(self.sandbox, ignore_errors=True)


TASK_LIST = None


def task_env_factory():
    dirs = sorted(TASKS.glob("*/"))
    if TASK_LIST:
        keep = set(TASK_LIST)
        dirs = [d for d in dirs if d.name in keep]
    return TaskEnv(dirs)


# --------------------------------------------------------------------- 解析
def _parse(self, ids, prefix=None, tools=None, **kwargs):
    text = self.decode(list(ids), skip_special_tokens=False)
    end_think = "<" + "/think>"
    think = ""
    if end_think in text:
        head, _, text = text.partition(end_think)
        think = head.split("<think>")[-1].strip()
    for junk in ("<|im_end|>", "<|im_start|>", "</s>", "<|endoftext|>"):
        text = text.replace(junk, "")

    calls, cleaned = [], text
    for i, m in enumerate(FUNC_RE.finditer(text)):
        name, body = m.group(1), m.group(2)
        args = {}
        for pm in PARAM_RE.finditer(body):
            v = pm.group(2).strip()
            cd = re.match(r"^<!\[CDATA\[(.*?)\]\]>$", v, re.S)
            args[pm.group(1)] = cd.group(1) if cd else v
        calls.append({"type": "function", "function": {"name": name, "arguments": args}})
    if calls:
        cleaned = FUNC_RE.sub("", text).strip()

    out = {"role": "assistant", "content": cleaned}
    if think:
        out["reasoning_content"] = think
    if calls:
        out["tool_calls"] = calls
    return out


def patch_tokenizer(tok):
    tok.response_template = "<patched>"
    tok.parse_response = types.MethodType(_parse, tok)
    return tok


# --------------------------------------------------------------------- 训练
ENTROPY_FLOOR = 0.005
ENTROPY_PATIENCE = 3


class EntropyGuard(TrainerCallback):
    """熵塌了就别再烧卡：连续 N 步 entropy < floor 直接停。"""

    def __init__(self):
        self.bad = 0

    def on_log(self, args, state, control, logs=None, **kwargs):
        if not logs or "entropy" not in logs:
            return
        ent = logs["entropy"]
        if ent < ENTROPY_FLOOR:
            self.bad += 1
            print(f"[guard] entropy={ent:.3f} < {ENTROPY_FLOOR} ({self.bad}/{ENTROPY_PATIENCE})", flush=True)
            if self.bad >= ENTROPY_PATIENCE:
                print("[guard] 熵持续坍缩，提前停止训练", flush=True)
                control.should_training_stop = True
        else:
            self.bad = 0
        # 奖励塌方（连续 10 步均值 < 0.05）也停
        self.rew = getattr(self, "rew", [])
        self.rew.append(logs.get("reward", 0.0))
        if len(self.rew) >= 10 and sum(self.rew[-10:]) / 10 < 0.05:
            print("[guard] 最近 10 步平均奖励 < 0.05，提前停止", flush=True)
            control.should_training_stop = True


def main():
    global TASK_LIST
    steps = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    lr = float(sys.argv[2]) if len(sys.argv) > 2 else 1e-4
    out = sys.argv[3] if len(sys.argv) > 3 else "/data/runs/p1"
    if len(sys.argv) > 4 and sys.argv[4] != "-":
        TASK_LIST = [t.strip() for t in Path(sys.argv[4]).read_text().split() if t.strip()]
        print(f"[train] task filter: {len(TASK_LIST)} tasks", flush=True)

    tok = patch_tokenizer(AutoTokenizer.from_pretrained(MODEL))

    cfg = GRPOConfig(
        output_dir=out,
        per_device_train_batch_size=8,
        gradient_accumulation_steps=1,
        num_generations=8,
        max_completion_length=3072,
        max_steps=steps,
        learning_rate=lr,
        logging_steps=1,
        logging_first_step=True,
        save_steps=min(40, max(steps // 3, 1)),
        save_strategy="steps",
        save_total_limit=2,
        max_grad_norm=0.3,
        warmup_steps=5,
        report_to="none",
        bf16=True,
        gradient_checkpointing=True,
        use_vllm=True,
        vllm_mode="colocate",
        vllm_gpu_memory_utilization=0.15,
        vllm_max_model_length=6144,
        temperature=0.8,
        max_tool_calling_iterations=LOOP_MAX,
        beta=0.0,
        loss_type="grpo",
        scale_rewards="group",
        log_completions=False,
        chat_template_kwargs={"enable_thinking": False},
    )

    lora = LoraConfig(
        r=32, lora_alpha=64, lora_dropout=0.0, bias="none",
        task_type="CAUSAL_LM", target_modules="all-linear",
    )

    full_ft = os.environ.get("FULL_FT") == "1"
    trainer = GRPOTrainer(
        model=MODEL,
        args=cfg,
        train_dataset=Dataset.from_dict(
            {"prompt": [[{"role": "user", "content": ""}] for _ in range(512)]}
        ),
        processing_class=tok,
        environment_factory=task_env_factory,
        callbacks=[EntropyGuard()],
        **({} if full_ft else {"peft_config": lora}),
    )
    print(f"[train] full_ft={full_ft}", flush=True)
    t0 = time.time()
    trainer.train()
    trainer.save_model(out)
    print(json.dumps({"status": "done", "steps": steps, "lr": lr, "hours": round((time.time()-t0)/3600, 2)}))


if __name__ == "__main__":
    main()