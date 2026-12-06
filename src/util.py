"""공통 유틸: 경로, .env 읽기, 로그, 시간."""
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "output"
LOG_DIR = ROOT / "logs"
KST = timezone(timedelta(hours=9))

WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]


def now_kst() -> datetime:
    return datetime.now(KST)


def kdate(dt: datetime) -> str:
    """2026-12-05 -> 12/05(토)"""
    return f"{dt:%m/%d}({WEEKDAYS[dt.weekday()]})"


def load_env(path: Path = ROOT / ".env") -> None:
    """간단한 .env 로더 (python-dotenv 없이). 이미 설정된 환경변수는 덮어쓰지 않음."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        os.environ.setdefault(k.strip(), v)


def load_config() -> dict:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def setup_logging() -> logging.Logger:
    LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(LOG_DIR / "clipping.log", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    return logging.getLogger("clipping")


def norm_title(title: str) -> str:
    """중복 판별용 제목 정규화: 언론사 꼬리·괄호·기호 제거 후 앞 28자."""
    t = re.sub(r"\s+-\s+[^-]{1,30}$", "", title)       # ' - 언론사' 제거
    t = re.sub(r"[\[\(【<].*?[\]\)】>]", "", t)          # [단독], (종합) 등
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", t).lower()
    return t[:28]
