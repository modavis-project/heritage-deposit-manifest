"""Generate or check the original mechanical-music teaching package."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import tempfile
import zlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from hdm.package import build_package, extract_asset, verify_package, write_manifest

EXAMPLE = Path(__file__).resolve().parent / "roll-disc"
TEACHING_LICENSE = "https://creativecommons.org/licenses/by/4.0/"
TEACHING_CREDIT = (
    "Original teaching materials by Dominik Ukolov, Digital Humanities, "
    "Friedrich-Schiller-University Jena."
)
MMIC = "https://w3id.org/modavis/vao/mmic#"


def ref(identifier):
    return {"@id": identifier}


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def png(width, height, intensity):
    """Eight-bit grayscale, unfiltered scanlines. The values illustrate synthetic evidence."""

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data))
        )

    body = b"".join(
        b"\x00" + bytes(intensity(x, y) for x in range(width)) for y in range(height)
    )
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(body, level=0))
        + chunk(b"IEND", b"")
    )


def disc_pixel(x, y):
    dx, dy = x - 16, y - 16
    if dx * dx + dy * dy > 15**2:
        return 250
    if dy < 0 and 3 * dx * dx <= dy * dy:
        return 128  # Missing wedge around the registration seam.
    if (x, y) in {(22, 16), (16, 25)}:
        return 0
    return 220


def demonstration_midi():
    # Standard MIDI File 0, 96 ticks per quarter. Positions 48..96 and 144..180
    # correspond to source rows [4,8) and [12,15) at eight rows per quarter.
    track = bytes.fromhex(
        "00 ff 51 03 07 a1 20 30 90 3c 40 30 80 3c 00 30 90 40 40 24 80 40 00 00 ff 2f 00"
    )
    return (
        b"MThd"
        + struct.pack(">IHHH", 6, 0, 1, 96)
        + b"MTrk"
        + struct.pack(">I", len(track))
        + track
    )


def representation(identifier, title, subject, kind, entry, related):
    return {
        "@id": identifier,
        "@type": ["CreativeWork", "hdm:Representation"],
        "name": title,
        "about": ref(subject),
        "hdm:representationType": kind,
        "mainEntity": ref(entry),
        "hasPart": [ref(f) for f in [entry, *related]],
    }


def build(stage):
    tracker = {
        "purpose": "Synthetic two-channel interpretation",
        "coordinateOrigin": "upper left",
        "readingDirection": "increasing image row",
        "trackColumns": {"8": 60, "24": 64},
        "rowsPerQuarterNote": 8,
        "ticksPerQuarterNote": 96,
        "microsecondsPerQuarterNote": 500000,
        "velocity": 64,
        "observationRule": "Intensity zero on the designated column marks an open aperture.",
    }
    disc_map = {
        "purpose": "Synthetic surface registration",
        "imageOrigin": "upper left",
        "centrePixels": [16, 16],
        "zeroDirection": "up",
        "positiveDirectionInImage": "clockwise",
        "angleUnit": "degree",
        "observedTrackRadiiPixels": [6, 9],
        "unknownFillValue": 128,
        "physicalRotationDirection": "undetermined",
        "channelReadoutModel": "undetermined",
    }
    coverage = {
        "scope": "Synthetic disc image only",
        "angleReference": "registration.json",
        "unknownIntervalsDegrees": [
            {"start": 330, "end": 360},
            {"start": 0, "end": 30},
        ],
        "explanation": "Sector around the seam has no source evidence. Pitch, timing and mechanism remain unknown.",
    }
    members = {
        "roll/surface.png": (
            png(
                32,
                24,
                lambda x, y: (
                    0
                    if (x in (8, 9) and 4 <= y < 8) or (x in (24, 25) and 12 <= y < 15)
                    else 220
                ),
            ),
            "#roll-image",
            "image/png",
            "surface-image",
        ),
        "roll/tracker.json": (
            json_bytes(tracker),
            "#tracker",
            "application/json",
            "interpretation-model",
        ),
        "roll/image-derived.mid": (
            demonstration_midi(),
            "#roll-midi",
            "audio/midi",
            "symbolic-transcription",
        ),
        "disc/surface.png": (
            png(33, 33, disc_pixel),
            "#disc-image",
            "image/png",
            "surface-image",
        ),
        "disc/registration.json": (
            json_bytes(disc_map),
            "#disc-frame",
            "application/json",
            "registration",
        ),
        "disc/coverage.json": (
            json_bytes(coverage),
            "#disc-coverage",
            "application/json",
            "source-coverage",
        ),
    }
    key = "mechanical-sources.zip"
    config = {}
    with ZipFile(stage / key, "x") as archive:
        for path, (data, identifier, mime, role) in sorted(members.items()):
            info = ZipInfo(path)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
            config[path] = {"id": identifier, "mediaType": mime, "roles": [role]}
    config["disc/coverage.json"]["requires"] = ["#disc-frame"]
    config["roll/image-derived.mid"]["annotations"] = {
        "prov:wasGeneratedBy": ref("#readout")
    }
    entities = [
        {
            "@id": TEACHING_LICENSE,
            "@type": "CreativeWork",
            "name": "Creative Commons Attribution 4.0 International",
            "description": "Applies to the original synthetic images, documentation and MIDI in this teaching deposit.",
        },
        {
            "@id": "#roll",
            "@type": ["Thing", MMIC + "PhysicalCarrier"],
            "name": "Teaching piano roll",
        },
        {
            "@id": "#disc",
            "@type": ["Thing", MMIC + "PhysicalCarrier"],
            "name": "Teaching perforated disc",
        },
        {
            "@id": "#readout",
            "@type": "prov:Activity",
            "name": "Synthetic roll interpretation",
            "prov:used": [ref("#roll-image"), ref("#tracker")],
            "prov:generated": [ref("#roll-midi")],
        },
        representation(
            "#roll-surface",
            "Piano roll surface",
            "#roll",
            "surface-image",
            "#roll-image",
            [],
        ),
        representation(
            "#roll-reading",
            "Two-note image-derived MIDI",
            "#roll",
            "symbolic-transcription",
            "#roll-midi",
            ["#tracker", "#roll-image"],
        ),
        representation(
            "#disc-surface",
            "Disc surface and coverage",
            "#disc",
            "surface-image",
            "#disc-image",
            ["#disc-frame", "#disc-coverage"],
        ),
    ]
    doc = build_package(
        stage,
        {
            key: {
                "mediaType": "application/zip",
                "inventory": "complete",
                "memberMetadata": config,
            }
        },
        name="Mechanical music surfaces and readings",
        description="A synthetic piano roll with a two-note reading and a perforated disc with an unobserved sector.",
        license_id=TEACHING_LICENSE,
        date_published="2026-12-02",
        metadata={
            "root": {
                "mainEntity": [ref("#roll-surface"), ref("#disc-surface")],
                "creditText": TEACHING_CREDIT,
            },
            "entities": entities,
        },
    )
    write_manifest(stage, doc)
    verify_package(stage)


def check_published_vao(vao_checkout, work):
    """Use published VAO 0.6 fixtures as opaque data. No code from them is run."""
    pins = {
        "roll": "74075ea61d7bc977715d38e0ea4a0fe3eb1941a9afc6c52898c86b3f001e6037",
        "disc": "4c09e302e7fbe91365ba5244b7ad18b6d918c048dfcb7f0c5ce3e409b1c1d365",
    }
    source = vao_checkout / "Fixtures/MMIC/1.0.0"
    deposit = work / "deposit"
    deposit.mkdir()
    plan = {}
    entities = [
        {"@id": "#terms", "@type": "CreativeWork", "name": "Source fixture terms apply"}
    ]
    for carrier, pin in pins.items():
        key = carrier + ".vao"
        path = source / carrier / "preservation-closure.vao"
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != pin:
                raise ValueError(
                    f"{carrier} fixture differs from the published v0.6.0 input."
                )
        shutil.copyfile(path, deposit / key)
        plan[key] = {
            "mediaType": "application/vnd.modavis.vao+zip",
            "inventory": "opaque",
        }
        subject = "#" + carrier
        entities.append(
            {
                "@id": subject,
                "@type": "CreativeWork",
                "name": f"Published synthetic {carrier} fixture",
            }
        )
        entities.append(
            representation(
                subject + "-view",
                f"Native {carrier} preservation package",
                subject,
                "native-preservation-package",
                key,
                [],
            )
        )
    doc = build_package(
        deposit,
        plan,
        name="Native MMIC fixtures",
        description="Offline preservation of two public VAO 0.6.0 synthetic carriers.",
        date_published="2026-12-02",
        license_id="#terms",
        metadata={"entities": entities},
    )
    write_manifest(deposit, doc)
    receipt = verify_package(deposit)
    if (receipt["files"], receipt["opaqueFiles"], receipt["members"]) != (2, 2, 0):
        raise ValueError("Unexpected native carrier coverage.")
    for carrier, pin in pins.items():
        key = carrier + ".vao"
        recovered = work / key
        extract_asset(deposit, key, recovered)
        with recovered.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != pin:
                raise ValueError("Recovered carrier differs from source pin.")
        print(f"{carrier} VAO: {recovered.stat().st_size} bytes verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-vao",
        type=Path,
        help="Check original public carriers in a trusted VAO v0.6.0 checkout",
    )
    mode.add_argument(
        "--check", action="store_true", help="Compare both files byte-for-byte"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work)
        if args.check_vao:
            check_published_vao(args.check_vao, stage)
            return
        build(stage)
        if args.check:
            expected = {
                p.name: p.read_bytes() for p in EXAMPLE.iterdir() if p.is_file()
            }
            generated = {p.name: p.read_bytes() for p in stage.iterdir()}
            if expected != generated:
                raise SystemExit("Generated mechanical-music example differs.")
        else:
            EXAMPLE.mkdir(exist_ok=True)
            for path in stage.iterdir():
                shutil.copyfile(path, EXAMPLE / path.name)
    print("roll-disc verified")


if __name__ == "__main__":
    main()
