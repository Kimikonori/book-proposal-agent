"""서버 환경변수 및 전역 설정 모듈 (최하위 의존성)."""

import os
from pathlib import Path
from typing import List

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


BASE_DIR: Path = Path(__file__).resolve().parent
OUTPUTS_DIR: Path = BASE_DIR / "outputs"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
PORT: int = int(os.getenv("PORT", "8080"))
SERVICE_NAME: str = "book-proposal-multi-agent"
SERVICE_VERSION: str = "1.0.0"

ALLOWED_ORIGINS: List[str] = [
    "https://script.google.com",
    "https://script.googleusercontent.com",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]


def is_gemini_configured() -> bool:
    """GEMINI_API_KEY가 설정되어 있는지 반환한다."""
    return bool(GEMINI_API_KEY)


if __name__ == "__main__":
    print(f"SERVICE={SERVICE_NAME}, PORT={PORT}, GEMINI_CONFIGURED={is_gemini_configured()}")
