"""โหลด settings.yaml (กติกาการวิเคราะห์)."""

from __future__ import annotations

from pathlib import Path

import yaml

SETTINGS_PATH = Path(__file__).resolve().parent.parent / "settings.yaml"


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)
