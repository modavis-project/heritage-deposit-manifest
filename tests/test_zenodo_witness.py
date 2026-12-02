import hashlib
import json
import zipfile
from urllib.error import HTTPError

import pytest
from test_zenodo_discovery import Response
from test_zenodo_fixture import EXAMPLES, FIXTURE, HOST, load

from hdm import zenodo

NORTH = "north.txt"
SAMPLE = (FIXTURE / "package" / NORTH).read_bytes()
DESCRIPTOR = (FIXTURE / "package" / zenodo.DESCRIPTOR).read_bytes()


def no_network(*args):
    pytest.fail("This observation must be completely offline.")


def row(data):
    return {
        "size": len(data),
        "checksums": {"sha256": hashlib.sha256(data).hexdigest()},
        "access": "public",
        "status": "completed",
    }


def vessel():
    package = EXAMPLES / "vessel"
    snap = load("snapshot.json")
    graph = json.loads((package / zenodo.DESCRIPTOR).read_bytes())
    nodes = {n["@id"]: n for n in graph["@graph"]}
    nodes["./"]["identifier"] = f"https://{HOST}/records/{snap['recordId']}"
    descriptor = json.dumps(graph).encode()
    key = "terracotta-vessel.zip"
    snap["files"] = {
        p.name: row(p.read_bytes()) for p in package.iterdir() if p.is_file()
    }
    snap["files"][zenodo.DESCRIPTOR] = row(descriptor)
    with zipfile.ZipFile(package / key) as archive:
        selected = archive.read(nodes["#clay"]["hdm:memberPath"])
    return snap, descriptor, selected


def test_offline_loose_file_names_the_exact_body_and_observation(monkeypatch):
    monkeypatch.setattr(zenodo, "build_opener", no_network)
    snap = load("snapshot.json")
    got = zenodo.witness(
        snap, NORTH, descriptor_bytes=DESCRIPTOR, sample=SAMPLE, max_bytes=len(SAMPLE)
    )
    assert (
        got["scope"] == "top-level-file" and got["status"] == "selected-bytes-verified"
    )
    assert got["source"] == got["descriptorSource"] == "supplied-bytes"
    assert got["routeObserved"] is False
    assert got["responseMediaType"] is None
    assert got["host"] == HOST and got["recordId"] == snap["recordId"]
    assert got["descriptorSha256"] == hashlib.sha256(DESCRIPTOR).hexdigest()
    assert got["carrierKey"] == got["asset"] == NORTH and got["memberPath"] is None
    assert got["carrierBytesVerified"] is True
    assert (
        got["carrierDeclaredSha256"]
        == got["sha256"]
        == hashlib.sha256(SAMPLE).hexdigest()
    )
    assert got["contentSize"] == 31 and got["download"].endswith(
        "/files/north.txt/content"
    )
    assert got["byteRanges"] == got["cors"] == "untested"
    assert got["observedAt"] is None and got["verifiedAt"]


def test_member_body_preserves_distinct_carrier_evidence(monkeypatch):
    monkeypatch.setattr(zenodo, "build_opener", no_network)
    snap, raw, selected = vessel()
    got = zenodo.witness(
        snap, "#clay", descriptor_bytes=raw, sample=selected, max_bytes=len(selected)
    )
    assert got["scope"] == "archive-member" and got["asset"] == "#clay"
    assert got["memberPath"] == "vessel/export/geometry/images/clay.png"
    assert got["routeObserved"] is False and got["carrierBytesVerified"] is False
    assert (
        got["contentSize"] == len(selected) < snap["files"][got["carrierKey"]]["size"]
    )
    assert got["sha256"] == hashlib.sha256(selected).hexdigest()
    assert (
        got["carrierDeclaredSha256"]
        == snap["files"][got["carrierKey"]]["checksums"]["sha256"]
    )
    assert got["carrierDeclaredSha256"] != got["sha256"]
    assert got["download"].endswith(
        "/files/terracotta-vessel.zip/container/" + got["memberPath"]
    )
    with pytest.raises(ValueError, match="length"):
        zenodo.witness(
            snap,
            "#clay",
            descriptor_bytes=raw,
            sample=(EXAMPLES / "vessel" / got["carrierKey"]).read_bytes(),
        )


def test_selected_live_route_uses_one_exact_endpoint_and_an_identity_get(monkeypatch):
    snap, raw, selected = vessel()
    expected = (
        f"https://{HOST}/records/{snap['recordId']}/files/terracotta-vessel.zip"
        "/container/vessel/export/geometry/images/clay.png"
    )
    urls = []

    class Opener:
        def open(self, request, timeout):
            urls.append(request.full_url)
            assert request.full_url == expected and request.get_method() == "GET"
            assert request.get_header("Accept-encoding") == "identity" and timeout > 0
            assert not request.has_header("Authorization") and not request.has_header(
                "Cookie"
            )
            return Response(selected, expected, "image/png")

    def opener(handler):
        assert isinstance(handler, zenodo._NoRedirect)
        return Opener()

    monkeypatch.setattr(zenodo, "build_opener", opener)
    got = zenodo.witness(snap, "#clay", descriptor_bytes=raw)
    assert got["responseMediaType"] == got["declaredMediaType"] == "image/png"
    assert urls == [expected] and got["download"] == expected
    assert got["source"] == "public-download" and got["routeObserved"] is True
    assert (
        got["descriptorSource"] == "supplied-bytes"
        and got["carrierBytesVerified"] is False
    )


@pytest.mark.parametrize(
    "bad",
    [
        "wrong-bytes",
        "short",
        "over",
        "no-descriptor",
        "bytearray",
        "over-cap",
        "huge-cap",
        "bool-cap",
        "zero-cap",
        "repo-md5",
        "pending",
        "status-missing",
        "restricted",
        "unknown-size",
        "missing",
        "partial",
    ],
)
def test_witness_failures_never_imply_a_match_or_trigger_asset_reads(monkeypatch, bad):
    monkeypatch.setattr(zenodo, "build_opener", no_network)
    snap = load("snapshot.json")
    file = snap["files"][NORTH]
    raw, selected, maximum = DESCRIPTOR, SAMPLE, len(SAMPLE)
    if bad == "wrong-bytes":
        selected = b"?" * len(SAMPLE)
    elif bad == "short":
        selected = SAMPLE[:-1]
    elif bad == "over":
        selected += b"?"
    elif bad == "no-descriptor":
        raw = None
    elif bad == "bytearray":
        selected = bytearray(SAMPLE)
    elif bad in ("over-cap", "huge-cap", "bool-cap", "zero-cap"):
        maximum = {
            "over-cap": len(SAMPLE) - 1,
            "huge-cap": zenodo.MAX_WITNESS_BYTES + 1,
            "bool-cap": True,
            "zero-cap": 0,
        }[bad]
        selected = None
    elif bad == "repo-md5":
        file["checksums"] = {"md5": "0" * 32}
    elif bad in ("pending", "status-missing"):
        file["status"] = "pending" if bad == "pending" else None
    elif bad == "restricted":
        file["access"] = "restricted"
    elif bad == "unknown-size":
        file["size"] = None
    elif bad == "partial":
        snap["complete"] = False
    elif bad == "missing":
        del snap["files"][NORTH]
    with pytest.raises(ValueError):
        zenodo.witness(
            snap, NORTH, descriptor_bytes=raw, sample=selected, max_bytes=maximum
        )


@pytest.mark.parametrize(
    "bad", ["redirect", "range", "encoded", "overflow", "truncated"]
)
def test_invalid_live_body_is_never_certified(monkeypatch, bad):
    class Opener:
        def open(self, request, timeout):
            if bad == "redirect":
                raise HTTPError("https://unused.invalid/?token=test", 302, "", {}, None)
            data = SAMPLE + b"x" if bad == "overflow" else SAMPLE
            response = Response(
                data[:-1] if bad == "truncated" else data, request.full_url
            )
            del response.headers["Content-Length"]
            if bad == "range":
                response.headers["Content-Range"] = "bytes 0-30/31"
            elif bad == "encoded":
                response.headers["Content-Encoding"] = "gzip"
            return response

    monkeypatch.setattr(zenodo, "build_opener", lambda *args: Opener())
    with pytest.raises(ValueError) as err:
        zenodo.witness(load("snapshot.json"), NORTH, descriptor_bytes=DESCRIPTOR)
    assert "token=" not in str(err.value)


def test_empty_loose_file_has_a_distinct_supplied_sample(monkeypatch):
    monkeypatch.setattr(zenodo, "build_opener", no_network)
    snap = load("snapshot.json")
    graph = json.loads(DESCRIPTOR)
    node = next(node for node in graph["@graph"] if node["@id"] == NORTH)
    node["contentSize"] = "0"
    node["sha256"] = hashlib.sha256(b"").hexdigest()
    raw = json.dumps(graph).encode()
    snap["files"][zenodo.DESCRIPTOR] = row(raw)
    snap["files"][NORTH] = row(b"")
    got = zenodo.witness(snap, NORTH, descriptor_bytes=raw, sample=b"", max_bytes=1)
    assert got["source"] == "supplied-bytes" and got["contentSize"] == 0


def test_missing_member_endpoint_never_substitutes_whole_carrier(monkeypatch):
    monkeypatch.setattr(zenodo, "build_opener", no_network)
    snap, raw, selected = vessel()
    # A valid ZIP carrier may have a key that lacks Zenodo's .zip route suffix.
    raw = raw.replace(b"terracotta-vessel.zip", b"vessel-container.bin")
    snap["files"][zenodo.DESCRIPTOR] = row(raw)
    snap["files"]["vessel-container.bin"] = snap["files"].pop("terracotta-vessel.zip")
    for sample in (None, selected):
        with pytest.raises(ValueError, match="No direct public download"):
            zenodo.witness(snap, "#clay", descriptor_bytes=raw, sample=sample)
