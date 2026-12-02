"""Private, offline intake of nested CHRFM 1.1 and its two authoring tables."""

import csv
import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path
from urllib.parse import quote, urlsplit

from ._package_io import safe_path

SECTIONS = {
    "chrfm:objects": "Thing",
    "chrfm:agents": "Agent",
    "chrfm:activities": "CreateAction",
    "chrfm:rightsStatements": "CreativeWork",
    "chrfm:representations": "CreativeWork",
}
RECORD_FIELDS = {
    "identifier",
    "version",
    "creator",
    "chrfm:versionStatus",
    "chrfm:versionSequence",
    "chrfm:changeType",
    "chrfm:changeSummary",
    "dcterms:isVersionOf",
    "prov:wasRevisionOf",
    "dcterms:replaces",
    "dcterms:isReplacedBy",
}
COMMON = {
    "identifier",
    "name",
    "description",
    "copyrightNotice",
    "keywords",
    "spatialCoverage",
    "temporalCoverage",
    "accessMode",
    "provider",
    "instrument",
    "license",
    "thumbnail",
    "url",
    "used",
    "generated",
    "wasAssociatedWith",
    "usageTerms",
    "subject",
    "wasRevisionOf",
    "startTime",
    "endTime",
    "accessRights",
    "dcterms:hasVersion",
    "dcterms:isVersionOf",
    "prov:wasRevisionOf",
    "prov:specializationOf",
    "dcterms:replaces",
    "dcterms:isReplacedBy",
    "chrfm:reviewer",
    "chrfm:confidence",
    "chrfm:humanReviewStatus",
    "attributionText",
}
RENAMES = {
    "used": "prov:used",
    "generated": "prov:generated",
    "wasAssociatedWith": "prov:wasAssociatedWith",
    "usageTerms": "usageInfo",
    "subject": "dct:subject",
    "attributionText": "creditText",
    "wasRevisionOf": "prov:wasRevisionOf",
    "accessRights": "dct:accessRights",
}


def _id(value):
    return value.get("@id") if isinstance(value, dict) else value


def _fingerprint(value):
    data = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _clean(value):
    """Keep unknown context definitions and session-dependent URLs out of plans."""
    if isinstance(value, str) and "://" in value:
        for candidate in re.findall(r'https?://[^\s<>"\']+', value):
            try:
                parsed = urlsplit(candidate)
                if (
                    parsed.username is not None
                    or parsed.password is not None
                    or parsed.query
                ):
                    return False
            except ValueError:
                return False
    if isinstance(value, dict):
        return "@context" not in value and all(_clean(v) for v in value.values())
    if isinstance(value, list):
        return all(_clean(v) for v in value)
    return True


def _rewrite(value, ids):
    if isinstance(value, list):
        return [_rewrite(item, ids) for item in value]
    if isinstance(value, dict):
        return {
            key: (ids.get(item, item) if key == "@id" else _rewrite(item, ids))
            for key, item in value.items()
        }
    return deepcopy(value)


def _copy(source, fields, ids):
    return {
        RENAMES.get(k, k.replace("dcterms:", "dct:")).replace("chrfm:", "hdm:"): _rewrite(v, ids)
        for k, v in source.items()
        if k in fields and _clean(v)
    }


def _rows(document, key):
    rows = document.get(key, [])
    if not isinstance(rows, list) or not all(isinstance(n, dict) for n in rows):
        raise ValueError(f"Expected a list of entities in {key}.")
    return rows


def _shape(document):
    if not isinstance(document, dict) or not str(
        document.get("chrfm:specVersion", "")
    ).startswith("1.1."):
        raise ValueError("Expected a nested CHRFM 1.1 manifest.")
    if not isinstance(document.get("chrfm:record"), dict):
        raise ValueError("A legacy record is required.")
    files = _rows(document, "chrfm:files")
    if not files:
        raise ValueError("A legacy file inventory is required.")
    ids = set()
    for section in ("chrfm:files", *SECTIONS):
        for row in _rows(document, section):
            identifier = row.get("@id")
            if not isinstance(identifier, str) or not identifier or identifier in ids:
                raise ValueError("Missing or repeated legacy entity ID.")
            # Retain the untouched input locally; never output a credential-bearing ID.
            if not _clean(identifier):
                raise ValueError(
                    "Redact session-specific legacy identifiers before intake."
                )
            ids.add(identifier)


def _project_entities(document, ids, notes):
    entities = []
    for section, default in SECTIONS.items():
        for index, item in enumerate(_rows(document, section)):
            if section == "chrfm:representations":
                entry = _id(item.get("chrfm:entryFile"))
                subject = _id(item.get("chrfm:aboutObject"))
                members = [_id(v) for v in item.get("chrfm:memberFiles", [])]
                if not entry or not subject:
                    notes.append(
                        f"{section}/{index}: entry file and subject need review"
                    )
                    continue
                members = list(dict.fromkeys([entry, *members]))
                rep_type = item["chrfm:representationType"]
                # Historical samples use an undeclared 1.1 namespace token for plain METS.
                if rep_type == "chrfm:mets":
                    rep_type = "mets"
                node = {
                    "@id": item["@id"],
                    "@type": ["CreativeWork", "hdm:Representation"],
                    "about": {"@id": subject},
                    "mainEntity": {"@id": ids.get(entry, entry)},
                    "hasPart": [{"@id": ids.get(m, m)} for m in members],
                    "hdm:representationType": rep_type,
                    "name": item.get("name") or rep_type,
                }
            else:
                types = item.get("@type", [])
                if isinstance(types, str):
                    types = [types]
                # Reuse known standard types. Never silently redefine a legacy class
                # by expanding its compact prefix against the new vocabulary.
                types = [
                    t
                    for t in types
                    if t
                    in {
                        "Person",
                        "Organization",
                        "Thing",
                        "SoftwareApplication",
                        "CreativeWork",
                        "CreateAction",
                        "UpdateAction",
                    }
                    or t.startswith("prov:")
                ]
                if default == "Agent":
                    default_type = "prov:Agent"
                else:
                    default_type = default
                node = {"@id": item["@id"], "@type": types or default_type}
            if section == "chrfm:rightsStatements":
                node["@type"] = ["CreativeWork", "hdm:RightsStatement"]
            node.update(_copy(item, COMMON, ids))
            entities.append(node)
    family = document.get("chrfm:versionFamily")
    if isinstance(family, dict) and _clean(family.get("@id")):
        entities.append(
            {
                "@id": family["@id"],
                "@type": "CreativeWorkSeries",
                **_copy(family, COMMON, ids),
            }
        )
    return entities


def propose_plan(document):
    """Return a reviewable projection. Missing knowledge is explicitly blank."""
    _shape(document)
    record = document["chrfm:record"]
    files, placements, ids, notes = {}, {}, {}, []
    for index, item in enumerate(document["chrfm:files"]):
        old = item["@id"]
        key = item.get("chrfm:path")
        try:
            if not isinstance(key, str):
                raise ValueError()
            safe_path(key, root=True)
        except ValueError:
            notes.append(
                f"chrfm:files/{index}: bind to an actual root key or container and member path"
            )
            placements[old] = None
            continue
        if key in files:
            raise ValueError("Multiple legacy files claim the same root key.")
        placements[old] = {"key": key}
        ids[old] = quote(key, safe="")
        roles = item.get("chrfm:roles", [])
        files[key] = {"roles": deepcopy(roles), "mediaType": item.get("encodingFormat")}
        if not roles or not item.get("encodingFormat"):
            notes.append(f"chrfm:files/{index}: review media type and roles")
        if item.get("encodingFormat") == "application/zip":
            notes.append(
                f"chrfm:files/{index}: select complete or opaque archive inventory"
            )
    license_id = _id(record.get("license"))
    rights = {n["@id"]: n for n in _rows(document, "chrfm:rightsStatements")}
    if isinstance(license_id, str) and license_id in rights:
        license_id = _id(rights[license_id].get("license"))
    if not isinstance(license_id, str) or not _clean(license_id):
        license_id = None
    root = _copy(record, RECORD_FIELDS, ids)
    # Scope is the edition. Source identifiers stay identifiable even if local
    # ids/entry points change under the new serialization.
    record_id = record.get("@id")
    if isinstance(record_id, str) and _clean(record_id):
        identifiers = root.get("identifier", [])
        if not isinstance(identifiers, list):
            identifiers = [identifiers]
        if record_id not in identifiers:
            identifiers.append(record_id)
        root["identifier"] = identifiers
    if record.get("chrfm:isLatestVersion") is not None:
        notes.append(
            "chrfm:record/chrfm:isLatestVersion: requires a dated repository observation"
        )
    entities = _project_entities(document, ids, notes)
    if document.get("chrfm:manifestRevision"):
        root["hdm:manifestRevision"] = document["chrfm:manifestRevision"]
    new = {
        "sourceFingerprint": _fingerprint(document),
        "files": files,
        "legacyMap": placements,
        "name": record.get("name"),
        "description": record.get("description"),
        "datePublished": record.get("datePublished"),
        "license": license_id,
        "metadata": {"root": root, "entities": entities},
        "review": notes,
    }
    for key in ("name", "description", "datePublished"):
        if not _clean(new[key]):
            new[key] = None
    return new


def _audit_rows(document):
    # All fields are recoverable from the unchanged, separately held input. The
    # audit preserves their exact JSON pointers and value fingerprints, not copies
    # of historical extensions/credentials in public output.
    results = []

    def visit(value, pointer):
        if isinstance(value, dict):
            for key, child in value.items():
                visit(child, pointer + "/" + key.replace("~", "~0").replace("/", "~1"))
        elif isinstance(value, list):
            for i, child in enumerate(value):
                visit(child, pointer + "/" + str(i))
        results.append({"pointer": pointer, "sha256": _fingerprint(value)})

    visit(document, "")
    return results


def intake(document):
    """Produce a private inventory, preservation audit and editable build plan."""
    plan = propose_plan(document)
    return {
        "sourceFingerprint": plan["sourceFingerprint"],
        "status": "review-required",
        "counts": {
            key: len(_rows(document, key)) for key in ("chrfm:files", *SECTIONS)
        },
        "audit": _audit_rows(document),
        "plan": plan,
    }


def _csv_rows(path):
    if Path(path).stat().st_size > 64 * 1024**2:
        raise ValueError("Legacy CSV exceeds the intake size limit.")
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(
            reader.fieldnames
        ):
            raise ValueError("CSV headers must be present and unique.")
        result = []
        for row in reader:
            if len(result) >= 100_000:
                raise ValueError("Legacy CSV exceeds the row limit.")
            if None in row:
                raise ValueError("CSV row contains more values than headers.")
            result.append({k: v for k, v in row.items() if v not in (None, "")})
    return result


def read_csv(record_csv, files_csv):
    """Read the legacy templates. Unknown columns remain private source evidence."""
    records = _csv_rows(record_csv)
    if len(records) != 1:
        raise ValueError("The record table must contain exactly one record row.")
    r = records[0]
    if not r.get("record_url"):
        raise ValueError("The record table requires record_url.")
    record = {"@id": r["record_url"]}
    for source, target in {
        "identifier": "identifier",
        "title": "name",
        "creator": "creator",
        "description": "description",
        "date_published": "datePublished",
        "record_version": "version",
        "record_license": "license",
        "version_status": "chrfm:versionStatus",
    }.items():
        if source in r:
            record[target] = r[source]
    doc = {
        "chrfm:specVersion": "1.1.0",
        "chrfm:profile": "mvm",
        "@id": r.get("manifest_id"),
        "chrfm:record": record,
        "chrfm:files": [],
        "intake:csvRecord": r,
    }
    if "version_sequence" in r:
        record["chrfm:versionSequence"] = int(r["version_sequence"])
    if "version_family_id" in r:
        doc["chrfm:versionFamily"] = {"@id": r["version_family_id"]}
        record["dcterms:isVersionOf"] = {"@id": r["version_family_id"]}
    for row in _csv_rows(files_csv):
        entry = {
            "@id": row.get("file_id"),
            "name": row.get("file_name"),
            "intake:csvRow": row,
        }
        for source, target in {
            "file_path": "chrfm:path",
            "content_url": "contentUrl",
            "encoding_format": "encodingFormat",
            "content_size": "contentSize",
            "description": "description",
            "license": "license",
        }.items():
            if source in row:
                entry[target] = row[source]
        if "roles" in row:
            entry["chrfm:roles"] = [
                s.strip() for s in re.split("[,;|]", row["roles"]) if s.strip()
            ]
        if "checksum_algorithm" in row or "checksum_value" in row:
            if not all(row.get(k) for k in ("checksum_algorithm", "checksum_value")):
                raise ValueError("Incomplete CSV checksum assertion.")
            entry["chrfm:hashes"] = [
                {
                    "chrfm:algorithm": row["checksum_algorithm"],
                    "chrfm:value": row["checksum_value"],
                }
            ]
        doc["chrfm:files"].append(entry)
    _shape(doc)
    return doc


def intake_csv(record_csv, files_csv):
    return intake(read_csv(record_csv, files_csv))


def migrate(document, package_dir, *, approved_plan):
    """Build and validate from author-reviewed facts and original payload bytes.

    Raw imports and review notes are never written to the public graph. This
    function writes neither the descriptor nor the review plan.
    """
    from .graph import validate_graph
    from .package import build_package, member_id

    _shape(document)
    if approved_plan.get("sourceFingerprint") != _fingerprint(document):
        raise ValueError("Approved plan does not match the retained legacy source.")
    if any(
        not isinstance(approved_plan.get(k), str) or not approved_plan[k].strip()
        for k in ("name", "description", "datePublished", "license")
    ):
        raise ValueError(
            "Supply the reviewed record name, description, publication date and license."
        )
    files = deepcopy(approved_plan["files"])
    mapping = approved_plan["legacyMap"]
    if {r["@id"] for r in document["chrfm:files"]} != set(mapping):
        raise ValueError("Every legacy file needs exactly one reviewed placement.")
    new_ids, mapped, claims = {}, set(), {}
    for item in document["chrfm:files"]:
        old = item["@id"]
        placement = mapping[old]
        if not isinstance(placement, dict) or not isinstance(placement.get("key"), str):
            raise ValueError("Unresolved legacy file placement.")
        key = safe_path(placement["key"], root=True)
        if key not in files:
            raise ValueError(
                "Legacy placement is missing from the reviewed package plan."
            )
        path = placement.get("memberPath")
        if path is not None:
            safe_path(path)
            if files[key].get("inventory") != "complete":
                raise ValueError(
                    "A migrated archive member requires complete container inventory."
                )
            option = files[key].setdefault("memberMetadata", {}).setdefault(path, {})
            new_id = option.get("id") or member_id(key, path)
        else:
            option = files[key]
            new_id = quote(key, safe="")
        if new_id in mapped:
            raise ValueError("Multiple legacy files map to one physical file.")
        mapped.add(new_id)
        new_ids[old] = new_id
        if not option.get("roles") or not option.get("mediaType"):
            raise ValueError("Each former file requires reviewed media type and roles.")
        known = {}
        for h in item.get("chrfm:hashes", []):
            algorithm = h["chrfm:algorithm"].lower().replace("-", "")
            value = h["chrfm:value"].lower()
            if algorithm in known and known[algorithm] != value:
                raise ValueError("Conflicting legacy checksum claims.")
            if algorithm in {"md5", "sha1", "sha256", "sha384", "sha512"}:
                known[algorithm] = value
        if known:
            option["hashes"] = [
                {"hdm:algorithm": a, "hdm:value": v}
                for a, v in sorted(known.items())
            ]
        claims[new_id] = (item, known)
    for key, option in files.items():
        if option.get("mediaType") == "application/zip" and option.get(
            "inventory"
        ) not in {"complete", "opaque"}:
            raise ValueError("Review archive inventory policy before conversion.")
    # The proposed metadata used preliminary root IDs; rebind those as well
    # if review chose a different container or filename. Ambiguous IDs abort.
    original_map = propose_plan(document)["legacyMap"]
    ids = dict(new_ids)
    for old, place in original_map.items():
        if place is not None:
            preliminary = quote(place["key"], safe="")
            if preliminary in ids and ids[preliminary] != new_ids[old]:
                raise ValueError(
                    "Legacy identity and physical filename overlap ambiguously."
                )
            ids[preliminary] = new_ids[old]
    metadata = _rewrite(approved_plan.get("metadata") or {}, ids)
    if not _clean(metadata):
        raise ValueError(
            "Reviewed graph metadata contains a session URL or nested context."
        )
    new = build_package(
        package_dir,
        files,
        name=approved_plan["name"],
        description=approved_plan["description"],
        date_published=approved_plan["datePublished"],
        license_id=approved_plan["license"],
        metadata=metadata,
    )
    nodes = {node["@id"]: node for node in new["@graph"]}
    for new_id, (item, known) in claims.items():
        n = nodes[new_id]
        if item.get("contentSize") is not None and int(item["contentSize"]) != int(
            n["contentSize"]
        ):
            raise ValueError("Legacy byte count disagrees with the physical payload.")
        if "sha256" in known and known["sha256"] != n["sha256"]:
            raise ValueError("Legacy SHA-256 disagrees with the physical payload.")
        rights = _id(item.get("license"))
        if isinstance(rights, str) and _clean(rights):
            if rights in nodes and "hdm:RightsStatement" in nodes[rights].get(
                "@type", []
            ):
                n["hdm:rightsStatement"] = {"@id": rights}
            elif rights.startswith(("https://", "http://")):
                n["license"] = {"@id": rights}
    validate_graph(new)
    return new
