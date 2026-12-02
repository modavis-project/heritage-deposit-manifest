"""Structural and RDF validation for the canonical HDM writer format."""

import json
import re
import unicodedata
from functools import lru_cache
from importlib.resources import files
from urllib.parse import urljoin, urlsplit

from jsonschema import Draft202012Validator

PROFILE = "https://modavis-project.github.io/heritage-deposit-manifest/1.0/"
VOCAB = "https://modavis-project.github.io/heritage-deposit-manifest/vocab/#"
BASE_CONTEXT = "https://w3id.org/ro/crate/1.3/context"
CONTEXT = PROFILE + "context.jsonld"
DEFAULT_BASE_IRI = "https://package.invalid/ro-crate-metadata.json"


def _read(name):
    return files("hdm").joinpath("resources", name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _schema_validator():
    checker = Draft202012Validator.FORMAT_CHECKER
    if not {"date", "date-time"} <= checker.checkers.keys():
        raise RuntimeError("Install jsonschema[format-nongpl] to validate calendar dates and timestamps")
    schema = json.loads(_read("schema.json"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=checker)


@lru_cache(maxsize=1)
def _contexts():
    return [json.loads(_read(name))["@context"] for name in ("ro-crate-1.3-context.jsonld", "context.jsonld")]


_ILLEGAL_IRI = re.compile(r'[\s<>"{}|\\^`]|%(?![0-9A-Fa-f]{2})')


@lru_cache(maxsize=1)
def _active_terms():
    terms = {key: value for ctx in _contexts() for key, value in ctx.items()}
    mapping = {key: definition if isinstance(definition, str) else definition.get("@id")
               for key, definition in terms.items() if isinstance(definition, (str, dict))}
    prefixes = {
        key: mapping[key] for key, value in terms.items()
        if (isinstance(value, str) and value.endswith(("/", "#")))
        or (isinstance(value, dict) and value.get("@prefix"))
    }
    return mapping, prefixes


def _expand_term(term):
    terms, prefixes = _active_terms()
    if term in terms:
        return terms[term]
    if term.startswith(("https://", "http://", "urn:")):
        return term
    prefix, separator, suffix = term.partition(":")
    if separator and suffix and prefix in prefixes:
        return prefixes[prefix] + suffix
    return None


@lru_cache(maxsize=1)
def _canonical_properties():
    names = (
        "about conformsTo license identifier url thumbnail name description datePublished creator "
        "isBasedOn hasPart isPartOf mainEntity mainEntityOfPage contentSize encodingFormat sha256 "
        "dct:requires dct:isVersionOf dct:replaces dct:isReplacedBy dct:hasVersion dct:accessRights "
        "prov:wasRevisionOf prov:specializationOf prov:wasAssociatedWith prov:used prov:generated"
    ).split()
    mapping = {_expand_term(name): name for name in names}
    mapping["http://www.w3.org/1999/02/22-rdf-syntax-ns#type"] = "@type"
    return mapping


def _document_base(base_iri):
    if base_iri is None:
        return DEFAULT_BASE_IRI
    if not isinstance(base_iri, str) or _ILLEGAL_IRI.search(base_iri):
        raise ValueError("Invalid manifest document base IRI")
    parsed = urlsplit(base_iri)
    if (parsed.scheme not in {"https", "http", "file"} or parsed.query or parsed.fragment
            or (parsed.scheme != "file" and not parsed.netloc)
            or not parsed.path.endswith("/ro-crate-metadata.json")):
        raise ValueError("Use the logical absolute document IRI ending in /ro-crate-metadata.json")
    return base_iri


def _resolved_id(value, base):
    if (not isinstance(value, str) or not value or _ILLEGAL_IRI.search(value)
            or any(unicodedata.category(c) in {"Cc", "Cs"} for c in value)):
        raise ValueError(f"Invalid IRI reference {value!r}")
    _, prefixes = _active_terms()
    prefix, colon, _ = value.partition(":")
    if (colon and prefix in prefixes) or value.startswith(("_:", "//")):
        raise ValueError(f"Use an absolute IRI, package file ID or local fragment for {value!r}")
    parts = urlsplit(value)
    if parts.scheme in {"http", "https"} and not parts.netloc:
        raise ValueError(f"HTTP(S) entity IRI requires an authority: {value!r}")
    if parts.scheme and any(part in {".", ".."} for part in parts.path.split("/")):
        raise ValueError(f"Absolute entity IRI contains dot segments: {value!r}")
    if value.startswith("#") and len(value) == 1:
        raise ValueError("Empty local fragment identifier")
    return urljoin(base, value)


def _check_jsonld_terms(doc, base):
    # Check the writer's identities before compact names are lost in RDF.
    identifiers = {}
    for entry in doc["@graph"]:
        source = entry["@id"]
        resolved = _resolved_id(source, base)
        if resolved in identifiers:
            raise ValueError(f"Duplicate entity ID after IRI resolution: {source!r}")
        identifiers[resolved] = source

    vocabulary = "http://schema.org/"
    canonical_types = {
        vocabulary + "MediaObject": "File",
        vocabulary + "Dataset": "Dataset",
        VOCAB + "Representation": "hdm:Representation",
        VOCAB + "ArchiveMember": "hdm:ArchiveMember",
        VOCAB + "SignatureObservation": "hdm:SignatureObservation",
        VOCAB + "RightsStatement": "hdm:RightsStatement",
    }
    canonical_properties = _canonical_properties()
    pending = list(doc["@graph"])
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            properties = set()
            for key, value in node.items():
                if key.startswith("@"):
                    if key not in {"@id", "@type"}:
                        raise ValueError(f"{key} is not allowed inside the canonical graph")
                    if key == "@id":
                        resolved = _resolved_id(value, base)
                        canonical = identifiers.get(resolved)
                        if canonical is not None and canonical != value:
                            raise ValueError(f"Reference {value!r} aliases {canonical!r}")
                        if canonical is None and (not urlsplit(value).scheme or resolved.startswith(base + "#")):
                            raise ValueError(f"Unresolved local graph reference {value!r}")
                    if key == "@type":
                        values = value if isinstance(value, list) else [value]
                        for typ in values:
                            iri = _expand_term(typ) if isinstance(typ, str) else None
                            if not iri:
                                raise ValueError(f"Unknown JSON-LD type in {value!r}")
                            if iri in canonical_types and typ != canonical_types[iri]:
                                raise ValueError(f"Use canonical type {canonical_types[iri]!r} for {typ!r}")
                            if typ == "Dataset" and node.get("@id") != "./" and not str(node.get("@id", "")).startswith("#"):
                                raise ValueError("A contextual Dataset requires a fragment identifier")
                else:
                    iri = _expand_term(key)
                    if not iri:
                        raise ValueError(f"Property {key!r} has no term in the pinned contexts")
                    canonical = ("hdm:" + iri[len(VOCAB):] if iri.startswith(VOCAB)
                                 else canonical_properties.get(iri))
                    if canonical is not None and key != canonical:
                        raise ValueError(f"Use canonical property {canonical!r} for {key!r}")
                    if iri in properties:
                        raise ValueError(f"Multiple spellings of property {iri!r} on a node")
                    properties.add(iri)
                if key in {"hdm:roles", "hdm:representationType", "hdm:changeType"}:
                    for code in value if isinstance(value, list) else [value]:
                        if not isinstance(code, str):
                            raise ValueError(f"Expected a string code for {key}")
                        if ":" in code and not _expand_term(code):
                            raise ValueError(f"Code {code!r} has an undeclared prefix")
                if isinstance(value, (dict, list)):
                    pending.append(value)


def validate_structure(doc, *, base_iri=None):
    """Raise ValueError on a noncanonical document; does not open any payload."""
    error = next(_schema_validator().iter_errors(doc), None)
    if error is not None:
        raise ValueError(f"{error.json_path}: {error.message}")
    _check_jsonld_terms(doc, _document_base(base_iri))


def validate_shacl(doc, *, base_iri=None):
    """Run structural and SHACL checks with packaged contexts and a fixed base."""
    base = _document_base(base_iri)
    validate_structure(doc, base_iri=base)
    try:
        from pyshacl import validate
        from rdflib import Graph
    except ImportError as exc:
        raise ValueError("Install pyshacl and rdflib to run SHACL validation") from exc

    # These are the only contexts the wire schema permits. Replacing their
    # references with local definitions leaves their expanded terms unchanged.
    local_doc = {**doc, "@context": _contexts()}
    graph = Graph()
    graph.parse(data=json.dumps(local_doc), format="json-ld", publicID=base)
    shapes = Graph().parse(data=_read("shapes.ttl"), format="turtle")
    conforms, _, report = validate(graph, shacl_graph=shapes, inference="none", do_owl_imports=False)
    if not conforms:
        raise ValueError(str(report))
