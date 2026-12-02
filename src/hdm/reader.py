"""Portable discovery and comparisons over a validated HDM deposit graph."""

from __future__ import annotations

import json
import re
from urllib.parse import unquote, urlsplit

from .package import validate_graph


def by_id(doc):
    validate_graph(doc)
    return {entry["@id"]: entry for entry in doc["@graph"]}


def safe_web(value):
    """Eligible external presentation or attribution URL for an HTML link."""
    if not isinstance(value, str):
        return False
    try:
        parts = urlsplit(value)
        return bool(
            parts.scheme in {"http", "https"}
            and parts.hostname
            and parts.username is None
            and parts.password is None
        )
    except ValueError:
        return False


def presentation_pages(nodes):
    """Index expressly identified human rendition pages without guessing translations."""
    by_rendition = {}
    for page in nodes.values():
        types = page.get("@type", [])
        types = [types] if isinstance(types, str) else types
        if "WebPage" not in types or not safe_web(page["@id"]):
            continue
        target = page.get("mainEntity")
        if isinstance(target, dict) and isinstance(target.get("@id"), str):
            by_rendition.setdefault(target["@id"], set()).add(page["@id"])
    return by_rendition


def page_details(nodes, identifiers, preferred):
    found = []
    for identifier in sorted(identifiers | ({preferred} if preferred else set())):
        page = nodes[identifier]
        language = page.get("inLanguage")
        # A simple string is the interoperable form for this optional display hint.
        # Authors supply BCP 47 tags. Avoid emitting prose or structures as HTML lang.
        if not isinstance(language, str) or not re.fullmatch(
            r"[a-zA-Z]{1,8}(?:-[a-zA-Z0-9]{1,8})*", language
        ):
            language = None
        name = page.get("name")
        found.append(
            {
                "url": identifier,
                "name": name if isinstance(name, str) and name else identifier,
                "inLanguage": language,
                "preferred": identifier == preferred,
            }
        )
    return sorted(
        found,
        key=lambda p: (
            not p["preferred"],
            (p["inLanguage"] or "").casefold(),
            p["url"],
        ),
    )


# Keys in a discovery receipt describe one entity. Its entry file and dependencies
# have their own declarations, even when they use the same media type.
VOCABULARY = "http://rdfs.org/ns/void#vocabulary"
REFERENCE_FIELDS = {
    "conformsTo": "conformsTo",
    VOCABULARY: "vocabularies",
    "additionalType": "additionalTypes",
    "prov:wasGeneratedBy": "wasGeneratedBy",
    "prov:wasDerivedFrom": "wasDerivedFrom",
    "isBasedOn": "isBasedOn",
}


def as_list(item):
    if item is None:
        return []
    return item if isinstance(item, list) else [item]


def ref_ids(items):
    return [
        v["@id"]
        for v in as_list(items)
        if isinstance(v, dict) and isinstance(v.get("@id"), str)
    ]


def simple_value(item):
    return item.get("@id") if isinstance(item, dict) else item


def declarations(node, nodes):
    """Read declared discovery fields without resolving external IRIs or opening files."""
    fields = {}
    for key, label in REFERENCE_FIELDS.items():
        ids = ref_ids(node.get(key))
        if ids:
            fields[label] = ids
    languages = [simple_value(v) for v in as_list(node.get("inLanguage"))]
    languages = [v for v in languages if isinstance(v, str)]
    if languages:
        fields["inLanguage"] = languages

    properties = []
    for value in as_list(node.get("additionalProperty")):
        if not isinstance(value, dict):
            continue
        info = nodes.get(value.get("@id"), value)
        if "PropertyValue" not in as_list(info.get("@type")):
            continue
        prop_id = simple_value(info.get("propertyID"))
        actual = info.get("value")
        if not isinstance(prop_id, str):
            continue
        if (
            isinstance(actual, dict)
            and set(actual) == {"@id"}
            and isinstance(actual["@id"], str)
        ):
            if prop_id == VOCABULARY:
                fields.setdefault("vocabularies", []).append(actual["@id"])
        elif not isinstance(actual, (str, int, float)):
            continue
        prop = {"propertyID": prop_id, "value": actual}
        for key in ("name", "unitText", "unitCode", "valueReference"):
            v = simple_value(info.get(key))
            if isinstance(v, str):
                prop[key] = v
        properties.append(prop)
    if "vocabularies" in fields:
        fields["vocabularies"] = sorted(set(fields["vocabularies"]))
    if properties:
        fields["properties"] = properties
    return fields


def language_matches(wanted, candidate):
    # Compare language tags case-insensitively. A language entity IRI keeps its spelling.
    if re.fullmatch(r"[a-zA-Z]{1,8}(?:-[a-zA-Z0-9]{1,8})*", wanted):
        return wanted.lower() == candidate.lower()
    return wanted == candidate


def representations(
    doc,
    representation_id=None,
    *,
    subject=None,
    kind=None,
    media_type=None,
    profile=None,
    vocabulary=None,
    language=None,
    properties=(),
):
    """Select declared renditions and identify their entry files and transitive dependencies."""
    nodes = by_id(doc)
    primary_refs = nodes["./"].get("mainEntity", [])
    if isinstance(primary_refs, dict):
        primary_refs = [primary_refs]
    primary = {ref["@id"] for ref in primary_refs}
    selections = [
        n
        for n in nodes.values()
        if n.get("@type") == ["CreativeWork", "hdm:Representation"]
    ]
    if representation_id is not None:
        selections = [n for n in selections if n["@id"] == representation_id]
        if not selections:
            raise ValueError("representation does not exist")

    def asset(ref):
        n = nodes[ref["@id"]]
        parent = n.get("isPartOf", {}).get("@id") if "hdm:memberPath" in n else None
        return {
            "id": n["@id"],
            "name": n["name"],
            "mediaType": n["encodingFormat"],
            "bytes": int(n["contentSize"]),
            "sha256": n["sha256"],
            "roles": n["hdm:roles"],
            "key": unquote(parent or n["@id"]),
            "member": n.get("hdm:memberPath"),
            **declarations(n, nodes),
        }

    result = []
    pages = presentation_pages(nodes)
    for rep in selections:
        entry_node = nodes[rep["mainEntity"]["@id"]]
        if (
            (subject is not None and rep["about"]["@id"] != subject)
            or (kind is not None and rep["hdm:representationType"] != kind)
            or (media_type is not None and entry_node["encodingFormat"] != media_type)
        ):
            continue
        rep_fields = declarations(rep, nodes)
        entry_fields = declarations(entry_node, nodes)
        scopes = (rep_fields, entry_fields)
        if any(
            needle is not None
            and not any(needle in scope.get(key, []) for scope in scopes)
            for key, needle in (
                ("conformsTo", profile),
                ("vocabularies", vocabulary),
            )
        ):
            continue
        if language is not None and not any(
            language_matches(language, tag)
            for scope in scopes
            for tag in scope.get("inLanguage", [])
        ):
            continue
        if not all(
            any(
                p["propertyID"] == key
                and isinstance(p["value"], bool) == isinstance(value, bool)
                and p["value"] == value
                for scope in scopes
                for p in scope.get("properties", [])
            )
            for key, value in properties
        ):
            continue
        queue = [rep["mainEntity"]]
        seen = set()
        dependencies = []
        while queue:
            ref = queue.pop()
            if ref["@id"] in seen:
                continue
            seen.add(ref["@id"])
            dependencies.append(asset(ref))
            queue.extend(reversed(nodes[ref["@id"]].get("dct:requires", [])))
        result.append(
            {
                "id": rep["@id"],
                "name": rep["name"],
                "type": rep["hdm:representationType"],
                "primary": rep["@id"] in primary,
                "subjectId": rep["about"]["@id"],
                "subject": nodes[rep["about"]["@id"]].get("name", rep["about"]["@id"]),
                "presentationPage": rep.get("mainEntityOfPage", {}).get("@id"),
                "presentationPages": page_details(
                    nodes,
                    pages.get(rep["@id"], set()),
                    rep.get("mainEntityOfPage", {}).get("@id"),
                ),
                **rep_fields,
                "entry": dependencies[0],
                "dependencies": dependencies[1:],
                "members": [asset(ref) for ref in rep["hasPart"]],
            }
        )
    return sorted(result, key=lambda x: (not x["primary"], x["id"]))


def changes(before, after):
    """Report differences in declared inventories, using raw physical locations as keys."""

    def snapshot(doc):
        nodes = by_id(doc)
        files = {}
        for node in nodes.values():
            if node.get("@type") == "File":
                key = (unquote(node["@id"]), "")
            elif "hdm:memberPath" in node:
                key = (unquote(node["isPartOf"]["@id"]), node["hdm:memberPath"])
            else:
                continue
            files[key] = node
        return nodes, files

    old_nodes, old = snapshot(before)
    new_nodes, new = snapshot(after)

    def loc(key):
        return {"key": key[0], **({"member": key[1]} if key[1] else {})}

    def equal_node(a, b):
        # JSON-LD ordered lists, if supplied by an extension, retain sequence.
        def norm(value):
            if isinstance(value, dict):
                return {
                    k: (
                        [norm(x) for x in v]
                        if k == "@list" and isinstance(v, list)
                        else norm(v)
                    )
                    for k, v in value.items()
                }
            if isinstance(value, list):
                return sorted(
                    (norm(x) for x in value),
                    key=lambda x: json.dumps(x, sort_keys=True),
                )
            return value

        return norm(a) == norm(b)

    changed_bytes, changed_fields = [], []
    for key in sorted(old.keys() & new.keys()):
        a, b = old[key], new[key]
        if (a["sha256"], a["contentSize"]) != (b["sha256"], b["contentSize"]):
            changed_bytes.append(
                {**loc(key), "oldSha256": a["sha256"], "newSha256": b["sha256"]}
            )
        if not equal_node(a, b):
            changed_fields.append(loc(key))
    return {
        "added": [loc(k) for k in sorted(new.keys() - old.keys())],
        "removed": [loc(k) for k in sorted(old.keys() - new.keys())],
        "changedBytes": changed_bytes,
        "changedFileDescriptions": changed_fields,
        "addedEntityIds": sorted(new_nodes.keys() - old_nodes.keys()),
        "removedEntityIds": sorted(old_nodes.keys() - new_nodes.keys()),
        "changedEntityIds": sorted(
            k
            for k in old_nodes.keys() & new_nodes.keys()
            if not equal_node(old_nodes[k], new_nodes[k])
        ),
    }
