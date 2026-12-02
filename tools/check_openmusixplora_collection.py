"""Reproduce the local Edition 1 collection-index trial from two separately supplied inputs."""

import argparse
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

from hdm.collection import (
    COLLECTION_PROFILE,
    lookup_collection,
    verify_collection,
    write_index,
)
from hdm.package import DESCRIPTOR, build_package, write_manifest

INVENTORY_SHA256 = "d306d073cfd0524016374095d445ea41e3a69e326f64a274f26612aa88883651"
NAMESPACE = "urn:example:openmusixplora:edition:1:record"
INDEX = "items.jsonl.gz"
LOCATOR = "record-locations.jsonl.gz"
TEST_ID = "4013925"
TEST_DIGEST = "a286b17d1d48de759d2226769af97750e7f2bf563cbfc81d2a06071cb66e24e8"


def pinned_input(archive, path, pin, dest):
    matches = [i for i in archive.infolist() if i.filename == path]
    if len(matches) != 1 or matches[0].file_size != pin["bytes"]:
        raise ValueError(f"Missing, duplicate or wrong-sized package entry: {path}")
    with archive.open(matches[0]) as source, dest.open("xb") as target:
        shutil.copyfileobj(source, target, 1024**2)
    with dest.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != pin["sha256"]:
            raise ValueError(f"Wrong package entry SHA-256: {path}")


def run(inventory, portable, work, reader=None):
    with inventory.open("rb") as stream:
        raw = stream.read(15345)
    if hashlib.sha256(raw).hexdigest() != INVENTORY_SHA256:
        raise ValueError("This trial requires the pinned Edition 1 files.json.")
    source = json.loads(raw)
    pins = {
        r["filename"]: r
        for r in source["source_edition_files"] + source["navigator_and_portable_files"]
    }
    shards = sorted(k for k in pins if re.fullmatch(r"records-[0-9]{4}\.zip", k))
    stage = work / "deposit"
    stage.mkdir()
    with ZipFile(portable) as archive:
        for key in shards:
            pinned_input(archive, "version/1/native/" + key, pins[key], stage / key)
        pinned_input(archive, "version/1/" + LOCATOR, pins[LOCATOR], work / LOCATOR)
    totals = {"decodedMemberBytes": 0}

    def entries():
        with gzip.open(work / LOCATOR, "rb") as stream:
            for line in stream:
                row = json.loads(line)
                totals["decodedMemberBytes"] += row["bytes"]
                yield {
                    "namespace": NAMESPACE,
                    "id": row["id"],
                    "carrier": row["archive"],
                    "member": row["member"],
                    "memberBytes": str(row["bytes"]),
                    "memberSha256": row["sha256"],
                }

    write_index(stage / INDEX, entries(), compressed=True)

    def ref(key):
        return {"@id": key}

    files = {k: {"mediaType": "application/zip", "inventory": "opaque"} for k in shards}
    files[INDEX] = {
        "mediaType": "application/gzip",
        "roles": ["metadata", "collection-index"],
        "annotations": {
            "about": [ref(k) for k in shards],
            "conformsTo": ref(COLLECTION_PROFILE),
        },
    }
    doc = build_package(
        stage,
        files,
        name="openMusiXplora Edition 1 native catalogue trial",
        description="Local projection of the edition inventory and exact native record locator.",
        license_id="#terms",
        date_published="2026-12-02",
        metadata={
            "root": {"mainEntity": ref("#records")},
            "entities": [
                {
                    "@id": "#terms",
                    "@type": "CreativeWork",
                    "name": "See source edition rights",
                },
                {
                    "@id": "#edition",
                    "@type": "CreativeWork",
                    "name": "Edition 1 native catalogue",
                },
                {
                    "@id": "#records",
                    "@type": ["CreativeWork", "hdm:Representation"],
                    "name": "Native JSON records",
                    "about": ref("#edition"),
                    "mainEntity": ref(INDEX),
                    "hasPart": [ref(INDEX), *[ref(k) for k in shards]],
                    "hdm:representationType": "indexed-collection",
                },
                {
                    "@id": COLLECTION_PROFILE,
                    "@type": ["CreativeWork", "Profile"],
                    "name": "HDM Collection Index",
                },
            ],
        },
    )
    write_manifest(stage, doc)
    physical_members = 0
    for shard in shards:
        with ZipFile(stage / shard) as archive:
            physical_members += sum(not info.is_dir() for info in archive.infolist())
    if physical_members != 221004:
        raise ValueError("Unexpected native carrier membership.")
    start = time.monotonic()
    report = verify_collection(stage, INDEX)
    verify_seconds = round(time.monotonic() - start, 2)
    if (report["rows"], report["membersVerified"], report["carriersVerified"]) != (
        221004,
        221004,
        31,
    ):
        raise ValueError("Incomplete Edition 1 collection coverage.")
    start = time.monotonic()
    selected_file = work / "selected-python.json"
    selected = lookup_collection(
        stage, INDEX, NAMESPACE, TEST_ID, destination=selected_file
    )
    if (selected["selectedBytes"], selected["selectedSha256"]) != (465842, TEST_DIGEST):
        raise ValueError("Python lookup disagrees with source control.")
    report.update(
        totals,
        storedCarrierBytes=sum(pins[k]["bytes"] for k in shards),
        rootBytes=(stage / DESCRIPTOR).stat().st_size,
        storedIndexBytes=(stage / INDEX).stat().st_size,
        fullVerifySeconds=verify_seconds,
        singleLookupSeconds=round(time.monotonic() - start, 2),
        selectedId=TEST_ID,
        selectedBytes=selected["selectedBytes"],
        selectedSha256=TEST_DIGEST,
    )
    if reader:
        go_file = work / "selected-go.json"
        result = subprocess.run(
            [
                str(reader.resolve()),
                "collection",
                str(stage),
                INDEX,
                NAMESPACE,
                TEST_ID,
                "--output",
                str(go_file),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        other = json.loads(result.stdout)
        if (
            str(other["selectedBytes"]) != "465842"
            or other["selectedSha256"] != TEST_DIGEST
        ):
            raise ValueError("Independent lookup disagrees with source control.")
        if (
            go_file.read_bytes() != selected_file.read_bytes()
            or hashlib.sha256(go_file.read_bytes()).hexdigest() != TEST_DIGEST
        ):
            raise ValueError("Extracted bytes disagree with the source pin.")
        report["independentGoLookup"] = "passed"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("portable", type=Path)
    parser.add_argument("--go-reader", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        print(
            json.dumps(
                run(args.inventory, args.portable, Path(work), args.go_reader), indent=2
            )
        )


if __name__ == "__main__":
    main()
