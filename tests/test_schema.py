"""Conformance vectors for the canonical JSON and RDF forms."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from hdm.schema import BASE_CONTEXT, CONTEXT, PROFILE, validate_shacl, validate_structure


def ref(identifier):
    return {"@id": identifier}


def package():
    descriptor = {"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
                  "about": ref("./"), "conformsTo": ref("https://w3id.org/ro/crate/1.3")}
    root = {"@id": "./", "@type": "Dataset", "name": "Field recording", "description": "Two-channel field take.",
            "datePublished": "2024-02-29", "license": ref("#conditions"), "hasPart": [ref("recording.wav")],
            "mainEntity": ref("#rendition"), "conformsTo": ref(PROFILE)}
    asset = {"@id": "recording.wav", "@type": "File", "name": "Field take", "encodingFormat": "audio/wav",
             "sha256": "a" * 64, "contentSize": "0", "hdm:roles": ["capture", "source"]}
    rep = {"@id": "#rendition", "@type": ["CreativeWork", "hdm:Representation"], "about": ref("#take"),
           "name": "Stereo recording", "mainEntity": ref("recording.wav"), "hasPart": [ref("recording.wav")],
           "hdm:representationType": "audio-master"}
    return {"@context": [BASE_CONTEXT, CONTEXT], "@graph": [
        descriptor, root, asset, rep, {"@id": "#take", "@type": "Event", "name": "Take 1"},
        {"@id": "#conditions", "@type": "CreativeWork", "name": "Permission terms"},
        {"@id": PROFILE, "@type": ["CreativeWork", "Profile"], "name": "HDM"}]}


@pytest.mark.parametrize("value", ["not-a-date", "2023-02-29", "2025-03-01T12:15:00", "2026-03-01T25:00:00Z"])
def test_assert_calendar_and_timezone(value):
    doc = package()
    doc["@graph"][1]["datePublished"] = value
    with pytest.raises(ValueError):
        validate_structure(doc)


@pytest.mark.parametrize("field,value", [
    ("@context", "https://unexpected.invalid/context"), ("@base", "https://unexpected.invalid/"),
    ("unknownProperty", "lost on expansion"), ("schema:sha256", "b"*64), ("@type", "schema:MediaObject")
])
def test_reject_context_redefinition_and_conflicting_aliases(field, value):
    doc = package()
    doc["@graph"][2][field] = value
    with pytest.raises(ValueError):
        validate_structure(doc)


def test_typed_references_and_supplementary_hashes():
    doc = package()
    doc["@graph"][2]["hdm:hashes"] = [{"hdm:algorithm": "md5", "hdm:value": "0" * 32}]
    doc["@graph"][2]["prov:wasRevisionOf"] = ref("https://example.org/v1/recording.wav")
    doc["@graph"][3]["hdm:representationType"] = "3d-access"
    validate_structure(doc)
    doc["@graph"][2]["prov:wasRevisionOf"] = "#older"
    with pytest.raises(ValueError):
        validate_structure(doc)


def test_offline_expansion_placement_and_relationships():
    pytest.importorskip("pyshacl")
    doc = package()
    with patch("socket.socket.connect", side_effect=AssertionError("unexpected outbound connection")):
        validate_shacl(doc)
        doc["@graph"][3]["hasPart"] = [ref("#take")]
        with pytest.raises(ValueError, match="entry file"):
            validate_shacl(doc)


def test_moved_manifest_cannot_rebind_the_profile():
    doc = package()
    doc["@context"] = [BASE_CONTEXT, {"hdm": "https://wrong.invalid/"}]
    with pytest.raises(ValueError):
        validate_structure(doc)


def test_pinned_upstream_context_and_profile_artifacts():
    from importlib.resources import files
    from rdflib import Graph, Namespace, RDF
    resources = files("hdm").joinpath("resources")
    raw = resources.joinpath("ro-crate-1.3-context.jsonld").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "5a3df1a43185501db4d45cdde5a478c57eeb1d673eedfe400488fc4c4b21dd91"
    base = Path(__file__).resolve().parents[1]
    definition = json.loads((base/"docs/1.0/ro-crate-metadata.json").read_text())
    root = next(n for n in definition["@graph"] if n["@id"] == PROFILE)
    assert root["isProfileOf"] == ref("https://w3id.org/ro/crate/1.3")
    assert ref("index.html") in root["hasPart"]
    vocab = Graph().parse(data=resources.joinpath("vocab.ttl").read_text(), format="turtle")
    ns = Namespace("https://modavis-project.github.io/heritage-deposit-manifest/vocab/#")
    assert (ns.memberPath, RDF.type, RDF.Property) in vocab


def test_profile_license_scopes_and_attribution():
    from importlib.resources import files
    from rdflib import Graph, Literal, Namespace, URIRef
    from rdflib.namespace import DCTERMS

    resources = files("hdm").joinpath("resources")
    root = Path(__file__).resolve().parents[1]
    profile = json.loads((root / "docs/1.0/ro-crate-metadata.json").read_text())
    profile["@context"] = json.loads(resources.joinpath("ro-crate-1.3-context.jsonld").read_text())["@context"]
    descriptor = PROFILE + "ro-crate-metadata.json"
    graph = Graph().parse(data=json.dumps(profile), format="json-ld", publicID=descriptor)
    graph.parse(data=resources.joinpath("collection-index-profile.jsonld").read_text(), format="json-ld")
    graph.parse(data=resources.joinpath("vocab.ttl").read_text(), format="turtle")
    schema = Namespace("http://schema.org/")
    site = PROFILE.removesuffix("1.0/")
    collection = site + "collection-index/1.0/"
    apache = URIRef("https://www.apache.org/licenses/LICENSE-2.0")
    cc_by = URIRef("https://creativecommons.org/licenses/by/4.0/")

    profile_terms = URIRef(descriptor + "#project-terms")
    assert set(graph.objects(URIRef(PROFILE), schema.license)) == {profile_terms}
    assert (URIRef(collection), DCTERMS.rights, profile_terms) in graph
    assert set(graph.objects(profile_terms, schema.mentions)) == {apache, cc_by}
    assert (apache, schema.identifier, Literal("Apache-2.0")) in graph
    assert (cc_by, schema.identifier, Literal("CC-BY-4.0")) in graph
    for path, license_url in {
        descriptor: apache,
        PROFILE + "index.html": cc_by,
        PROFILE + "SPECIFICATION.md": cc_by,
        PROFILE + "schema.json": apache,
        PROFILE + "shapes.ttl": apache,
        PROFILE + "context.jsonld": apache,
        site + "vocab/vocab.ttl": apache,
    }.items():
        assert set(graph.objects(URIRef(path), schema.license)) == {license_url}
    for path, license_url in {
        collection + "SPECIFICATION.md": cc_by,
        collection + "collection-index.schema.json": apache,
        collection + "profile.jsonld": apache,
        site + "vocab/": apache,
    }.items():
        assert set(graph.objects(URIRef(path), DCTERMS.license)) == {license_url}

    author = graph.value(URIRef(PROFILE), schema.creator, any=False)
    assert author == URIRef(descriptor + "#dominik-ukolov")
    assert (author, schema.name, Literal("Dominik Ukolov")) in graph
    affiliation = graph.value(author, schema.affiliation, any=False)
    assert affiliation is not None
    assert (affiliation, schema.name, Literal("Digital Humanities, Friedrich-Schiller-University Jena")) in graph
    for resource in [collection, site + "vocab/"]:
        assert (URIRef(resource), DCTERMS.creator, author) in graph


def test_presentation_page_is_distinct_from_the_deposited_entry():
    pytest.importorskip("pyshacl")
    doc = package()
    viewer = "https://museum.example/recordings/47/stereo"
    rendition = doc["@graph"][3]
    rendition["mainEntityOfPage"] = ref(viewer)
    doc["@graph"].append({"@id": viewer, "@type": "WebPage", "name": "Listen to the stereo take"})
    validate_shacl(doc)
    assert rendition["mainEntity"] == ref("recording.wav")
    doc["@graph"][-1]["@type"] = "Service"
    with pytest.raises(ValueError, match="WebPage"):
        validate_shacl(doc)
    rendition["mainEntityOfPage"] = ref("recording.wav")
    with pytest.raises(ValueError):
        validate_structure(doc)


def test_expanded_identifiers_and_canonical_properties():
    from hdm.graph import validate_graph

    base = "https://museum.example/releases/take/ro-crate-metadata.json"
    doc = package()
    validate_graph(doc, base_iri=base)
    doc["@graph"].append({"@id": base + "#take", "@type": "Thing", "name": "Duplicate"})
    with pytest.raises(ValueError, match="Duplicate entity ID after IRI resolution"):
        validate_graph(doc, base_iri=base)
    doc["@graph"].pop()
    doc["@graph"][3]["about"] = ref(base + "#take")
    with pytest.raises(ValueError, match="aliases"):
        validate_graph(doc, base_iri=base)
    doc["@graph"][3]["about"] = ref("#take")
    doc["@graph"].append({"@id": "hdm:Representation", "@type": "Thing", "name": "Not an absolute IRI"})
    with pytest.raises(ValueError, match="absolute IRI"):
        validate_graph(doc)
    doc["@graph"].pop()
    doc["@graph"][2]["http://purl.org/dc/terms/requires"] = [ref("#take")]
    with pytest.raises(ValueError, match="canonical property 'dct:requires'"):
        validate_graph(doc)


def test_same_document_unknown_fragment_is_not_external():
    from hdm.graph import validate_graph

    base = "https://museum.example/ro-crate-metadata.json"
    doc = package()
    doc["@graph"][2]["prov:wasRevisionOf"] = ref(base + "#absent")
    with pytest.raises(ValueError, match="Unresolved local graph reference"):
        validate_graph(doc, base_iri=base)
