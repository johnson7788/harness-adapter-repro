#!/bin/bash
# 用法: run_eval_any.sh <model_dir> <served_name> <out_jsonl> [n]
# 起 vLLM（带 LoRA 支持）+ 代理，然后跑评测。
set -u
MD=$1; NAME=$2; OUT=$3; N=${4:-8}
pkill -f "vllm serve" 2>/dev/null; pkill -f mcproxy 2>/dev/null; sleep 4
mkdir -p /data/logs /data/eval
setsid nohup vllm serve "$MD" --tokenizer openbmb/MiniCPM5-2B \
  --served-model-name "$NAME" --max-model-len 16384 --gpu-memory-utilization 0.35 \
  --enable-lora --max-loras 2 --max-lora-rank 64 --port 8000 \
  > /data/logs/vllm_$NAME.log 2>&1 < /dev/null &
for i in $(seq 1 60); do curl -sf -m 3 http://127.0.0.1:8000/health >/dev/null && break; sleep 5; done
setsid nohup python "$(dirname "$0")/../src/proxy/mcproxy.py" --port 8010 \
  > /data/logs/mcproxy_eval.log 2>&1 < /dev/null &
sleep 8
curl -s -m 5 http://127.0.0.1:8010/health; echo
cd "$(dirname "$0")/../src/train" && python eval_agent.py --n "$N" --workers 10 --model "$NAME" --out "$OUT"
