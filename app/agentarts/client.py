"""AgentArts runtime client with an explicit local mock mode."""

from __future__ import annotations
import json, os, urllib.error, urllib.request, uuid

class AgentArtsError(RuntimeError): pass

class AgentArtsClient:
    def __init__(self):
        self.mode = os.getenv("AGENTARTS_MODE", "mock").lower()
        self.endpoint = os.getenv("AGENTARTS_ENDPOINT", "").strip()
        self.api_key = os.getenv("AGENTARTS_API_KEY", "").strip()
        self.timeout = float(os.getenv("AGENTARTS_TIMEOUT", "30"))

    @property
    def is_live(self): return self.mode == "live"

    def invoke(self, *, query, task, context, session_id=None):
        if not self.is_live: return self._mock(task, query, context)
        if not self.endpoint or not self.api_key:
            raise AgentArtsError("live mode requires AGENTARTS_ENDPOINT and AGENTARTS_API_KEY")
        body = json.dumps({"inputs": {"query": query, "task": task, "context": context}}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.endpoint, data=body, method="POST", headers={
            "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
            "x-hw-agentarts-session-id": session_id or uuid.uuid4().hex,
            "X-Invoke-Mode": os.getenv("AGENTARTS_INVOKE_MODE", "published")})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise AgentArtsError(f"AgentArts HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AgentArtsError(f"AgentArts invocation failed: {exc}") from exc
        return {"provider": "agentarts", "mode": "live", "result": payload}

    def _mock(self, task, query, context):
        if task == "diagnosis":
            names = "、".join(x.get("name", "未知知识点") for x in context.get("weak_points", [])[:3])
            message = f"本次需要继续巩固：{names or '暂无明显薄弱点'}。建议先核对定义与一般形式，再用基础题确认错误来自概念还是运算。"
        else:
            message = f"这是本地 Mock 回答。已收到问题：{query}。配置 AgentArts 后将返回带知识库引用的正式回答。"
        return {"provider": "local-mock", "mode": "mock", "message": message}
