# cloudscope-data

Sample datasets for AcqStore and CloudScope.

AcqStore discovers available samples from the catalog on the `main` branch:

```text
https://raw.githubusercontent.com/mapmanager/cloudscope-data/main/catalog.json
```

Large sample ZIP files are stored as GitHub Release assets rather than committed to this repository. CloudScope uses the AcqStore sample-data API and does not maintain its own dataset registry.

## Repository layout

```text
cloudscope-data/
├── README.md
├── catalog.json
└── scripts/
    └── build_sample_archive.py
```

Generated ZIP files are written to ignored `dist/`.

## Catalog format

`catalog.json` is an ordered JSON list. Each item requires:

```json
{
  "id": "diameter-sample-data",
  "label": "Diameter Sample Data",
  "description": "TIF kymograph sample data for diameter analysis demos.",
  "url": "https://github.com/mapmanager/cloudscope-data/releases/download/v0.1.0/diameter-sample-data.zip",
  "sha256": "c84048c404497585cfa2813b00cf8993d838237f4c796d609abe6024b5ebbc24"
}
```

Rules:

- `id` is permanent and uses lowercase letters, numbers, and hyphens.
- `label` and `description` are user-facing text.
- `url` is the full HTTPS URL of an immutable GitHub Release asset.
- `sha256` is the 64-character SHA-256 digest of that ZIP.
- List order is client display order.
- Every item is an AcqStore-loadable sample folder.

## ZIP layout

Every ZIP must contain exactly one top-level directory whose name equals the catalog `id`:

```text
diameter-sample-data.zip
└── diameter-sample-data/
    ├── condition-1/
    ├── condition-2/
    └── ...
```

The top-level directory must be directly loadable by `AcqImageList` as a folder.

## Build a sample archive

From the repository root:

```bash
python scripts/build_sample_archive.py \
    data-samples/diameter-sample-data \
    --label "Diameter Sample Data" \
    --description "TIF kymograph sample data for diameter analysis demos." \
    --release-tag v0.2.0
```

The source directory name is used as the default `id`. Use `--id` only when a different stable ID is required.

The command:

1. Creates `dist/<id>.zip` with the required top-level directory.
2. Validates the ZIP layout.
3. Computes its SHA-256 digest.
4. Constructs the GitHub Release asset URL.
5. Adds the item to `catalog.json`.

Preview without writing files:

```bash
python scripts/build_sample_archive.py \
    data-samples/diameter-sample-data \
    --label "Diameter Sample Data" \
    --description "TIF kymograph sample data for diameter analysis demos." \
    --release-tag v0.2.0 \
    --dry-run
```

To intentionally update an existing catalog item, add `--replace`:

```bash
python scripts/build_sample_archive.py \
    data-samples/diameter-sample-data \
    --label "Diameter Sample Data" \
    --description "Updated TIF kymograph sample data for diameter analysis demos." \
    --release-tag v0.2.0 \
    --replace
```

## Publish a sample

1. Prepare the local source directory.
2. Run `scripts/build_sample_archive.py`.
3. Inspect the generated ZIP and the `catalog.json` change.
4. Create or open the matching GitHub release.
5. Upload `dist/<id>.zip` as a release asset.
6. Open the URL recorded in `catalog.json` and verify that it downloads.
7. Commit and push `catalog.json` and any documentation changes.

Upload and verify the ZIP before pushing the catalog update so clients never see an entry whose release asset is unavailable.

## Managed sample data

Downloaded samples are AcqStore-managed example data. AcqStore may replace a local sample when its catalog checksum changes. Copy modified sample data elsewhere before treating it as permanent work.