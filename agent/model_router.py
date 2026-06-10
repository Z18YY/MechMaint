from __future__ import annotations

from dataclasses import dataclass, replace

from .model_config import build_provider_snapshot
from .providers import ProviderSnapshot

MAIN_ROLE = "main"  # 主模型
SECONDARY_ROLE = "secondary"  # 次模型

LIGHTWEIGHT_AGENT_TYPES = {  # 轻量只读/核验子代理
    "field_inspector",
    "knowledge_retriever",
    "diagnosis_reviewer",
}

MAIN_CAPABLE_AGENT_TYPES = {"signal_analyst", "maintenance_executor"}  # 复杂分析/写入型子代理


@dataclass(frozen=True)
class ModelRoute:
    snapshot: ProviderSnapshot
    fallback: ProviderSnapshot | None
    use_case: str
    reason: str
    estimated_tokens: int | None = None

    @property
    def model_role(self) -> str:
        return self.snapshot.model_role


class ModelRouter:
    """Central model role selector.

    A model entry owns one credential bundle and two model ids. The router decides
    which id should be used for each internal use case, and attaches the main
    snapshot as a one-shot fallback for secondary routes.
    """

    def __init__(self, root, *, model_override: str | None = None):
        self.root = root
        self.model_override = model_override
        self.main = build_provider_snapshot(root, model_override=model_override, role=MAIN_ROLE)
        self.secondary = build_provider_snapshot(root, model_override=model_override, role=SECONDARY_ROLE)

    def route(
        self,
        use_case: str,
        *,
        agent_type: str | None = None,
        task: str | None = None,
    ) -> ModelRoute:
        key = str(use_case or "main_agent")

        # 根据use_case(业务场景)+agent_type(子代理类型)做分支选型：
        if key == "main_agent":  # 主对话Agent：全局核心交互 → 固定主模型
            return self._main("main_agent")
    
        if key in {"memory_compaction", "watchlist_check"}:  # 记忆压缩/监控检查 → 次模型
            return self._secondary(key)

        if key == "subagent":  # 子Agent/团队Agent场景：按Agent类型分流
            normalized_agent = str(agent_type or "").strip()
            estimated = _rough_token_estimate(task or "") if task else None
            if normalized_agent in MAIN_CAPABLE_AGENT_TYPES:  # 复杂分析/写入型Agent → 主模型
                return self._main(f"{key}:{normalized_agent}:main_capable", estimated_tokens=estimated)
            if normalized_agent in LIGHTWEIGHT_AGENT_TYPES:  # 轻量只读/核验Agent → 次模型
                return self._secondary(f"{key}:{normalized_agent}:lightweight", task=task)
            return self._main(f"{key}:{normalized_agent or 'unknown'}:default_main", estimated_tokens=estimated)
        return self._main(f"{key}:default_main")  # 兜底主模型

    # 生成使用主模型的路由结果
    def _main(self, reason: str, *, estimated_tokens: int | None = None) -> ModelRoute:
        snapshot = replace(self.main, route_reason=reason)
        return ModelRoute(
            snapshot=snapshot,
            fallback=None,
            use_case=reason.split(":", 1)[0],
            reason=reason,
            estimated_tokens=estimated_tokens,
        )

    # 生成使用副模型的路由
    def _secondary(self, reason: str, *, task: str | None = None) -> ModelRoute:
        estimated = _rough_token_estimate(task or "") if task else None
        if self.secondary.model_role != SECONDARY_ROLE:
            return self._main(f"{reason}:secondary_missing", estimated_tokens=estimated)
        if estimated is not None and estimated > int(self.secondary.context_window_tokens * 0.65):
            return self._main(f"{reason}:secondary_context_too_small", estimated_tokens=estimated)
        snapshot = replace(self.secondary, route_reason=reason)
        fallback = replace(self.main, route_reason=f"{reason}:fallback_main")
        return ModelRoute(
            snapshot=snapshot,
            fallback=fallback,
            use_case=reason.split(":", 1)[0],
            reason=reason,
            estimated_tokens=estimated,
        )

    # 对外输出结构化配置信息，供给前端页面展示
    def payload(self) -> dict[str, object]:
        return {
            "secondaryEnabled": self.secondary.model_role == SECONDARY_ROLE,
            "fallbackToMain": True,
            "mainEntry": self.main.entry_name,
            "mainModel": self.main.model,
            "secondaryModel": self.secondary.model if self.secondary.model_role == SECONDARY_ROLE else None,
        }

# 简易 token 粗算：文本长度//3，是行业通用粗略估值，
# 用于预判任务会不会超出副模型上下文阈值，
def _rough_token_estimate(text: str) -> int:
    return max(1, len(text or "") // 3)
