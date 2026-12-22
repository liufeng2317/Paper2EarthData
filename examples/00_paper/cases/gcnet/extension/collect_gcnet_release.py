"""Collect one fixed PROMICE/GC-Net Level-3 hourly Dataverse release."""

from __future__ import annotations

import argparse
from concurrent.futures import as_completed, ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import time
import urllib.request


DATASET_DOI = "10.22008/FK2/IW73UU"
EXPECTED_VERSION = "39.0"
API_URL = (
    "https://dataverse.geus.dk/api/datasets/:persistentId/"
    f"?persistentId=doi:{DATASET_DOI}"
)
ACCESS_URL = "https://dataverse.geus.dk/api/access/datafile/{file_id}"
METADATA_FILES = {
    "AWS_data_readme.pdf",
    "AWS_latest_locations.csv",
    "AWS_sites_metadata.csv",
    "AWS_variables.csv",
}
DOWNLOAD_CHUNK_BYTES = 4 * 1024 * 1024
example_dir = Path(__file__).resolve().parent
default_snapshot_dir = (
    example_dir / "data" / "official_snapshots" / "promice_gcnet_v39_l3_hourly"
)
default_hourly_inventory = (
    example_dir
    / "data"
    / "official_snapshots"
    / "promice_gcnet_v39_hourly_inventory.json"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download and verify the official PROMICE/GC-Net V39 hourly snapshot."
    )
    parser.add_argument("--snapshot-dir", type=Path, default=default_snapshot_dir)
    parser.add_argument(
        "--use-environment-proxy",
        action="store_true",
        help="Honor HTTP(S)_PROXY instead of connecting directly to GEUS.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Verify the release identity and selection without downloading files.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=12,
        help="Concurrent downloads; defaults to 12 because GEUS limits single-stream speed.",
    )
    parser.add_argument(
        "--offline-hourly-inventory",
        type=Path,
        nargs="?",
        const=default_hourly_inventory,
        help="Use the saved hourly inventory when the Dataverse metadata API is unavailable.",
    )
    return parser.parse_args()


def build_opener(use_environment_proxy: bool) -> urllib.request.OpenerDirector:
    if use_environment_proxy:
        return urllib.request.build_opener()
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def read_json(opener: urllib.request.OpenerDirector, url: str) -> dict:
    last_error: Exception | None = None
    for attempt, delay in enumerate((0, 5, 15), start=1):
        if delay:
            time.sleep(delay)
        try:
            with opener.open(url, timeout=90) as response:
                return json.load(response)
        except Exception as exc:
            last_error = exc
            print(f"metadata retry [{attempt}/3]: {exc}", flush=True)
    raise RuntimeError("Unable to read GEUS Dataverse metadata") from last_error


def selected_files(version: dict) -> list[dict]:
    selected = []
    for entry in version.get("files", []):
        data_file = entry.get("dataFile") or {}
        label = data_file.get("filename")
        directory = entry.get("directoryLabel")
        if label in METADATA_FILES:
            relative_path = f"metadata/{label}"
        elif directory == "hour" and label and label.endswith("_hour.nc"):
            relative_path = f"hour/{label}"
        else:
            continue
        checksum = data_file.get("checksum") or {}
        if checksum.get("type") != "MD5" or not checksum.get("value"):
            raise RuntimeError(f"Missing published MD5 for {label}")
        selected.append(
            {
                "relative_path": relative_path,
                "dataverse_file_id": data_file["id"],
                "size_bytes": data_file["filesize"],
                "md5": checksum["value"].lower(),
            }
        )
    return sorted(selected, key=lambda item: item["relative_path"])


def file_md5(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - Dataverse publishes MD5 checksums.
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(
    use_environment_proxy: bool, item: dict, snapshot_dir: Path
) -> None:
    destination = snapshot_dir / item["relative_path"]
    destination.parent.mkdir(parents=True, exist_ok=True)
    expected_md5 = item["md5"]
    if destination.is_file() and destination.stat().st_size == item["size_bytes"]:
        if file_md5(destination) == expected_md5:
            print(f"verified {item['relative_path']}", flush=True)
            return

    partial = destination.with_suffix(destination.suffix + ".part")
    completed_bytes = partial.stat().st_size if partial.is_file() else 0
    completed_bytes = min(completed_bytes, item["size_bytes"])
    completed_bytes -= completed_bytes % DOWNLOAD_CHUNK_BYTES
    if partial.is_file() and partial.stat().st_size != completed_bytes:
        with partial.open("r+b") as output:
            output.truncate(completed_bytes)

    for start in range(completed_bytes, item["size_bytes"], DOWNLOAD_CHUNK_BYTES):
        end = min(start + DOWNLOAD_CHUNK_BYTES, item["size_bytes"]) - 1
        expected_length = end - start + 1
        last_error: Exception | None = None
        retry_delays = (10, 30, 60, 120, 180)
        max_attempts = len(retry_delays) + 1
        for attempt in range(1, max_attempts + 1):
            if partial.is_file():
                with partial.open("r+b") as output:
                    output.truncate(start)
            opener = build_opener(use_environment_proxy)
            request = urllib.request.Request(
                ACCESS_URL.format(file_id=item["dataverse_file_id"]),
                headers={
                    "User-Agent": "Paper2EarthData-GCNet-Snapshot/1.0",
                    "Range": f"bytes={start}-{end}",
                },
            )
            try:
                received = 0
                with opener.open(request, timeout=180) as response:
                    content_range = response.headers.get("Content-Range", "")
                    expected_range = f"bytes {start}-{end}/{item['size_bytes']}"
                    if response.status != 206 or content_range != expected_range:
                        raise RuntimeError(
                            f"unexpected range response: {response.status} {content_range}"
                        )
                    with partial.open("ab") as output:
                        while chunk := response.read(1024 * 1024):
                            output.write(chunk)
                            received += len(chunk)
                if received != expected_length:
                    raise RuntimeError(
                        f"short range: expected {expected_length}, received {received}"
                    )
                break
            except Exception as exc:
                last_error = exc
                print(
                    f"retry {item['relative_path']} bytes={start}-{end} "
                    f"[{attempt}/{max_attempts}]: {exc}",
                    flush=True,
                )
                if attempt < max_attempts:
                    time.sleep(retry_delays[attempt - 1])
        else:
            raise RuntimeError(
                f"Failed range {start}-{end} for {item['relative_path']}"
            ) from last_error

    if partial.stat().st_size != item["size_bytes"] or file_md5(partial) != expected_md5:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"Final checksum or size mismatch for {item['relative_path']}")
    shutil.move(partial, destination)
    print(f"downloaded {item['relative_path']}", flush=True)


def main() -> None:
    args = parse_args()
    if args.workers < 1 or args.workers > 32:
        raise SystemExit("--workers must be between 1 and 32")
    snapshot_dir = args.snapshot_dir.expanduser().resolve()
    complete_inventory = args.offline_hourly_inventory is None
    if complete_inventory:
        opener = build_opener(args.use_environment_proxy)
        payload = read_json(opener, API_URL)
        version = payload["data"]["latestVersion"]
        actual_version = f"{version['versionNumber']}.{version['versionMinorNumber']}"
        release_time = version["releaseTime"]
        files = selected_files(version)
    else:
        inventory = json.loads(
            args.offline_hourly_inventory.expanduser().read_text(encoding="utf-8")
        )
        if inventory.get("dataset_doi") != DATASET_DOI:
            raise SystemExit("Unexpected DOI in offline hourly inventory")
        actual_version = inventory.get("version")
        release_time = inventory.get("release_time")
        files = inventory.get("files") or []
    if actual_version != EXPECTED_VERSION:
        raise SystemExit(
            f"Latest official release is V{actual_version}, not required V{EXPECTED_VERSION}; "
            "freeze a new extension contract instead of silently changing this snapshot."
        )
    if not files or not any(item["relative_path"].startswith("hour/") for item in files):
        raise SystemExit("No Level-3 hourly files found in the official release")
    hourly_count = sum(
        item["relative_path"].startswith("hour/") for item in files
    )
    total_bytes = sum(item["size_bytes"] for item in files)
    print(
        f"release=V{actual_version} files={len(files)} hourly={hourly_count} "
        f"bytes={total_bytes}",
        flush=True,
    )
    if args.dry_run:
        return
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [
            executor.submit(
                download_file, args.use_environment_proxy, item, snapshot_dir
            )
            for item in files
        ]
        for future in as_completed(futures):
            future.result()

    if not complete_inventory:
        print(
            "hourly files complete; rerun without --offline-hourly-inventory "
            "to collect metadata and write snapshot_manifest.json",
            flush=True,
        )
        return

    manifest = {
        "dataset_doi": DATASET_DOI,
        "version": actual_version,
        "release_time": release_time,
        "source_api": API_URL,
        "selection": "all metadata files required by this case and all hour/*_hour.nc files",
        "files": files,
    }
    manifest_path = snapshot_dir / "snapshot_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"snapshot_manifest={manifest_path}", flush=True)


if __name__ == "__main__":
    main()
