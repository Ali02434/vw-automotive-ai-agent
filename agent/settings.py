"""Liest die lokale YAML-Konfiguration relativ zum Repository."""

from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def loadconfig():
    """Lädt config.yaml mit verständlichen Fehlern bei ungültigen Werten."""
    try:
        with (PROJECT_ROOT / "config.yaml").open(encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except (OSError, yaml.YAMLError):
        raise ValueError("config.yaml konnte nicht gelesen werden.") from None

    if not isinstance(config, dict):
        raise ValueError("config.yaml muss Einstellungen als Schlüssel und Werte enthalten.")
    for key, default, maximum in (
        ("search_limit", 5, None),
        ("pages_per_result", 3, 5),
        ("limit", 100, None),
    ):
        value = config.setdefault(key, default)
        if type(value) is not int or value < 1 or (maximum is not None and value > maximum):
            bounds = f"zwischen 1 und {maximum}" if maximum is not None else "größer als 0"
            raise ValueError(f"{key} muss eine Ganzzahl {bounds} sein.")

    llm = config.get("llm")
    if not isinstance(llm, dict) or any(
        not isinstance(llm.get(key), str) or not llm[key].strip() for key in ("model", "url")
    ):
        raise ValueError("config.yaml benötigt llm.model und llm.url.")
    return config
