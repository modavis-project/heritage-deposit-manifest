"""Reproduce the 1,024-member inventory check without external datasets."""

import json
import tempfile
import time
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from hdm.package import build_package, member_id, verify_package, write_manifest


def main():
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work)
        files = {}
        for carrier in range(8):
            key = f"carrier-{carrier}.zip"
            files[key] = {"roles": ["source-package"], "inventory": "complete"}
            with ZipFile(stage / key, "w") as archive:
                for column in range(128):
                    info = ZipInfo(f"data/tile-{column:03d}.txt", (2026, 1, 1, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    archive.writestr(
                        info, f"{carrier},{column}\n".encode(), compress_type=ZIP_STORED
                    )
        start = time.perf_counter()
        doc = build_package(
            stage,
            files,
            name="Synthetic inventory",
            description="Repeated path families over eight carriers",
            date_published="2026-12-02",
            license_id="#fixture-terms",
        )
        write_manifest(stage, doc)
        written = time.perf_counter()
        receipt = verify_package(stage)
        done = time.perf_counter()
        assert (receipt["files"], receipt["members"]) == (8, 1024)
        ids = {n["@id"] for n in doc["@graph"]}
        assert all(member_id(key, "data/tile-000.txt") in ids for key in files)
        print(
            json.dumps(
                {
                    "files": receipt["files"],
                    "members": receipt["members"],
                    "payloadBytes": receipt["physicalBytes"],
                    "descriptorBytes": receipt["descriptor"]["bytes"],
                    "buildAndInstallSeconds": round(written - start, 3),
                    "reverifySeconds": round(done - written, 3),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
