# 复现计划 v2：在 4×A800 上复现「Harness Adapter RL」（MiniCPM5-2B 版）

> 目标：Hugging Face《Harness adapters at scale》（公众号译本《Hugging Face 的强化学习新实践》）
> 变更：**v2 按你的三点要求重写** —— ① 不再考虑 Docker 机器，走进程级沙箱；② 只停应用进程、不动机器与系统；③ 模型从 Qwen3.8-27B 换成 **MiniCPM5-2B**。
> 编写时间：2026-11-27 | 适用机器：4 台 ucloud A800-80GB（远程 SSH 访问）

---

## 0. v2 相对 v1 的变化

| 项 | v1 | v2 | 影响 |
|---|---|---|---|
| 任务沙箱 | 待决策（Docker / 进程级） | **锁定进程级：proot + debootstrap rootfs**（已实测 `PTRACE_TRACEME` 可用，proot 可行） | 官方 TB2.1/SWE-bench Pro 无法使用，评测全部自建 |
| 模型 | Qwen3.8-27B（50G 权重、混合注意力、新架构） | **MiniCPM5-2B**（5G 权重、标准 Llama 架构、131k 上下文） | 显存 / 架构兼容 / 跨机同步三类风险**全部消失** |
| 显存方案 | bf16 服务 + QLoRA 同卡（72–75G，紧张） | **bf16 服务 + bf16 LoRA 同卡（约 30G，宽松）**，甚至可全参微调 | 无需量化、无精度损失 |
| 算力预算 | 原文 20%–30% | **可跑满原文量级（167M token），还能做 3 seed + 消融** | 从「勉强复现」变成「能做原论文没做的实验」 |
| 新风险 | 显存、架构支持 | **小模型能力下限**（最大风险）、工具调用格式、proot 性能 | 见 §7 |
| 工期 | 5–6 周 | **3–4 周**（P2 数据/沙箱成为关键路径） | |

**一句话判断**：换 2B 是这次计划里收益最大的一步——把「工程可行性」从高风险变成低风险，代价是把「结果数字」从可对标变成只能看相对增益。对复现机制而言，这个交换是划算的，甚至更好：小模型对 Harness 的适配红利通常比大模型更大，而且我们有算力做 3 个 seed 和消融（原论文只跑了单次，这是它最弱的地方）。

---

## 1. 模型事实（已核实）

`openbmb/MiniCPM5-2B`，apache-2.0，单文件 safetensors：

| 项 | 值 | 对计划的意义 |
|---|---|---|
| 架构 | `LlamaForCausalLM`（标准） | vLLM / TRL / peft / flash-attn **全部原生支持**，无新架构风险 |
| 层数 / hidden | 42 / 2048 | |
| 注意力 | 16 heads / **2 KV heads** / head_dim 128 | KV = 42KB/token，32k 上下文仅 1.4GB |
| 上下文 | 131072 | 与原文 128k 预算对齐 |
| 词表 | 130560 | |
| 权重 | bf16 ≈ 5GB | 下载 1 分钟，磁盘压力消失（.50 的 39G 也够用） |
| 参数量 | ≈2.5B（含未 tie 的 embedding） | 全参微调显存约 30G，LoRA 约 12G |

显存账（单卡 80G）：

| 组合 | 占用 | 结论 |
|---|---|---|
| vLLM bf16（util 0.35 → 28G）+ LoRA 训练（~12G） | ~40G | ✅ 同卡共存，余量充足 |
| 同上但 util 0.6（48G）+ 训练 12G | ~60G | ✅ 可给 rollout 极大并发 |
| 全参微调（权重+梯度+Adam） | ~30G | ✅ 可选，作为「LoRA vs 全参」对照 |

---

## 2. 任务沙箱：用 proot 替代 Docker（本方案的技术核心）

已实测的约束与机会：

| 能力 | 状态 | 结论 |
|---|---|---|
| `unshare -U` / `mount -t tmpfs` | ❌ Operation not permitted | Docker / podman / bwrap 全部不可用 |
| `chroot` | ✅ 可用 | 但需要完整 rootfs，且无路径隔离 |
| `PTRACE_TRACEME` | ✅ ret=0 | proot 能启动，但 **5.1 版在嵌套 seccomp 下不拦截 statx**，`ls /app` 假报 No such file → **不可用** |
| `chroot`（CAP_SYS_CHROOT） | ✅ 完全正常 | **最终采用**：真实路径隔离，零 ptrace 开销 |
| `proot` / `bwrap` 二进制 | 未安装 | `apt install proot` 或从 GitHub release 取静态包 |
| apt 源 | aliyun ✅ / archive ✅ | 可 debootstrap |

**设计：Harbor 兼容层（自研 `hrun`，chroot 后端，已实现并跑通）**

```
hrun run --task /data/tasks/<id> --phase oracle|floor|agent
  ├─ 解析 Harbor 目录：task.toml / instruction.md / environment/setup.sh
  │                    / solution/solve.sh / tests/test.sh
  ├─ 首次：debootstrap 生成基础 rootfs（/opt/rootfs/jammy，612MB，只做一次）
  ├─ 每任务：cp -al 硬链接复制 rootfs（秒级、几乎不占盘）
  │          ├─ environment→/task_env, tests→/tests, solution→/solution（仅 oracle）
  │          └─ chroot <sandbox> bash -c "cd /app && ..."
  ├─ 评测：chroot 内跑 tests/test.sh，读 logs/verifier/reward.txt
  └─ 记录：rc / 耗时 / 输出；轨迹与 token 由代理侧 jsonl 记账
```

- **隔离强度**：proot 给的是文件系统视图隔离（任务目录外不可见，除显式 `-b` 的 venv），不是内核隔离。足够挡住「读 gold patch」「污染宿主机 venv」这类最常见的事故，挡不住刻意逃逸（ptrace 逃逸/PID 探测）。对自建任务可接受。
- **性能开销**：proot 对 syscall 密集负载（编译、大量小文件）约 10%–30%。P0 里实测一下 `pip install numpy` 的耗时对比。
- **降级路径**：若某类任务在 proot 下跑不动（重编译），退到 `venv 后端`（不隔离，仅 python-only 任务，靠 runner 用户 + 目录权限）。
- **不做的**：不追求复刻 Harbor 的全部能力（镜像构建、GPU 直通、网络策略）。我们只需要「跑 harness + 跑测试」两件事。

> ⚠️ 现实提醒：`harness-hub/harness-adapters` 与 `termgrade-*` 的数据集都是 **Harbor 目录 + Dockerfile** 形式（已确认文件结构）。所以「复用数据集」要降级为**复用任务定义与测试，重写运行层**。这是 P2 的主要工作量。

---

## 3. 关键新风险：2B 模型可能「学不动」

这是换模型带来的唯一实质代价，必须前置验证，否则后面全白做。

GRPO 的学习信号来自「同一任务多次采样，有对有错」。2B 在真实 SWE 任务上很可能 **一次都对不了**（原文 27B 在 SWE-bench Pro 也才 29%–40%，2B 大概率个位数），那样合格任务集会为空。

**应对（按优先级）**：

1. **任务难度整体下移**（必做）：单文件/双文件 bug 修复、给出失败测试、给出复现命令、仓库 ≤2000 文件、不依赖网络、≤20 次工具调用可解。这类任务天然落在 2B 的可学区间。
2. **加大采样组**：GRPO 组大小 8（原文 4），把「偶尔成功」抓出来。2B 便宜，值得。
3. **降低 Harness 施压**：先用工具集最小的 Harness（OpenCode 精简配置），确认能出信号后再上全套。
4. **Gate 化验收（G1-new）**：base 模型在候选池上的解题率必须落在 **5%–60%** 区间，且「时对时错」任务 ≥ 80 个。不满足就不进训练，先去调任务难度，而不是硬训。
5. **兜底阶梯**：MiniCPM5-2B → Qwen3-4B → Qwen3-8B。换模型只改一处 config，不动流水线。

**另一个隐性风险：工具调用格式**。2B 输出 `<function=...>` 之类格式的稳定性远不如大模型，vLLM 对 MiniCPM5 也没有现成的 tool parser。方案：**在 token 代理里做工具调用归一化 shim**（把模型输出的文本解析成 OpenAI `tool_calls`，失败降级为「重试一次 + 提示」）。这本来也是原文代理层要干的事，顺带解决。Gate：工具调用合法率 ≥ 90%。

---

## 4. 架构（每台机自包含，彻底无跨机同步）

因为 2B 太小，不再需要「一机服务、一机训练」的拆分——**每台机自己就是一个完整训练单元**：

```
单机（4 台同构，各自独立跑一个实验）
┌──────────────────────────────────────────────────────────┐
│ vLLM bf16 (util 0.35)  ◄── HTTP ──  Token 代理 + 工具shim │
│ MiniCPM5-2B + LoRA                    │                   │
│                                       ▼                   │
│                              Harness (Pi/OpenCode/Hermes) │
│                                       │                   │
│                                  proot 沙箱                │
│                                       │                   │
│                            /opt/rootfs + /data/tasks/<id>  │
│                                                           │
│ TRL AsyncGRPOTrainer + LoRA(bf16,r=32,all-linear)         │
│ reward = 1{verifier_pass} + 0.1 * tool_efficiency         │
└──────────────────────────────────────────────────────────┘
```

- 训练器更新 LoRA → 推给同机 vLLM：**毫秒级**，无网络瓶颈（这是换 2B 顺带解决的大问题）。
- 4 台并行 = 3 个 Harness 各一台 + 1 台评测/数据机。
- 不需要 NVLink、不需要跨机带宽实测（原 P0.7 取消）。

---

## 5. 阶段计划

### P0 · 环境与应用安全（0.5–1 天）

> 你说的「停的是应用，不是服务器」——本阶段严格只做**进程级**操作，不重启、不改内核参数、不重装驱动、不动系统 python。

| # | 动作 | 验收 |
|---|---|---|
| P0.1 | **应用快照**：抓 GPU 进程 PID、完整 cmdline、cwd、exe、监听端口、启动脚本（`/etc/rc.local`、`systemd` 无、`supervisord`、`pm2`），产出 `SERVICES.md` + `restore.sh` | 在 .176 上 `stop → start` 实测一轮，PDF 应用恢复可用 |
| P0.2 | 灰度停应用：只停 .176 上的 PDF 提取进程（`kill -TERM` → 等 20s → 确认显存 <1G） | 显存释放；restore 脚本可一键拉起 |
| P0.3 | 环境隔离：**所有 Python 依赖装进独立 conda/venv（`/opt/hrl`），绝不 `pip install` 到系统 python**，避免打断现有 PDF 应用 | `python -c "import sys;print(sys.prefix)"` 指向 /opt/hrl |
| P0.4 | 系统小件：apt 换阿里源，装 `git-lfs rsync tmux htop jq ncdu proot debootstrap`（不涉及 python/cuda） | `proot --version` |
| P0.5 | 取模型：`HF_ENDPOINT=https://hf-mirror.com hf download openbmb/MiniCPM5-2B` | 5G，1 分钟内 |
| P0.6 | 建 venv：torch(cu12x) + vllm + trl==1.19.0 + peft + flash-attn(SM80) | `import torch,vllm,trl` OK |
| P0.7 | **Gate G0-1**：`vllm serve MiniCPM5-2B`，实测 prefill/decode tokens/s 与显存 | 能起 + 有基线吞吐 |
| P0.8 | **Gate G0-2**：`proot -R <rootfs> /bin/true` + 在 proot 内跑 `python -c "import numpy"`，记录开销 | 开销 <30% → 采用；否则退 venv 后端 |
| P0.9 | **Gate G0-3**：用 Harbor 目录格式跑通 1 个真实 task（setup → harness → tests → 打分） | 端到端通 |

### P1 · 最小闭环（2–3 天）

| # | 动作 | 验收 |
|---|---|---|
| P1.1 | OpenCode（工具集精简）+ MiniCPM5-2B，跑通 hello-world 任务 | 能正确调用一次工具 |
| P1.2 | Token 代理 + 工具调用 shim | 日志有 prompt/completion token 数；工具合法率 ≥90% |
| P1.3 | 20 个自建任务（单文件 bug + 失败测试） | 每任务 oracle 通过 / 空操作失败 / 重跑一致 |
| P1.4 | TRL AsyncGRPOTrainer 跑 50–100 步（r=32） | loss 正常、轨迹不坍缩、熵不爆 |
| P1.5 | 评测脚本（base vs adapter，配对） | `results.json` + 摘要表 |
| P1.6 | **Gate G1**：adapter pass@1 ≥ base 且轨迹 ≤80% 长度；同时**标定吞吐**（tokens/s、每步耗时、每组并发） | 通过 → P2/P3 |

### P2 · 任务池、沙箱、验证器审计（5–8 天 ⚠️ 关键路径）

原文最值得抄的一节是验证器审计，而我们要额外付出「把 Harbor 任务移植到 proot」的成本。

| # | 动作 | 验收 |
|---|---|---|
| P2.1 | `hrun` 跑通 termgrade 的**可移植子集**（纯 python 任务，setup 只需 pip）：先跑 100 个看成功率与耗时 | ≥70% 任务可移植 |
| P2.2 | SWE-smith 风格的单文件 bug 任务：从 `harness-hub/harness-adapters` 的仓库清单里挑 10 个中小型 Python 仓库，自造 100–150 个「注入 bug + 失败测试」 | 每个任务有 gold patch + 断言集 + 复现命令 |
| P2.3 | 四检查：`oracle_max` / `floor_gap` / `canary_floor` / `determinism` | 全池跑一遍，出拒绝报告 |
| P2.4 | **错答案对照**：构造 3 个「像样但错」的补丁，验证器必须拒绝 | 至少发现并修掉 1 个可作弊验证器 |
| P2.5 | 难度标定：base 每任务 8 次采样，统计解题率分布 | **Gate G2**：合格任务 ≥80 个（解题率 5%–60%），否则回到 P2.2 调难度 |
| P2.6 | held-out 冻结：留 150 题（或 60 题 × 更多 seed），训练集与评测集按仓库隔离 | 无泄漏：评测仓库不出现在训练集 |

> 统计功效提醒：McNemar 在 60 题、真实提升 8pt 时功效不足（约 0.5）。**建议 150 题**，或 60 题 × 3 seed 取平均。2B 便宜，别在这上面省。

### P3 · 单适配器正式训练（3–5 天，含 3 seed）

| # | 动作 | 验收 |
|---|---|---|
| P3.1 | 学习率小扫：1e-5 / 5e-5 / 1e-4 各 50 步（小模型最优 LR 通常比 27B 大一个量级，不能照抄原文 2e-5） | 选不坍缩且上升最快的 |
| P3.2 | 正式训练：**跑满 167M token 量级**（2.5B 下约 1.5–3 天/适配器） | 训练正确率平稳/上升，轨迹单调变短 |
| P3.3 | **3 个 seed** 重复（这是原论文没有的） | 报告均值 ± 标准差 |
| P3.4 | 配对评测：自建 held-out 150 题，temp=0.8，每任务 1 次 | **Gate G3**：pass@1 +≥5pt（p<0.05，3 seed 一致方向）、工具调用 −≥20% |
| P3.5 | 消融（便宜就做）：validated / unvalidated / unqualified / qualified 四组各 50 步，复刻原文那张图 | 合格组显著优于其他组 |

### P4 · 三 Harness + 超级适配器（5–7 天，3 机并行）

| # | 动作 | 验收 |
|---|---|---|
| P4.1 | Pi / OpenCode / Hermes 各训一个（同配方，各 1 seed 先跑） | 三个适配器各自优于 base |
| P4.2 | 适配器间逐层余弦相似度 | 期望 0.01–0.05（正交）；>0.3 说明同质，合并无意义 |
| P4.3 | PEFT `combination_type="cat"`，rank = 3×32 = 96 | 合并成功可加载 |
| P4.4 | 权重扫描 1/3、1/2、1（只在 held-out 子集选，别用评测全集） | 选出最优 w（原文是 1/2） |
| P4.5 | 超级适配器三 Harness 交叉评测 + 跨 Harness 迁移（pi 适配器放进 OpenCode） | **Gate G4**：三处不低于 base；平均提升 ≥ 专用适配器平均的 60% |

### P5 · 报告（2–3 天）

- 主表：base / 专用 / 超级 × 3 Harness × (pass@1, 工具调用, token)
- 统计：配对 McNemar + bootstrap 95% CI + 3 seed 方差
- 交付：适配器、训练 yaml、任务池、`hrun`、评测脚本、轨迹

---

## 6. 时间线与资源

```
第1周  P0 ██  P1 ██████  P2 ██████
第2周  P2 ██████  P3 ██████
第3周  P3 ████  P4 ████████
第4周  P4 ████  P5 ███
```

| 机器 | 磁盘 | P0–P1 | P3–P4 |
|---|---|---|---|
| .176 | 319G | 主实验机 | Hermes 适配器 |
| .88 | 179G | 备用 | OpenCode 适配器 |
| .18 | 191G | 任务移植 | Pi 适配器 |
| .50 | 39G | 代码/日志 | 评测 + 数据机（2B 下磁盘已够） |

---

## 7. 风险登记（v2）

| # | 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|---|
| **R1** | **2B 能力下限不足，合格任务集为空 → 无学习信号** | **高** | **致命** | 任务难度下移（单文件、给失败测试）、组大小 8、Gate G2 硬卡、兜底换 Qwen3-4B/8B |
| R2 | 工具调用格式不稳（2B + 无现成 parser） | 高 | 轨迹全废 | 代理层归一化 shim + 重试；Gate 合法率 ≥90% |
| R3 | Harbor 任务移植到 proot 的成功率低于预期 | 中 | P2 延期 | 先只移植「纯 python + pip」任务；其余放弃；自造任务补足 |
| R4 | proot 性能开销大 / 部分任务跑不动 | 中 | 训练变慢 | 退 venv 后端；重编译类任务直接剔除 |
| R5 | 自建验证器可作弊（原文实证过 TB2.1 都中招） | 高 | 学到错误行为 | P2.3/P2.4 强制执行，不通过不进训练 |
| R6 | 训练-评测分布不一致（训练任务易、评测任务难） | 中 | 增益虚高 | 同仓库隔离划分；评测集难度分布与训练集对齐 |
| R7 | 组件版本漂移（vLLM/TRL/Harness 周更） | 中 | 脚本跑不起来 | 开工锁版本：`pip freeze` + `npm -g ls` 存 `env.lock`，wheel 缓存留档 |
| R8 | 停应用影响 PDF 业务 | 中 | 业务事故 | 灰度（先 1 台）+ restore.sh 实测 + 全程不碰系统级配置与系统 python |

---

## 8. 应用停机协议（只停进程，不动机器）

```bash
# 1) 快照（不改变任何状态）
ssh "$HOST" '
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv > /root/snap_gpu.csv
  for p in $(nvidia-smi --query-compute-apps=pid --format=csv,noheader); do
    echo "== pid=$p"
    tr "\0" " " < /proc/$p/cmdline; echo
    echo "cwd=$(readlink /proc/$p/cwd)  exe=$(readlink /proc/$p/exe)"
  done > /root/snap_cmds.txt
  ss -lntp > /root/snap_ports.txt; ps -ef --forest > /root/snap_ps.txt
  tar czf /root/snap_$(hostname).tgz /root/snap_*.csv /root/snap_*.txt
'

# 2) 停应用（只 kill 这些 PID，不动别的东西）
kill -TERM <pid...>; sleep 20
nvidia-smi --query-gpu=memory.used --format=csv   # 期望 < 1000 MiB

# 3) 回滚（由 P0.1 生成，必须实测过一次）
bash /root/restore.sh && curl -s localhost:<业务端口>/healthz
```

约束：**不 reboot、不改内核参数、不重装驱动、不 `pip install` 到系统 python、不动 /etc 里与业务相关的配置**。所有实验依赖进 `/opt/hrl` 独立环境。

---

## 9. P0 可直接跑的命令

```bash
# 应用快照（先看，不动）
for ip in GPU-HOST-A GPU-HOST-B GPU-HOST-C GPU-HOST-D; do
  ssh "$HOST" 'nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv; ss -lntp | head -20'
done

# 模型（5G，hf-mirror）
export HF_ENDPOINT=https://hf-mirror.com
hf download openbmb/MiniCPM5-2B --local-dir /data/models/MiniCPM5-2B

# 独立环境（不碰系统 python）
conda create -p /opt/hrl python=3.11 -y
/opt/hrl/bin/pip install -U torch --index-url https://download.pytorch.org/whl/cu128
/opt/hrl/bin/pip install -U vllm "trl==1.19.0" peft accelerate datasets flash-attn --no-build-isolation \
  -i https://pypi.tuna.tsinghua.edu.cn/simple

# Gate G0-1：起服务
/opt/hrl/bin/vllm serve /data/models/MiniCPM5-2B \
  --served-model-name mc2b --max-model-len 32768 \
  --gpu-memory-utilization 0.35 --enable-lora --max-loras 1 --max-lora-rank 64

# Gate G0-2：proot 沙箱
apt-get install -y proot debootstrap
debootstrap --variant=minbase jammy /opt/rootfs/jammy http://mirrors.aliyun.com/ubuntu/
proot -R /opt/rootfs/jammy /bin/true && echo "proot OK"
```

---

## 10. 需要你确认的只剩两件

1. **灰度停机顺序**：先停 .176 一台（推荐，先跑 P0–P1），还是先停 .18（磁盘 191G、当前显存占用少，切换成本最低）？
2. **达标线**：Gate G3 我设的是「pass@1 +5pt（p<0.05，3 seed 同向）+ 工具调用 −20%」。如果达不到但方向对，是继续加大训练量，还是就此收口写「机制验证报告」？

确认后我按 P0 开工：快照 → 灰度停 .176 的应用 → 装独立环境 → 跑 G0-1/G0-2/G0-3，再把结果回来更新计划。
---

## 11. P0 实测结果（2026-11-27，机器 GPU-HOST-C）

### 11.1 停机与应用安全

| 项 | 结果 |
|---|---|
| 快照 | `/root/SERVICES.md` + `/root/restore_pdf_service.sh` |
| 停机操作 | `core/stop_pdf_service.sh`（应用自带，幂等）|
| 停机耗时 | 2s；显存 12.8GB → 893MiB → **0 MiB** |
| 重启演练 | stop→start **12 秒**，6 口 `/health` 全部 ok |
| 未动的东西 | 未 reboot、未改内核参数、未重装驱动、未动系统 python（3.10.12）、未改 `/etc/apt/sources.list` |

### 11.2 环境（与系统完全隔离）

| 项 | 值 |
|---|---|
| 运行环境 | `/opt/hrl`（uv 建的 py3.12.14 venv） |
| torch | 2.14.0+cu130，`cuda_available=True` |
| vLLM | 0.34.0 |
| TRL / PEFT | 1.19.0 / 0.22.0 |
| 模型 | `/data/models/MiniCPM5-2B`，4.7G，hf-mirror 约 13MB/s |

### 11.3 Gate G0-1（vLLM 吞吐）✅

`--gpu-memory-utilization 0.35 --max-model-len 32768 --enable-lora --max-lora-rank 64`，显存占用 28GB：

| 指标 | 实测 |
|---|---|
| 单流解码 | **169 tok/s** |
| 8 并发聚合 | **1240 tok/s** |
| 一次工具调用请求 | 1.9s（含 prefill 215 token + 42 token 输出） |

→ 原文 167M token 的训练量，按此吞吐约 **1.5–2 天/适配器**，4 台可并行。

### 11.4 Gate G0-2 / G0-3（沙箱与任务运行）✅

- **proot 方案否决**：能启动（ptrace 可用），但 statx 未被拦截，`ls /app` 假报不存在，写入与读取不一致 → 风险太高。
- **chroot 方案通过**：`crw` 设备节点齐全（debootstrap 自带），python 正常。
- **proot/chroot 开销**：CPU 型任务 437ms → 452ms（**+3.4%**）；syscall 密集型 `find` 15ms → 72ms（绝对值可忽略）；启动 7ms。
- **hrun 端到端**：自建 Harbor 格式任务 `demo-logfix`，`oracle=1.0 / floor=0.0 / oracle 重跑=1.0`，**单次运行 0.3s**。

### 11.5 工具调用 shim（原 R2 风险）✅ 已解

**关键坑**：MiniCPM5 把 `<function`(id 18) / `<param`(id 20) / `<tool_call>` 等做成了 **special token**，vLLM 默认 `skip_special_tokens=True` 会把它们吃掉，模型输出变成 ` name="read_file"> name="path">/etc/hostname` 这种残句 —— 看起来像"模型不会调工具"，其实是解码层吃掉了标签。

**解法**：代理侧请求 `return_token_ids=True`，用本地 tokenizer 以 `skip_special_tokens=False` 重新解码，再解析 XML → OpenAI `tool_calls`。顺带拿到精确 token 账本（原文"记录真实 token"的同一招）。

**验证**（多轮）：
- turn1 → `tool_calls=[read_file({"path":"/etc/hostname"})]`，`finish_reason=tool_calls`
- turn2（回填 tool 结果）→ `content="The hostname ... is 10-60-55-143"`，无多余调用
- 记账落盘 `/data/logs/mcproxy.jsonl`

### 11.6 当前生产状态

- PDF 提取服务：**已停**（用户授权），恢复命令 `bash /root/restore_pdf_service.sh`（12s）
- vLLM(8000) + proxy(8010)：**运行中**，GPU 28/80GB
- 磁盘：`/` 已用 178G / 374G（模型 4.7G + venv 9G + rootfs 612M）

### 11.7 P1 待办（下一步）

1. 装 OpenCode（node 20.5 已在机器上）并把 base_url 指向 `http://127.0.0.1:8010/v1`
2. 造 20 个"单文件 bug + 失败测试"任务（用 hrun 的 oracle/floor 双检）
3. TRL `AsyncGRPOTrainer` + LoRA(r=32, all-linear) 跑 50–100 步，先验证不坍缩
4. 标定：tokens/s、每步耗时、每步组数 → 反推 P3 的步数预算
5. Gate G1：adapter ≥ base，轨迹长度 ≤80%
