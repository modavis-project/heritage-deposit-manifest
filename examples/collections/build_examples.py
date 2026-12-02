"""Reproduce the two synthetic HDM collection deposits. Requires the local HDM package."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import shutil
import struct
import tempfile
import zipfile
import zlib
from pathlib import Path

from hdm.graph import physical_id
from hdm.package import build_package, verify_package, write_manifest

TEACHING_LICENSE = "https://creativecommons.org/licenses/by/4.0/"
TEACHING_CREDIT = (
    "Original teaching materials by Dominik Ukolov, Digital Humanities, "
    "Friedrich-Schiller-University Jena."
)
PROFILE = "https://modavis-project.github.io/heritage-deposit-manifest/collection-index/1.0/"
ROOT = Path(__file__).resolve().parent


def ref(identifier):
    return {"@id": identifier}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def json_line(value):
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()


def archive(path, members):
    with zipfile.ZipFile(path, "x") as bundle:
        for name, raw in sorted(members.items()):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, raw, compress_type=zipfile.ZIP_STORED)


def locator(namespace, identifier, carrier, member, raw):
    return {
        "namespace": namespace,
        "id": identifier,
        "carrier": carrier,
        "member": member,
        "memberBytes": str(len(raw)),
        "memberSha256": digest(raw),
    }


def finish(
    stage, title, description, view_id, view_title, index, carriers, rows, pages=()
):
    rows.sort(key=lambda row: (row["namespace"].encode(), row["id"].encode()))
    wire = b"".join(json_line(row) for row in rows)
    mime = "application/x-ndjson"
    if index.endswith(".gz"):
        mime = "application/gzip"
        stream = io.BytesIO()
        with gzip.GzipFile(
            filename="", mode="wb", fileobj=stream, compresslevel=0, mtime=0
        ) as writer:
            writer.write(wire)
        wire = stream.getvalue()
    (stage / index).write_bytes(wire)
    carrier_refs = [ref(physical_id(key)) for key in carriers]
    plan = {
        key: {
            "mediaType": "application/zip",
            "inventory": policy,
            "roles": ["source-package"],
        }
        for key, policy in carriers.items()
    }
    plan[index] = {
        "name": view_title,
        "mediaType": mime,
        "roles": ["metadata", "collection-index"],
        "annotations": {"about": carrier_refs, "conformsTo": ref(PROFILE)},
    }
    view = {
        "@id": view_id,
        "@type": ["CreativeWork", "hdm:Representation"],
        "name": view_title,
        "about": ref("#collection"),
        "mainEntity": ref(index),
        "hdm:representationType": "indexed-collection",
        "hasPart": [ref(index), *carrier_refs],
    }
    if pages:
        view["mainEntityOfPage"] = ref(pages[0]["@id"])
    entities = [
        {
            "@id": TEACHING_LICENSE,
            "@type": "CreativeWork",
            "name": "Creative Commons Attribution 4.0 International",
            "description": "Applies to the original synthetic records and images in this teaching deposit.",
        },
        {"@id": "#collection", "@type": "CreativeWork", "name": title},
        {
            "@id": PROFILE,
            "@type": ["CreativeWork", "Profile"],
            "name": "Collection Index",
        },
        view,
        *pages,
    ]
    doc = build_package(
        stage,
        plan,
        name=title,
        description=description,
        date_published="2026-12-02",
        license_id=TEACHING_LICENSE,
        metadata={
            "root": {"mainEntity": ref(view_id), "creditText": TEACHING_CREDIT},
            "entities": entities,
        },
    )
    write_manifest(stage, doc)
    verify_package(stage)


def catalogue(stage):
    key = "catalogue blocks.zip"
    members = {}
    rows = []
    profiles = [
        {"profile": {"id": identifier}, "label": label}
        for identifier, label in [
            ("A", "Handbell"),
            ("A ", "Handbell case"),
            ("a", "Rehearsal ledger"),
            ("العود", "Lute"),
            ("笙", "Mouth organ"),
        ]
    ]
    evidence = [
        {"source/key": {"~id": "A"}, "observation": "Synthetic teaching entry."}
    ]
    groups = [
        (
            "records/musical.jsonl",
            profiles,
            "urn:example:catalogue:records",
            "/profile/id",
        ),
        (
            "evidence/citations.jsonl",
            evidence,
            "urn:example:catalogue:evidence",
            "/source~1key/~0id",
        ),
    ]
    for member, objects, namespace, pointer in groups:
        lines = [json_line(obj) for obj in objects]
        members[member] = b"".join(lines)
        for line_num, (obj, line) in enumerate(zip(objects, lines), start=1):
            ident = (
                obj["profile"]["id"] if "profile" in obj else obj["source/key"]["~id"]
            )
            row = locator(namespace, ident, key, member, members[member])
            row["selector"] = {
                "line": line_num,
                "pointer": pointer,
                "bytes": str(len(line)),
                "sha256": digest(line),
            }
            rows.append(row)
    archive(stage / key, members)
    finish(
        stage,
        "Teaching collection of music catalogue entries",
        "Five synthetic catalogue records and one evidence row in two shared JSONL blocks.",
        "#catalogue-view",
        "Catalogue records and evidence",
        "records.jsonl.gz",
        {key: "opaque"},
        rows,
    )


def test_pattern(seed):
    """Make an 8 × 8 RGB tile with simulated calibration marks."""
    pixels = bytearray()
    for y in range(8):
        pixels.append(0)
        for x in range(8):
            pixels.extend(((seed + 17 * x) % 256, (seed + 13 * y) % 256, (x ^ y) * 32))

    def chunk(name, data):
        return (
            struct.pack(">I", len(data))
            + name
            + data
            + struct.pack(">I", zlib.crc32(name + data))
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">II5B", 8, 8, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(pixels), level=0))
        + chunk(b"IEND", b"")
    )


def scan_series(stage):
    rows = []
    carriers = {"coastal + west.zip": "complete", "north #2.zip": "opaque"}
    deposits = [
        (
            "urn:example:survey:coast",
            "coastal + west.zip",
            [
                ("L02/東:0,1", "tiles/L02/0,1.png", 45),
                ("L02/غرب:1,0", "tiles/L02/1,0.png", 64),
            ],
        ),
        (
            "urn:example:survey:north",
            "north #2.zip",
            [
                ("L02/東:0,1", "tiles/L02/0,1.png", 85),
                ("L02/É:0,0", "tiles/L02/0,0.png", 114),
                ("L02/E\u0301:0,0", "tiles/L02/2,0.png", 142),
            ],
        ),
    ]
    for namespace, key, tiles in deposits:
        members = {member: test_pattern(seed) for _, member, seed in tiles}
        archive(stage / key, members)
        for identifier, member, _ in tiles:
            rows.append(locator(namespace, identifier, key, member, members[member]))
    # These are descriptive example URLs, never requested by the readers.
    pages = [
        {
            "@id": f"https://example.org/museum/scan-series/{lang}",
            "@type": "WebPage",
            "name": label,
            "inLanguage": lang,
            "mainEntity": ref("#scan-view"),
        }
        for lang, label in [
            ("en", "Calibration tiles"),
            ("de", "Kalibrierungskacheln"),
            ("ar", "بلاطات المعايرة"),
        ]
    ]
    finish(
        stage,
        "Shared survey calibration tiles",
        "Two fictional partner surveys publish independently keyed colour reference tiles.",
        "#scan-view",
        "Calibration tile series",
        "tiles.jsonl",
        carriers,
        rows,
        pages,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare regenerated bytes with the checked-in fixtures",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        for name, make in [("catalogue", catalogue), ("scan-series", scan_series)]:
            stage = Path(work) / name
            stage.mkdir()
            make(stage)
            output = ROOT / name
            if args.check:
                same_keys = {p.name for p in stage.iterdir()} == {
                    p.name for p in output.iterdir()
                }
                if not same_keys or any(
                    p.read_bytes() != (output / p.name).read_bytes()
                    for p in stage.iterdir()
                ):
                    raise SystemExit(f"Regenerated files differ for {name}")
            else:
                output.mkdir(exist_ok=True)
                for file in stage.iterdir():
                    shutil.copyfile(file, output / file.name)
            print(f"{name} verified")


if __name__ == "__main__":
    main()
