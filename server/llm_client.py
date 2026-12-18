"""Gemini API 호출 및 구조화 텍스트 생성 유틸리티 모듈."""

import json
import re
from typing import Any, Dict, Optional

from config import GEMINI_API_KEY, GEMINI_MODEL

try:
    from google import genai
    from google.genai import types as genai_types
    GENAI_SDK_AVAILABLE = True
except ImportError:
    genai = None
    genai_types = None
    GENAI_SDK_AVAILABLE = False


def get_llm_status() -> Dict[str, Any]:
    """현재 Gemini 연동 가능 상태를 반환한다."""
    return {
        "sdk_available": GENAI_SDK_AVAILABLE,
        "api_key_configured": bool(GEMINI_API_KEY),
        "model": GEMINI_MODEL,
        "mode": "gemini" if (GENAI_SDK_AVAILABLE and GEMINI_API_KEY) else "structured-fallback",
    }


def generate_text(prompt: str, system_instruction: str = "", temperature: float = 0.4) -> Optional[str]:
    """Gemini API로 텍스트를 생성한다. API 키 미설정 또는 호출 실패 시 None을 반환한다."""
    if not (GENAI_SDK_AVAILABLE and GEMINI_API_KEY):
        return None

    client = genai.Client(api_key=GEMINI_API_KEY)
    candidate_models = [GEMINI_MODEL, "gemini-2.5-flash", "gemini-2.0-flash"]
    tried = set()

    for model_name in candidate_models:
        if not model_name or model_name in tried:
            continue
        tried.add(model_name)
        try:
            config_kwargs: Dict[str, Any] = {"temperature": temperature}
            if system_instruction:
                config_kwargs["system_instruction"] = system_instruction
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=genai_types.GenerateContentConfig(**config_kwargs),
            )
            text = getattr(response, "text", None)
            if text and text.strip():
                return text.strip()
        except Exception:
            continue
    return None


def extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    """LLM 출력 텍스트에서 JSON 객체를 안전하게 파싱한다."""
    if not raw_text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.DOTALL)
    candidate = fenced.group(1) if fenced else raw_text
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(candidate[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


if __name__ == "__main__":
    print(get_llm_status())
