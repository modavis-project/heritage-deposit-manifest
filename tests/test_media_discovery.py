"""Domain metadata must remain scoped and discoverable through local and repository entry points."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

from hdm import cli
from hdm.landing import record_html
from hdm.package import ASSET_ANNOTATIONS, DESCRIPTOR, build_package, read_manifest
from hdm.reader import VOCABULARY, representations


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "examples/media/model-graphs"
CRM = "http://www.cidoc-crm.org/cidoc-crm/"
EDM = "http://www.europeana.eu/schemas/edm/"
TRIANGLES = "https://example.org/survey/properties/triangle-count"


def test_formats_are_inferred_for_unambiguous_suffixes_only(tmp_path):
    examples = {
        "events.mid": "audio/midi",
        "events.midi": "audio/midi",
        "score.musicxml": "application/vnd.recordare.musicxml+xml",
        "score.mxl": "application/vnd.recordare.musicxml",
        "scene.TTL": "text/turtle",
        "graph.nt": "application/n-triples",
        "graphs.nq": "application/n-quads",
        "graphs.trig": "application/trig",
        "voice.ssml": "application/ssml+xml",
        "hrtf.sofa": "audio/sofa",
        "carrier.img": "application/octet-stream",
        "scan.raw": "application/octet-stream",
    }
    for key in examples:
        (tmp_path / key).write_bytes(b"")
    doc = build_package(
        tmp_path,
        list(examples),
        name="Extension inference",
        description="File-plan test",
        date_published="2026-12-02",
        license_id="#terms",
        metadata={
            "entities": [
                {"@id": "#terms", "@type": "CreativeWork", "name": "Example terms"}
            ]
        },
    )
    assert {
        n["@id"]: n["encodingFormat"] for n in doc["@graph"] if n["@type"] == "File"
    } == examples
    assert {"additionalType", "additionalProperty"} <= ASSET_ANNOTATIONS


def test_vocabulary_and_profile_are_distinct_from_syntax():
    doc = read_manifest(MODEL / DESCRIPTOR)
    selected = representations(doc, vocabulary=CRM, media_type="text/turtle")
    assert [r["id"] for r in selected] == ["#crm-turtle"]
    assert (
        representations(
            doc, vocabulary=CRM, profile="https://example.org/profiles/relief-edm/1"
        )
        == []
    )
    assert selected[0]["entry"]["conformsTo"] == [
        "https://example.org/profiles/relief-crm/1"
    ]
    assert "conformsTo" not in selected[0]
    nodes = {n["@id"]: n for n in doc["@graph"]}
    nodes["#vocabulary-crm"]["value"] = (
        CRM  # A literal spelling does not assert an IRI.
    )
    assert representations(doc, vocabulary=CRM) == []
    assert [r["id"] for r in representations(doc, vocabulary=EDM)] == ["#edm-turtle"]
    nodes["#frame"]["conformsTo"] = {"@id": "https://example.org/frame"}
    assert representations(doc, profile="https://example.org/frame") == []


def test_property_types_languages_and_html_scope():
    doc = read_manifest(MODEL / DESCRIPTOR)
    nodes = {n["@id"]: n for n in doc["@graph"]}
    nodes["#coarse-surface"]["inLanguage"] = "en-GB"
    assert [
        r["id"]
        for r in representations(doc, properties=[(TRIANGLES, 2.0)], language="EN-gb")
    ] == ["#coarse-surface"]
    assert not representations(doc, properties=[(TRIANGLES, "2")])
    nodes["#coarse-surface-triangles"]["value"] = True
    assert not representations(doc, properties=[(TRIANGLES, 1)])
    html = record_html(doc)
    section = html.split('<article id="edm-turtle">')[1].split("</article>")[0]
    assert "RDF vocabulary" in section and EDM in section and CRM not in section
    assert "text/turtle" in section and "Declared profile" in section
    assert VOCABULARY not in section


def test_offline_repository_discovery_returns_only_matching_rendition(tmp_path, capsys):
    doc = read_manifest(MODEL / DESCRIPTOR)
    snap = read_manifest(ROOT / "examples/repository/snapshot.json")
    root = next(n for n in doc["@graph"] if n["@id"] == "./")
    root["identifier"] = f"https://{snap['host']}/records/{snap['recordId']}"
    data = json.dumps(doc).encode()
    (tmp_path / DESCRIPTOR).write_bytes(data)
    files = {
        DESCRIPTOR: data,
        "relief study.zip": (MODEL / "relief study.zip").read_bytes(),
    }
    snap["files"] = {
        key: {
            "size": len(raw),
            "access": "public",
            "status": "completed",
            "checksums": {"sha256": hashlib.sha256(raw).hexdigest()},
        }
        for key, raw in files.items()
    }
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps(snap), encoding="utf-8")
    with patch(
        "hdm.zenodo.build_opener",
        side_effect=AssertionError("unexpected network request"),
    ):
        result = cli.main(
            [
                "discover",
                "--snapshot",
                str(snapshot),
                "--descriptor",
                str(tmp_path / DESCRIPTOR),
                "--type",
                "3d-surface",
                "--property",
                TRIANGLES,
                "2",
            ]
        )
    found = json.loads(capsys.readouterr().out)
    assert result == 0 and not found["receipt"]["payloadsVerified"]
    [view] = found["representations"]
    assert view["id"] == "#coarse-surface" and view["entry"]["member"].endswith(".obj")


def test_multilingual_cli_survives_non_utf8_output_stream():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "hdm",
            "show",
            str(ROOT / "examples/collections/scan-series"),
        ],
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
        check=True,
    )
    view = json.loads(result.stdout.decode("cp1252"))[0]
    assert any(
        p["inLanguage"] == "ar" and "ب" in p["name"] for p in view["presentationPages"]
    )


@pytest.mark.parametrize("value", ["[]", "null", "NaN", "Infinity"])
def test_query_rejects_non_scalar_or_nonfinite_values(value):
    args = cli.parser().parse_args(["show", str(MODEL), "--property", TRIANGLES, value])
    with pytest.raises(ValueError):
        cli.run(args)


def test_mechanical_subjects_and_missing_coverage(tmp_path):
    from hdm.package import extract_asset

    dep = ROOT / "examples/media/roll-disc"
    doc = read_manifest(dep / DESCRIPTOR)
    [reading] = representations(doc, subject="#roll", kind="symbolic-transcription")
    assert reading["entry"]["wasGeneratedBy"] == ["#readout"]
    assert reading["entry"]["member"] == "roll/image-derived.mid"
    assert not representations(doc, subject="#disc", kind="symbolic-transcription")
    [surface] = representations(doc, subject="#disc", kind="surface-image")
    assert "#disc-coverage" in {asset["id"] for asset in surface["members"]}
    output = tmp_path / "coverage.json"
    extract_asset(dep, "#disc-coverage", output)
    assert json.loads(output.read_bytes())["unknownIntervalsDegrees"] == [
        {"start": 330, "end": 360},
        {"start": 0, "end": 30},
    ]
