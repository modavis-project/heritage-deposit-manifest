"""Semantic checks on a compacted HDM package graph without network requests."""

from __future__ import annotations

import re
from urllib.parse import quote, unquote, urlsplit

from ._package_io import DESCRIPTOR, PathSet, safe_path
from .schema import PROFILE, validate_structure


def physical_id(key):
    return quote(safe_path(key, root=True), safe="-._~")


def physical_key(identifier):
    try:
        name = unquote(identifier, encoding="utf-8", errors="strict")
        if physical_id(name) != identifier:
            raise ValueError(
                f"File ID must be the canonical encoded root key: {identifier!r}"
            )
        return name
    except UnicodeError as exc:
        raise ValueError("File ID is not a UTF-8 encoded path segment.") from exc


def _types(entity):
    value = entity["@type"]
    return {value} if isinstance(value, str) else set(value)


def targets(value):
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    if not all(
        isinstance(item, dict) and isinstance(item.get("@id"), str) for item in items
    ):
        raise ValueError("Expected one or more JSON-LD references.")
    ids = [item["@id"] for item in items]
    if len(set(ids)) != len(ids):
        raise ValueError("Repeated entity reference.")
    return ids


def _check_fragment_refs(item, entities):
    pending = [item]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if set(value) == {"@id"}:
                target = value["@id"]
                if (
                    isinstance(target, str)
                    and target.startswith("#")
                    and target not in entities
                ):
                    raise ValueError(f"Unresolved local graph reference: {target!r}")
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)


def asset_hashes(node):
    hashes = {"sha256": node["sha256"]}
    seen = set()
    lengths = {"md5": 32, "sha1": 40, "sha256": 64, "sha384": 96, "sha512": 128}
    for item in node.get("hdm:hashes", []):
        algorithm = item["hdm:algorithm"]
        value = item["hdm:value"]
        if algorithm in seen or (algorithm in hashes and hashes[algorithm] != value):
            raise ValueError(
                f"Duplicate or inconsistent {algorithm!r} digest on {node['@id']!r}"
            )
        if algorithm in lengths and not re.fullmatch(
            rf"[0-9a-f]{{{lengths[algorithm]}}}", value
        ):
            raise ValueError(f"Invalid {algorithm} digest on {node['@id']!r}")
        seen.add(algorithm)
        hashes[algorithm] = value
    return hashes


def validate_graph(doc, *, base_iri=None):
    """Check schema and relationships. This check makes no assertion about file bytes."""
    if base_iri is None:
        validate_structure(doc)
    else:
        validate_structure(doc, base_iri=base_iri)
    nodes = doc["@graph"]
    entities = {node["@id"]: node for node in nodes}
    if len(entities) != len(nodes):
        raise ValueError("Entity IDs must be unique.")
    if {"sha256", "hdm:hashes", "contentSize"} & entities[DESCRIPTOR].keys():
        raise ValueError(
            "The descriptor must not describe its own serialized size or digest."
        )
    root = entities["./"]
    assets = {k: n for k, n in entities.items() if "File" in _types(n)}
    members = {k: n for k, n in assets.items() if "hdm:ArchiveMember" in _types(n)}
    roots = {k: n for k, n in assets.items() if k not in members}
    representations = {
        k for k, n in entities.items() if "hdm:Representation" in _types(n)
    }
    if set(targets(root["hasPart"])) != set(roots):
        raise ValueError(
            "Root hasPart must list exactly the deposited files, once each."
        )
    if set(targets(root.get("mainEntity"))) - representations:
        raise ValueError("Root mainEntity must identify a declared representation.")
    license_id = targets(root["license"])[0]
    if (
        license_id not in entities
        or license_id in {DESCRIPTOR, "./", PROFILE} | representations
    ):
        raise ValueError("Invalid license target.")
    _check_fragment_refs(nodes, entities)
    reserved = {DESCRIPTOR, "./", PROFILE}
    for node in nodes:
        identifier = node["@id"]
        for rights in targets(node.get("hdm:rightsStatement")):
            if rights not in entities or "hdm:RightsStatement" not in _types(
                entities[rights]
            ):
                raise ValueError(f"Invalid rights statement target: {rights!r}")
        if identifier in assets or identifier in reserved or identifier.startswith("#"):
            continue
        # All other contextual entities use absolute IRIs or local fragments, never
        # an accidental second spelling of a deposited file.
        if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", identifier):
            raise ValueError(
                f"Expected an absolute or fragment contextual ID: {identifier!r}"
            )
    root_names = PathSet()
    listed_members = set()
    for identifier, node in roots.items():
        key = physical_key(identifier)
        root_names.add(key)
        policy = node.get("hdm:inventory")
        if node["encodingFormat"] == "application/zip" and policy is None:
            raise ValueError(
                f"ZIP file {key!r} must declare a complete or opaque inventory."
            )
        if policy == "complete":
            if node["encodingFormat"] != "application/zip":
                raise ValueError(
                    "Complete transport inventories require application/zip."
                )
            children = targets(node.get("hasPart"))
            names = PathSet()
            for child in children:
                if child not in members or targets(members[child]["isPartOf"]) != [
                    identifier
                ]:
                    raise ValueError(
                        f"Archive membership does not agree for {child!r}."
                    )
                names.add(members[child]["hdm:memberPath"])
            listed_members.update(children)
        elif node.get("hasPart") is not None:
            raise ValueError(
                "A physical file with member references must declare a complete inventory."
            )
    if listed_members != set(members):
        raise ValueError(
            "Every member must belong to exactly one complete physical archive."
        )
    for identifier, node in assets.items():
        deps = targets(node.get("dct:requires"))
        if set(deps) - assets.keys() or identifier in deps:
            raise ValueError(f"Invalid file dependency on {identifier!r}.")
        if "thumbnail" in node["hdm:roles"] and not node["encodingFormat"].startswith(
            "image/"
        ):
            raise ValueError(f"Thumbnail {identifier!r} must identify image bytes.")
        asset_hashes(node)
    for identifier in representations:
        node = entities[identifier]
        entries = targets(node["mainEntity"])
        parts = targets(node["hasPart"])
        subjects = targets(node["about"])
        if len(entries) != 1 or entries[0] not in parts or set(parts) - assets.keys():
            raise ValueError(
                f"Representation {identifier!r} needs a deposited entry within its assets."
            )
        if (
            len(subjects) != 1
            or subjects[0] not in entities
            or subjects[0] in reserved | representations | assets.keys()
        ):
            raise ValueError(
                f"Representation {identifier!r} must reference a described subject."
            )
        for page in targets(node.get("mainEntityOfPage")):
            url = urlsplit(page)
            if (
                page not in entities
                or "WebPage" not in _types(entities[page])
                or url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username is not None
                or url.password is not None
            ):
                raise ValueError(
                    f"Representation {identifier!r} must link to a described HTTP(S) WebPage."
                )
        for image in targets(node.get("thumbnail")):
            if image not in assets or not assets[image]["encodingFormat"].startswith(
                "image/"
            ):
                raise ValueError(
                    f"Representation {identifier!r} references an invalid thumbnail."
                )
