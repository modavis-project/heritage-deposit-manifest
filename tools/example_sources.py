"""Reproduce the original teaching data and authoring plans. Run from repository root."""

from pathlib import Path
import io
import json
import math
import struct
import wave
import zipfile

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
VESSEL_LICENSE = "https://creativecommons.org/publicdomain/zero/1.0/"
TEACHING_CREDIT = (
    "Original teaching materials by Dominik Ukolov, Digital Humanities, "
    "Friedrich-Schiller-University Jena."
)
EXAMPLE_TERMS = {
    "@id": "https://creativecommons.org/licenses/by/4.0/",
    "@type": "CreativeWork",
    "name": "Creative Commons Attribution 4.0 International",
    "description": "Applies to the original teaching materials in this deposit.",
}


def save(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def ref(key):
    return {"@id": key}


def rep(key, name, subject, entry, members, kind):
    return {
        "@id": key,
        "@type": ["CreativeWork", "hdm:Representation"],
        "name": name,
        "about": ref(subject),
        "mainEntity": ref(entry),
        "hasPart": list(map(ref, members)),
        "hdm:representationType": kind,
    }


def subject(key, name, kind="Thing"):
    return {"@id": key, "@type": kind, "name": name}


def plan(slug, title, description, files, entities, entries):
    root = {"creditText": TEACHING_CREDIT}
    if entries:
        root["mainEntity"] = list(map(ref, entries))
    save(
        EXAMPLES / "plans" / (slug + ".json"),
        {
            "name": title,
            "description": description,
            "datePublished": "2026-12-02",
            "license": EXAMPLE_TERMS["@id"],
            "files": files,
            "metadata": {"root": root, "entities": [*entities, EXAMPLE_TERMS]},
        },
    )


def zipped(path, entries):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in entries:
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_STORED)


def vessel():
    stem = "vessel/export/geometry/"
    files = {
        "terracotta-vessel.zip": {
            "roles": ["source-package", "preservation-master"],
            "inventory": "complete",
            "memberMetadata": {
                stem + "vessel.obj": {
                    "id": "#mesh",
                    "name": "Vessel mesh",
                    "roles": ["geometry"],
                    "mediaType": "model/obj",
                    "requires": ["#material"],
                },
                stem + "vessel.mtl": {
                    "id": "#material",
                    "name": "Material library",
                    "roles": ["material"],
                    "mediaType": "model/mtl",
                    "requires": ["#clay"],
                },
                stem + "images/clay.png": {
                    "id": "#clay",
                    "name": "Painted clay texture",
                    "roles": ["texture"],
                },
                "metadata.csv": {"id": "#catalogue", "roles": ["metadata"]},
            },
        },
        "terracotta-vessel.png": {
            "name": "Vessel preview",
            "roles": ["thumbnail", "delivery", "derivative"],
        },
    }
    for options in [
        *files.values(),
        *files["terracotta-vessel.zip"]["memberMetadata"].values(),
    ]:
        options["annotations"] = {"license": ref(VESSEL_LICENSE)}
    model = rep(
        "#source-view",
        "Textured OBJ",
        "#vessel",
        "#mesh",
        ["#mesh", "#material", "#clay", "terracotta-vessel.png"],
        "3d-master",
    )
    model["thumbnail"] = ref("terracotta-vessel.png")
    plan(
        "vessel",
        "Terracotta vessel",
        "A synthetic training vessel with a textured mesh, a preservation ZIP and a loose preview image.",
        files,
        [
            subject("#vessel", "Terracotta vessel (training object)"),
            model,
            subject(VESSEL_LICENSE, "CC0 1.0 Universal", "CreativeWork"),
            subject("#dh-jena", "Digital Humanities Jena", "Organization"),
        ],
        ["#source-view"],
    )
    path = EXAMPLES / "plans" / "vessel.json"
    d = json.loads(path.read_text())
    d["metadata"]["root"]["creator"] = ref("#dh-jena")
    d["metadata"]["root"]["creditText"] = (
        "Geometry, texture and preview by Digital Humanities Jena. "
        "WebHDP v0.1.0-alpha.5 teaching collection. "
        f"{TEACHING_CREDIT}"
    )
    save(path, d)


def tone(hz):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, 8000, 4000, "NONE", "not compressed"))
        w.writeframes(
            b"".join(
                struct.pack("<h", round(5500 * math.sin(2 * math.pi * hz * i / 8000)))
                for i in range(4000)
            )
        )
    return buf.getvalue()


def performance():
    path = EXAMPLES / "performance"
    # Both carriers intentionally use the exact same internal name.
    member = "audio/Ton + 01 #é.wav"
    files = {}
    entities = [subject("#session", "Demonstration recording session", "Event")]
    entries = []
    for letter, hz in (("A", 220), ("B", 330)):
        key = f"take-{letter}.zip"
        zipped(path / key, [(member, tone(hz))])
        asset = f"#take-{letter}-audio"
        files[key] = {
            "roles": ["source-package"],
            "inventory": "complete",
            "memberMetadata": {
                member: {
                    "id": asset,
                    "name": f"Reference tone {letter}",
                    "roles": ["audio", "delivery"],
                    "mediaType": "audio/vnd.wave",
                }
            },
        }
        entry = f"#take-{letter}"
        entities.append(
            rep(
                entry,
                f"Take {letter} · {hz} Hz",
                "#session",
                asset,
                [asset, "alignment.json", "captions.vtt"],
                "audio-access",
            )
        )
        entries.append(entry)
    save(
        path / "alignment.json",
        {
            "timeBase": "seconds",
            "origin": "start of each take",
            "synthetic": True,
            "tracks": {"A": [0, 0.5], "B": [0, 0.5]},
            "captionInterval": [0.1, 0.4],
        },
    )
    (path / "captions.vtt").write_text(
        "WEBVTT\n\n00:00:00.100 --> 00:00:00.400\nSteady reference tone.\n",
        encoding="utf-8",
    )
    files["alignment.json"] = {
        "roles": ["metadata", "documentation"],
        "mediaType": "application/json",
    }
    files["captions.vtt"] = {
        "roles": ["transcript", "accessibility"],
        "mediaType": "text/vtt",
    }
    plan(
        "performance",
        "Two recorded takes",
        "Two synthetic tones illustrate time alignment, captions and repeated filenames across carriers.",
        files,
        entities,
        entries,
    )


def survey():
    p = EXAMPLES / "survey"
    (p / "sample.ply").write_text(
        "ply\nformat ascii 1.0\ncomment training coordinates in metres\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n1 0 0\n0 1 0\n",
        encoding="ascii",
    )
    save(
        p / "frame.json",
        {
            "units": "metre",
            "axes": ["local east", "local north", "up"],
            "origin": "training grid, coordinate (0,0,0)",
            "georeferenced": False,
        },
    )
    zipped(
        p / "acquisition.zip",
        [("readme.txt", b"Synthetic example of an opaque original capture package.\n")],
    )
    files = {
        "sample.ply": {
            "name": "Three survey points",
            "roles": ["geometry", "derivative"],
            "mediaType": "application/octet-stream",
            "requires": ["frame.json"],
        },
        "frame.json": {"roles": ["calibration", "documentation"]},
        "acquisition.zip": {"roles": ["capture"], "inventory": "opaque"},
    }
    plan(
        "survey",
        "Survey reference grid",
        "A teaching point cloud with local coordinates. Its capture package is preserved as an opaque original.",
        files,
        [
            subject("#grid", "Local survey grid"),
            rep(
                "#points",
                "Documented point cloud",
                "#grid",
                "sample.ply",
                ["sample.ply", "frame.json"],
                "survey",
            ),
        ],
        ["#points"],
    )
    plan(
        "empty",
        "Catalogue record awaiting digitisation",
        "A descriptor-only teaching record with an explicitly empty deposited payload.",
        {},
        [],
        [],
    )


def folios():
    path = EXAMPLES / "folios"
    path.mkdir(exist_ok=True)
    leaves = [
        ("north", "North elevation", "Two arches face the courtyard."),
        ("south", "South elevation", "One opening sits beneath the cornice."),
    ]
    files = {}
    entities = [
        subject("#editor", "Teaching collection editorial group", "Organization")
    ]
    for direction, title, caption in leaves:
        key = direction + ".txt"
        (path / key).write_text(caption + "\n", encoding="utf-8")
        files[key] = {
            "name": title + " transcription",
            "mediaType": "text/plain",
            "roles": ["transcript", "delivery"],
        }
        source = "#" + direction
        entry = rep(
            source + "-reading",
            title + " transcription",
            source,
            key,
            [key],
            "transcription",
        )
        entities.extend([subject(source, title + " (invented folio)"), entry])
    entities.append(
        {
            "@id": "#transcription",
            "@type": "prov:Activity",
            "name": "Transcription of two teaching folios",
            "prov:wasAssociatedWith": ref("#editor"),
            "prov:generated": [ref("north.txt"), ref("south.txt")],
        }
    )
    plan(
        "folios",
        "Two architectural folios",
        "A single catalogue record with two separately identified teaching subjects and transcriptions credited to one editorial activity.",
        files,
        entities,
        ["#north-reading", "#south-reading"],
    )


if __name__ == "__main__":
    vessel()
    performance()
    survey()
    folios()
