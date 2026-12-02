"""Create, check and extract offline HDM packages from an explicit deposit plan."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from ._package_io import (
    DESCRIPTOR,
    Limits,
    inspected_zip,
    regular_file,
    root_files,
    safe_path,
    stream_hash,
)
from .graph import asset_hashes, physical_id, physical_key, targets, validate_graph
from .schema import BASE_CONTEXT, CONTEXT, PROFILE

MEDIA = {
    "bin": "application/octet-stream",
    "csv": "text/csv",
    "flac": "audio/flac",
    "geojson": "application/geo+json",
    "glb": "model/gltf-binary",
    "gltf": "model/gltf+json",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "jp2": "image/jp2",
    "json": "application/json",
    "jsonld": "application/ld+json",
    "md": "text/markdown",
    "mid": "audio/midi",
    "midi": "audio/midi",
    "mp3": "audio/mpeg",
    "mp4": "video/mp4",
    "mtl": "model/mtl",
    "musicxml": "application/vnd.recordare.musicxml+xml",
    "mxl": "application/vnd.recordare.musicxml",
    "nq": "application/n-quads",
    "nt": "application/n-triples",
    "obj": "model/obj",
    "pdf": "application/pdf",
    "png": "image/png",
    "rdf": "application/rdf+xml",
    "sofa": "audio/sofa",
    "ssml": "application/ssml+xml",
    "stl": "model/stl",
    "svg": "image/svg+xml",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "trig": "application/trig",
    "ttl": "text/turtle",
    "txt": "text/plain",
    "usdz": "model/vnd.usdz+zip",
    "vtt": "text/vtt",
    "wav": "audio/wav",
    "webm": "video/webm",
    "webp": "image/webp",
    "xml": "application/xml",
    "zip": "application/zip",
}
ASSET_OPTIONS = {"name", "roles", "mediaType", "requires", "hashes", "annotations"}
# A positive set keeps both current and future identity, fixity and location
# fields under control of the producer, including their alternative IRI spellings.
ASSET_ANNOTATIONS = frozenset(
    """
    about description identifier conformsTo additionalType additionalProperty
    license creditText copyrightNotice copyrightHolder
    copyrightYear usageInfo creator author contributor inLanguage spatialCoverage temporalCoverage
    dateCreated dateModified datePublished duration width height measurementTechnique material
    version isBasedOn dct:accessRights dct:isVersionOf dct:replaces dct:isReplacedBy
    prov:wasDerivedFrom prov:wasGeneratedBy prov:wasAttributedTo prov:wasRevisionOf
    prov:specializationOf hdm:rightsStatement hdm:versionSequence hdm:versionStatus
    hdm:changeType hdm:changeSummary
""".split()
)


def member_id(key, path):
    """Stable within and across versions while both exact physical names stay unchanged."""
    identity = safe_path(key, root=True) + "\0" + safe_path(path)
    return "#member-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _ref(identifier):
    return {"@id": identifier}


def _options(data, allowed):
    if not isinstance(data, Mapping) or set(data) - allowed:
        raise ValueError(f"Expected an object with options from {sorted(allowed)}.")
    return data


def _media(key, opts):
    return opts.get(
        "mediaType",
        MEDIA.get(key.rpartition(".")[2].lower(), "application/octet-stream"),
    )


def _asset(identifier, key, stream, size, opts):
    node = {
        "@id": identifier,
        "@type": "File",
        "name": opts.get("name", key.rsplit("/", 1)[-1]),
        "encodingFormat": _media(key, opts),
        "contentSize": str(size),
        "hdm:roles": opts.get("roles", ["other"]),
    }
    declarations = opts.get("hashes")
    if declarations is not None:
        if not isinstance(declarations, list) or not all(
            isinstance(d, dict)
            and isinstance(d.get("hdm:algorithm"), str)
            and isinstance(d.get("hdm:value"), str)
            for d in declarations
        ):
            raise ValueError("hashes must contain algorithm/value objects.")
        node["hdm:hashes"] = declarations
    algorithms = [d["hdm:algorithm"] for d in declarations or []]
    actual = stream_hash(stream, size, algorithms)
    node["sha256"] = actual["sha256"]
    if asset_hashes(node) != actual:
        raise ValueError(f"Expected digest does not match the approved file: {key!r}")
    if "requires" in opts:
        dependencies = opts["requires"]
        if not isinstance(dependencies, list) or not all(
            isinstance(d, str) for d in dependencies
        ):
            raise ValueError("requires must contain file identifiers.")
        node["dct:requires"] = [_ref(dep) for dep in dependencies]
    annotations = opts.get("annotations", {})
    if not isinstance(annotations, Mapping) or set(annotations) - ASSET_ANNOTATIONS:
        raise ValueError(
            f"Unsupported or structural asset annotation on {identifier!r}. Use a canonical descriptive property."
        )
    _add_annotations(node, annotations)
    return node


def _plan(files):
    if isinstance(files, Mapping):
        result = dict(files)
    else:
        if isinstance(files, (str, bytes)):
            raise ValueError("Expected a file plan, not a single path.")
        result = {}
        for name in files:
            if name in result:
                raise ValueError(f"Duplicate approved filename: {name!r}")
            result[name] = {}
    for key in result:
        safe_path(key, root=True)
    return result


def _add_annotations(node, fields):
    if not isinstance(fields, Mapping) or set(node) & set(fields):
        raise ValueError("Annotations cannot replace generated fields.")
    node.update(fields)


def _entities(metadata, root, profile, license_id):
    _options(metadata, {"root", "entities", "profile"})
    _add_annotations(root, metadata.get("root", {}))
    _add_annotations(profile, metadata.get("profile", {}))
    entities = metadata.get("entities", [])
    if not isinstance(entities, list) or not all(
        isinstance(e, dict) and isinstance(e.get("@id"), str) for e in entities
    ):
        raise ValueError("metadata.entities must be a list of described JSON-LD nodes.")
    if license_id not in targets(root["hasPart"]) and not any(
        node["@id"] == license_id for node in entities
    ):
        entities = [
            *entities,
            {"@id": license_id, "@type": "CreativeWork", "name": license_id},
        ]
    return sorted(entities, key=lambda node: node["@id"])


class _Budget:
    def __init__(self, limits):
        self.limits = limits
        self.files = self.members = self.size = self.expanded = self.zip_entries = 0

    def root(self, size):
        self.files += 1
        self.size += size
        if (
            self.size > self.limits.max_total_bytes
            or self.files + self.zip_entries > self.limits.max_files
        ):
            raise ValueError("Package exceeds physical byte or entry limits.")

    def archive(self, members, directory_count):
        self.zip_entries += directory_count
        self.members += len(members)
        self.expanded += sum(m.file_size for m in members.values())
        if (
            self.files + self.zip_entries > self.limits.max_files
            or self.expanded > self.limits.max_expanded_bytes
        ):
            raise ValueError("Package exceeds total expanded byte or entry limits.")

    def receipt(self):
        return {
            "files": self.files,
            "members": self.members,
            "physicalBytes": self.size,
            "memberBytes": self.expanded,
        }


def build_package(
    directory,
    files,
    *,
    name,
    description,
    date_published,
    license_id,
    metadata=None,
    limits=None,
):
    """Build a manifest in memory for exactly the selected, staged root files."""
    directory = Path(directory)
    limits = limits or Limits()
    plan = _plan(files)
    root_files(directory, plan)
    root = {
        "@id": "./",
        "@type": "Dataset",
        "name": name,
        "description": description,
        "datePublished": date_published,
        "license": _ref(license_id),
        "conformsTo": _ref(PROFILE),
        "hasPart": [_ref(physical_id(key)) for key in sorted(plan)],
    }
    descriptor = {
        "@id": DESCRIPTOR,
        "@type": "CreativeWork",
        "about": _ref("./"),
        "conformsTo": _ref("https://w3id.org/ro/crate/1.3"),
    }
    profile = {
        "@id": PROFILE,
        "@type": ["CreativeWork", "Profile"],
        "name": "Heritage Deposit Manifest 2.0 RC1",
    }
    others = _entities(metadata or {}, root, profile, license_id)
    nodes = [descriptor, root, profile]
    budget = _Budget(limits)
    for key in sorted(plan):
        opts = _options(plan[key], ASSET_OPTIONS | {"inventory", "memberMetadata"})
        parent = physical_id(key)
        with regular_file(directory / key) as (stream, size):
            budget.root(size)
            node = _asset(parent, key, stream, size, opts)
            nodes.append(node)
            mode = opts.get(
                "inventory",
                "complete" if node["encodingFormat"] == "application/zip" else None,
            )
            if mode is not None:
                if mode not in {"opaque", "complete"}:
                    raise ValueError(f"Invalid inventory mode for {key!r}")
                node["hdm:inventory"] = mode
            config = opts.get("memberMetadata", {})
            if not isinstance(config, Mapping):
                raise ValueError("memberMetadata must be keyed by exact archive paths.")
            if mode != "complete":
                if config:
                    raise ValueError(
                        "Only a complete archive may specify member metadata."
                    )
                continue
            if node["encodingFormat"] != "application/zip":
                raise ValueError("Complete inventory requires a transport ZIP.")
            with inspected_zip(stream, size, limits) as (archive, members):
                budget.archive(members, len(archive.infolist()))
                if set(config) - members.keys():
                    raise ValueError(
                        "The plan describes a member absent from the source ZIP."
                    )
                node["hasPart"] = []
                for path, info in sorted(members.items()):
                    member_opts = _options(config.get(path, {}), ASSET_OPTIONS | {"id"})
                    child = member_opts.get("id", member_id(key, path))
                    with archive.open(info) as content:
                        part = _asset(child, path, content, info.file_size, member_opts)
                    part.update(
                        {
                            "@type": ["File", "hdm:ArchiveMember"],
                            "hdm:memberPath": path,
                            "isPartOf": _ref(parent),
                        }
                    )
                    nodes.append(part)
                    node["hasPart"].append(_ref(child))
    doc = {"@context": [BASE_CONTEXT, CONTEXT], "@graph": [*nodes, *others]}
    validate_graph(doc)
    return doc


def _unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _parse_manifest(raw):
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_keys,
            parse_constant=_reject_constant,
        )
    except (UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid UTF-8 JSON descriptor.") from exc


def _document_bytes(stream, size, limits):
    if size > limits.max_manifest_bytes:
        raise ValueError("Descriptor exceeds local size limit.")
    raw = stream.read(size + 1)
    if len(raw) != size:
        raise ValueError("Descriptor size changed during verification.")
    return raw


def read_manifest(path, *, limits=None):
    limits = limits or Limits()
    with regular_file(Path(path)) as (stream, size):
        return _parse_manifest(_document_bytes(stream, size, limits))


def _reject_constant(value):
    raise ValueError(f"Invalid numeric JSON constant: {value}")


def _check_stream(node, stream, length, destination=None):
    if node["contentSize"] != str(length):
        raise ValueError(f"Byte size differs for {node['@id']!r}.")
    expected = asset_hashes(node)
    if stream_hash(stream, length, expected, destination) != expected:
        raise ValueError(f"File checksum differs for {node['@id']!r}.")


def _verify_payload(directory, doc, limits):
    validate_graph(doc)
    entities = {n["@id"]: n for n in doc["@graph"]}
    roots = targets(entities["./"]["hasPart"])
    root_files(directory, [physical_key(key) for key in roots])
    budget = _Budget(limits)
    algorithms = {"sha256"}
    complete = opaque = 0
    for identifier in roots:
        node = entities[identifier]
        key = physical_key(identifier)
        with regular_file(directory / key) as (stream, size):
            budget.root(size)
            _check_stream(node, stream, size)
            algorithms.update(asset_hashes(node))
            if node.get("hdm:inventory") != "complete":
                opaque += int(node.get("hdm:inventory") == "opaque")
                continue
            complete += 1
            expected = {
                entities[child]["hdm:memberPath"]: entities[child]
                for child in targets(node["hasPart"])
            }
            with inspected_zip(stream, size, limits) as (archive, members):
                budget.archive(members, len(archive.infolist()))
                if members.keys() != expected.keys():
                    raise ValueError(f"Member inventory differs for {key!r}.")
                for path, info in members.items():
                    with archive.open(info) as content:
                        _check_stream(expected[path], content, info.file_size)
                        algorithms.update(asset_hashes(expected[path]))
    root_files(directory, [physical_key(key) for key in roots])
    return {
        **budget.receipt(),
        "completeArchives": complete,
        "opaqueFiles": opaque,
        "checksums": sorted(algorithms),
    }


def verify_package(directory, doc=None, *, limits=None):
    """Check every declared byte and identify the installed descriptor in an external receipt.

    An explicitly supplied document without an installed descriptor produces a
    payload-only result, suitable for preflight before writing the descriptor.
    """
    directory = Path(directory)
    limits = limits or Limits()
    path = directory / DESCRIPTOR
    descriptor = None
    if doc is not None and not path.exists():
        result = _verify_payload(directory, doc, limits)
        status = "payload-verified"
        scope = "proposed graph, physical files and all members of complete archives"
    else:
        with regular_file(path) as (stream, size):
            raw = _document_bytes(stream, size, limits)
            installed = _parse_manifest(raw)
            if doc is not None and installed != doc:
                raise ValueError(
                    "Installed descriptor disagrees with the supplied graph."
                )
            result = _verify_payload(directory, installed, limits)
            descriptor = {
                "key": DESCRIPTOR,
                "bytes": size,
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        status = "verified"
        scope = (
            "installed descriptor, physical files and all members of complete archives"
        )
    return {
        **result,
        "status": status,
        "scope": scope,
        "descriptor": descriptor,
        "verifiedAt": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
    }


@contextmanager
def _new_output(destination, *, replace=False):
    destination = Path(destination)
    if destination.is_symlink() or (
        destination.exists() and (not replace or not destination.is_file())
    ):
        raise ValueError(f"Output already exists or is unsafe: {destination.name!r}")
    handle = tempfile.NamedTemporaryFile(
        dir=destination.parent, prefix=".hdm-", delete=False
    )
    temporary = Path(handle.name)
    try:
        # Windows needs the handle closed before either publishing or deleting the file.
        with handle:
            yield handle
            handle.flush()
            os.fsync(handle.fileno())
        if replace:
            os.replace(temporary, destination)
        else:
            try:
                os.link(temporary, destination)
            except FileExistsError as exc:
                raise ValueError(f"Output already exists: {destination.name!r}") from exc
    finally:
        temporary.unlink(missing_ok=True)


def write_manifest(directory, doc, *, replace=False, limits=None):
    """Install the verified descriptor atomically. Replacement requires explicit opt-in."""
    directory = Path(directory)
    limits = limits or Limits()
    _verify_payload(directory, doc, limits)
    encoded = (
        json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")
    if len(encoded) > limits.max_manifest_bytes:
        raise ValueError("Descriptor exceeds local size limit.")
    path = directory / DESCRIPTOR
    with _new_output(path, replace=replace) as handle:
        handle.write(encoded)
    return path


def locate(doc, asset_id, *, snapshot=None):
    """Return the physical locator, optionally adding repository access observations."""
    validate_graph(doc)
    entities = {n["@id"]: n for n in doc["@graph"]}
    node = entities.get(asset_id, {})
    if node.get("@type") == "File":
        result = {"key": physical_key(asset_id)}
    elif node.get("@type") == ["File", "hdm:ArchiveMember"]:
        result = {
            "key": physical_key(node["isPartOf"]["@id"]),
            "memberPath": node["hdm:memberPath"],
        }
    else:
        raise ValueError("Select a physical file or archive-member ID.")
    if snapshot is not None:
        from .zenodo import resolve

        result["repository"] = resolve(doc, asset_id, snapshot)
    return result


def extract_asset(directory, asset_id, destination, *, doc=None, limits=None):
    """Materialize one checked file at a caller-selected, previously unused destination."""
    directory = Path(directory)
    destination = Path(destination)
    limits = limits or Limits()
    if destination.resolve().is_relative_to(directory.resolve()):
        raise ValueError(
            "Extraction destination must be outside the package directory."
        )
    doc = read_manifest(directory / DESCRIPTOR, limits=limits) if doc is None else doc
    verify_package(directory, doc, limits=limits)
    locator = locate(doc, asset_id)
    entities = {n["@id"]: n for n in doc["@graph"]}
    node = entities[asset_id]
    with (
        _new_output(destination) as output,
        regular_file(directory / locator["key"]) as (stream, size),
    ):
        if "memberPath" not in locator:
            _check_stream(node, stream, size, output)
        else:
            _check_stream(entities[node["isPartOf"]["@id"]], stream, size)
            with inspected_zip(stream, size, limits) as (archive, members):
                info = members[locator["memberPath"]]
                with archive.open(info) as content:
                    _check_stream(node, content, info.file_size, output)
    return destination
