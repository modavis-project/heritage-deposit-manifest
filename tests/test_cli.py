from __future__ import annotations

import hashlib
import json
import shutil
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import pytest

from hdm import cli
from hdm.landing import record_html
from hdm.package import DESCRIPTOR, read_manifest
from hdm.reader import changes, representations

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def invoke(capsys, *args, expected=0):
    assert cli.main(list(map(str, args))) == expected
    output = capsys.readouterr()
    if not output.out:
        return output.err
    return json.loads(output.out)


@pytest.mark.parametrize("slug", ["vessel", "survey", "performance", "empty", "folios"])
def test_repeatable_deposit(tmp_path, capsys, slug):
    source = EXAMPLES / slug
    plan = EXAMPLES / "plans" / (slug + ".json")
    stage = tmp_path / "stage"
    stage.mkdir()
    for key in read_manifest(plan)["files"]:
        shutil.copyfile(source / key, stage / key)
    invoke(capsys, "build", stage, "--plan", plan)
    assert (source / DESCRIPTOR).read_bytes() == (stage / DESCRIPTOR).read_bytes()
    receipt = invoke(capsys, "verify", stage, "--shacl")
    assert receipt["status"] == "verified" and receipt["shacl"] == "passed"
    assert (
        receipt["descriptor"]["sha256"]
        == hashlib.sha256((stage / DESCRIPTOR).read_bytes()).hexdigest()
    )
    assert not any(invoke(capsys, "diff", stage, source).values())
    invoke(capsys, "build", stage, "--plan", plan, expected=2)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag in {"a", "link"} and "href" in attrs:
            self.links.append(attrs["href"])


def test_landing_and_individual_bytes(tmp_path, capsys):
    record = EXAMPLES / "vessel"
    site = tmp_path / "museum"
    invoke(capsys, "render", record, site)
    parsed = Links()
    parsed.feed((site / "index.html").read_text())
    assert "source-view" in parsed.ids
    assert "files/" + DESCRIPTOR in parsed.links
    assert (site / "files" / "terracotta-vessel.zip").read_bytes() == (
        record / "terracotta-vessel.zip"
    ).read_bytes()
    assert not any("clay.png" in link for link in parsed.links)
    data = invoke(capsys, "show", record, "#source-view")[0]
    assert data["entry"]["id"] == "#mesh" and data["primary"]
    assert [a["id"] for a in data["dependencies"]] == ["#material", "#clay"]
    assert invoke(capsys, "locate", record, "#clay") == {
        "key": "terracotta-vessel.zip",
        "memberPath": "vessel/export/geometry/images/clay.png",
    }
    output = tmp_path / "clay.png"
    invoke(capsys, "extract", record, "#clay", output)
    assert (
        hashlib.sha256(output.read_bytes()).hexdigest()
        == data["dependencies"][-1]["sha256"]
    )
    invoke(capsys, "extract", record, "#clay", output, expected=2)
    invoke(capsys, "render", record, site, expected=2)
    invoke(capsys, "render", record, record / "invalid", expected=2)


def test_discovers_rendition_page_from_valid_graph():
    doc = read_manifest(EXAMPLES / "vessel" / DESCRIPTOR)
    nodes = {n["@id"]: n for n in doc["@graph"]}
    web = "https://museum.example/objects/vessel/renditions/master"
    nodes["#source-view"]["mainEntityOfPage"] = {"@id": web}
    doc["@graph"].append({"@id": web, "@type": "WebPage", "name": "Museum viewer"})
    nodes["#source-view"]["name"] = "Vessel <conservation study>"
    parsed = Links()
    html = record_html(doc)
    parsed.feed(html)
    assert web in parsed.links and "&lt;conservation study&gt;" in html
    assert representations(doc)[0]["presentationPage"] == web


def test_inventory_delta_includes_removed_locations_and_descriptive_changes():
    first = read_manifest(EXAMPLES / "folios" / DESCRIPTOR)
    second = deepcopy(first)
    nodes = {n["@id"]: n for n in second["@graph"]}
    nodes["north.txt"]["sha256"] = "9" * 64
    nodes["south.txt"]["name"] = "Updated label"
    nodes["#editor"]["name"] = "Editorial team"
    delta = changes(first, second)
    assert [k["key"] for k in delta["changedBytes"]] == ["north.txt"]
    assert [k["key"] for k in delta["changedFileDescriptions"]] == [
        "north.txt",
        "south.txt",
    ]
    assert "#editor" in delta["changedEntityIds"]
    removed = changes(first, read_manifest(EXAMPLES / "empty" / DESCRIPTOR))
    assert {row["key"] for row in removed["removed"]} == {"north.txt", "south.txt"}


def test_tampering_differs_from_graph_validation_and_render_fails_cleanly(
    tmp_path, capsys
):
    stage = tmp_path / "stage"
    shutil.copytree(EXAMPLES / "vessel", stage)
    preview = stage / "terracotta-vessel.png"
    data = preview.read_bytes()
    preview.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    invoke(capsys, "validate", stage)
    invoke(capsys, "verify", stage, expected=2)
    invoke(capsys, "render", stage, tmp_path / "public", expected=2)
    assert not (tmp_path / "public").exists()


def test_public_record_discovery_requires_only_the_root_document(capsys):
    evidence = EXAMPLES / "repository"
    args = (
        "discover",
        "--snapshot",
        evidence / "snapshot.json",
        "--descriptor",
        evidence / "package" / DESCRIPTOR,
    )
    summary = invoke(capsys, *args)
    assert [r["id"] for r in summary["representations"]] == [
        "#north-reading",
        "#south-reading",
    ]
    selected = invoke(capsys, *args, "--representation", "#north-reading")
    assert set(selected["locations"]) == {"north.txt"}
    assert selected["locations"]["north.txt"]["download"].endswith("north.txt/content")
    assert selected["locations"]["north.txt"]["verification"] == "unverified"
    invoke(capsys, "discover", "--snapshot", evidence / "snapshot.json", expected=2)


def test_multilingual_pages_share_one_rendition(capsys):
    source = EXAMPLES / "collections/scan-series"
    doc = read_manifest(source / DESCRIPTOR)
    doc["@graph"].extend(
        [
            {
                "@id": "https://example.org/other",
                "@type": "WebPage",
                "name": "Other item",
                "mainEntity": {"@id": "#collection"},
            },
            {
                "@id": "urn:example:unlinked-page",
                "@type": "WebPage",
                "name": "Archival page identity",
                "mainEntity": {"@id": "#scan-view"},
            },
        ]
    )
    pages = representations(doc)[0]["presentationPages"]
    assert [(p["inLanguage"], p["preferred"]) for p in pages] == [
        ("en", True),
        ("ar", False),
        ("de", False),
    ]
    output = record_html(doc)
    assert (
        'hreflang="ar"' in output
        and "بلاطات المعايرة" in output
        and "Collection indexes" in output
    )
    assert (
        "https://example.org/other" not in output
        and "urn:example:unlinked-page" not in output
    )
    found = invoke(capsys, "show", source, "#scan-view")[0]
    assert found["presentationPage"] == pages[0]["url"]


def test_collection_cli_through_entry_points(tmp_path, capsys):
    source = EXAMPLES / "collections/scan-series"
    file_id = "tiles.jsonl"
    assert invoke(capsys, "collection", "list", source)[0]["id"] == file_id
    receipt = invoke(capsys, "collection", "verify", source, file_id)
    assert receipt["membersVerified"] == 5
    output = tmp_path / "tile.png"
    selected = invoke(
        capsys,
        "collection",
        "lookup",
        source,
        file_id,
        "urn:example:survey:north",
        "L02/東:0,1",
        "--output",
        output,
    )
    assert output.stat().st_size == selected["selectedBytes"] == 268
    encoded = tmp_path / "new.jsonl.gz"
    invoke(capsys, "collection", "write", source / file_id, encoded, "--gzip")
    from hdm.collection import read_rows

    assert list(read_rows(encoded, compressed=True)) == list(
        read_rows(source / file_id)
    )
    invoke(capsys, "collection", "write", source / file_id, encoded, expected=2)


def test_absence_vector_rejects_damaged_index(monkeypatch, tmp_path):
    import runpy

    check = runpy.run_path(str(ROOT / "tools/check_partner_vectors.py"))["verify_case"]
    case = {
        "deposit": "absent-package",
        "index": "tiles.jsonl",
        "namespace": "urn:example:survey:north",
        "id": "missing",
        "expected": None,
    }

    def corrupt(*args, **kwargs):
        raise ValueError("Incorrect index checksum")

    monkeypatch.setitem(check.__globals__, "lookup_collection", corrupt)
    with pytest.raises(ValueError, match="Missing key"):
        check(tmp_path, case, tmp_path / "output")
