"""Resolve storage endpoints for the project without storing credentials in code."""

import os
import re
from pathlib import Path

from dotenv import load_dotenv


def storage_account_name() -> str:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    name = os.getenv("AZURE_STORAGE_ACCOUNT") or os.getenv("TF_VAR_storage_account_name", "")
    if not re.fullmatch(r"[a-z0-9]{3,24}", name):
        raise ValueError("Set AZURE_STORAGE_ACCOUNT in the project .env or your environment.")
    return name


def account_url(service: str) -> str:
    if service not in {"dfs", "blob"}:
        raise ValueError("Expected dfs or blob.")
    return f"https://{storage_account_name()}.{service}.core.windows.net"
