import hashlib
import json
from zipfile import ZipFile

import pytest

from hdm.legacy import intake, intake_csv, migrate, propose_plan, read_csv
from hdm.package import verify_package


def historical():
    return {
        "chrfm:specVersion": "1.1.0",
        "chrfm:profile": "extended",
        "chrfm:record": {
            "@id": "urn:test:ed1",
            "name": "Stone sample",
            "description": "Colour reference.",
            "datePublished": "2026-03-01",
            "license": {"@id": "#rights/a"},
            "version": "2",
        },
        "chrfm:files": [
            {
                "@id": "#f/photo",
                "chrfm:path": "tone.txt",
                "name": "Tone",
                "chrfm:roles": ["metadata", "delivery"],
                "encodingFormat": "text/plain",
                "contentSize": 0,
                "chrfm:hashes": [
                    {
                        "chrfm:algorithm": "sha256",
                        "chrfm:value": hashlib.sha256(b"").hexdigest(),
                    }
                ],
                "license": {"@id": "#rights/a"},
            }
        ],
        "chrfm:objects": [{"@id": "#sample", "name": "Stone", "identifier": "S-104"}],
        "chrfm:activities": [
            {
                "@id": "#derivation",
                "description": "Capture",
                "generated": [{"@id": "#f/photo"}],
            }
        ],
        "chrfm:rightsStatements": [
            {
                "@id": "#rights/a",
                "license": {
                    "@id": "urn:example:historical-rights-assertion"
                },
                "usageTerms": "Credit field team.",
            }
        ],
        "chrfm:representations": [
            {
                "@id": "#rendition",
                "chrfm:representationType": "documentation",
                "chrfm:aboutObject": {"@id": "#sample"},
                "chrfm:entryFile": {"@id": "#f/photo"},
            }
        ],
        "chrfm:extensions": {
            "example:privateObservation": "private archival information",
            "example:signed": "https://example.invalid/x?token=secret",
        },
    }


def test_intake_conversion_verification_and_private_audit(tmp_path):
    raw = historical()
    report = intake(raw)
    assert "secret" not in json.dumps(report)
    pointers = {n["pointer"] for n in report["audit"]}
    assert "/chrfm:extensions/example:privateObservation" in pointers
    (tmp_path / "tone.txt").write_bytes(b"")
    doc = migrate(raw, tmp_path, approved_plan=report["plan"])
    assert "private archival information" not in json.dumps(doc)
    assert verify_package(tmp_path, doc)["files"] == 1
    nodes = {n["@id"]: n for n in doc["@graph"]}
    assert nodes["tone.txt"]["hdm:roles"] == ["metadata", "delivery"]
    assert nodes["#rendition"]["mainEntity"] == {"@id": "tone.txt"}
    assert nodes["#derivation"]["prov:generated"] == [{"@id": "tone.txt"}]
    assert nodes["#rights/a"]["usageInfo"] == "Credit field team."
    assert nodes["./"]["version"] == "2"
    assert nodes["./"]["license"] == {"@id": "urn:example:historical-rights-assertion"}
    assert nodes["tone.txt"]["contentSize"] == "0"


def test_relocating_file_rewrites_dependency_and_provenance(tmp_path):
    raw = historical()
    plan = propose_plan(raw)
    with ZipFile(tmp_path / "release.zip", "w") as archive:
        archive.writestr("data/tone.txt", b"")
    plan["files"] = {
        "release.zip": {
            "roles": ["delivery"],
            "mediaType": "application/zip",
            "inventory": "complete",
            "memberMetadata": {"data/tone.txt": plan["files"]["tone.txt"]},
        }
    }
    plan["legacyMap"]["#f/photo"] = {
        "key": "release.zip",
        "memberPath": "data/tone.txt",
    }
    doc = migrate(raw, tmp_path, approved_plan=plan)
    nodes = {n["@id"]: n for n in doc["@graph"]}
    member = next(n for n in nodes.values() if "hdm:memberPath" in n)
    assert nodes["#rendition"]["mainEntity"] == {"@id": member["@id"]}
    assert nodes["#derivation"]["prov:generated"] == [{"@id": member["@id"]}]
    assert verify_package(tmp_path, doc)["members"] == 1


def test_requires_matching_evidence_and_resolved_placement(tmp_path):
    raw = historical()
    plan = propose_plan(raw)
    raw["chrfm:record"]["version"] = "changed"
    with pytest.raises(ValueError, match="source"):
        migrate(raw, tmp_path, approved_plan=plan)
    (tmp_path / "tone.txt").write_bytes(b"wrong")
    with pytest.raises(ValueError, match="igest"):
        migrate(raw, tmp_path, approved_plan=propose_plan(raw))
    raw["chrfm:files"][0]["chrfm:path"] = "folder/tone.txt"
    plan = propose_plan(raw)
    assert plan["legacyMap"] == {"#f/photo": None}
    with pytest.raises(ValueError, match="placement"):
        migrate(raw, tmp_path, approved_plan=plan)


def test_minimum_csv_does_not_invent_missing_evidence(tmp_path):
    r, f = tmp_path / "record.csv", tmp_path / "files.csv"
    r.write_text(
        "record_url,title,record_version,extra\nurn:test:ed2,Offline set,2,local\n"
    )
    f.write_text(
        "file_id,file_name,file_path,content_size,roles\n#zero,zero.bin,zero.bin,0,source|delivery\n"
    )
    source = read_csv(r, f)
    assert source["intake:csvRecord"]["extra"] == "local"
    report = intake_csv(r, f)
    assert report["plan"]["license"] is None
    assert report["plan"]["files"]["zero.bin"] == {
        "roles": ["source", "delivery"],
        "mediaType": None,
    }
    with pytest.raises(ValueError, match="license"):
        migrate(source, tmp_path, approved_plan=report["plan"])
