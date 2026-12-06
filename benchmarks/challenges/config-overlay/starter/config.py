"""Load a job's JSON configuration over defaults."""

import json
from pathlib import Path


def load_config(path, defaults):
    """Return defaults updated with settings from an optional JSON file."""
    config = dict(defaults)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return config

    settings = json.loads(text)
    if not isinstance(settings, dict):
        raise ValueError("configuration must be a JSON object")
    config.update(settings)
    return config
