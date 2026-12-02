import hashlib
import json
from urllib.parse import quote

import pytest

from hdm import zenodo

BASE = "https://zenodo.org/api/records/80"
KEY = "archive + #1.zip"
FILE = quote(KEY, safe="")
PATH = "Tür #5/50%+x.glb"
DESCRIPTOR = zenodo.DESCRIPTOR


def graph():
    return {
        "@graph": [
            {"@id": "./", "identifier": "https://zenodo.org/records/80"},
            {
                "@id": FILE,
                "@type": "File",
                "contentSize": "0",
                "sha256": hashlib.sha256(b"").hexdigest(),
                "encodingFormat": "application/zip",
            },
            {
                "@id": "#model",
                "@type": ["File", "hdm:ArchiveMember"],
                "isPartOf": {"@id": FILE},
                "hdm:memberPath": PATH,
            },
        ]
    }


def inventory(graph, *, access="public", include_descriptor=True):
    data = json.dumps(graph).encode()
    record = {
        "id": 80,
        "conceptrecid": 70,
        "doi": "10.5281/zenodo.80",
        "conceptdoi": "10.5281/zenodo.70",
        "access": {"files": access},
        "links": {"self": BASE},
    }
    entries = [
        {
            "key": KEY,
            "size": 0,
            "checksum": "md5:" + hashlib.md5(b"").hexdigest(),
            "links": {
                "self": BASE + "/files/file-metadata",
                "content": "https://elsewhere.invalid/ref?token=redact",
            },
        }
    ]
    if include_descriptor:
        entries.append(
            {
                "key": DESCRIPTOR,
                "size": len(data),
                "checksum": "md5:" + hashlib.md5(data).hexdigest(),
            }
        )
    return record, {"entries": entries, "links": {"self": BASE + "/files"}}


def test_member_access_encodes_each_segment_and_retains_fallback(tmp_path):
    g = graph()
    rec, page = inventory(g)
    snap = zenodo.snapshot(rec, [page])
    hit = zenodo.resolve(g, "#model", snap)
    assert hit["download"].endswith(
        "/" + FILE + "/container/T%C3%BCr%20%235/50%25%2Bx.glb"
    )
    assert hit["fallback"]["download"] == BASE + "/files/" + FILE + "/content"
    assert hit["fallback"]["archiveBytes"] == 0
    assert hit["cors"] == hit["byteRanges"] == "untested"
    assert hit["editionBinding"] == "bound"
    assert snap["conceptId"] == "70"
    assert "redact" not in json.dumps(snap)
    (tmp_path / KEY).write_bytes(b"")
    assert zenodo.reconcile(g, json.dumps(g).encode(), snap, package_dir=tmp_path)["ok"]
    assert not zenodo.reconcile(g, json.dumps(g).encode(), snap)["ok"]


def test_reconcile_requires_descriptor_exact_digest_and_full_set(tmp_path):
    g = graph()
    rec, page = inventory(g, include_descriptor=False)
    (tmp_path / KEY).write_bytes(b"")
    snap = zenodo.snapshot(rec, [page])
    check = zenodo.reconcile(g, json.dumps(g).encode(), snap, package_dir=tmp_path)
    assert not check["ok"] and check["missing"] == [DESCRIPTOR]
    rec, page = inventory(g)
    page["entries"].append({"key": "extra.dat", "size": 0})
    snap = zenodo.snapshot(rec, [page])
    check = zenodo.reconcile(
        g, json.dumps(g, indent=2).encode(), snap, package_dir=tmp_path
    )
    assert not check["ok"] and check["extra"] == ["extra.dat"]
    assert (
        "digest-mismatch"
        in next(e for e in check["entries"] if e["key"] == DESCRIPTOR)["issues"]
    )
    assert not zenodo.snapshot({**rec, "files": page["entries"]})["complete"]


@pytest.mark.parametrize(
    "record_access,file_access,result",
    [
        ({}, {}, "unknown"),
        ({"record": "public"}, {"hidden": False}, "unknown"),
        ({"files": "public"}, {"hidden": True}, "restricted"),
        ({"files": "public"}, {"visibility": "restricted"}, "restricted"),
        ({"files": "public", "embargo": {"active": True}}, {}, "restricted"),
        ({"files": "restricted"}, {"visibility": "public"}, "restricted"),
    ],
)
def test_visibility_never_defaults_open(record_access, file_access, result):
    g = graph()
    rec, page = inventory(g)
    rec["access"] = record_access
    page["entries"][0]["access"] = file_access
    snap = zenodo.snapshot(rec, [page])
    link = zenodo.resolve(g, "#model", snap)
    assert link["access"] == result
    assert link["download"] is link["preview"] is link["fallback"] is None


def test_partial_pages_duplicates_wrong_record_and_secret_query():
    g = graph()
    rec, page = inventory(g)
    more = page["entries"].pop()
    page["links"]["next"] = BASE + "/files?page=2"
    assert not zenodo.snapshot(rec, [page])["complete"]
    p2 = {"entries": [more], "links": {"self": page["links"]["next"]}}
    assert zenodo.snapshot(rec, [page, p2])["complete"]
    with pytest.raises(ValueError):
        zenodo.snapshot(rec, [page, {**p2, "entries": page["entries"]}])
    for url in (BASE.replace("80", "90") + "/files", BASE + "/files?token=secret"):
        with pytest.raises(ValueError) as err:
            zenodo.snapshot(
                rec, [{**page, "links": {"self": BASE + "/files", "next": url}}]
            )
        assert "secret" not in str(err.value)
    g["@graph"][0]["identifier"] = "https://zenodo.org/records/999"
    with pytest.raises(ValueError, match="different"):
        zenodo.resolve(g, "#model", zenodo.snapshot(rec, [page]))


def test_nonzip_payload_and_status_are_not_promoted_to_native_access():
    g = graph()
    rec, page = inventory(g)
    g["@graph"][1]["encodingFormat"] = "model/vnd.usdz+zip"
    hit = zenodo.resolve(g, "#model", zenodo.snapshot(rec, [page]))
    assert hit["download"] is None and hit["fallback"]
    page["entries"][0]["status"] = "pending"
    assert zenodo.resolve(g, FILE, zenodo.snapshot(rec, [page]))["download"] is None


def test_fetch_readonly_paginated_exact_id(monkeypatch):
    g = graph()
    rec, page = inventory(g)
    calls = []

    def fetch(url):
        calls.append(url)
        return rec if url == BASE else page

    monkeypatch.setattr(zenodo, "_get_json", fetch)
    assert zenodo.fetch_snapshot("80")["complete"]
    assert calls == [BASE, BASE + "/files"]
    rec["id"] = 81
    with pytest.raises(ValueError):
        zenodo.fetch_snapshot("80")


def test_unbound_offline_dataset_is_locatable_only_after_edition_binding():
    g = graph()
    rec, page = inventory(g)
    g["@graph"][0]["identifier"] = "urn:study:one"
    loc = zenodo.resolve(g, FILE, zenodo.snapshot(rec, [page]))
    assert loc["editionBinding"] == "unspecified" and loc["download"] is None


def test_public_record_metadata_alone_is_insufficient_to_link_a_file():
    g = graph()
    rec, page = inventory(g)
    rec["files"] = page["entries"]
    snap = zenodo.snapshot(rec)
    assert not snap["complete"] and zenodo.resolve(g, FILE, snap)["download"] is None


def test_restricted_live_reader_stops_at_public_record_metadata(monkeypatch):
    record, _ = inventory(graph(), access="restricted")
    calls = []

    def fixture(url):
        calls.append(url)
        return record

    monkeypatch.setattr(zenodo, "_get_json", fixture)
    result = zenodo.fetch_snapshot("80")
    assert (
        result["access"] == "restricted"
        and not result["files"]
        and not result["complete"]
    )
    assert calls == [BASE]


def test_receipt_is_bound_to_exact_edition_descriptor_and_separate_clocks(
    tmp_path, monkeypatch
):
    g = graph()
    rec, page = inventory(g)
    data = json.dumps(g).encode()
    (tmp_path / KEY).write_bytes(b"")
    live_time = "2026-03-15T00:01:02Z"
    monkeypatch.setattr(zenodo, "_now", lambda: live_time)
    monkeypatch.setattr(zenodo, "_get_json", lambda url: rec if url == BASE else page)
    live = zenodo.fetch_snapshot("80")
    assert live["observedAt"] == live_time and live["observationSource"] == "live"
    saved = zenodo.snapshot(rec, [page])
    assert saved["observedAt"] is None and saved["observationSource"] == "unknown"
    asserted = zenodo.snapshot(rec, [page], observed_at="2026-03-08T01:00:00+01:00")
    assert asserted["observedAt"] == "2026-03-08T00:00:00Z"
    assert asserted["observationSource"] == "supplied"
    for snap in (saved, asserted, live):
        check = zenodo.reconcile(g, data, snap, package_dir=tmp_path)
        assert (
            check["ok"] and check["host"] == "zenodo.org" and check["recordId"] == "80"
        )
        assert check["versionDoi"] == "10.5281/zenodo.80"
        assert check["descriptorSha256"] == hashlib.sha256(data).hexdigest()
        assert (
            check["observedAt"] == snap["observedAt"]
            and check["verifiedAt"] == live_time
        )
        assert all("contentUrl" not in row for row in snap["files"].values())
    with pytest.raises(ValueError, match="timezone"):
        zenodo.snapshot(rec, [page], observed_at="2026-03-08")


def test_unknown_restricted_partial_and_unbound_snapshots_do_not_expose_routes():
    g = graph()
    rec, page = inventory(g)
    _, unknown_page = inventory(g)
    _, restricted_page = inventory(g)
    restricted_page["entries"][0]["access"] = {"hidden": True}
    cases = [
        (zenodo.snapshot({**rec, "access": {}}, [unknown_page]), g),
        (zenodo.snapshot(rec, [restricted_page]), g),
        (zenodo.snapshot({**rec, "files": page["entries"]}), g),
    ]
    no_edition = graph()
    no_edition["@graph"][0]["identifier"] = "urn:study:offline"
    cases.append((zenodo.snapshot(rec, [page]), no_edition))
    for snap, doc in cases:
        assert "/content" not in json.dumps(snap)
        result = zenodo.resolve(doc, "#model", snap)
        assert result["download"] is result["fallback"] is result["preview"] is None
