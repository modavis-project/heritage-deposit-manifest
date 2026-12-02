"""Offline-first Zenodo adapter for metadata and exact-version descriptor discovery."""

import hashlib
import json
import re
from datetime import UTC, datetime
from http.client import HTTPException
from pathlib import Path
from time import monotonic
from urllib.error import URLError
from urllib.parse import parse_qsl, quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__
from ._package_io import Limits, regular_file, stream_hash

HOSTS = {"zenodo.org", "sandbox.zenodo.org"}
USER_AGENT = f"Heritage-Deposit-Manifest/{__version__}"
DESCRIPTOR = "ro-crate-metadata.json"
MAX_JSON_BYTES = 8 * 1024 * 1024
MAX_PAGES = 100
MAX_TOTAL_METADATA_BYTES = 32 * 1024 * 1024
MAX_WITNESS_BYTES = 64 * 1024 * 1024
MAX_FILES = 100_000
SAFE_PAGING = {"page", "size", "page_size", "cursor"}
HASH_LENGTH = {"md5": 32, "sha1": 40, "sha256": 64, "sha384": 96, "sha512": 128}


def _id(value):
    value = str(value)
    if not re.fullmatch(r"[1-9][0-9]{0,20}", value):
        raise ValueError("An exact numeric Zenodo record ID is required.")
    return value


def _host(host):
    if host not in HOSTS:
        raise ValueError("Unsupported Zenodo host.")
    return host


def _key(value):
    if (
        not isinstance(value, str)
        or not value
        or value in {".", ".."}
        or any(c in "/\\" or ord(c) < 32 or ord(c) == 127 for c in value)
    ):
        raise ValueError("Unsafe repository key or archive path segment.")
    return value


def _file_url(host, rid, key):
    return f"https://{host}/api/records/{rid}/files/{quote(_key(key), safe='')}/content"


def _endpoint(host, rid):
    return f"https://{_host(host)}/api/records/{_id(rid)}"


def _page_url(url, base):
    """Only public inventory pages of this exact record are eligible for fetching."""
    if not isinstance(url, str):
        raise ValueError("Invalid inventory page URL.")
    parts, expected = urlsplit(url), urlsplit(base)
    if (parts.scheme, parts.netloc, parts.path) != (
        expected.scheme,
        expected.netloc,
        expected.path,
    ):
        raise ValueError("Inventory page is outside the selected Zenodo record.")
    if parts.fragment or any(
        k not in SAFE_PAGING for k, _ in parse_qsl(parts.query, keep_blank_values=True)
    ):
        raise ValueError("Unsupported inventory pagination parameter.")
    return url


def _level(value):
    if value in ("public", "open"):
        return "public"
    if value in ("restricted", "closed", "embargoed"):
        return "restricted"
    return "unknown"


def _effective_access(record, file=None):
    if (
        record.get("submitted") is False
        or record.get("is_published") is False
        or record.get("state") in {"draft", "unsubmitted"}
    ):
        return "restricted"
    if isinstance(file, str):
        file = {"visibility": file}
    if file is not None and not isinstance(file, dict):
        return "unknown"
    modern = record.get("access") or {}
    metadata = record.get("metadata") or {}
    signals = [
        _level(value)
        for value in (
            modern.get("files"),
            modern.get("status"),
            metadata.get("access_right"),
        )
        if value is not None
    ]
    if (modern.get("embargo") or {}).get("active") or modern.get(
        "record"
    ) == "restricted":
        return "restricted"
    if file is not None:
        if file.get("hidden") is True or (file.get("embargo") or {}).get("active"):
            return "restricted"
        for field in ("files", "visibility", "status", "access_right"):
            if field in file:
                signals.append(_level(file[field]))
    if "restricted" in signals:
        return "restricted"
    # A file's hidden=False is not an affirmative record-file permission.
    if (
        signals
        and all(signal == "public" for signal in signals)
        and (
            modern.get("files") == "public"
            or modern.get("status") == "open"
            or metadata.get("access_right") == "open"
        )
    ):
        return "public"
    return "unknown"


def _checksums(entry):
    claims = {}
    raw = entry.get("checksum")
    supplied = entry.get("checksums") or {}
    if not isinstance(supplied, dict):
        raise ValueError("Malformed repository checksums.")
    pairs = list(supplied.items())
    if raw:
        if not isinstance(raw, str) or ":" not in raw:
            raise ValueError("Malformed repository checksum.")
        pairs.append(raw.split(":", 1))
    for algorithm, value in pairs:
        algorithm = str(algorithm).lower().replace("-", "")
        value = str(value).lower()
        if algorithm not in HASH_LENGTH:
            continue
        if not re.fullmatch(rf"[0-9a-f]{{{HASH_LENGTH[algorithm]}}}", value):
            raise ValueError("Invalid repository digest length or encoding.")
        if algorithm in claims and claims[algorithm] != value:
            raise ValueError("Conflicting repository digest values.")
        claims[algorithm] = value
    return claims


def _listed(entries):
    if isinstance(entries, dict):
        for key, entry in entries.items():
            if not isinstance(entry, dict) or entry.get("key", key) != key:
                raise ValueError("Malformed repository file inventory.")
            yield {**entry, "key": key}
    elif isinstance(entries, list):
        yield from entries
    else:
        raise ValueError("Malformed repository file inventory.")


def _now():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _timestamp(value):
    if value is None:
        return None
    try:
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})",
            value,
        ):
            raise ValueError()
        stamp = datetime.fromisoformat(value)
        return stamp.astimezone(UTC).isoformat().replace("+00:00", "Z")
    except (ValueError, OverflowError):
        raise ValueError(
            "Provide the original capture time as an RFC 3339 timestamp with timezone."
        ) from None


def snapshot(record, pages=None, *, host="zenodo.org", observed_at=None):
    """Normalize a specific version record and ordered saved /files responses.

    A record alone is suitable for discovery. Passing complete, linked /files
    pages permits exact reconciliation. A missing page is never treated as empty.
    """
    if not isinstance(record, dict):
        raise ValueError("Expected Zenodo record metadata.")
    rid = _id(record.get("id"))
    base = _endpoint(host, rid)
    parent = record.get("parent") or {}
    concept = record.get("conceptrecid") or parent.get("id")
    if concept is not None and _id(concept) == rid:
        raise ValueError("A version record, not a concept ID, is required.")
    links = record.get("links") or {}
    if links.get("self") and links["self"].rstrip("/") != base:
        raise ValueError("Record identity and public metadata URL disagree.")
    pids = record.get("pids") or {}
    doi = (
        record.get("doi")
        or (pids.get("doi") or {}).get("identifier")
        or (record.get("metadata") or {}).get("doi")
    )
    result = {
        "host": host,
        "observedAt": _timestamp(observed_at),
        "observationSource": "unknown" if observed_at is None else "supplied",
        "recordId": rid,
        "versionDoi": doi,
        "conceptId": str(concept) if concept is not None else None,
        "conceptDoi": record.get("conceptdoi")
        or ((parent.get("pids") or {}).get("doi") or {}).get("identifier"),
        "access": _effective_access(record),
        "files": {},
        "complete": False,
    }
    groups = []
    if pages is not None:
        if not isinstance(pages, list) or not (1 <= len(pages) <= MAX_PAGES):
            raise ValueError(
                "A bounded, nonempty sequence of inventory pages is required."
            )
        next_url = base + "/files"
        seen = set()
        for page in pages:
            if not next_url or next_url in seen:
                raise ValueError("Unexpected or repeated inventory page.")
            seen.add(next_url)
            if not isinstance(page, dict):
                raise ValueError("Inventory page must be a JSON object.")
            page_links = page.get("links") or {}
            if page_links.get("self") != next_url:
                raise ValueError(
                    "Inventory page identity differs from the expected page."
                )
            _page_url(next_url, base + "/files")
            if "entries" not in page:
                raise ValueError("Inventory page lacks entries.")
            groups.append(page["entries"])
            next_url = page_links.get("next")
            if next_url:
                _page_url(next_url, base + "/files")
        result["complete"] = not bool(next_url)
    else:
        raw = record.get("files")
        if isinstance(raw, dict):
            raw = raw.get("entries")
        if raw is not None:
            groups.append(raw)
    for group in groups:
        for entry in _listed(group):
            if not isinstance(entry, dict):
                raise ValueError("Inventory entry must be a JSON object.")
            key = _key(entry.get("key", entry.get("filename")))
            if len(result["files"]) >= MAX_FILES:
                raise ValueError("Repository file count exceeds the inventory limit.")
            if key in result["files"]:
                raise ValueError("Duplicate repository file key.")
            size = entry.get("size", entry.get("filesize"))
            if size is not None and (type(size) is not int or size < 0):
                raise ValueError("Invalid repository byte size.")
            result["files"][key] = {
                "size": size,
                "checksums": _checksums(entry),
                "access": _effective_access(
                    record, entry.get("access", entry.get("access_right", {}))
                ),
                "status": entry.get("status"),
                "mediaType": entry.get("mimetype"),
            }
    if pages is not None:
        for page in pages:
            total = page.get("total")
            if type(total) is int and total != len(result["files"]):
                result["complete"] = False
    return result


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get_json(url):
    # Deliberately no cookies, credentials, or redirect follow-up.
    req = Request(
        url, headers={"Accept": "application/json", "User-Agent": USER_AGENT}
    )
    try:
        with build_opener(_NoRedirect()).open(req, timeout=12) as response:
            if response.headers.get_content_type() != "application/json":
                raise ValueError("Repository did not return JSON.")
            data = response.read(MAX_JSON_BYTES + 1)
    except (URLError, OSError):
        raise ValueError(
            "Repository inventory unavailable. Retain the previous snapshot and retry."
        ) from None
    if len(data) > MAX_JSON_BYTES:
        raise ValueError("Repository response exceeds the metadata size limit.")
    try:
        obj = json.loads(data)
    except (UnicodeError, ValueError):
        raise ValueError("Repository response is not valid JSON.") from None
    if not isinstance(obj, dict):
        raise ValueError("Repository response is not a JSON object.")
    return obj


def fetch_snapshot(record_id, *, host="zenodo.org"):
    """Fetch public metadata only, for one explicit version ID; never writes."""
    base = _endpoint(host, record_id)
    record = _get_json(base)
    if _id(record.get("id")) != _id(record_id):
        raise ValueError("Zenodo did not return the requested version.")
    if _effective_access(record) == "restricted":
        # Public record metadata can be visible even when the file inventory is private.
        result = snapshot({**record, "files": []}, host=host, observed_at=_now())
        result["observationSource"] = "live"
        return result
    url = base + "/files"
    pages, seen = [], set()
    byte_budget = MAX_TOTAL_METADATA_BYTES
    while url:
        if url in seen or len(pages) >= MAX_PAGES:
            raise ValueError("Repeated or excessive inventory pagination.")
        seen.add(url)
        page = _get_json(_page_url(url, base + "/files"))
        byte_budget -= len(
            json.dumps(page, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        if byte_budget < 0:
            raise ValueError(
                "Combined repository inventory exceeds its metadata size limit."
            )
        pages.append(page)
        url = (page.get("links") or {}).get("next")
    result = snapshot(record, pages, host=host, observed_at=_now())
    result["observationSource"] = "live"
    return result


def _nodes(manifest):
    graph = manifest.get("@graph")
    if not isinstance(graph, list):
        raise ValueError("A current HDM graph is required.")
    nodes = {}
    for node in graph:
        if (
            not isinstance(node, dict)
            or not isinstance(node.get("@id"), str)
            or node["@id"] in nodes
        ):
            raise ValueError("Missing or repeated graph identifier.")
        nodes[node["@id"]] = node
    return nodes


def _top_key(node_id):
    key = _key(unquote(node_id, errors="strict"))
    if quote(key, safe="") != node_id:
        raise ValueError("Ambiguous or noncanonical top-level file identity.")
    return key


def _ref(obj):
    return obj.get("@id") if isinstance(obj, dict) else None


def _types(node):
    types = node.get("@type", [])
    return [types] if isinstance(types, str) else types


def _snapshot_binding(root, snap):
    # An unbound offline package can be deliberately reconciled against any
    # chosen edition. A known conflicting Zenodo version prevents resolution.
    identifiers = root.get("identifier", [])
    if not isinstance(identifiers, list):
        identifiers = [identifiers]
    host, rid = snap["host"], snap["recordId"]
    seen = []
    for value in identifiers:
        if isinstance(value, dict):
            value = value.get("@id", value.get("value"))
        if not isinstance(value, str):
            continue
        match = re.fullmatch(
            r"https://(zenodo\.org|sandbox\.zenodo\.org)/records/([1-9]\d*)/?", value
        )
        if match:
            if match.groups() != (host, str(snap.get("conceptId"))):
                seen.append(match.groups() == (host, rid))
        elif (
            snap.get("versionDoi")
            and value.lower().removeprefix("https://doi.org/")
            == str(snap["versionDoi"]).lower()
        ):
            seen.append(True)
        elif re.fullmatch(
            r"(?:https://doi\.org/)?10\.\d{4,9}/zenodo\.\d+", value, re.I
        ):
            doi = value.lower().removeprefix("https://doi.org/")
            # Concept DOI is a family locator and cannot confirm the edition.
            if doi != str(snap.get("conceptDoi")).lower():
                seen.append(doi == str(snap.get("versionDoi")).lower())
    return "conflict" if False in seen else ("bound" if seen else "unspecified")


def resolve(manifest, file_id, snapshot):
    """Return repository access candidates for this exact edition.

    Routes are candidates for user-initiated downloads. Byte validation and
    browser capabilities are independent of route construction.
    """
    nodes = _nodes(manifest)
    if file_id not in nodes or "File" not in _types(nodes[file_id]):
        raise ValueError("Select an inventoried file identifier.")
    if _snapshot_binding(nodes.get("./", {}), snapshot) == "conflict":
        raise ValueError("Manifest and snapshot identify different Zenodo editions.")
    node = nodes[file_id]
    member = "hdm:ArchiveMember" in _types(node)
    parent_id = _ref(node.get("isPartOf")) if member else file_id
    if parent_id not in nodes or (
        member and "hdm:ArchiveMember" in _types(nodes[parent_id])
    ):
        raise ValueError("File has no addressable top-level container.")
    key = _top_key(parent_id)
    host, rid = _host(snapshot["host"]), _id(snapshot["recordId"])
    row = snapshot["files"].get(key)
    if row is not None and not isinstance(row, dict):
        raise ValueError("Malformed repository file inventory row.")
    state = (
        row.get("access", "unknown")
        if row
        else ("absent" if snapshot.get("complete") else "unknown")
    )
    if snapshot.get("access") == "restricted":
        state = "restricted"
    elif snapshot.get("access") != "public" and state == "public":
        state = "unknown"
    result = {
        "recordId": rid,
        "key": key,
        "access": state,
        "landing": f"https://{host}/records/{rid}",
        "editionBinding": _snapshot_binding(nodes.get("./", {}), snapshot),
        "download": None,
        "preview": None,
        "fallback": None,
        "verification": "unverified",
        "byteRanges": "untested",
        "cors": "untested",
    }
    if (
        not snapshot.get("complete")
        or result["editionBinding"] != "bound"
        or not row
        or state != "public"
        or row.get("status") not in (None, "completed")
    ):
        return result
    parent = nodes[parent_id]
    if row.get("size") is not None and str(row["size"]) != parent.get("contentSize"):
        raise ValueError("Local and repository file sizes differ.")
    declared = {
        h["hdm:algorithm"]: h["hdm:value"] for h in parent.get("hdm:hashes", [])
    }
    declared["sha256"] = parent.get("sha256")
    observed = _checksums(row)
    shared = declared.keys() & observed.keys()
    if any(observed[name] != declared[name] for name in shared):
        raise ValueError("Declared and repository fixity claims differ.")
    result["matchedDigestClaims"] = sorted(shared)
    root_url = _file_url(host, rid, key)
    if not member:
        result["download"] = root_url
        return result
    path = node.get("hdm:memberPath")
    if not isinstance(path, str):
        raise ValueError("Archive member path is missing.")
    encoded = "/".join(quote(_key(part), safe="") for part in path.split("/"))
    result["fallback"] = {
        "download": root_url,
        "memberPath": path,
        "archiveBytes": row.get("size"),
    }
    if (
        key.lower().endswith(".zip")
        and parent.get("encodingFormat") == "application/zip"
    ):
        endpoint = f"{quote(key, safe='')}/container/{encoded}"
        result["download"] = f"https://{host}/records/{rid}/files/{endpoint}"
        result["preview"] = f"https://{host}/records/{rid}/preview/{endpoint}"
    return result


def reconcile(manifest, descriptor_bytes, snapshot, *, package_dir=None):
    """Compare exact deposited key set, bytes and reported repository digests.

    A positive result verifies only against inventory claims, not a download of
    the remote content. Equal sizes or the presence of a URL never pass fixity.
    """
    try:
        identical = json.loads(descriptor_bytes) == manifest
    except (UnicodeError, ValueError):
        identical = False
    if not identical:
        raise ValueError("Supply the original bytes of the exact manifest.")
    nodes = _nodes(manifest)
    binding = _snapshot_binding(nodes.get("./", {}), snapshot)
    limits = Limits()
    remaining = limits.max_total_bytes
    expected = {}
    for node_id, node in nodes.items():
        if "File" not in _types(node) or "hdm:ArchiveMember" in _types(node):
            continue
        key = _top_key(node_id)
        if key == DESCRIPTOR:
            raise ValueError("The descriptor cannot inventory its own checksum.")
        expected[key] = (int(node["contentSize"]), node["sha256"])
    expected[DESCRIPTOR] = (
        len(descriptor_bytes),
        hashlib.sha256(descriptor_bytes).hexdigest(),
    )
    evidence = []
    remote = snapshot["files"]
    missing, extra = (
        sorted(expected.keys() - remote.keys()),
        sorted(remote.keys() - expected.keys()),
    )
    for key in sorted(expected.keys() & remote.keys()):
        row = remote[key]
        size, declared = expected[key]
        issues = []
        if row.get("size") is None:
            issues.append("unknown-size")
        elif row["size"] != size:
            issues.append("size-mismatch")
        if row.get("status") not in (None, "completed"):
            issues.append("uncommitted")
        if row.get("access") != "public" or snapshot.get("access") != "public":
            issues.append("access-unverified")
        if key != DESCRIPTOR and package_dir is not None:
            path = Path(package_dir) / key
            if path.is_file() and not path.is_symlink():
                with regular_file(path) as (stream, actual_size):
                    if actual_size > remaining:
                        raise ValueError(
                            "Package exceeds the local reconciliation size limit."
                        )
                    remaining -= actual_size
                    digests = stream_hash(stream, actual_size, row.get("checksums", {}))
                if digests["sha256"] != declared:
                    issues.append("local-bytes-differ-from-manifest")
            else:
                digests = {}
                issues.append("local-file-unavailable")
        elif key == DESCRIPTOR:
            digests = {
                name: hashlib.new(
                    name, descriptor_bytes, usedforsecurity=False
                ).hexdigest()
                for name in row.get("checksums", {})
            }
        else:
            digests = {"sha256": declared}
        compared = sorted(row.get("checksums", {}).keys() & digests.keys())
        if not compared:
            issues.append("digest-unverified")
        elif any(row["checksums"][name] != digests[name] for name in compared):
            issues.append("digest-mismatch")
        evidence.append({"key": key, "compared": compared, "issues": issues})
    complete = snapshot["complete"]
    matches = bool(
        complete
        and not missing
        and not extra
        and not any(e["issues"] for e in evidence)
    )
    return {
        "ok": matches and binding == "bound",
        "inventoryMatches": matches,
        "host": _host(snapshot["host"]),
        "recordId": _id(snapshot["recordId"]),
        "versionDoi": snapshot.get("versionDoi"),
        "observedAt": _timestamp(snapshot.get("observedAt")),
        "observationSource": snapshot.get("observationSource", "unknown"),
        "verifiedAt": _now(),
        "descriptorSha256": expected[DESCRIPTOR][1],
        "completeInventory": complete,
        "editionBinding": binding,
        "missing": missing,
        "extra": extra,
        "entries": evidence,
    }


_DESCRIPTOR_MEDIA = (
    "application/ld+json",
    "application/json",
    "application/octet-stream",
    "binary/octet-stream",
    "text/plain",
)


def _download_bytes(url, size, *, media_types=()):
    """Fetch the exact bounded body from a locally constructed repository endpoint."""
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": ", ".join(media_types) if media_types else "*/*",
            "Accept-Encoding": "identity",
        },
    )
    deadline = monotonic() + 30
    try:
        with build_opener(_NoRedirect()).open(request, timeout=8) as response:
            if (
                response.status != 200
                or response.geturl() != url
                or "Content-Range" in response.headers
            ):
                raise ValueError(
                    "Repository did not return the exact complete response."
                )
            encodings = response.headers.get_all("Content-Encoding")
            if encodings and [v.strip().lower() for v in encodings] != ["identity"]:
                raise ValueError("Unexpected content encoding for deposited bytes.")
            if media_types:
                # Zenodo can repeat the same field. Its value must be explicit:
                # get_content_type() defaults missing or malformed fields to text/plain.
                types = {v.strip() for v in response.headers.get_all("Content-Type", [])}
                content_type = next(iter(types), "")
                if (
                    len(types) != 1
                    or "," in content_type
                    or content_type.partition(";")[0].strip().lower() not in media_types
                ):
                    raise ValueError("Repository returned an unexpected descriptor media type.")
            lengths = response.headers.get_all("Content-Length")
            if lengths and lengths != [str(size)]:
                raise ValueError("Response length differs from the expected size.")
            data = bytearray()
            while len(data) <= size and monotonic() < deadline:
                block = response.read1(min(256 * 1024, size - len(data) + 1))
                if not block:
                    break
                data.extend(block)
            if monotonic() >= deadline:
                raise ValueError("Public file transfer exceeded its time budget.")
            if len(data) != size:
                raise ValueError(
                    "Response bytes differ in length from the expected size."
                )
            observed_type = (
                response.headers.get_content_type()
                if response.headers.get("Content-Type")
                else None
            )
            return bytes(data), observed_type
    except (HTTPException, URLError, OSError):
        raise ValueError(
            "Public file transfer unavailable. Recheck access and retry."
        ) from None


def _download_descriptor(host, record_id, size):
    url = _file_url(_host(host), _id(record_id), DESCRIPTOR)
    return _download_bytes(url, size, media_types=_DESCRIPTOR_MEDIA)[0]


def discover(snapshot, descriptor_bytes=None, *, max_bytes=MAX_JSON_BYTES):
    """Authenticate descriptor identity against a public version inventory and validate the graph.

    Supplying the original serialized bytes keeps the entire operation offline.
    The receipt covers this descriptor alone. Payloads and their checksums are not downloaded.
    """
    from .graph import validate_graph
    from .package import _parse_manifest

    if not isinstance(snapshot, dict):
        raise ValueError("Supply an exact version repository snapshot.")
    host, rid = _host(snapshot.get("host")), _id(snapshot.get("recordId"))
    if snapshot.get("conceptId") is not None and _id(snapshot["conceptId"]) == rid:
        raise ValueError("Descriptor discovery requires a version record.")
    if snapshot.get("access") != "public" or snapshot.get("complete") is not True:
        raise ValueError(
            "Descriptor discovery requires a complete public file inventory."
        )
    files = snapshot.get("files")
    if not isinstance(files, dict) or DESCRIPTOR not in files:
        raise ValueError(
            "The exact root descriptor is absent from the repository inventory."
        )
    row = files[DESCRIPTOR]
    if (
        not isinstance(row, dict)
        or row.get("access") != "public"
        or row.get("status") != "completed"
    ):
        raise ValueError("The root descriptor is not confirmed public and complete.")
    if type(max_bytes) is not int or not 1 <= max_bytes <= Limits().max_manifest_bytes:
        raise ValueError(
            "Descriptor read limit must be positive and within the package metadata limit."
        )
    size = row.get("size")
    if type(size) is not int or not 0 < size <= max_bytes:
        raise ValueError("Unknown, empty or excessive repository descriptor size.")
    claims = _checksums(row)
    if not claims:
        raise ValueError("No supported repository checksum for the descriptor.")
    if descriptor_bytes is None:
        raw = _download_descriptor(host, rid, size)
        source = "public-download"
    else:
        raw = descriptor_bytes
        source = "supplied-bytes"
    if not isinstance(raw, bytes) or len(raw) != size:
        raise ValueError(
            "Descriptor bytes differ in length from the repository inventory."
        )
    actual = {
        name: hashlib.new(name, raw, usedforsecurity=False).hexdigest()
        for name in set(claims) | {"sha256"}
    }
    if any(actual[name] != expected for name, expected in claims.items()):
        raise ValueError("Descriptor bytes differ from the repository checksum.")
    try:
        manifest = _parse_manifest(raw)
        validate_graph(
            manifest, base_iri=f"https://{host}/records/{rid}/files/{DESCRIPTOR}"
        )
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ValueError(
            "Repository content is not a valid, unambiguous UTF-8 HDM descriptor."
        ) from None
    if _snapshot_binding(_nodes(manifest)["./"], snapshot) != "bound":
        raise ValueError("The descriptor does not identify this exact Zenodo edition.")
    receipt = {
        "status": "descriptor-verified",
        "scope": "descriptor bytes and graph",
        "source": source,
        "host": host,
        "recordId": rid,
        "versionDoi": snapshot.get("versionDoi"),
        "editionBinding": "bound",
        "contentSize": size,
        "matchedChecksums": claims,
        "descriptorSha256": actual["sha256"],
        "observedAt": _timestamp(snapshot.get("observedAt")),
        "verifiedAt": _now(),
        "payloadsVerified": False,
    }
    return {"manifest": manifest, "receipt": receipt}


def discover_record(record_id, *, host="zenodo.org", max_bytes=MAX_JSON_BYTES):
    """Read public version metadata and its exact root descriptor. No payload requests."""
    return discover(fetch_snapshot(record_id, host=host), max_bytes=max_bytes)


def witness(
    snapshot, asset, *, descriptor_bytes=None, sample=None, max_bytes=MAX_JSON_BYTES
):
    """Compare one complete public file or ZIP member to the edition-bound descriptor.

    With supplied descriptor and sample bytes this is an entirely offline comparison.
    The selected response limit is independent of the descriptor discovery limit.
    """
    from .graph import asset_hashes

    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_WITNESS_BYTES:
        raise ValueError("Selected response limit must be between 1 byte and 64 MiB.")
    if not isinstance(asset, str) or not asset or asset == DESCRIPTOR:
        raise ValueError("Select an inventoried payload file identifier.")
    if sample is not None:
        if not isinstance(sample, bytes) or not isinstance(descriptor_bytes, bytes):
            raise ValueError(
                "An offline witness requires original descriptor and sample bytes."
            )
        if len(sample) > max_bytes:
            raise ValueError("Supplied sample exceeds the selected response limit.")

    discovered = discover(snapshot, descriptor_bytes)
    graph, receipt = discovered["manifest"], discovered["receipt"]
    route = resolve(graph, asset, snapshot)
    if not route["download"]:
        raise ValueError(
            "No direct public download for this asset in the bound edition."
        )
    row = snapshot["files"][route["key"]]
    if row.get("status") != "completed" or type(row.get("size")) is not int:
        raise ValueError(
            "Carrier needs a completed public inventory row with an exact size."
        )
    nodes = _nodes(graph)
    selected = nodes[asset]
    member = "hdm:ArchiveMember" in _types(selected)
    carrier = nodes[_ref(selected["isPartOf"])] if member else selected
    size = int(selected["contentSize"])
    if size > max_bytes:
        raise ValueError("Declared asset size exceeds the selected response limit.")

    if sample is None:
        raw, response_type = _download_bytes(route["download"], size)
    else:
        raw, response_type = sample, None
    if len(raw) != size:
        raise ValueError("Selected bytes differ in length from the declaration.")
    claims = asset_hashes(selected)
    if not member:
        # A repository may report only MD5 while the descriptor mandates SHA-256.
        claims.update(_checksums(row))  # resolve already rejected shared discrepancies
    actual = {
        name: hashlib.new(name, raw, usedforsecurity=False).hexdigest()
        for name in claims.keys() & HASH_LENGTH.keys()
    }
    if any(value != claims[name] for name, value in actual.items()):
        raise ValueError(
            "Selected bytes differ from the declared or repository checksum."
        )
    return {
        "status": "selected-bytes-verified",
        "scope": "archive-member" if member else "top-level-file",
        "asset": asset,
        "source": "public-download" if sample is None else "supplied-bytes",
        "routeObserved": sample is None,
        "declaredMediaType": selected["encodingFormat"],
        "responseMediaType": response_type,
        "download": route["download"],
        "host": receipt["host"],
        "recordId": receipt["recordId"],
        "versionDoi": receipt["versionDoi"],
        "descriptorSha256": receipt["descriptorSha256"],
        "descriptorSource": receipt["source"],
        "observedAt": receipt["observedAt"],
        "verifiedAt": _now(),
        "contentSize": size,
        "sha256": actual["sha256"],
        "carrierKey": route["key"],
        "carrierDeclaredSha256": carrier["sha256"],
        "carrierBytesVerified": not member,
        "memberPath": selected.get("hdm:memberPath"),
        "byteRanges": route["byteRanges"],
        "cors": route["cors"],
    }
