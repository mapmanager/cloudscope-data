#!/usr/bin/env python3
"""
Validate cloudscope-data/catalog.json.

Usage
-----
python scripts/validate_catalog.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parent.parent / "catalog.json"

REQUIRED_FIELDS = {
    "id",
    "label",
    "description",
    "url",
    "sha256",
}

ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
URL_PREFIX = (
    "https://github.com/mapmanager/cloudscope-data/releases/download/"
)


def fail(message: str) -> None:
    print(f"ERROR: {message}")
    sys.exit(1)


def main() -> None:
    print(f"Validating {CATALOG_PATH.name}...")

    if not CATALOG_PATH.is_file():
        fail(f"Catalog not found: {CATALOG_PATH}")

    try:
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"Invalid JSON: {exc}")

    if not isinstance(catalog, list):
        fail("Catalog root must be a JSON list.")

    ids: set[str] = set()

    for i, item in enumerate(catalog):
        if not isinstance(item, dict):
            fail(f"Entry {i} is not a JSON object.")

        missing = REQUIRED_FIELDS - item.keys()
        if missing:
            fail(f"Entry {i} missing required field(s): {sorted(missing)}")

        sample_id = item["id"]

        if sample_id in ids:
            fail(f"Duplicate id: '{sample_id}'")
        ids.add(sample_id)

        if not ID_PATTERN.fullmatch(sample_id):
            fail(f"Invalid id: '{sample_id}'")

        if not SHA256_PATTERN.fullmatch(item["sha256"]):
            fail(f"Invalid sha256 for '{sample_id}'")

        if not item["url"].startswith(URL_PREFIX):
            fail(f"Invalid release URL for '{sample_id}'")

    print(f"✓ {len(catalog)} catalog entries")
    print("✓ Catalog validation passed")


if __name__ == "__main__":
    main()