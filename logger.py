"""Structured logging for lead-forge-engine (console stderr + rotating JSONL file)."""
import json
import logging
import re
import sys
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

SECRET_RE = re.compile(r"(AIza[0-9A-Za-z\-_]{20,}|apify_api_[0-9A-Za-z]+|key=[^&\s]+)", re.I)


def redact(msg: str) -> str:
    return SECRET_RE.sub("[REDACTED]", msg)


class JsonlFormatter(logging.Formatter):
    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "run_id": self.run_id,
            "logger": record.name,
            "msg": redact(record.getMessage()),
        }
        return json.dumps(payload, ensure_ascii=False)


class ConsoleFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(record.getMessage())


def get_logger(name: str = "lead_forge_engine") -> tuple[logging.Logger, str]:
    run_id = uuid.uuid4().hex[:8]
    logger = logging.getLogger(f"{name}.{run_id}")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:
        stderr_h = logging.StreamHandler(sys.stderr)
        stderr_h.setFormatter(ConsoleFormatter())
        logger.addHandler(stderr_h)

        log_dir = Path(__file__).resolve().parent / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        file_h = RotatingFileHandler(
            log_dir / "engine.jsonl",
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_h.setFormatter(JsonlFormatter(run_id))
        logger.addHandler(file_h)

    return logger, run_id
