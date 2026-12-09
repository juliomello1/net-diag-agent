import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = PROJECT_ROOT / "reports"


class Settings(BaseModel):
    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = Field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    max_agent_iterations: int = Field(
        default_factory=lambda: int(os.getenv("MAX_AGENT_ITERATIONS", "8"))
    )
    dns_timeout_sec: float = 3.0
    tcp_timeout_sec: float = 3.0
    ping_timeout_sec: float = 1.5
    max_ping_count: int = 10
    traceroute_timeout_sec: float = 15.0
    reports_dir: Path = REPORTS_DIR


settings = Settings()