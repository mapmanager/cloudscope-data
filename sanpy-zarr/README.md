# SanPy Web sample data

This folder holds local SanPy Zarr samples and the small catalog published to
Cloudflare R2 for SanPy Web. The `.sanpy.zarr` directories are ignored by Git;
commit the catalog and this documentation, not the generated datasets.

## Paths used by the current sample

```bash
SANPY_REPO=/Users/cudmore/Sites/sanpy-zarr
SAMPLE_ROOT=/Users/cudmore/Sites/cs_project/cloudscope-data/sanpy-zarr/sample-data.sanpy.zarr
CATALOG=/Users/cudmore/Sites/cs_project/cloudscope-data/sanpy-zarr/samples.json
R2_ROOT=cloudflare-r2:mapmanager-data/sanpy-web
```

These shell variables are optional conveniences. Define them in each new shell
before using the commands below, or substitute the full paths directly.

## 1. Export the sample

Run the exporter from the SanPy repository. The source `data` folder must
contain `sanpy_recording_db.h5` and its referenced recordings.

```bash
cd "$SANPY_REPO"

uv run scripts/export_folder_to_zarr.py \
  data \
  "$SAMPLE_ROOT"
```

The exporter refuses to replace an existing destination unless explicitly run
with `--overwrite`. Inspect the destination before choosing that option.

## 2. Validate the SanPy Zarr contract

SanPy's validator checks the JSON schemas, manifests, resource paths, Zarr v3
arrays, dimensions, tables, metadata, overlays, and collection summaries.

```bash
cd "$SANPY_REPO"

uv run python -c \
  "from sanpy.io.zarr_export.validator import validate_collection; validate_collection('$SAMPLE_ROOT'); print('SanPy Zarr validation passed')"
```

Do not upload the sample unless this command prints:

```text
SanPy Zarr validation passed
```

The same command can validate any SanPy Zarr collection by changing
`SAMPLE_ROOT`.

## 3. Inspect local files

Confirm that no operating-system metadata will be uploaded:

```bash
find "$SAMPLE_ROOT" -name '.DS_Store' -print
```

No output is expected. Remove any reported `.DS_Store` files before upload.

Measure the collection and count files:

```bash
du -sh "$SAMPLE_ROOT"
find "$SAMPLE_ROOT" -type f | wc -l
```

The current `sample-data` export contains 686 files. Its exact byte size can
change after a new export.

## 4. Maintain the catalog

`samples.json` is intentionally maintained by hand. It is an ordered JSON
array; the first entry is the default sample opened by SanPy Web.

```json
[
  {
    "name": "sample-data",
    "description": "sample-data",
    "url": "./samples/sample-data.sanpy.zarr/"
  }
]
```

Validate its JSON syntax:

```bash
python3 -m json.tool "$CATALOG"
```

Relative sample URLs are resolved from the public catalog URL:

```text
https://data.mapmanager.net/sanpy-web/samples.json
```

## 5. Upload the sample first

Copy the collection to its stable R2 prefix:

```bash
rclone copy \
  "$SAMPLE_ROOT" \
  "$R2_ROOT/samples/sample-data.sanpy.zarr" \
  --progress
```

Compare local and remote sizes:

```bash
rclone size "$SAMPLE_ROOT"
rclone size "$R2_ROOT/samples/sample-data.sanpy.zarr"
```

Count remote files with `--files-only`. Without that option, `rclone lsf`
also reports directory entries and produces a larger count.

```bash
rclone lsf \
  "$R2_ROOT/samples/sample-data.sanpy.zarr" \
  --recursive \
  --files-only | wc -l
```

The current remote collection should report 686 objects. Verify its public
manifest before publishing the catalog:

```bash
curl \
  https://data.mapmanager.net/sanpy-web/samples/sample-data.sanpy.zarr/collection.json
```

## 6. Upload the catalog last

Publishing the catalog last prevents SanPy Web from advertising a partially
uploaded collection.

```bash
rclone copyto \
  "$CATALOG" \
  "$R2_ROOT/samples.json" \
  --progress
```

Verify the public catalog:

```bash
curl https://data.mapmanager.net/sanpy-web/samples.json
```

## 7. Verify CORS

Local SanPy Web development currently permits the exact origin
`http://localhost:5173`. `http://127.0.0.1:5173` is a different browser origin
and is not currently permitted by the R2 CORS policy.

```bash
curl -I \
  -H 'Origin: http://localhost:5173' \
  https://data.mapmanager.net/sanpy-web/samples.json

curl -I \
  -H 'Origin: https://mapmanager.github.io' \
  https://data.mapmanager.net/sanpy-web/samples.json
```

Each response should include the matching `access-control-allow-origin` header.

## 8. Test SanPy Web locally

```bash
cd /Users/cudmore/Sites/cs_project/sanpy-web
npm run dev -- --host localhost --port 5173
```

Open:

```text
http://localhost:5173/
```

Confirm that:

1. `sample-data` appears in the sample dropdown.
2. The first catalog entry opens automatically.
3. Recordings, signal traces, tables, and overlays load.
4. NicePool opens and displays analysis results.
5. A manually entered collection URL still works.
6. An explicit `?collection=...` URL overrides the catalog default.

After SanPy Web is deployed, repeat the smoke test at its GitHub Pages URL.

## Updating the sample

For an update, export and validate locally first, upload the complete collection,
verify its remote size and public manifest, and only then update or re-upload
`samples.json`. Never publish the catalog before its referenced collection is
ready.
