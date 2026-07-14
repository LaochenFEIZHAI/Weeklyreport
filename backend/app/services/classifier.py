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


@dataclass(frozen=True)
class DepartmentClassificationResult:
    department: str | None
    confidence: float | None
    reason: str | None


class LLMDepartmentClassifier:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def classify_department(
        self, *, desc: str, raw_dept: str, candidates: list[str]
    ) -> DepartmentClassificationResult:
        if not self.settings.llm_api_key or not self.settings.llm_base_url:
            return DepartmentClassificationResult(None, 0.0, "LLM is not configured")

        prompt = {
            "任务": "识别医院运维工单实际报障或使用设备的科室。只返回 JSON。",
            "候选科室": candidates,
            "原始科室或地点": raw_dept,
            "工单描述": desc,
            "判断规则": (
                "只能从候选科室中选择。来源科室、借出方、送修地点、软件名称和移交对象"
                "不能覆盖实际报障或使用设备的科室；无法可靠判断时 confidence 必须低于 0.75。"
            ),
            "返回格式": {
                "department": "候选科室之一",
                "confidence": "0到1数字",
                "reason": "一句简短中文理由",
            },
        }
        url = str(self.settings.llm_base_url).rstrip("/") + "/chat/completions"
        payload = {
            "model": self.settings.llm_model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "你是医院科室定位助手。"},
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
            department = str(parsed.get("department") or "")
            if department not in candidates:
                raise ValueError("department is not in the active department index")
            confidence = float(parsed.get("confidence", 0))
            reason = str(parsed.get("reason") or "")
            return DepartmentClassificationResult(department, confidence, reason)
        except Exception as exc:  # noqa: BLE001 - department failure must become review
            return DepartmentClassificationResult(None, 0.0, f"LLM department failed: {exc}")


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
