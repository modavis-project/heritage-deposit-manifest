"""Domain checks for the synthetic multiresolution mesh and RDF archive example."""

import json
from pathlib import Path
from shutil import copyfile

from pyshacl import validate
from rdflib import Graph, URIRef
from rdflib.compare import isomorphic

from hdm.package import extract_asset, read_manifest, verify_package, write_manifest

DEPOSIT = Path(__file__).resolve().parents[1] / "examples/media/model-graphs"
MANIFEST = DEPOSIT / "ro-crate-metadata.json"
VOCABULARY = "http://rdfs.org/ns/void#vocabulary"


def graph_nodes(doc):
    return {entry["@id"]: entry for entry in doc["@graph"]}


def extract(tmp_path, identifier):
    target = tmp_path / identifier[1:]
    extract_asset(DEPOSIT, identifier, target)
    return target.read_bytes()


def terms(rendition, nodes):
    return {
        nodes[item["@id"]]["propertyID"]: nodes[item["@id"]]["value"]
        for item in rendition["additionalProperty"]
    }


def test_select_model_and_serialization_then_validate_exact_members(tmp_path):
    doc = read_manifest(MANIFEST)
    nodes = graph_nodes(doc)
    rdf_renditions = [
        node
        for node in nodes.values()
        if node.get("hdm:representationType") == "rdf-description"
    ]
    graphs, shapes = {}, {}
    for rendition in rdf_renditions:
        entry = nodes[rendition["mainEntity"]["@id"]]
        profile = nodes[entry["conformsTo"]["@id"]]
        assert rendition["about"]["@id"] == "https://example.org/study/relief"
        syntax = {"text/turtle": "turtle", "application/ld+json": "json-ld"}[
            entry["encodingFormat"]
        ]
        graphs[rendition["@id"]] = Graph().parse(
            data=extract(tmp_path, entry["@id"]), format=syntax
        )
        shape_id = profile["hasPart"][0]["@id"]
        assert {"@id": shape_id} in rendition["hasPart"]
        if shape_id not in shapes:
            shapes[shape_id] = Graph().parse(
                data=extract(tmp_path, shape_id), format="turtle"
            )
        conforms, _, _ = validate(
            graphs[rendition["@id"]], shacl_graph=shapes[shape_id]
        )
        assert conforms
        assert entry["hdm:memberPath"].rsplit("/", 1)[-1] in (
            "record.ttl",
            "record.jsonld",
        )
        assert entry["isPartOf"]["@id"] == "relief%20study.zip"
    assert len(shapes) == 2 and len(graphs) == 3
    assert isomorphic(graphs["#crm-turtle"], graphs["#crm-jsonld"])
    assert not isomorphic(graphs["#crm-turtle"], graphs["#edm-turtle"])
    for view, wrong_shapes in (
        ("#crm-turtle", "#edm-constraints"),
        ("#edm-turtle", "#crm-constraints"),
    ):
        assert not validate(graphs[view], shacl_graph=shapes[wrong_shapes])[0]
    for view, namespace in [
        ("#edm-turtle", "http://www.europeana.eu/schemas/edm/"),
        ("#crm-jsonld", "http://www.cidoc-crm.org/cidoc-crm/"),
    ]:
        assert any(
            nodes[ref["@id"]]["propertyID"] == VOCABULARY
            and nodes[ref["@id"]]["value"] == {"@id": namespace}
            for ref in nodes[view]["additionalProperty"]
        )
        assert any(
            str(term).startswith(namespace)
            for triple in graphs[view]
            for term in triple
            if isinstance(term, URIRef)
        )


def read_triangles(data):
    vertices, faces = [], []
    for line in data.decode().splitlines():
        if line.startswith("v "):
            vertices.append(tuple(map(int, line.split()[1:])))
        elif line.startswith("f "):
            face = tuple(map(int, line.split()[1:]))
            assert len(face) == len(set(face)) == 3
            assert all(1 <= i <= len(vertices) for i in face)
            faces.append(face)
    return vertices, faces


def test_mesh_levels_and_units_match_the_selected_geometry(tmp_path):
    nodes = graph_nodes(read_manifest(MANIFEST))
    frame = json.loads(extract(tmp_path, "#frame"))
    assert frame["units"] == "millimetre" and frame["georeferenced"] is False
    for level, count, peak in (("coarse", 2, 0), ("fine", 8, 20)):
        view = nodes[f"#{level}-surface"]
        metric = terms(view, nodes)
        entry = nodes[view["mainEntity"]["@id"]]
        assert view["hdm:representationType"] == "3d-surface"
        assert view["about"]["@id"] == "https://example.org/study/relief"
        assert entry["encodingFormat"] == "model/obj"
        assert entry["dct:requires"] == [{"@id": "#frame"}]
        vertices, faces = read_triangles(extract(tmp_path, entry["@id"]))
        assert metric["https://example.org/survey/properties/mesh-level"] == level
        assert (
            metric["https://example.org/survey/properties/triangle-count"]
            == len(faces)
            == count
        )
        assert [max(v[i] for v in vertices) for i in range(3)] == [100, 100, peak]
    assert nodes["#coarse-surface"]["prov:wasDerivedFrom"] == {"@id": "#fine-surface"}
    assert nodes["#coarse-surface-file"]["prov:wasDerivedFrom"] == {
        "@id": "#fine-surface-file"
    }


def test_correct_file_digests_do_not_authenticate_domain_claims(tmp_path):
    # Rebuild a structurally valid but incorrect triangle-count declaration. File bytes still match.
    doc = read_manifest(MANIFEST)
    graph_nodes(doc)["#coarse-surface-triangles"]["value"] = 8
    package = tmp_path / "edition"
    package.mkdir()
    copyfile(DEPOSIT / "relief study.zip", package / "relief study.zip")
    write_manifest(package, doc)
    verify_package(package)
    target = tmp_path / "coarse.obj"
    extract_asset(package, "#coarse-surface-file", target)
    vertices, faces = read_triangles(target.read_bytes())
    assert (
        vertices
        and len(faces) != graph_nodes(doc)["#coarse-surface-triangles"]["value"]
    )


def test_packaged_glb_contains_two_native_node_levels(tmp_path):
    import struct
    import subprocess
    import sys

    target = tmp_path / "verified.glb"
    command = DEPOSIT.parents[2] / "tools/check_embedded_mesh_levels.py"
    receipt = json.loads(subprocess.check_output([sys.executable, command, target]))
    blob = target.read_bytes()
    assert receipt["physicalFiles"] == 1 and receipt["archiveMembers"] == 0
    assert receipt["entry"] == "relief.glb"
    assert struct.unpack_from("<4sII", blob) == (b"glTF", 2, len(blob))
    size, kind = struct.unpack_from("<I4s", blob, 12)
    assert kind == b"JSON"
    meta = json.loads(blob[20 : 20 + size])
    assert meta["extensionsUsed"] == ["MSFT_lod"]
    root = meta["scenes"][meta["scene"]]["nodes"][0]
    levels = [root, *meta["nodes"][root]["extensions"]["MSFT_lod"]["ids"]]
    bin_size, bin_type = struct.unpack_from("<I4s", blob, 20 + size)
    binary = blob[28 + size :]
    assert bin_type == b"BIN\0" and len(binary) == bin_size
    for node, triangles in zip(levels, (8, 2), strict=True):
        mesh = meta["meshes"][meta["nodes"][node]["mesh"]]
        primitive = mesh["primitives"][0]
        acc = meta["accessors"][primitive["indices"]]
        view = meta["bufferViews"][acc["bufferView"]]
        indices = struct.unpack_from(
            "<" + "H" * acc["count"], binary, view["byteOffset"]
        )
        assert len(indices) // 3 == triangles
        positions = meta["accessors"][primitive["attributes"]["POSITION"]]
        assert max(indices) < positions["count"]
