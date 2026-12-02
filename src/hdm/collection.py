"""Offline readers and writers for the optional HDM collection index convention."""

from __future__ import annotations

import gzip
import hashlib
import io
import ipaddress
import itertools
import json
import re
import sqlite3
import tempfile
import zlib
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from ._package_io import (
    DESCRIPTOR,
    Limits,
    inspected_zip,
    regular_file,
    safe_path,
    stream_hash,
)
from .graph import physical_key, targets, validate_graph
from .package import (
    _check_stream,
    _document_bytes,
    _new_output,
    _parse_manifest,
    _reject_constant,
    _unique_keys,
)

COLLECTION_PROFILE = "https://modavis-project.github.io/heritage-deposit-manifest/collection-index/1.0/"
PLAIN = "application/x-ndjson"
GZIP = "application/gzip"
_FIELDS = {"namespace", "id", "carrier", "member", "memberBytes", "memberSha256"}
_DIGEST = re.compile(r"[0-9a-f]{64}")
_COUNT = re.compile(r"0|[1-9][0-9]{0,19}")
_BAD_POINTER = re.compile(r"~(?![01])")
_BAD_IRI = re.compile(r'[\s\x00-\x1f\x7f-\x9f<>"{}|\\^`]|%(?![0-9a-fA-F]{2})')
_URN = re.compile(r"urn:[a-zA-Z0-9][a-zA-Z0-9-]{0,30}[a-zA-Z0-9]:.+")
_AUTHORITY = re.compile(r"(?:\[[^\[\]%]+\]|[^\[\]:%@]+)(?::[0-9]+)?")
_ESCAPED_SURROGATE = re.compile(rb"\\u[dD][89a-fA-F][0-9a-fA-F]{2}")


@dataclass(frozen=True)
class CollectionLimits(Limits):
    """Collection-specific budgets, in addition to the base per-carrier ZIP limits."""

    max_index_stored_bytes: int = 1024**3
    max_index_decoded_bytes: int = 2 * 1024**3
    max_rows: int = 2_000_000
    max_index_line_bytes: int = 64 * 1024
    max_record_line_bytes: int = 64 * 1024**2


def _bindings(manifest):
    validate_graph(manifest)
    graph = {node["@id"]: node for node in manifest["@graph"]}
    result = {}
    for node in graph.values():
        conforms = node.get("conformsTo", [])
        values = conforms if isinstance(conforms, list) else [conforms]
        if not any(
            isinstance(value, dict) and value.get("@id") == COLLECTION_PROFILE
            for value in values
        ):
            continue
        if (
            conforms != {"@id": COLLECTION_PROFILE}
            or node["@type"] != "File"
            or "collection-index" not in node["hdm:roles"]
            or node["encodingFormat"] not in (PLAIN, GZIP)
            or not isinstance(node.get("about"), list)
        ):
            raise ValueError("Invalid collection index File declaration.")
        if any(
            not isinstance(ref, dict) or set(ref) != {"@id"} for ref in node["about"]
        ):
            raise ValueError(
                "Collection index about values must be single-ID references."
            )
        carriers = {}
        for identifier in targets(node["about"]):
            target = graph.get(identifier, {})
            if (
                target.get("@type") != "File"
                or target.get("encodingFormat") != "application/zip"
            ):
                raise ValueError(
                    "Collection index about must identify deposited ZIP files."
                )
            carriers[physical_key(identifier)] = target
        result[node["@id"]] = node, carriers
    return graph, result


def discover_indexes(manifest):
    """Return supported top-level collection indexes and their bound carrier keys."""
    _, bindings = _bindings(manifest)
    return [
        {
            "id": key,
            "key": physical_key(key),
            "mediaType": node["encodingFormat"],
            "carriers": sorted(carriers),
        }
        for key, (node, carriers) in sorted(bindings.items())
    ]


def _key(namespace, identifier):
    if (
        not isinstance(namespace, str)
        or not isinstance(identifier, str)
        or not identifier
    ):
        raise ValueError(
            "A collection key requires a namespace and a nonempty string ID."
        )
    namespace.encode("utf-8")
    identifier.encode("utf-8")
    if _BAD_IRI.search(namespace):
        raise ValueError("Use an absolute HTTPS or URN namespace.")
    if not _URN.fullmatch(namespace):
        parts = urlsplit(namespace)
        if (
            not namespace.startswith("https://")
            or not parts.hostname
            or not _AUTHORITY.fullmatch(parts.netloc)
            or parts.port == 0
        ):
            raise ValueError("Use an absolute HTTPS or URN namespace.")
        if parts.netloc.startswith("["):
            ipaddress.IPv6Address(parts.hostname)
    return namespace, identifier


def _size_and_digest(item, size_key, digest_key):
    size, digest = item[size_key], item[digest_key]
    if (
        not isinstance(size, str)
        or not _COUNT.fullmatch(size)
        or int(size) >= 2**64
        or not isinstance(digest, str)
        or not _DIGEST.fullmatch(digest)
    ):
        raise ValueError(
            "Expected a canonical unsigned ZIP64 decimal length and SHA-256."
        )


def _row_key(row):
    if not isinstance(row, dict) or set(row) not in (_FIELDS, _FIELDS | {"selector"}):
        raise ValueError("Incorrect collection index row fields.")
    key = _key(row["namespace"], row["id"])
    safe_path(row["carrier"], root=True)
    safe_path(row["member"])
    _size_and_digest(row, "memberBytes", "memberSha256")
    if "selector" in row:
        sel = row["selector"]
        if not isinstance(sel, dict) or set(sel) != {
            "line",
            "pointer",
            "bytes",
            "sha256",
        }:
            raise ValueError("Incorrect JSONL selector fields.")
        if type(sel["line"]) is not int or not 1 <= sel["line"] < 2**53:
            raise ValueError("Use a positive safe integer JSONL line number.")
        if (
            not isinstance(sel["pointer"], str)
            or not sel["pointer"].startswith("/")
            or _BAD_POINTER.search(sel["pointer"])
        ):
            raise ValueError("Use a nonempty RFC 6901 JSON Pointer.")
        sel["pointer"].encode("utf-8")
        _size_and_digest(sel, "bytes", "sha256")
        if not 0 < int(sel["bytes"]) <= int(row["memberBytes"]):
            raise ValueError("Selected JSONL row length must fit within its member.")
    return key


def _ordered(row, previous, count, limits):
    if count > limits.max_rows:
        raise ValueError("Collection index row count exceeds the configured limit.")
    key = _row_key(row)
    if previous is not None and key <= previous:
        raise ValueError("Duplicate or unsorted collection key.")
    return key


def _line_json(line):
    if not line.endswith(b"\n") or b"\r" in line:
        raise ValueError(
            "JSONL requires LF-terminated lines without raw carriage returns."
        )
    try:
        item = json.loads(
            line.decode("utf-8"),
            object_pairs_hook=_unique_keys,
            parse_constant=_reject_constant,
        )
        # JSON decoders may accept an escaped, unpaired UTF-16 surrogate.
        # Check decoded strings (including nested keys) when that syntax occurs.
        if _ESCAPED_SURROGATE.search(line):
            pending = [item]
            while pending:
                value = pending.pop()
                if isinstance(value, str):
                    value.encode("utf-8")
                elif isinstance(value, dict):
                    pending.extend(value.keys())
                    pending.extend(value.values())
                elif isinstance(value, list):
                    pending.extend(value)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid UTF-8 JSONL data.") from exc
    if not isinstance(item, dict):
        raise ValueError("Each JSONL line must contain an object.")
    return item


def write_index(path, rows, *, compressed=False, limits=None):
    """Write presorted entries to a fresh file atomically, bounding both encodings."""
    limits = limits or CollectionLimits()
    previous = None
    decoded = 0
    with _new_output(path) as output:
        writer = (
            gzip.GzipFile(
                filename="", fileobj=output, mode="wb", compresslevel=9, mtime=0
            )
            if compressed
            else nullcontext(output)
        )
        with writer as stream:
            for count, row in enumerate(rows, 1):
                previous = _ordered(row, previous, count, limits)
                line = (
                    json.dumps(
                        row,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                        allow_nan=False,
                    )
                    + "\n"
                ).encode()
                decoded += len(line)
                if (
                    len(line) > limits.max_index_line_bytes
                    or decoded > limits.max_index_decoded_bytes
                ):
                    raise ValueError(
                        "Collection index exceeds configured decoded limits."
                    )
                stream.write(line)
                if output.tell() > limits.max_index_stored_bytes:
                    raise ValueError("Collection index exceeds the stored byte limit.")
        if output.tell() > limits.max_index_stored_bytes:
            raise ValueError("Collection index exceeds the stored byte limit.")
    return Path(path)


class _GzipReader(io.RawIOBase):
    """Bound each inflate call and require a complete RFC 1952 member at every boundary."""

    def __init__(self, source):
        self.source = source
        self.decoder = zlib.decompressobj(wbits=31)
        self.pending = b""

    def readable(self):
        return True

    def readinto(self, target):
        while True:
            data = self.pending or self.source.read(64 * 1024)
            if not data:
                if self.decoder.eof:
                    return 0
                raise ValueError("Incomplete gzip member in collection index.")
            if self.decoder.eof:
                self.decoder = zlib.decompressobj(wbits=31)
            block = self.decoder.decompress(data, len(target))
            self.pending = (
                self.decoder.unused_data
                if self.decoder.eof
                else self.decoder.unconsumed_tail
            )
            if block:
                target[: len(block)] = block
                return len(block)


@contextmanager
def _index_stream(path, compressed, limits, node=None):
    with regular_file(path) as (source, size):
        if size > limits.max_index_stored_bytes:
            raise ValueError("Collection index exceeds the stored byte limit.")
        if node is not None:
            _check_stream(node, source, size)
            source.seek(0)
        reader = (
            io.BufferedReader(_GzipReader(source))
            if compressed
            else nullcontext(source)
        )
        try:
            with reader as stream:
                yield stream
        except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
            raise ValueError("Invalid compressed collection index.") from exc


def _rows(stream, limits):
    previous = None
    count = decoded = 0
    while line := stream.readline(limits.max_index_line_bytes + 1):
        decoded += len(line)
        count += 1
        if (
            len(line) > limits.max_index_line_bytes
            or decoded > limits.max_index_decoded_bytes
        ):
            raise ValueError("Collection index exceeds configured decoded limits.")
        row = _line_json(line)
        previous = _ordered(row, previous, count, limits)
        yield row


def read_rows(path, *, compressed=False, limits=None):
    """Stream valid rows in order. Complete consumption checks the entire unbound input."""
    limits = limits or CollectionLimits()
    with _index_stream(Path(path), compressed, limits) as stream:
        yield from _rows(stream, limits)


def _bound_rows(stream, carriers, claims, limits):
    for row in _rows(stream, limits):
        carrier = carriers.get(row["carrier"])
        if carrier is None:
            raise ValueError("Index row references an undeclared carrier.")
        if carrier["hdm:inventory"] == "complete":
            claim = claims.get(carrier["@id"], {}).get(row["member"])
            if not claim or (claim["contentSize"], claim["sha256"]) != (
                row["memberBytes"],
                row["memberSha256"],
            ):
                raise ValueError(
                    "Collection member disagrees with the complete root inventory."
                )
        yield row


def _pointer_value(value, pointer):
    for encoded in pointer[1:].split("/"):
        token = encoded.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict) and token in value:
            value = value[token]
        elif (
            isinstance(value, list)
            and re.fullmatch(r"0|[1-9][0-9]*", token)
            and len(token) < 20
            and int(token) < len(value)
        ):
            value = value[int(token)]
        else:
            raise ValueError("JSON Pointer does not resolve in selected record.")
    return value


def _member_rows(content, info, rows, output, limits):
    """Verify one member once, even when many identifiers select its lines."""
    rows = iter(rows)
    first = next(rows)
    expected = first["memberSha256"]
    selectors = 0

    def checked_rows():
        for row in itertools.chain([first], rows):
            if (
                row["memberBytes"] != str(info.file_size)
                or row["memberSha256"] != expected
            ):
                raise ValueError("Conflicting member size or digest.")
            if "selector" in row:
                yield row

    pending = iter(checked_rows())
    selected = next(pending, None)
    if selected is None:
        actual = stream_hash(content, info.file_size, destination=output)["sha256"]
    else:
        member_hash = hashlib.sha256()
        length = number = 0
        while raw := content.readline(limits.max_record_line_bytes + 1):
            number += 1
            length += len(raw)
            if len(raw) > limits.max_record_line_bytes or length > info.file_size:
                raise ValueError("JSONL member or line exceeds its byte limit.")
            value = _line_json(raw)
            member_hash.update(raw)
            if selected is not None and selected["selector"]["line"] == number:
                line_digest = hashlib.sha256(raw).hexdigest()
            while selected is not None and selected["selector"]["line"] == number:
                sel = selected["selector"]
                if (
                    _pointer_value(value, sel["pointer"]) != selected["id"]
                    or sel["bytes"] != str(len(raw))
                    or sel["sha256"] != line_digest
                ):
                    raise ValueError(
                        "JSONL selector identity, length or digest mismatch."
                    )
                if output:
                    output.write(raw)
                selectors += 1
                selected = next(pending, None)
        if selected is not None or length != info.file_size:
            raise ValueError("Incomplete JSONL member or missing selected line.")
        actual = member_hash.hexdigest()
    if actual != expected:
        raise ValueError("ZIP member SHA-256 mismatch.")
    return selectors


def _process(directory, carriers, claims, ordered, output, limits, receipt):
    carrier_bytes = expanded_bytes = 0
    for key, group in itertools.groupby(ordered, key=lambda row: row["carrier"]):
        with regular_file(directory / key) as (source, size):
            carrier_bytes += size
            if carrier_bytes > limits.max_total_bytes:
                raise ValueError(
                    "Referenced carriers exceed the configured total byte limit."
                )
            _check_stream(carriers[key], source, size)
            receipt["carriersVerified"] += 1
            receipt["carrierReceipts"].append(
                {"key": key, "bytes": str(size), "sha256": carriers[key]["sha256"]}
            )
            with inspected_zip(source, size, limits) as (archive, members):
                if carriers[key]["hdm:inventory"] == "complete":
                    declared = claims.get(carriers[key]["@id"], {})
                    if declared.keys() != members.keys() or any(
                        declared[name]["contentSize"] != str(info.file_size)
                        for name, info in members.items()
                    ):
                        raise ValueError(
                            "ZIP directory differs from its complete root inventory."
                        )
                for path, rows in itertools.groupby(
                    group, key=lambda row: row["member"]
                ):
                    if path not in members:
                        raise ValueError("Indexed regular ZIP member is missing.")
                    info = members[path]
                    expanded_bytes += info.file_size
                    if expanded_bytes > limits.max_expanded_bytes:
                        raise ValueError(
                            "Indexed members exceed the total expanded byte limit."
                        )
                    with archive.open(info) as content:
                        receipt["selectorsVerified"] += _member_rows(
                            content, info, rows, output, limits
                        )
                    receipt["membersVerified"] += 1


def _save_rows(db, rows):
    db.execute("CREATE TABLE work (carrier TEXT, member TEXT, line INTEGER, data TEXT)")
    for row in rows:
        db.execute(
            "INSERT INTO work VALUES (?,?,?,?)",
            (
                row["carrier"],
                row["member"],
                row.get("selector", {}).get("line", 0),
                json.dumps(row, ensure_ascii=False, separators=(",", ":")),
            ),
        )
    db.execute("CREATE INDEX traversal ON work(carrier,member,line)")


def _evaluate(directory, index_id, key, destination, limits):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected a regular package directory.")
    with regular_file(directory / DESCRIPTOR) as (source, size):
        raw = _document_bytes(source, size, limits)
    graph, bindings = _bindings(_parse_manifest(raw))
    if index_id not in bindings:
        raise ValueError("No supported collection index with that file ID.")
    node, carriers = bindings[index_id]
    claims = {}
    for member in graph.values():
        if "hdm:memberPath" in member:
            declared = claims.setdefault(member["isPartOf"]["@id"], {})
            declared[member["hdm:memberPath"]] = member
    receipt = {
        "scope": "collection-index" if key is None else "selected-item",
        "descriptorSha256": hashlib.sha256(raw).hexdigest(),
        "indexId": index_id,
        "indexSha256": node["sha256"],
        "rows": 0,
        "carriersVerified": 0,
        "carrierReceipts": [],
        "membersVerified": 0,
        "selectorsVerified": 0,
    }
    if destination is not None and Path(destination).resolve().is_relative_to(
        directory.resolve()
    ):
        raise ValueError("Extraction destination must be outside the package.")
    output = _new_output(destination) if destination is not None else nullcontext(None)
    with (
        output as out,
        _index_stream(
            directory / physical_key(index_id),
            node["encodingFormat"] == GZIP,
            limits,
            node,
        ) as stream,
    ):
        rows = _bound_rows(stream, carriers, claims, limits)
        if key is None:
            with tempfile.TemporaryDirectory() as work:
                db = sqlite3.connect(Path(work) / "rows.sqlite")
                try:
                    _save_rows(db, rows)
                    receipt["rows"] = db.execute(
                        "SELECT COUNT(*) FROM work"
                    ).fetchone()[0]
                    ordered = (
                        json.loads(row[0])
                        for row in db.execute(
                            "SELECT data FROM work ORDER BY carrier,member,line"
                        )
                    )
                    _process(
                        directory, carriers, claims, ordered, None, limits, receipt
                    )
                finally:
                    db.close()
        else:
            chosen = None
            for row in rows:
                receipt["rows"] += 1
                if key == (row["namespace"], row["id"]):
                    chosen = row
            if chosen is None:
                raise ValueError("Collection key absent from verified index.")
            _process(directory, carriers, claims, [chosen], out, limits, receipt)
            selected = chosen.get("selector")
            receipt.update(
                row=chosen,
                carrierSha256=carriers[chosen["carrier"]]["sha256"],
                selectedBytes=int(
                    selected["bytes"] if selected else chosen["memberBytes"]
                ),
                selectedSha256=selected["sha256"]
                if selected
                else chosen["memberSha256"],
            )
    receipt["verifiedAt"] = (
        datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    )
    return receipt


def verify_collection(directory, index_id, *, limits=None):
    """Verify the complete index and all referenced carriers, members and selectors."""
    return _evaluate(directory, index_id, None, None, limits or CollectionLimits())


def lookup_collection(
    directory, index_id, namespace, identifier, *, destination=None, limits=None
):
    """Verify index and selected bytes. Optionally install the exact result outside the package."""
    return _evaluate(
        directory,
        index_id,
        _key(namespace, identifier),
        destination,
        limits or CollectionLimits(),
    )
