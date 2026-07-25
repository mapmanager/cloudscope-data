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

OPTIONAL_FIELDS = {
    "primary_file",
}

ALLOWED_FIELDS = REQUIRED_FIELDS | OPTIONAL_FIELDS

ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
URL_PREFIX = (
    "https://github.com/mapmanager/cloudscope-data/releases/download/"
)


def fail(message: str) -> None:
    print(f"ERROR: {message}")
    sys.exit(1)


def check_primary_file(value: object, sample_id: str) -> None:
    """Fail unless ``value`` is a safe relative path inside the sample directory."""
    if not isinstance(value, str) or not value.strip():
        fail(f"Invalid primary_file for '{sample_id}': must be a non-empty string")

    if value != value.strip():
        fail(f"Invalid primary_file for '{sample_id}': must not have surrounding whitespace")
    if "\\" in value:
        fail(f"Invalid primary_file for '{sample_id}': use '/' as the path separator")
    if value.startswith("/"):
        fail(f"Invalid primary_file for '{sample_id}': must be relative to the '{sample_id}/' directory")
    if value.endswith("/"):
        fail(f"Invalid primary_file for '{sample_id}': must not end with '/'")
    if any(part in ("", ".", "..") for part in value.split("/")):
        fail(f"Invalid primary_file for '{sample_id}': must not contain empty, '.', or '..' segments")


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

        unknown = item.keys() - ALLOWED_FIELDS
        if unknown:
            fail(f"Entry {i} has unknown field(s): {sorted(unknown)}")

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

        if "primary_file" in item:
            check_primary_file(item["primary_file"], sample_id)

    single_file_count = sum(1 for item in catalog if "primary_file" in item)
    print(f"✓ {len(catalog)} catalog entries ({single_file_count} single-file, {len(catalog) - single_file_count} folder)")
    print("✓ Catalog validation passed")


if __name__ == "__main__":
    main()