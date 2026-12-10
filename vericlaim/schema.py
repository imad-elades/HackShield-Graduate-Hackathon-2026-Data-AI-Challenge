"""Validation du contrat EvidenceStore.

Le fichier contracts/evidence-store.schema.json est la reference. Plutot que
d'ajouter une dependance a une bibliotheque JSON Schema, on implemente les
mots-cles reellement utilises par ce contrat (type, required, properties,
items, enum, pattern, minimum, maximum). Le contrat reste ainsi la seule
source de verite et le prototype tourne sans installation.
"""

import json
import re
from pathlib import Path

from .models import SchemaError

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
}


def load_contract(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _type_ok(value, expected: str) -> bool:
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, _TYPES[expected])


def validate(instance, schema: dict, path: str = "$") -> list[str]:
    """Retourne la liste des erreurs. Liste vide = sortie conforme."""
    errors: list[str] = []

    expected = schema.get("type")
    if expected and not _type_ok(instance, expected):
        errors.append(f"{path}: type attendu {expected}, recu {type(instance).__name__}")
        return errors

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: valeur {instance!r} hors enum {schema['enum']}")

    if isinstance(instance, str) and "pattern" in schema:
        if re.search(schema["pattern"], instance) is None:
            errors.append(f"{path}: {instance!r} ne respecte pas {schema['pattern']}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: champ obligatoire manquant {key!r}")
        for key, sub in schema.get("properties", {}).items():
            if key in instance:
                errors.extend(validate(instance[key], sub, f"{path}.{key}"))

    if isinstance(instance, list) and "items" in schema:
        for index, item in enumerate(instance):
            errors.extend(validate(item, schema["items"], f"{path}[{index}]"))

    return errors


def validate_store(store_dict: dict, contract: dict) -> None:
    errors = validate(store_dict, contract)
    if errors:
        raise SchemaError("; ".join(errors[:10]))
