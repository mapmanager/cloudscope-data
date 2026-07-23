#!/usr/bin/env python3
"""Build one CloudScope/AcqStore sample-data ZIP and update catalog.json."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

REPOSITORY = "mapmanager/cloudscope-data"
ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_FIELDS = ("id", "label", "description", "url", "sha256")


def _parse_args() -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description=(
            "Create a ZIP with one top-level directory, compute its SHA-256, "
            "and add or replace its entry in catalog.json."
        )
    )
    parser.add_argument("source_dir", type=Path, help="Local sample-data directory to archive.")
    parser.add_argument("--label", required=True, help="Human-readable dataset label.")
    parser.add_argument("--description", required=True, help="Short dataset description.")
    parser.add_argument("--release-tag", required=True, help="GitHub release tag, for example v0.2.0.")
    parser.add_argument(
        "--id",
        dest="sample_id",
        help="Stable dataset ID. Defaults to the source directory name.",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=repo_root / "catalog.json",
        help="Catalog path (default: repository catalog.json).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=repo_root / "dist",
        help="ZIP output directory (default: repository dist/).",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Replace an existing catalog entry with the same ID.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print the planned entry without writing files.",
    )
    return parser.parse_args()


def _validate_text(value: str, field: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{field} must not be empty")
    return value


def _load_catalog(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read valid JSON from {path}: {exc}") from exc
    _validate_catalog(data)
    return data


def _validate_catalog(data: object) -> None:
    if not isinstance(data, list):
        raise ValueError("catalog.json must contain a JSON list")

    seen_ids: set[str] = set()
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"catalog item {index} must be a JSON object")

        for field in REQUIRED_FIELDS:
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"catalog item {index} has invalid {field!r}")

        sample_id = item["id"]
        if not ID_PATTERN.fullmatch(sample_id):
            raise ValueError(f"catalog item {index} has invalid id {sample_id!r}")
        if sample_id in seen_ids:
            raise ValueError(f"catalog contains duplicate id {sample_id!r}")
        seen_ids.add(sample_id)

        if not item["url"].startswith("https://"):
            raise ValueError(f"catalog item {sample_id!r} must use an HTTPS URL")
        if not SHA256_PATTERN.fullmatch(item["sha256"]):
            raise ValueError(f"catalog item {sample_id!r} has an invalid SHA-256 digest")


def _write_zip(source_dir: Path, sample_id: str, archive_path: Path) -> None:
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{sample_id}/", "")
        for path in sorted(source_dir.rglob("*")):
            relative = path.relative_to(source_dir)
            archive_name = Path(sample_id) / relative
            if path.is_dir():
                archive.writestr(f"{archive_name.as_posix()}/", "")
            elif path.is_file():
                archive.write(path, archive_name.as_posix())


def _validate_zip(archive_path: Path, sample_id: str) -> None:
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        if not names:
            raise ValueError(f"Archive is empty: {archive_path}")
        expected_prefix = f"{sample_id}/"
        if any(not name.startswith(expected_prefix) for name in names):
            raise ValueError(f"Every archive entry must be inside {expected_prefix!r}")
        top_levels = {name.split("/", 1)[0] for name in names if name}
        if top_levels != {sample_id}:
            raise ValueError(f"Archive must contain exactly one top-level directory named {sample_id!r}")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _updated_catalog(
    catalog: list[dict[str, str]],
    entry: dict[str, str],
    *,
    replace: bool,
) -> list[dict[str, str]]:
    matches = [index for index, item in enumerate(catalog) if item["id"] == entry["id"]]
    if matches and not replace:
        raise ValueError(
            f"Catalog already contains id {entry['id']!r}; use --replace to update it"
        )

    updated = list(catalog)
    if matches:
        updated[matches[0]] = entry
    else:
        updated.append(entry)
    _validate_catalog(updated)
    return updated


def main() -> int:
    args = _parse_args()
    try:
        source_dir = args.source_dir.expanduser().resolve(strict=True)
        if not source_dir.is_dir():
            raise ValueError(f"Source is not a directory: {source_dir}")

        sample_id = (args.sample_id or source_dir.name).strip()
        if not ID_PATTERN.fullmatch(sample_id):
            raise ValueError(
                "Dataset ID must contain only lowercase letters, numbers, and single hyphens"
            )

        label = _validate_text(args.label, "label")
        description = _validate_text(args.description, "description")
        release_tag = _validate_text(args.release_tag, "release tag")
        if "/" in release_tag or release_tag in {".", ".."}:
            raise ValueError("release tag must not contain '/' and must not be '.' or '..'")

        catalog_path = args.catalog.expanduser().resolve(strict=False)
        output_dir = args.output_dir.expanduser().resolve(strict=False)
        archive_name = f"{sample_id}.zip"
        archive_path = output_dir / archive_name
        url = f"https://github.com/{REPOSITORY}/releases/download/{release_tag}/{archive_name}"

        catalog = _load_catalog(catalog_path)
        base_entry = {
            "id": sample_id,
            "label": label,
            "description": description,
            "url": url,
        }

        if args.dry_run:
            with tempfile.TemporaryDirectory() as tmp_dir:
                temporary_archive = Path(tmp_dir) / archive_name
                _write_zip(source_dir, sample_id, temporary_archive)
                _validate_zip(temporary_archive, sample_id)
                entry = {**base_entry, "sha256": _sha256(temporary_archive)}
            _updated_catalog(catalog, entry, replace=args.replace)
            print("Dry run: no ZIP or catalog file was written.")
            print(json.dumps(entry, indent=2))
            print(f"Planned ZIP: {archive_path}")
            return 0

        if archive_path.exists():
            archive_path.unlink()
        _write_zip(source_dir, sample_id, archive_path)
        _validate_zip(archive_path, sample_id)

        entry = {**base_entry, "sha256": _sha256(archive_path)}
        updated_catalog = _updated_catalog(catalog, entry, replace=args.replace)

        catalog_path.parent.mkdir(parents=True, exist_ok=True)
        catalog_path.write_text(json.dumps(updated_catalog, indent=2) + "\n", encoding="utf-8")

        print(f"Created ZIP: {archive_path}")
        print(f"SHA-256: {entry['sha256']}")
        print(f"Release URL: {entry['url']}")
        print(f"Updated catalog: {catalog_path}")
        print("\nCatalog entry:")
        print(json.dumps(entry, indent=2))
        print("\nNext: upload the ZIP to the matching GitHub release, verify the URL, then commit and push catalog.json.")
        return 0
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
