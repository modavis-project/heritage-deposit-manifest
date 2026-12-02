import hashlib
import json
from pathlib import Path

import pytest

from hdm import landing, package, zenodo

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FIXTURE = EXAMPLES / "repository"
HOST = "sandbox.zenodo.org"


def load(name):
    return json.loads((FIXTURE / name).read_bytes())


def test_bound_snapshot_reconstructs_from_folios_without_network():
    source = EXAMPLES / "folios"
    directory = FIXTURE / "package"
    original = json.loads((EXAMPLES / "plans" / "folios.json").read_bytes())
    record = load("record.json")
    original["metadata"]["root"]["identifier"] = (
        f"https://{HOST}/records/{record['id']}"
    )
    assert int(record["id"]) > 2**63 - 1
    assert "doi" not in record
    for key in original["files"]:
        assert (source / key).read_bytes() == (directory / key).read_bytes()
    doc = package.build_package(
        directory,
        original["files"],
        name=original["name"],
        description=original["description"],
        date_published=original["datePublished"],
        license_id=original["license"],
        metadata=original["metadata"],
    )
    data = (directory / package.DESCRIPTOR).read_bytes()
    assert json.loads(data) == doc
    nodes = {entry["@id"]: entry for entry in doc["@graph"]}
    assert nodes["./"]["conformsTo"]["@id"] == "https://modavis-project.github.io/heritage-deposit-manifest/1.0/"
    license_iri = "https://creativecommons.org/licenses/by/4.0/"
    assert nodes["./"]["license"] == {"@id": license_iri}
    assert nodes[license_iri]["name"] == "Creative Commons Attribution 4.0 International"
    assert package.verify_package(directory)["files"] == 2
    page = load("files.json")
    for entry in page["entries"]:
        contents = (directory / entry["key"]).read_bytes()
        assert entry["size"] == len(contents)
        assert entry["checksum"] == "md5:" + hashlib.md5(contents).hexdigest()
    snap = zenodo.snapshot(record, [page], host=HOST)
    assert snap == load("snapshot.json")
    receipt = zenodo.reconcile(doc, data, snap, package_dir=directory)
    assert (
        receipt["ok"]
        and receipt["editionBinding"] == "bound"
        and len(receipt["entries"]) == 3
    )
    assert zenodo.resolve(doc, "north.txt", snap)["download"].endswith(
        "/north.txt/content"
    )


def test_restricted_fixture_withholds_links_and_landing(tmp_path):
    directory = FIXTURE / "package"
    data = (directory / package.DESCRIPTOR).read_bytes()
    doc = json.loads(data)
    snap = zenodo.snapshot(
        load("restricted-record.json"), [load("files.json")], host=HOST
    )
    loc = zenodo.resolve(doc, "north.txt", snap)
    assert (
        loc["access"] == "restricted"
        and loc["download"] is loc["fallback"] is loc["preview"] is None
    )
    assert not zenodo.reconcile(doc, data, snap, package_dir=directory)["ok"]
    out = tmp_path / "unsafe-landing"
    with pytest.raises(ValueError):
        landing.render(directory, out, snapshot=snap)
    assert not out.exists()
