"""Extensible product enums with stable keys, display labels and aliases."""

from functools import cache
from pathlib import Path
import re

import yaml


FIELDS = ("bereich", "kategorie", "modifikation")
_PATH = Path(__file__).resolve().parent.parent / "classification.yaml"
_KEY = re.compile(r"[a-z][a-z0-9_]*")


def _token(value):
    return " ".join(value.casefold().split())


class Classification:
    def __init__(self, catalog):
        self.catalog = catalog
        self.aliases = {}
        for field in FIELDS:
            aliases = self.aliases[field] = {}
            for key, entry in catalog[field].items():
                if not _KEY.fullmatch(key):
                    raise ValueError(f"Ungültige Kennung in {field}: {key}")
                for spelling in (key, entry["label"], *entry.get("aliases", [])):
                    alias = _token(spelling)
                    if not alias or aliases.setdefault(alias, key) != key:
                        raise ValueError(f"Mehrdeutige Bezeichnung in {field}: {spelling}")

        for upper, lower in zip(FIELDS, FIELDS[1:]):
            for key, entry in catalog[lower].items():
                if entry.get("parent") not in catalog[upper]:
                    raise ValueError(f"Unbekannte übergeordnete Zuordnung für {lower}: {key}")

    def keys(self, field):
        return list(self.catalog[field])

    def normalize(self, data):
        """Resolve aliases and fill ancestors implied by a more specific value."""
        result = dict.fromkeys(FIELDS)
        for field in FIELDS:
            value = data.get(field)
            if value is not None:
                key = self.aliases[field].get(_token(value)) if isinstance(value, str) else None
                if key is None:
                    raise ValueError(f"Unbekannter Wert für {field}: {value!r}")
                result[field] = key

        for upper, lower in reversed(tuple(zip(FIELDS, FIELDS[1:]))):
            child = result[lower]
            if child is None:
                continue
            parent = self.catalog[lower][child]["parent"]
            if result[upper] is not None and result[upper] != parent:
                raise ValueError(f"{lower} {child!r} passt nicht zu {upper} {result[upper]!r}")
            result[upper] = parent
        return result

    def labels(self, data):
        """Render recognized keys and preserve legacy text on read."""
        labels = {}
        for field in FIELDS:
            if field in data:
                value = data[field]
                entry = self.catalog[field].get(value)
                labels[field] = entry["label"] if entry else value
        return labels

    def named_modification(self, name, category):
        """Resolve an unambiguous modification explicitly named in the product title."""
        if not name or category is None:
            return None
        title = _token(name)
        matches = {
            key for alias, key in self.aliases["modifikation"].items()
            if self.catalog["modifikation"][key]["parent"] == category
            and re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", title)
        }
        return next(iter(matches)) if len(matches) == 1 else None


@cache
def load_classification(path=_PATH):
    with path.open(encoding="utf-8") as file:
        return Classification(yaml.safe_load(file))
