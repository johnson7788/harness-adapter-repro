# 模型卡：MiniCPM5-2B × harness-adapter（全参 GRPO，45 步）

## 基本信息

| 项 | 值 |
|---|---|
| 基座 | [`openbmb/MiniCPM5-2B`](https://huggingface.co/openbmb/MiniCPM5-2B)（apache-2.0） |
| 架构 | LlamaForCausalLM，42 层，hidden 2048，16 头 / 2 KV 头，131k 上下文 |
| 微调方式 | **全参微调**（不是 LoRA） |
| 训练数据 | 8 个自建单文件 bug 修复任务（见 `configs/train_split2.txt`） |
| 训练步数 | 45 步 / 360 个 rollout episode |
| 权重 | **未包含在本仓库**（9.4GB），见下方"获取权重" |

## 训练配置

```python
GRPOConfig(
    per_device_train_batch_size=8,      # = num_generations
    num_generations=8,                   # 组大小
    max_completion_length=3072,          # 整个多轮 episode 的上限
    max_tool_calling_iterations=12,      # 单个 episode 最多工具调用次数
    learning_rate=5e-6,
    warmup_steps=5,
    max_grad_norm=0.3,                   # 梯度裁剪，防一步打崩
    bf16=True,
    beta=0.0,
    loss_type="grpo",
    scale_rewards="group",
    temperature=0.8,
    use_vllm=True, vllm_mode="colocate",
    vllm_gpu_memory_utilization=0.15,
    chat_template_kwargs={"enable_thinking": False},
)
```

奖励（对齐 TRL `examples/async_grpo_harbor`）：

```python
reward = correctness + 0.1 * clip(1 - n_tool_calls/15, 0, 1)   # 仅当 correctness >= 1
```

## 评测结果

28 题 × 8 episodes，temperature 0.8，单次尝试（pass@1）：

| 指标 | base | 本模型 | Δ |
|---|---|---|---|
| 全部 28 题 | 0.629 | **0.790** | +16.1pt（95%CI +6.2 ~ +27.2）|
| 训练 8 题 | 0.391 | **0.734** | +34.4pt |
| 未见 20 题 | 0.725 | **0.812** | +8.8pt |
| 平均工具调用 | 5.64 | **3.46** | −39% |
| 平均 completion token | 484 | ~380 | −21% |

逐题变化见 `results/SUMMARY.md` 与报告第 2.3 节。原始数据在 `results/v2s45_n8.jsonl`。

## 使用

```bash
# 需要：vLLM + 本仓库的代理（MiniCPM5 的工具调用格式需要它）
vllm serve /path/to/v2_45 --tokenizer openbmb/MiniCPM5-2B \
  --served-model-name adapted --max-model-len 16384 --port 8000
python src/proxy/mcproxy.py --port 8010
```

然后把 Harness 的 `base_url` 指向 `http://127.0.0.1:8010/v1`。
**注意**：必须走代理，直接用 vLLM 会因为 special token 被吞而拿不到 `tool_calls`。

## 获取权重

模型 9.4GB，超过 GitHub 单文件限制，未入库。两种方式：

1. **申请**：在本仓库开 issue，或联系作者；
2. **自行复现**：45 步、单卡 A800 约 21 分钟，命令见 README 的"快速开始"。

## 已知偏差

- 训练任务只有 8 个，模型在 `csv-parse`、`median-percentile` 上**退化**（0.12 → 0.00），
  原因是这两个任务需要超过 12 步的探索
- 单 seed，未做多 seed 方差
- 未做 LoRA 合并/超级适配器
