import hashlib
import io
import json
from email.message import Message
from urllib.error import HTTPError

import pytest

from hdm import zenodo
from test_zenodo_fixture import FIXTURE, HOST, load

KEY = zenodo.DESCRIPTOR
RAW = (FIXTURE / "package" / KEY).read_bytes()


def snapshot(raw=RAW):
    snap = zenodo.snapshot(load("record.json"), [load("files.json")], host=HOST)
    row = snap["files"][KEY]
    row["size"] = len(raw)
    row["checksums"] = {
        "md5": hashlib.md5(raw).hexdigest(),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    return snap


def test_offline_discovery_returns_root_and_explicit_descriptor_only_receipt(
    monkeypatch,
):
    def no_network(*args):
        pytest.fail("No network access permitted for saved bytes")

    monkeypatch.setattr(zenodo, "_download_descriptor", no_network)
    got = zenodo.discover(load("snapshot.json"), RAW)
    assert got["manifest"] == json.loads(RAW)
    receipt = got["receipt"]
    assert receipt["matchedChecksums"] == {"md5": hashlib.md5(RAW).hexdigest()}
    assert receipt["descriptorSha256"] == hashlib.sha256(RAW).hexdigest()
    assert (
        receipt["source"] == "supplied-bytes"
        and receipt["scope"] == "descriptor bytes and graph"
    )
    assert receipt["editionBinding"] == "bound" and receipt["payloadsVerified"] is False
    assert receipt["observedAt"] is None


@pytest.mark.parametrize(
    "change",
    [
        "absent",
        "pending",
        "private",
        "unknown",
        "unknownRecord",
        "partial",
        "oversize",
        "zero",
        "nohash",
        "badkey",
        "concept",
        "case",
    ],
)
def test_inventory_holds_happen_before_fetch(change, monkeypatch):
    snap = snapshot()
    row = snap["files"][KEY]
    if change == "absent":
        del snap["files"][KEY]
    elif change == "case":
        snap["files"][KEY.upper()] = snap["files"].pop(KEY)
    elif change == "pending":
        row["status"] = "pending"
    elif change in ("private", "unknown"):
        row["access"] = change
    elif change == "unknownRecord":
        snap["access"] = "unknown"
    elif change == "partial":
        snap["complete"] = False
    elif change == "oversize":
        row["size"] = zenodo.MAX_JSON_BYTES + 1
    elif change == "zero":
        row["size"] = 0
    elif change == "nohash":
        row["checksums"] = {}
    elif change == "badkey":
        snap["host"] = "untrusted.invalid"
    elif change == "concept":
        snap["conceptId"] = snap["recordId"]
    monkeypatch.setattr(
        zenodo,
        "_download_descriptor",
        lambda *args: pytest.fail("Unexpected network access"),
    )
    with pytest.raises(ValueError):
        zenodo.discover(snap)


@pytest.mark.parametrize(
    "corrupt",
    [
        "utf8",
        "duplicate",
        "nan",
        "wrongEdition",
        "noEdition",
        "wrongProfile",
        "truncated",
        "different",
        "badSecondary",
    ],
)
def test_wrong_descriptor_is_never_returned(corrupt):
    doc = json.loads(RAW)
    if corrupt == "utf8":
        raw = b"\xff\xfe{}"
    elif corrupt == "duplicate":
        raw = b'{"a":1,"a":2}'
    elif corrupt == "nan":
        raw = b'{"x": NaN}'
    elif corrupt in ("wrongEdition", "noEdition"):
        root = next(n for n in doc["@graph"] if n["@id"] == "./")
        root["identifier"] = (
            "https://sandbox.zenodo.org/records/80"
            if corrupt == "wrongEdition"
            else "urn:test:unbound"
        )
        raw = json.dumps(doc).encode()
    elif corrupt == "wrongProfile":
        doc["@context"] = "https://untrusted.invalid/context"
        raw = json.dumps(doc).encode()
    else:
        raw = RAW
    snap = snapshot(raw)
    if corrupt == "truncated":
        raw = raw[:-1]
    elif corrupt == "different":
        raw = b" " + raw[1:]
    elif corrupt == "badSecondary":
        snap["files"][KEY]["checksums"]["md5"] = "0" * 32
    with pytest.raises(ValueError):
        zenodo.discover(snap, raw)


class Response(io.BytesIO):
    def __init__(self, data, url, mime="application/octet-stream"):
        super().__init__(data)
        self.url = url
        self.status = 200
        self.headers = Message()
        self.headers["Content-Type"] = mime
        self.headers["Content-Length"] = str(len(data))

    def geturl(self):
        return self.url


@pytest.mark.parametrize("content_types", [
    ["application/octet-stream"],
    ["text/plain"],
    ["text/plain; charset=utf-8", "text/plain; charset=utf-8"],
])
def test_live_discovery_fetches_only_the_trusted_exact_content_endpoint(monkeypatch, content_types):
    record = load("record.json")
    page = load("files.json")
    page["entries"][1]["links"] = {"content": "https://untrusted.invalid/no"}
    base = record["links"]["self"]
    calls = []

    def metadata(url):
        calls.append(url)
        return record if url == base else page

    class Opener:
        def open(self, request, timeout):
            assert not request.has_header("Authorization") and not request.has_header(
                "Cookie"
            )
            assert timeout > 0
            calls.append(request.full_url)
            response = Response(RAW, request.full_url, mime=content_types[0])
            for value in content_types[1:]:
                response.headers["Content-Type"] = value
            return response

    def opener(handler):
        assert isinstance(handler, zenodo._NoRedirect)
        return Opener()

    monkeypatch.setattr(zenodo, "_get_json", metadata)
    monkeypatch.setattr(zenodo, "build_opener", opener)
    got = zenodo.discover_record(record["id"], host=HOST)
    assert calls == [base, base + "/files", base + "/files/" + KEY + "/content"]
    assert (
        got["receipt"]["source"] == "public-download" and got["receipt"]["observedAt"]
    )


@pytest.mark.parametrize(
    "bad_response",
    ["redirect", "forbidden", "html", "missing-type", "invalid-type", "duplicate-type", "combined-type",
     "length", "compressed", "partial", "overflow"],
)
def test_transport_rejects_bad_responses_without_echoing_urls(
    monkeypatch, bad_response
):
    class Opener:
        def open(self, request, timeout):
            if bad_response in ("redirect", "forbidden"):
                raise HTTPError(
                    "https://unused.invalid/?token=sample",
                    302 if bad_response == "redirect" else 403,
                    "",
                    {},
                    None,
                )
            result = Response(RAW, request.full_url)
            if bad_response == "html":
                result.headers.replace_header("Content-Type", "text/html")
            elif bad_response == "missing-type":
                del result.headers["Content-Type"]
            elif bad_response == "invalid-type":
                result.headers.replace_header("Content-Type", "invalid")
            elif bad_response == "duplicate-type":
                result.headers["Content-Type"] = "text/plain"
            elif bad_response == "combined-type":
                result.headers.replace_header("Content-Type", "text/plain; charset=utf-8, text/html")
            elif bad_response == "length":
                result.headers.replace_header("Content-Length", "1")
            elif bad_response == "compressed":
                result.headers["Content-Encoding"] = "gzip"
            elif bad_response == "partial":
                result.status = 206
            elif bad_response == "overflow":
                result = Response(RAW + b"x", request.full_url)
                del result.headers["Content-Length"]
            return result

    monkeypatch.setattr(zenodo, "build_opener", lambda *a: Opener())
    with pytest.raises(ValueError) as err:
        zenodo.discover(snapshot())
    assert "token=" not in str(err.value)


@pytest.mark.parametrize("raw", [b"<html>Unrelated page</html>", b"\xff", b"{}"])
def test_text_plain_requires_valid_utf8_descriptor_even_with_matching_hashes(monkeypatch, raw):
    class Opener:
        def open(self, request, timeout):
            return Response(raw, request.full_url, mime="text/plain; charset=utf-8")

    monkeypatch.setattr(zenodo, "build_opener", lambda *args: Opener())
    with pytest.raises(ValueError, match="valid, unambiguous UTF-8 HDM descriptor"):
        zenodo.discover(snapshot(raw))
