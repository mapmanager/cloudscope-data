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
OPTIONAL_FIELDS = ("primary_file",)
ALLOWED_FIELDS = frozenset(REQUIRED_FIELDS) | frozenset(OPTIONAL_FIELDS)


def _parse_args() -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description=(
            "Create a ZIP with one top-level directory, compute its SHA-256, "
            "and add or replace its entry in catalog.json."
        )
    )
    parser.add_argument(
        "source",
        type=Path,
        help="Local sample-data directory, or a single file, to archive.",
    )
    parser.add_argument("--label", required=True, help="Human-readable dataset label.")
    parser.add_argument("--description", required=True, help="Short dataset description.")
    parser.add_argument("--release-tag", required=True, help="GitHub release tag, for example v0.1.0.")
    parser.add_argument(
        "--id",
        dest="sample_id",
        help="Stable dataset ID. Defaults to the source directory name.",
    )
    parser.add_argument(
        "--primary-file",
        dest="primary_file",
        help=(
            "Mark this as a single-file sample. Path relative to the top-level "
            "'<id>/' directory identifying the one thing AcqImage should open. "
            "Defaults to the file name when the source is a single file."
        ),
    )
    parser.add_argument(
        "--no-acqstore-sidecars",
        action="store_true",
        help=(
            "For a single-file sample from a directory source, pack only the "
            "primary file plus a sibling Olympus header '<stem>.txt' when "
            "present. Omit AcqStore '<primary>.json' and analysis CSV sidecars. "
            "Requires a primary file (via --primary-file or a file source)."
        ),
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


def _validate_primary_file(value: str) -> str:
    """Return ``value`` as a safe relative POSIX path inside the sample directory."""
    value = _validate_text(value, "primary file")
    if "\\" in value:
        raise ValueError("primary file must use '/' as the path separator")
    if value.startswith("/"):
        raise ValueError("primary file must be relative to the top-level '<id>/' directory")
    if value.endswith("/"):
        raise ValueError("primary file must not end with '/'")
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise ValueError("primary file must not contain empty, '.', or '..' segments")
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

        unknown = sorted(item.keys() - ALLOWED_FIELDS)
        if unknown:
            raise ValueError(f"catalog item {index} has unknown field(s): {unknown}")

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
        if "primary_file" in item:
            try:
                _validate_primary_file(item["primary_file"])
            except (AttributeError, TypeError, ValueError) as exc:
                raise ValueError(f"catalog item {sample_id!r} has an invalid primary_file: {exc}") from exc


def _olympus_txt_relative(primary_file: str) -> str:
    """Return the Olympus ``.txt`` path that sits next to ``primary_file``."""
    primary = Path(primary_file)
    return (primary.parent / f"{primary.stem}.txt").as_posix()


def _allowed_paths_for_no_acqstore_sidecars(source: Path, primary_file: str) -> set[str]:
    """Return relative POSIX paths to pack when ``--no-acqstore-sidecars`` is set."""
    primary_path = source / primary_file
    if not primary_path.exists():
        raise ValueError(f"Primary file {primary_file!r} is not present under {source}")

    allowed = {Path(primary_file).as_posix()}
    olympus_rel = _olympus_txt_relative(primary_file)
    if (source / olympus_rel).is_file():
        allowed.add(olympus_rel)
    return allowed


def _write_zip(
    source: Path,
    sample_id: str,
    archive_path: Path,
    *,
    primary_file: str | None = None,
    no_acqstore_sidecars: bool = False,
) -> None:
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    allowed: set[str] | None = None
    if no_acqstore_sidecars:
        if primary_file is None:
            raise ValueError("--no-acqstore-sidecars requires a primary file")
        if source.is_dir():
            allowed = _allowed_paths_for_no_acqstore_sidecars(source, primary_file)

    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(f"{sample_id}/", "")
        if source.is_file():
            print(f"  adding {source.name} → {sample_id}/{source.name} ...", flush=True)
            archive.write(source, (Path(sample_id) / source.name).as_posix())
            print("  done writing ZIP contents.", flush=True)
            return
        for path in sorted(source.rglob("*")):
            relative = path.relative_to(source)
            relative_posix = relative.as_posix()
            if allowed is not None and path.is_file() and relative_posix not in allowed:
                continue
            if allowed is not None and path.is_dir():
                # Only emit directory entries that lead to an allowed file.
                if not any(name == relative_posix or name.startswith(f"{relative_posix}/") for name in allowed):
                    continue
            archive_name = Path(sample_id) / relative
            if path.is_dir():
                archive.writestr(f"{archive_name.as_posix()}/", "")
            elif path.is_file():
                print(f"  adding {relative_posix} ...", flush=True)
                archive.write(path, archive_name.as_posix())
        print("  done writing ZIP contents.", flush=True)


def _validate_zip(archive_path: Path, sample_id: str, primary_file: str | None = None) -> None:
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
        if primary_file is not None:
            _validate_primary_file_in_zip(names, sample_id, primary_file)


def _validate_primary_file_in_zip(names: list[str], sample_id: str, primary_file: str) -> None:
    """Confirm the archive holds the primary file (or a directory-backed store such as OME-Zarr)."""
    target = f"{sample_id}/{primary_file}"
    if target in names:
        return
    if any(name.startswith(f"{target}/") for name in names):
        return
    raise ValueError(f"Archive does not contain primary file {primary_file!r} inside {sample_id}/")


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
        source = args.source.expanduser().resolve(strict=True)
        if not source.is_dir() and not source.is_file():
            raise ValueError(f"Source is neither a directory nor a file: {source}")

        default_id = source.name if source.is_dir() else source.stem
        sample_id = (args.sample_id or default_id).strip()
        if not ID_PATTERN.fullmatch(sample_id):
            raise ValueError(
                "Dataset ID must contain only lowercase letters, numbers, and single hyphens"
            )

        if args.primary_file is not None:
            primary_file: str | None = _validate_primary_file(args.primary_file)
        elif source.is_file():
            primary_file = _validate_primary_file(source.name)
        else:
            primary_file = None

        if args.no_acqstore_sidecars and primary_file is None:
            raise ValueError(
                "--no-acqstore-sidecars requires a primary file; pass --primary-file or a file source"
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
        primary_entry = {"primary_file": primary_file} if primary_file is not None else {}
        write_kwargs = {
            "primary_file": primary_file,
            "no_acqstore_sidecars": args.no_acqstore_sidecars,
        }

        if args.dry_run:
            with tempfile.TemporaryDirectory() as tmp_dir:
                temporary_archive = Path(tmp_dir) / archive_name
                print(f"Making ZIP (dry-run): {temporary_archive} ...", flush=True)
                _write_zip(source, sample_id, temporary_archive, **write_kwargs)
                _validate_zip(temporary_archive, sample_id, primary_file)
                entry = {**base_entry, "sha256": _sha256(temporary_archive), **primary_entry}
            _updated_catalog(catalog, entry, replace=args.replace)
            print("Dry run: no ZIP or catalog file was written.")
            print(json.dumps(entry, indent=2))
            print(f"Planned ZIP: {archive_path}")
            return 0

        if archive_path.exists():
            archive_path.unlink()
        print(f"Making ZIP: {archive_path} ...", flush=True)
        _write_zip(source, sample_id, archive_path, **write_kwargs)
        print("Validating ZIP ...", flush=True)
        _validate_zip(archive_path, sample_id, primary_file)
        print("Computing SHA-256 ...", flush=True)
        entry = {**base_entry, "sha256": _sha256(archive_path), **primary_entry}
        updated_catalog = _updated_catalog(catalog, entry, replace=args.replace)

        catalog_path.parent.mkdir(parents=True, exist_ok=True)
        catalog_path.write_text(json.dumps(updated_catalog, indent=2) + "\n", encoding="utf-8")

        print(f"Created ZIP: {archive_path}")
        print(f"SHA-256: {entry['sha256']}")
        print(f"Release URL: {entry['url']}")
        if primary_file is not None:
            print(f"Primary file: {primary_file}")
        if args.no_acqstore_sidecars:
            print("Sidecars: Olympus .txt kept when present; AcqStore .json / analysis CSV omitted")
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
