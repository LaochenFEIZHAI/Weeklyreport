import json
from dataclasses import dataclass

import httpx

from app.constants import CATEGORIES, Category
from app.core.config import get_settings


@dataclass(frozen=True)
class ClassificationResult:
    category: Category | None
    confidence: float | None
    reason: str | None

    @property
    def is_confident(self) -> bool:
        threshold = get_settings().llm_confidence_threshold
        return self.category is not None and self.confidence is not None and self.confidence >= threshold


class LLMClassifier:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def classify(self, *, desc: str, dept: str, area: str) -> ClassificationResult:
        if not self.settings.llm_api_key or not self.settings.llm_base_url:
            return ClassificationResult(None, 0.0, "LLM is not configured")

        category_values = [category.value for category in CATEGORIES]
        prompt = {
            "任务": "将桌面运维工单描述归入一个固定分类。只返回 JSON。",
            "候选分类": category_values,
            "工单": {"desc": desc, "dept": dept, "area": area},
            "返回格式": {"category": "候选分类之一", "confidence": "0到1数字", "reason": "一句简短中文理由"},
        }
        url = str(self.settings.llm_base_url).rstrip("/") + "/chat/completions"
        payload = {
            "model": self.settings.llm_model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "你是医院桌面运维工单分类助手。"},
                {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
            ],
        }
        headers = {"Authorization": f"Bearer {self.settings.llm_api_key}"}
        try:
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            category = Category(parsed.get("category"))
            confidence = float(parsed.get("confidence", 0))
            reason = str(parsed.get("reason") or "")
            return ClassificationResult(category, confidence, reason)
        except Exception as exc:  # noqa: BLE001 - classification failure must not block preview creation
            return ClassificationResult(None, 0.0, f"LLM classification failed: {exc}")

