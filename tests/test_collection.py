"""Conformance cases for file-level collection indexes and byte selections."""

from __future__ import annotations

import gzip
import hashlib
import json
from copy import deepcopy
from dataclasses import replace
from importlib.resources import files
from zipfile import ZipFile

import pytest
from jsonschema import Draft202012Validator

from hdm.collection import (
    COLLECTION_PROFILE,
    CollectionLimits,
    discover_indexes,
    lookup_collection,
    read_rows,
    verify_collection,
    write_index,
)
from hdm.graph import physical_id
from hdm.package import build_package, write_manifest

CARRIER = "β +#.zip"
INDEX = "keys.ndjson"
NS = "urn:heritage:catalogue"
LINES = [b'{"p":{"x/y":["A"]}}\n', b'{ "p":{"x/y":["B "]} }\n']
MEMBERS = {
    "items/a.txt": b"edition",
    "blocks/01.jsonl": b"".join(LINES),
    "unused.bin": b"extra",
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def entry(identifier, path="items/a.txt", namespace=NS):
    raw = MEMBERS[path]
    return {
        "namespace": namespace,
        "id": identifier,
        "carrier": CARRIER,
        "member": path,
        "memberBytes": str(len(raw)),
        "memberSha256": sha(raw),
    }


def selection(i):
    row = entry(["A", "B "][i], "blocks/01.jsonl")
    row["selector"] = {
        "line": i + 1,
        "pointer": "/p/x~1y/0",
        "sha256": sha(LINES[i]),
        "bytes": str(len(LINES[i])),
    }
    return row


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def stage(
    tmp_path, rows, *, compressed=False, complete=False, member_data=None, raw=None
):
    stage = tmp_path / "stage"
    stage.mkdir()
    with ZipFile(stage / CARRIER, "w") as archive:
        for path, data in (member_data or MEMBERS).items():
            archive.writestr(path, data)
    plain = b"".join(compact(row) + b"\n" for row in rows) if raw is None else raw
    (stage / INDEX).write_bytes(gzip.compress(plain, mtime=0) if compressed else plain)
    about = [{"@id": physical_id(CARRIER)}]
    options = {
        INDEX: {
            "roles": ["collection-index"],
            "mediaType": "application/gzip" if compressed else "application/x-ndjson",
            "annotations": {"about": about, "conformsTo": {"@id": COLLECTION_PROFILE}},
        },
        CARRIER: {
            "roles": ["source-package"],
            "inventory": "complete" if complete else "opaque",
        },
    }
    doc = build_package(
        stage,
        options,
        name="Collection",
        description="Test collection",
        date_published="2026-01-01",
        license_id="#terms",
        metadata={
            "entities": [
                {"@id": "#terms", "@type": "CreativeWork", "name": "Source terms"}
            ]
        },
    )
    write_manifest(stage, doc)
    return stage, doc


@pytest.mark.parametrize("compressed", [False, True])
@pytest.mark.parametrize("complete", [False, True])
def test_full_index_and_one_item(tmp_path, compressed, complete):
    # Different keys may refer to a complete block as well as selected lines from it.
    rows = [
        entry(" A", "blocks/01.jsonl"),
        selection(0),
        selection(1),
        entry("asset"),
        entry("empty-alias", "unused.bin"),
    ]
    stage_path, doc = stage(tmp_path, rows, compressed=compressed, complete=complete)
    assert discover_indexes(doc)[0]["carriers"] == [CARRIER]
    receipt = verify_collection(stage_path, INDEX)
    assert (
        receipt["rows"],
        receipt["carriersVerified"],
        receipt["membersVerified"],
        receipt["selectorsVerified"],
    ) == (5, 1, 3, 2)
    assert receipt["descriptorSha256"] == sha(
        (stage_path / "ro-crate-metadata.json").read_bytes()
    )
    for i, identifier in enumerate(["A", "B ", "asset", " A"]):
        expected = [
            LINES[0],
            LINES[1],
            MEMBERS["items/a.txt"],
            MEMBERS["blocks/01.jsonl"],
        ][i]
        dest = tmp_path / f"out-{i}"
        selected = lookup_collection(
            stage_path, INDEX, NS, identifier, destination=dest
        )
        assert selected["scope"] == "selected-item" and selected["membersVerified"] == 1
        assert selected["selectedSha256"] == sha(expected) == sha(dest.read_bytes())
        assert selected["carrierSha256"] == sha((stage_path / CARRIER).read_bytes())
        assert selected["selectedBytes"] == len(expected)
        with pytest.raises(ValueError, match="exists"):
            lookup_collection(stage_path, INDEX, NS, identifier, destination=dest)
    missing = tmp_path / "missing"
    with pytest.raises(ValueError, match="absent"):
        lookup_collection(stage_path, INDEX, NS, "B", destination=missing)
    assert not missing.exists()
    assert list(tmp_path.glob(".hdm-*")) == []


def test_exact_key_order_and_namespace(tmp_path):
    a = entry("é", "items/a.txt", "urn:part:a")
    b = entry("é", "items/a.txt", "urn:part:b")
    distinct = [
        entry(x, "items/a.txt", "urn:part:a") for x in [" e", "e", "e ", "e\u0301", "é"]
    ] + [b]
    path = tmp_path / "index"
    write_index(path, distinct, compressed=True)
    assert list(read_rows(path, compressed=True)) == distinct
    for i, rows in enumerate(([a, a], [b, a])):
        dest = tmp_path / f"invalid{i}"
        with pytest.raises(ValueError, match="unsorted"):
            write_index(dest, rows)
        assert not dest.exists()


def test_writer_gzip_reproducibility_and_limits(tmp_path):
    rows = [entry("a"), entry("b")]
    a, b = tmp_path / "one", tmp_path / "two"
    for path in (a, b):
        write_index(path, rows, compressed=True)
    assert a.read_bytes() == b.read_bytes()
    with pytest.raises(ValueError):
        write_index(a, [], compressed=True)
    for field in (
        "max_rows",
        "max_index_line_bytes",
        "max_index_stored_bytes",
        "max_index_decoded_bytes",
    ):
        dest = tmp_path / "limited"
        limits = replace(CollectionLimits(), **{field: 1})
        with pytest.raises(ValueError):
            write_index(dest, rows, compressed=True, limits=limits)
        assert not dest.exists()
        with pytest.raises(ValueError):
            list(read_rows(a, compressed=True, limits=limits))


def test_gzip_members_and_boundaries(tmp_path):
    rows = [entry(f"{i:04d}") for i in range(500)]
    raw = b"".join(compact(row) + b"\n" for row in rows)
    split = len(raw) // 2 + 3
    valid = gzip.compress(raw[:split]) + gzip.compress(b"") + gzip.compress(raw[split:])
    path = tmp_path / "index.gz"
    path.write_bytes(valid)
    assert list(read_rows(path, compressed=True)) == rows
    for invalid in (valid[:-1], valid + b"\0", valid + b"padding", b""):
        path.write_bytes(invalid)
        with pytest.raises(ValueError):
            list(read_rows(path, compressed=True))


@pytest.mark.parametrize(
    "namespace",
    [
        "https://example.org:443/é?x=%20",
        "https://[2001:db8::1]:65535/#ids",
        "urn:xx:ids",
    ],
)
def test_namespace_authorities(tmp_path, namespace):
    path = tmp_path / "index"
    row = entry("id", namespace=namespace)
    write_index(path, [row])
    assert list(read_rows(path)) == [row]


@pytest.mark.parametrize(
    "raw",
    [
        b"{}",
        b"{}\r\n",
        b"\n",
        b"[]\n",
        b"\xef\xbb\xbf{}\n",
        b'{"x":0,"x":1}\n',
        b'{"a":NaN}\n',
        b"\xff\n",
        b"null\n",
        b"{}\x00\n",
    ],
)
def test_invalid_stream_fails_even_after_selected_key(tmp_path, raw):
    row = entry("first")
    src, _ = stage(tmp_path, [], raw=compact(row) + b"\n" + raw)
    dest = tmp_path / "result"
    with pytest.raises(ValueError):
        lookup_collection(src, INDEX, NS, "first", destination=dest)
    assert not dest.exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("namespace", "relative"),
        ("namespace", "https://name:password@example.org/"),
        ("namespace", "https://example.org:/"),
        ("namespace", "https://example.org:zero/"),
        ("namespace", "https://example.org:0/"),
        ("namespace", "https://example.org:65536/"),
        ("namespace", "https://[2001:db8::1]suffix"),
        ("namespace", "https://[v1.x]/"),
        ("namespace", "https://[fe80::1%25zone]/"),
        ("namespace", "https://example.org/%١١"),
        ("namespace", "https://example.org/\x80"),
        ("namespace", "urn:x:private"),
        ("namespace", "urn:-xx:private"),
        ("namespace", "urn:xx-:private"),
        ("namespace", "urn:invalid"),
        ("id", 1),
        ("id", ""),
        ("member", "../a"),
        ("carrier", "../a.zip"),
        ("memberBytes", "01"),
        ("memberBytes", 7),
        ("memberBytes", str(2**64)),
        ("memberSha256", "A" * 64),
        ("extra", "future"),
        ("selector", {}),
    ],
)
def test_invalid_entries(tmp_path, field, value):
    row = entry("x")
    row[field] = value
    with pytest.raises(ValueError):
        write_index(tmp_path / "unused", [row])
    assert not (tmp_path / "unused").exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("line", 0),
        ("line", True),
        ("line", 1.0),
        ("line", 2**53),
        ("pointer", ""),
        ("pointer", "/~2"),
        ("bytes", "0"),
        ("bytes", "999"),
        ("sha256", "none"),
    ],
)
def test_selector_shape(tmp_path, field, value):
    row = selection(0)
    row["selector"][field] = value
    with pytest.raises(ValueError):
        write_index(tmp_path / "unused", [row])


def test_schema(tmp_path):
    validator = Draft202012Validator(
        json.loads(
            files("hdm")
            .joinpath("resources/collection-index.schema.json")
            .read_text()
        )
    )
    Draft202012Validator.check_schema(validator.schema)
    for row in (entry("x"), selection(1)):
        validator.validate(row)
    bad = selection(0)
    bad["selector"]["unknown"] = True
    assert not validator.is_valid(bad)


def test_empty_index_declares_no_coverage(tmp_path):
    path, _ = stage(tmp_path, [])
    receipt = verify_collection(path, INDEX)
    assert receipt["rows"] == receipt["carriersVerified"] == 0
    alias = tmp_path / "alias"
    alias.symlink_to(path, target_is_directory=True)
    with pytest.raises(ValueError, match="regular package directory"):
        verify_collection(alias, INDEX)


@pytest.mark.parametrize(
    "field,value",
    [
        ("line", 2),
        ("line", 3),
        ("pointer", "/p/x~1y/1"),
        ("pointer", "/p/x~1y/00"),
        ("sha256", "0" * 64),
        ("bytes", "9"),
    ],
)
def test_selector_identity_and_fixity(tmp_path, field, value):
    row = selection(0)
    row["selector"][field] = value
    path, _ = stage(tmp_path, [row])
    dest = tmp_path / "new"
    with pytest.raises(ValueError):
        lookup_collection(path, INDEX, NS, "A", destination=dest)
    assert not dest.exists()


@pytest.mark.parametrize(
    "line", [b"null\n", b'{"a":["\\ud800"]}\n', b'{"\\udfff":{}}\n']
)
def test_invalid_unselected_line_in_selected_block(tmp_path, line):
    row = selection(0)
    raw = LINES[0] + line
    row.update(memberBytes=str(len(raw)), memberSha256=sha(raw))
    src, _ = stage(tmp_path, [row], member_data={"blocks/01.jsonl": raw})
    with pytest.raises(ValueError):
        lookup_collection(src, INDEX, NS, "A")


def test_claims_and_byte_mismatches(tmp_path):
    row = entry("a")
    row["memberSha256"] = "0" * 64
    src, _ = stage(tmp_path, [row], complete=True)
    with pytest.raises(ValueError, match="complete root inventory"):
        verify_collection(src, INDEX)


def test_complete_carrier_directory_reconciled_for_selected_lookup(tmp_path):
    row = entry("first")
    stage_path, doc = stage(tmp_path, [row], complete=True)
    unselected = next(
        n for n in doc["@graph"] if n.get("hdm:memberPath") == "unused.bin"
    )
    unselected["contentSize"] = "900"
    (stage_path / "ro-crate-metadata.json").write_bytes(compact(doc))
    with pytest.raises(ValueError, match="ZIP directory"):
        lookup_collection(stage_path, INDEX, NS, "first")


@pytest.mark.parametrize(
    "change",
    [
        "memberDigest",
        "memberSize",
        "undeclared",
        "missing",
        "staleIndex",
        "staleCarrier",
        "budget",
    ],
)
def test_scoped_rejection(tmp_path, change):
    row = entry("a")
    if change == "memberDigest":
        row["memberSha256"] = "0" * 64
    if change == "memberSize":
        row["memberBytes"] = "42"
    if change == "undeclared":
        row["carrier"] = "moved.zip"
    if change == "missing":
        row["member"] = "missing.dat"
    src, _ = stage(tmp_path, [row])
    if change == "staleIndex":
        (src / INDEX).write_bytes(b"")
    if change == "staleCarrier":
        (src / CARRIER).write_bytes(b"bad")
    limits = (
        replace(CollectionLimits(), max_expanded_bytes=1)
        if change == "budget"
        else None
    )
    with pytest.raises(ValueError):
        verify_collection(src, INDEX, limits=limits)


@pytest.mark.parametrize(
    "changed", ["about", "mime", "role", "list", "extra", "future"]
)
def test_discovery_only_explicit_binding(tmp_path, changed):
    _, doc = stage(tmp_path, [])
    doc = deepcopy(doc)
    asset = next(n for n in doc["@graph"] if n["@id"] == INDEX)
    if changed == "about":
        asset["about"] = {"@id": physical_id(CARRIER)}
    if changed == "mime":
        asset["encodingFormat"] = "text/plain"
    if changed == "role":
        asset["hdm:roles"] = ["other"]
    if changed == "list":
        asset["conformsTo"] = [{"@id": COLLECTION_PROFILE}]
    if changed == "extra":
        asset["conformsTo"]["name"] = "Known convention but invalid binding"
    if changed == "future":
        asset["conformsTo"] = {"@id": "https://example.org/future/v9"}
        assert discover_indexes(doc) == []
    else:
        with pytest.raises(ValueError):
            discover_indexes(doc)


def test_mixed_claims_do_not_hide_late_digest_change(tmp_path):
    row = selection(1)
    row["memberSha256"] = "0" * 64
    path, _ = stage(tmp_path, [selection(0), row])
    with pytest.raises(ValueError, match="Conflicting"):
        verify_collection(path, INDEX)
    assert lookup_collection(path, INDEX, NS, "A")["scope"] == "selected-item"
