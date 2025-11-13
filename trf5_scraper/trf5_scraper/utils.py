from datetime import datetime
import re

BR_DATE_PATTERNS = [
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
    "%d-%m-%Y",
]

def parse_br_datetime(text: str):
    if not text:
        return None
    t = re.sub(r"\s+", " ", text).strip()
    t = t.replace(" - ", " ")  # ex: 01/02/2020 - 13:45
    for fmt in BR_DATE_PATTERNS:
        try:
            return datetime.strptime(t, fmt)
        except ValueError:
            continue
    return None

def norm(s: str) -> str:
    return " ".join((s or "").replace("\xa0", " ").split())


def _safe_name(self, s: str) -> str:
    return re.sub(r"[^0-9A-Za-z_.-]+", "_", s or "consulta")
