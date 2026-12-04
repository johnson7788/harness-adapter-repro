# Harness Adapter RL — 在单张 A800 上复现「在 Harness 内训练」

对一个 2.5B 小模型（MiniCPM5-2B）在**自有任务分布**上做 GRPO，训练出一个"适配器"，
让它在同样的任务上**更准、更省工具调用**。复现目标来自 Hugging Face 的
[Harness adapters at scale](https://huggingface.co/blog/harness-adapters-at-scale)，
但整套东西是在**没有 Docker 的受限容器 + 单卡 A800** 上跑起来的。

## 结果

28 个任务 × 8 次采样，temperature 0.8：

| 配置 | 全部 28 题 | 训练 8 题 | 未见 20 题 | 平均工具调用 |
|---|---|---|---|---|
| base (MiniCPM5-2B) | 0.629 | 0.391 | 0.725 | 5.64 |
| **全参 GRPO 45 步** | **0.790** | **0.734** | **0.812** | **3.46** |
| LoRA 120 步（错误配置） | 0.629 | 0.656 | 0.619 | 4.54 |
| 全参 200 步（熵崩） | 0.094 | 0.047 | 0.113 | 5.76 |

- pass@1 **+16.1pt**（95% CI +6.2 ~ +27.2），训练任务 **+34.4pt**
- 工具调用 **−39%**，completion token **−21%**
- 未训练的任务也涨了 **+8.8pt**（通用策略迁移，不是背题）

## 仓库结构

```
src/hrun/       Harbor 格式任务的运行器（chroot 后端，替代 Docker）
src/proxy/      Harness ↔ vLLM 代理：工具调用归一化 + token 记账
src/tasks/      28 个任务 + 生成器（单文件 bug 修复，带验证器）
src/train/      GRPO 训练脚本 + 评测脚本
configs/        训练/留出划分
results/        五份评测原始数据（每份 224 episodes）+ 汇总表
docs/           复现报告（Markdown / Word）
models/         模型卡（权重不含，见 MODEL_CARD 说明）
```

## 三个关键设计

**1. 用 chroot 替代 Docker。** 目标机器是受限容器：`unshare -U`、`mount` 全部 EPERM，
Docker 跑不了；proot 能启动但 `statx` 未拦截，`ls /app` 会假报不存在。
最终用 `chroot + cp -al 硬链接 rootfs`，每次任务一个沙箱，开销仅 +3.4%。

**2. 代理层吃掉 special token 的坑。** MiniCPM5 把 `<function` / `<param` 做成了 special token，
vLLM 默认 `skip_special_tokens=True` 会把它们从输出里丢掉，表现是"模型不会调工具"。
代理请求 `return_token_ids=True`，用本地 tokenizer 以 `skip_special_tokens=False` 重解码，
再解析成 OpenAI `tool_calls`，顺带把 token 账本落盘。

**3. 奖励严格对齐官方实现**（TRL `examples/async_grpo_harbor`）：

```python
TOOL_BUDGET = 15.0
eff = clip(1.0 - n_tool_calls / TOOL_BUDGET, 0, 1)
reward = correctness + 0.1 * eff        # 只在 correctness >= 1 时加
```

> 我们用 6 作为 budget、并把 episode 限制在 4–6 次工具调用时，训练完全学不动；
> 改成 15 和 12 步之后，同一个模型 45 步就涨了 34pt。**episode 步数预算是这套方法最敏感的旋钮。**

## 快速开始

```bash
# 1. 环境（不要装进系统 python）
uv venv /opt/hrl --python 3.12
uv pip install --python /opt/hrl/bin/python vllm "trl==1.19.0" peft accelerate datasets

# 2. 基础 rootfs（只做一次）
debootstrap --variant=minbase --components=main,universe \
  --include=python3 python3-pip git curl build-essential \
  jammy /opt/rootfs/jammy http://mirrors.aliyun.com/ubuntu/

# 3. 验证任务（oracle=1 / floor=0 / 重跑一致）
python3 src/hrun/hrun.py check --task src/tasks/base-convert

# 4. 训练 45 步
cd src/train
FULL_FT=1 /opt/hrl/bin/python train_p2.py 45 5e-6 /data/runs/v2_45 ../../configs/train_split2.txt

# 5. 评测
bash scripts/run_eval_any.sh /data/runs/v2_45 v2s45 /data/eval/v2s45_n8.jsonl 8
```

## 硬件与耗时

| 项 | 值 |
|---|---|
| GPU | 1× A800-80GB |
| 基座 | MiniCPM5-2B（bf16，约 5GB） |
| 训练 | 全参微调，45 步 ≈ 21 分钟 |
| 单步 | 约 25–50 秒（8 rollouts，12 步上限） |
| 评测 | 224 episodes ≈ 8–11 分钟 |
| 显存 | 训练峰值约 65GB（vLLM 配额 0.15） |

## 已知限制

- 只有 **8 个训练任务**，每步 8 个 rollout 经常采到同一题，任务多样性是最大瓶颈
- **12 步上限**偏紧，`csv-parse`、`median-percentile` 这类多步任务学不动（反而退化）
- 只跑了**单个 seed**，+16.1pt 的置信区间有 ±10pt
- 用的是"最小 harness"（bash 工具 + 循环），还没接真实的 OpenCode / Pi / Hermes
- **没做超级适配器合并**（原文的 LoRA `cat` 合并）

## 致谢

方法来自 Hugging Face 的 harness adapters 系列工作；奖励公式与训练契约参考 TRL 的
`examples/async_grpo_harbor`；任务格式沿用 Harbor。

## License

Apache-2.0
