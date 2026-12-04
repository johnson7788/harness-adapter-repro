#!/usr/bin/env python3
"""
mcproxy — 夹在 Harness 与 vLLM 之间的薄代理。

做三件原文里必须有、但 vLLM 不提供的事：
  1. **工具调用归一化**：MiniCPM5 用 XML 格式输出工具调用
     `<function name="f"><param name="x">v</param></function>`，
     而 Harness（OpenCode / Pi / Hermes）只认 OpenAI `tool_calls`。这里双向翻译。
  2. **token 记账**：把每次请求/响应的 usage 落成 jsonl，用来做效率分析
     （原文的核心结论之一就是 token 与工具调用次数下降）。
  3. **原样透传**：除此之外不改任何行为，保证 Harness 跑的还是它自己那套循环。

为什么不让 vLLM 自己解析：vLLM 的内置 tool parser 没有 MiniCPM5 这一种，
而且我们还需要把 tool 结果再翻译回模板认的 `<tool_response>` 形式。
"""
import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from transformers import AutoTokenizer

APP = FastAPI()
UPSTREAM = "http://127.0.0.1:8000"
LOG_PATH = "/data/logs/mcproxy.jsonl"
PASS_TOOLS = False
MODEL_PATH = "/data/models/MiniCPM5-2B"
TOK = None

# MiniCPM5 把 <function / <param / <tool_call> 等做成了 special token；
# vLLM 默认 skip_special_tokens=True 会把它们吃掉，导致输出变成
# ` name="read_file">` 这种残句。解法：请求 return_token_ids=True，
# 再在这里用 skip_special_tokens=False 自己解码 —— 顺带拿到精确 token 账本。

FUNC_RE = re.compile(r'<function\s+name="([^"]+)"\s*>(.*?)</function>', re.S)
PARAM_RE = re.compile(r'<param\s+name="([^"]+)"\s*>(.*?)</param>', re.S)

# 与 MiniCPM5 chat_template.jinja 中 tools 分支逐字一致的文本。
# 我们自己注入、不把 tools 传给 vLLM，好处是：不需要 vLLM 的 tool parser、
# 也不会被 "auto tool choice requires --enable-auto-tool-choice" 拦住。
TOOL_BLOCK = """# Tools

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{tools}
</tools>

Tool usage guidelines:
- You may call zero or more functions. If no function calls are needed, just answer normally and do not include any <function ... </function>.
- When calling a function, return an XML object within <function ... </function> using:
<function name="function-name"><param name="param-name">param-value</param></function>
- param-value may be multi-line. If it contains <, & or newline characters, wrap it in a CDATA block: <param name="param-name"><![CDATA[...multi-line value...]]></param>"""


def render_tools(tools: list[dict]) -> str:
    lines = []
    for t in tools:
        fn = t.get("function", t) if isinstance(t, dict) else t
        lines.append(json.dumps(fn, ensure_ascii=False))
    return TOOL_BLOCK.format(tools="\n".join(lines))


def inject_tools(messages: list[dict], tools: list[dict]) -> list[dict]:
    block = render_tools(tools)
    msgs = [dict(m) for m in messages]
    if msgs and msgs[0].get("role") == "system":
        content = msgs[0].get("content") or ""
        msgs[0]["content"] = content + "\n\n" + block if content else block
    else:
        msgs.insert(0, {"role": "system", "content": block})
    return msgs


def _unwrap(v: str) -> str:
    v = v.strip()
    m = re.match(r"^<!\[CDATA\[(.*?)\]\]>$", v, re.S)
    return m.group(1) if m else v


def parse_tool_calls(text: str) -> tuple[str, list[dict]]:
    """从模型输出里抽出 <function ...> 块，返回 (去掉了工具块的正文, tool_calls)。"""
    calls = []
    for i, m in enumerate(FUNC_RE.finditer(text)):
        name, body = m.group(1), m.group(2)
        args = {pm.group(1): _unwrap(pm.group(2)) for pm in PARAM_RE.finditer(body)}
        calls.append({
            "id": f"call_{int(time.time()*1000)}_{i}",
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
        })
    if not calls:
        return text, []
    cleaned = FUNC_RE.sub("", text).strip()
    return cleaned, calls


def to_template_messages(messages: list[dict]) -> list[dict]:
    """把 OpenAI 的 tool 消息折回 MiniCPM5 模板认识的形态。"""
    out = []
    for m in messages:
        role = m.get("role")
        if role == "tool":
            content = m.get("content")
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
            out.append({"role": "user", "content": f"<tool_response>{content}</tool_response>"})
        elif role == "assistant" and m.get("tool_calls"):
            parts = []
            if m.get("content"):
                parts.append(m["content"] if isinstance(m["content"], str) else "")
            for tc in m["tool_calls"]:
                fn = tc.get("function", {})
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {"_raw": fn.get("arguments")}
                inner = "".join(
                    f'<param name="{k}">{v}</param>' for k, v in args.items()
                )
                parts.append(f'<function name="{fn.get("name")}">{inner}</function>')
            out.append({"role": "assistant", "content": "\n".join(p for p in parts if p)})
        else:
            out.append({"role": role, "content": m.get("content")})
    return out


def decode_tokens(token_ids: list[int]) -> str:
    global TOK
    if TOK is None:
        TOK = AutoTokenizer.from_pretrained(MODEL_PATH, trust_remote_code=True)
    return TOK.decode(token_ids, skip_special_tokens=False)


def clean_text(text: str) -> tuple[str, str]:
    """拆出 (thinking, 正文)，并去掉残留的对话控制 token。"""
    LT, GT = "\u003c", "\u003e"
    end_think = LT + "/think" + GT
    start_think = LT + "think" + GT
    reasoning = ""
    if end_think in text:
        head, _, tail = text.partition(end_think)
        reasoning = head.split(start_think)[-1].strip()
        text = tail
    elif text.startswith(start_think):
        reasoning = text[len(start_think):].strip()
        text = ""
    for junk in (LT + "|im_end|" + GT, LT + "|im_start|" + GT, LT + "|endoftext|" + GT, LT + "/s" + GT):
        text = text.replace(junk, "")
    return reasoning, text.strip()


def _post(url: str, payload: dict, timeout: float = 900):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _log(rec: dict):
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


@APP.get("/health")
def health():
    return {"status": "ok"}


@APP.get("/v1/models")
def models():
    try:
        with urllib.request.urlopen(f"{UPSTREAM}/v1/models", timeout=30) as r:
            return JSONResponse(json.loads(r.read().decode()))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=502)


@APP.post("/v1/chat/completions")
async def chat_completions(request: Request):
    body: dict[str, Any] = await request.json()
    t0 = time.time()

    payload = dict(body)
    payload["return_token_ids"] = True
    tools = body.get("tools") or []
    payload["messages"] = to_template_messages(body.get("messages", []))
    if tools and not PASS_TOOLS:
        payload["messages"] = inject_tools(payload["messages"], tools)
        payload.pop("tools", None)
        payload.pop("tool_choice", None)
        payload.pop("parallel_tool_calls", None)

    try:
        resp = _post(f"{UPSTREAM}/v1/chat/completions", payload)
    except urllib.error.HTTPError as e:
        return JSONResponse({"error": e.read().decode()[:2000]}, status_code=e.code)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": str(e)}, status_code=502)

    n_calls = 0
    for choice in resp.get("choices", []):
        msg = choice.get("message", {})
        tids = choice.pop("token_ids", None)
        text = decode_tokens(tids) if tids else (msg.get("content") or "")
        reasoning, text = clean_text(text)
        cleaned, calls = parse_tool_calls(text)
        msg["content"] = cleaned
        if reasoning:
            msg["reasoning_content"] = reasoning
        if calls:
            msg["tool_calls"] = calls
            n_calls += len(calls)
            choice["finish_reason"] = "tool_calls"

    usage = resp.get("usage", {}) or {}
    _log({
        "ts": round(time.time(), 3),
        "latency_s": round(time.time() - t0, 2),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "n_messages": len(body.get("messages", [])),
        "n_tools": len(body.get("tools", []) or []),
        "n_tool_calls": n_calls,
        "finish_reason": (resp.get("choices") or [{}])[0].get("finish_reason"),
    })
    return JSONResponse(resp)


if __name__ == "__main__":
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8010)
    ap.add_argument("--upstream", default="http://127.0.0.1:8000")
    ap.add_argument("--log", default="/data/logs/mcproxy.jsonl")
    ap.add_argument("--model", default="/data/models/MiniCPM5-2B")
    a = ap.parse_args()
    UPSTREAM, LOG_PATH, MODEL_PATH = a.upstream, a.log, a.model
    uvicorn.run(APP, host="0.0.0.0", port=a.port, log_level="warning")