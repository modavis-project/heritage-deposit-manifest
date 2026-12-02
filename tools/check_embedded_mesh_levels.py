"""Pack the two synthetic relief meshes into one self-contained GLB, verify it and save the exact entry bytes."""

import argparse
import hashlib
import json
import struct
import tempfile
from pathlib import Path

from hdm.package import build_package, extract_asset, verify_package, write_manifest
from hdm.reader import representations

SOURCE = Path(__file__).resolve().parents[1] / "examples/media/model-graphs"


def glb_from_relief(work):
    binary = bytearray()
    views, accessors, meshes = [], [], []

    def accessor(data, target, element, components, count, **properties):
        while len(binary) % 4:
            binary.append(0)
        views.append(
            {
                "buffer": 0,
                "byteOffset": len(binary),
                "byteLength": len(data),
                "target": target,
            }
        )
        binary.extend(data)
        accessors.append(
            {
                "bufferView": len(views) - 1,
                "componentType": element,
                "type": components,
                "count": count,
                **properties,
            }
        )
        return len(accessors) - 1

    for level in ("fine", "coarse"):
        path = work / (level + ".obj")
        extract_asset(SOURCE, f"#{level}-surface-file", path)
        vertices, indices = [], []
        # These fixture OBJs contain only integral positions in millimetres and triangular faces.
        for line in path.read_text().splitlines():
            if line.startswith("v "):
                x, y, z = map(int, line.split()[1:])
                vertices.append((x / 1000, z / 1000, -y / 1000))
            elif line.startswith("f "):
                indices.extend(int(v) - 1 for v in line.split()[1:])
        positions = b"".join(struct.pack("<3f", *v) for v in vertices)
        position_id = accessor(
            positions,
            34962,
            5126,
            "VEC3",
            len(vertices),
            min=list(map(min, zip(*vertices))),
            max=list(map(max, zip(*vertices))),
        )
        index_data = struct.pack("<" + "H" * len(indices), *indices)
        index_id = accessor(index_data, 34963, 5123, "SCALAR", len(indices))
        meshes.append(
            {
                "primitives": [
                    {"attributes": {"POSITION": position_id}, "indices": index_id}
                ]
            }
        )
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [
            {"mesh": 0, "name": "fine", "extensions": {"MSFT_lod": {"ids": [1]}}},
            {"mesh": 1, "name": "coarse"},
        ],
        "extensionsUsed": ["MSFT_lod"],
        "meshes": meshes,
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    meta = json.dumps(doc, separators=(",", ":")).encode()
    meta += b" " * (-len(meta) % 4)
    binary.extend(b"\0" * (-len(binary) % 4))
    chunks = (
        struct.pack("<I4s", len(meta), b"JSON")
        + meta
        + struct.pack("<I4s", len(binary), b"BIN\0")
        + binary
    )
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "destination", type=Path, help="Fresh file for the single verified GLB"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        stage = work / "deposit"
        stage.mkdir()
        original = glb_from_relief(work)
        key = "relief.glb"
        (stage / key).write_bytes(original)
        view = {
            "@id": "#surface",
            "@type": ["CreativeWork", "hdm:Representation"],
            "name": "Embedded relief mesh levels",
            "about": {"@id": "#relief"},
            "hdm:representationType": "3d-surface",
            "mainEntity": {"@id": key},
            "hasPart": [{"@id": key}],
        }
        doc = build_package(
            stage,
            {key: {"mediaType": "model/gltf-binary", "roles": ["geometry"]}},
            name="Embedded mesh levels",
            description="Synthetic relief in glTF 2.0 with MSFT_lod.",
            date_published="2026-12-02",
            license_id="#terms",
            metadata={
                "root": {"mainEntity": {"@id": "#surface"}},
                "entities": [
                    view,
                    {
                        "@id": "#terms",
                        "@type": "CreativeWork",
                        "name": "Original example terms pending",
                    },
                    {"@id": "#relief", "@type": "Thing", "name": "Synthetic relief"},
                ],
            },
        )
        write_manifest(stage, doc)
        receipt = verify_package(stage)
        entry = representations(doc, "#surface")[0]["entry"]["id"]
        extract_asset(stage, entry, args.destination)
        if args.destination.read_bytes() != original:
            raise ValueError("Selected GLB differs from its source.")
        print(
            json.dumps(
                {
                    "physicalFiles": receipt["files"],
                    "archiveMembers": receipt["members"],
                    "bytes": len(original),
                    "sha256": hashlib.sha256(original).hexdigest(),
                    "entry": entry,
                }
            )
        )


if __name__ == "__main__":
    main()
