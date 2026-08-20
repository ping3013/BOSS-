"""大模型调用客户端（OpenAI 兼容协议，默认接 DeepSeek）。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .config import LLMConfig


class LLMError(Exception):
    pass


def _endpoint(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/chat/completions"


def chat(cfg: LLMConfig, messages: list[dict], temperature: float = 0.7) -> str:
    """调用 OpenAI 兼容的 chat completions 接口，返回回复文本。"""
    if not cfg.api_key:
        raise LLMError("未配置 API Key（config.yaml 的 llm.api_key 或环境变量 DEEPSEEK_API_KEY）")

    url = _endpoint(cfg.base_url)
    payload = {
        "model": cfg.model,
        "messages": messages,
        "temperature": temperature,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=cfg.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "ignore")[:300]
        raise LLMError(f"HTTP {exc.code}: {body}") from exc
    except Exception as exc:
        raise LLMError(f"请求失败: {exc}") from exc

    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"响应格式异常: {json.dumps(data, ensure_ascii=False)[:300]}") from exc
