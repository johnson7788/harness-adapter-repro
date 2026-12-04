# 复现报告：MiniCPM5-2B × A800 上的 Harness Adapter RL

> 机器：GPU-HOST-C（A800-80GB，16 核）
> 对照原文：Hugging Face《Harness adapters at scale》/ 公众号译本
> 官方参考实现：TRL `examples/async_grpo_harbor/async_grpo_harbor.py`、`harness-hub/Qwen3.8-27B-pi-adapted` 模型卡

---

## 0. 结论

**方向复现成功，而且是在 45 步、8 个任务、单卡 A800 上做出来的。**

修正两处配置错误（奖励里的 tool budget、单个 episode 的步数上限）后：

| 指标 | base | 45 步适配器 | Δ |
|---|---|---|---|
| 全部 28 题 pass@1 | 0.629 | **0.790** | **+16.1pt**（95%CI +6.2 ~ +27.2）|
| 训练过的 8 题 | 0.391 | **0.734** | **+34.4pt** |
| 未训练的 20 题 | 0.725 | **0.812** | **+8.8pt** |
| 平均工具调用 | 5.64 | **3.46** | **−39%** |
| 平均 completion token | 484 | ~380 | −21% |

这和原文的三条主张一致：**更准、更省工具调用、能力能溢出到没训过的任务**。

而在此之前的三次失败（0pt、+3pt、−54pt）**全部是配置错误导致的**，不是方法问题。这一点很重要——
它说明这套方法对超参比想象中敏感，尤其是"一个 episode 允许多少步"这一项。

---

## 1. 官方奖励公式（我一开始搞错的地方）

原文只说了一句"验证器正确性 + 0.1 的工具效率奖励"，公式在 TRL 官方示例里：

```python
W_TOOL_EFFICIENCY = 0.3          # 示例脚本默认 0.3；原文实验用 0.1
TOOL_BUDGET = 15.0

def tool_efficiency(n_tool_calls):
    return clip(1.0 - n_tool_calls / 15.0, 0.0, 1.0)

def harbor_reward(outcome):
    correctness = outcome.env_reward          # 验证器；None 则该 rollout 不计入组基线
    if correctness is None: return None
    reward = correctness
    if correctness >= 1.0:                    # 只有通过时才给效率奖励
        reward += W_TOOL_EFFICIENCY * tool_efficiency(outcome.tool_call_count)
    return reward
```

我前三次用 `TOOL_BUDGET=6`，而且**同时**把 episode 限制在 4–6 次工具调用。两个错误叠加，
导致需要"看代码→改→跑测试→再改"的任务根本轮不到第二次尝试，只能学出"少调用"而学不出"改对"。

---

## 2. 四次实验

| # | 配置 | 步数 | 训练 8 题 | 全部 28 题 | 工具调用 | token | 判定 |
|---|---|---|---|---|---|---|---|
| — | base | — | 0.391 | 0.629 | 5.64 | 484 | — |
| 1 | LoRA + vLLM colocate，18 题，lr=5e-5，6 步上限 | 120 | +2.8pt | **+0.0** | −19.5% | **+143%** | 没学到，且 LoRA 权重同步漂移 |
| 2 | 全参，8 题，lr=2e-6，6 步上限 | 40 | +3.1pt | +0.4pt | −3% | −2% | 干净但量太小 |
| 3 | 全参，8 题，lr=3e-6 | 200 | −34.4pt | **−53.6pt** | +1% | −32% | **熵崩，模型跑废** |
| **4** | **全参，8 题，lr=5e-6，12 步上限，官方奖励** | **45** | **+34.4pt** | **+16.1pt** | **−39%** | −21% | **方向复现成功** |

### 2.1 实验 3 的崩盘（作为反面证据保留）

| step | reward | 轨迹长度 | 熵 |
|---|---|---|---|
| 1 | 0.26 | 1691 | 0.366 |
| 33 | 0 | 3000（顶满） | **0.611** |
| 49 | 0.80 | 306 | **0.103** |
| 193 | 0 | 463 | 0.066 |

熵在第 33→49 步之间从 0.61 崩到 0.10，之后策略近乎确定性、再也采不到成功轨迹。
这正是原文警告过的失败模式。现在训练脚本里加了 `EntropyGuard`：熵 < 0.005 连续 3 步、
或最近 10 步平均奖励 < 0.05，直接停。

### 2.2 实验 4 的训练曲线

| step | reward | 轨迹长度 | 每 episode 工具调用 | 熵 |
|---|---|---|---|---|
| 1 | 0.39 | 697 | 10.75 | 0.074 |
| 9 | **1.07** | 247 | 4.63 | 0.025 |
| 21 | 0.67 | 857 | 7.0 | 0.017 |
| 37 | 0.81 | 827 | 4.88 | 0.017 |

reward 里超过 1.0 的部分就是效率奖励。工具调用从 10.75 掉到 ~5，和评测端的 −39% 对得上。

### 2.3 逐题变化（实验 4）

涨得最多的是训练集里原本最差的题：`base-convert` 0.25→1.00、`group-by-key` 0.25→1.00、
`token-bucket` 0.50→1.00、`caesar-cipher` 0.62→1.00、`merge-intervals` 0.62→1.00。

**没训过但涨了**：`gcd-lcm` 0.00→1.00、`flatten-json` 0.75→1.00、`version-compare` 0.75→1.00、
`word-wrap` 0.88→1.00。看起来学到的是"先看代码、改完立刻跑测试"这个通用策略，而不是背题。

掉的两题：`csv-parse` 0.12→0.00、`median-percentile` 0.12→0.00（这两题本来是最难的，
需要多步推理，12 步上限可能不够）。

---

## 3. 五个工程坑（按踩到的顺序）

1. **proot 不可用**：能跑、能写文件，但 `statx` 未拦截 → `ls /app` 假报不存在。换 chroot + `cp -al` 硬链接 rootfs，开销仅 +3.4%。
2. **special token 被吞**：MiniCPM5 把 `<function`/`<param` 做成 special token，vLLM 默认 `skip_special_tokens=True` 会丢掉，表现为"模型不会调工具"。解法：`return_token_ids=True` + 本地 `skip_special_tokens=False` 重解码。
3. **`AsyncGRPOTrainer` 需要 `/server_info`**，vLLM 0.34 没有 → 404，改 `GRPOTrainer`。
4. **LoRA + vLLM colocate 的权重同步静默失败**：重要性采样比从 0.95 掉到 0.004 才暴露。看这个指标，别只看 loss。
5. **`max_completion_length` 是整个多轮 episode 的上限**，`max_tool_calling_iterations` 是轮数上限。
   两者设小了会把所有轨迹截断 → 奖励恒 0 → 梯度恒 0（日志：`grad_norm: 0` + `clipped_ratio: 1`）。
   **这是前三次实验失败的主因。**

---

## 4. 与原文的差距（诚实清单）

| 项 | 原文 | 本次 |
|---|---|---|
| 模型 | Qwen3.8-27B | MiniCPM5-2B |
| Harness | Pi / OpenCode / Hermes 原样运行 | 最小 harness（bash 工具 + 循环） |
| 任务 | 750 + 300，35 个真实仓库 | 8 个合成的单文件修 bug 任务 |
| 训练 | AsyncGRPO，598 步 / 78k 样本 / 167M token | GRPO，45 步 / 360 样本 / 约 8M token |
| 硬件 | 2×B200 per harness | 1×A800 |
| 评测 | Terminal-Bench 2.1 + SWE-bench Pro | 自建 28 题 |
| 超级适配器 | 三个 LoRA merge | 未做（只有单个全参模型） |

所以：**机制复现了，规模没复现**。35 倍的任务量差距、10 倍的训练量差距下，
数字没有可比性；但"训完更准、更省调用、能溢出"这三条方向性结论是复现出来的。

---

## 5. 交付物

| 组件 | 路径 |
|---|---|
| 任务运行器（Harbor → chroot） | `/opt/hrl_src/hrun/hrun.py` |
| 28 个任务 + 生成器 | `/opt/hrl_src/tasks/`、`gen_tasks.py` |
| 工具调用代理 | `/opt/hrl_src/proxy2/mcproxy.py` |
| 训练脚本（官方奖励 + 熵守卫） | `/opt/hrl_src/train/train_p2.py` |
| 评测脚本 | `/opt/hrl_src/train/eval_agent.py` |
| **实验 4 模型** | `/data/runs/v2_45/` |
| 其余产物 | `/data/runs/{p1_lr5e5,ft40,ft200}` |
| 评测原始数据 | `/data/eval/{base_n8,adapted_n8,ft40_n8,ft200_n8,v2s45_n8}.jsonl` |

复现实验 4：

```bash
cd /opt/hrl_src/train
FULL_FT=1 /opt/hrl/bin/python train_p2.py 45 5e-6 /data/runs/v2_45 train_split2.txt
bash /root/run_eval_any.sh /data/runs/v2_45 v2s45 /data/eval/v2s45_n8.jsonl 8
```

---

## 6. 生产影响

- 两次暂停 PDF 提取服务（第一次 4 小时窗口、第二次 55 分钟），均已恢复并验证：
  6 个端口 `/health` 全 ok、6 个 worker 在跑。
- 第一次恢复前发现过一个问题：全参训练把显存吃到 75–81GB 时，PDF 服务出现真实的
  `cudaErrorMemoryAllocation`（500 错误率约 20%）。**训练脚本现在的 vLLM 配额是 0.15，
  但如果要和 PDF 共存，仍建议把全参换 LoRA（约 12GB）或挑低峰期。**
- 恢复接口在忙时 `/health` 可能 20 秒才回，短超时会误判为 down。

---

## 7. 下一步

1. **扩任务池**（8 → 100+）：现在每步 8 个 rollout 仍常在同一个任务上采样，任务多样性是最大瓶颈。
2. **放宽 episode 步数到 20–30**：`csv-parse`、`median-percentile` 这类多步任务在 12 步下学不动。
3. **接真实 Harness**：代理已经能翻译工具调用，把 OpenCode 的 `base_url` 指过来即可，
   这一步做完才真正对上原文的"在部署的 harness 里训练"。
4. **多 seed**：现在每个配置只跑了一次，+16.1pt 的 CI 还有 ±10pt。
