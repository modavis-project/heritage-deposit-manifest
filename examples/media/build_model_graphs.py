"""Reproduce the geometry and semantic crosswalk deposit using synthetic inputs."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from hdm.package import build_package, verify_package, write_manifest

DESTINATION = Path(__file__).resolve().parent / "model-graphs"
CARRIER = "relief study.zip"
BASE = "https://example.org/study/"
TEACHING_LICENSE = "https://creativecommons.org/licenses/by/4.0/"
TEACHING_CREDIT = (
    "Original teaching materials by Dominik Ukolov, Digital Humanities, "
    "Friedrich-Schiller-University Jena."
)
SUBJECT = BASE + "relief"
CRM = "http://www.cidoc-crm.org/cidoc-crm/"
EDM = "http://www.europeana.eu/schemas/edm/"
ORE = "http://www.openarchives.org/ore/terms/"
DC = "http://purl.org/dc/elements/1.1/"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
VOCABULARY = "http://rdfs.org/ns/void#vocabulary"
LEVEL = "https://example.org/survey/properties/mesh-level"
TRIANGLES = "https://example.org/survey/properties/triangle-count"
PROFILES = {
    k: "https://example.org/profiles/relief-" + k + "/1" for k in ("crm", "edm")
}


def ref(identifier):
    return {"@id": identifier}


def json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def surface(grid):
    """Emit a single-sided surface; coarse sampling omits the raised centre point."""
    lines = ["# Synthetic relief in local millimetres"]
    for y in grid:
        for x in grid:
            height = 20 if (x, y) == (50, 50) else 0
            lines.append(f"v {x} {y} {height}")
    n = len(grid)
    for y in range(n - 1):
        for x in range(n - 1):
            a = 1 + x + n * y
            lines.extend([f"f {a} {a + 1} {a + n + 1}", f"f {a} {a + n + 1} {a + n}"])
    return ("\n".join(lines) + "\n").encode()


def graph_files():
    prefixes = f"""@prefix item: <{BASE}> .
@prefix crm: <{CRM}> .
@prefix edm: <{EDM}> .
@prefix ore: <{ORE}> .
@prefix dc: <{DC}> .
@prefix rdfs: <{RDFS}> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
"""
    crm = """item:relief a crm:E22_Human-Made_Object ;
    rdfs:label "Relief tile"@en ;
    crm:P1_is_identified_by item:identifier .
item:identifier a crm:E42_Identifier ; rdfs:label "R-01" .
item:production a crm:E12_Production ; crm:P108_has_produced item:relief .
"""
    jsonld = {
        "@context": {"crm": CRM, "rdfs": RDFS, "item": BASE},
        "@graph": [
            {
                "@id": "item:relief",
                "@type": "crm:E22_Human-Made_Object",
                "rdfs:label": {"@value": "Relief tile", "@language": "en"},
                "crm:P1_is_identified_by": ref("item:identifier"),
            },
            {
                "@id": "item:identifier",
                "@type": "crm:E42_Identifier",
                "rdfs:label": "R-01",
            },
            {
                "@id": "item:production",
                "@type": "crm:E12_Production",
                "crm:P108_has_produced": ref("item:relief"),
            },
        ],
    }
    edm = """item:relief a edm:ProvidedCHO ; dc:title "Relief tile"@en ; dc:identifier "R-01" .
item:aggregation a ore:Aggregation ; edm:aggregatedCHO item:relief ;
    edm:isShownBy item:mesh .
item:mesh a edm:WebResource ; dc:format "model/obj" .
"""
    crm_shapes = """item:CRMShape a sh:NodeShape ; sh:targetNode item:relief ;
    sh:class crm:E22_Human-Made_Object ;
    sh:property [ sh:path crm:P1_is_identified_by ; sh:minCount 1 ; sh:class crm:E42_Identifier ] .
item:ProductionShape a sh:NodeShape ; sh:targetNode item:production ;
    sh:class crm:E12_Production ; sh:property [ sh:path crm:P108_has_produced ; sh:hasValue item:relief ] .
"""
    edm_shapes = """item:EDMShape a sh:NodeShape ; sh:targetNode item:relief ; sh:class edm:ProvidedCHO ;
    sh:property [ sh:path dc:title ; sh:minCount 1 ] .
item:AggregationShape a sh:NodeShape ; sh:targetNode item:aggregation ; sh:class ore:Aggregation ;
    sh:property [ sh:path edm:aggregatedCHO ; sh:hasValue item:relief ] ;
    sh:property [ sh:path edm:isShownBy ; sh:minCount 1 ; sh:class edm:WebResource ] .
"""
    return {
        "graphs/crm/record.ttl": (prefixes + crm).encode(),
        "graphs/crm/record.jsonld": json_bytes(jsonld),
        "graphs/edm/record.ttl": (prefixes + edm).encode(),
        "profiles/crm/check.ttl": (prefixes + crm_shapes).encode(),
        "profiles/edm/check.ttl": (prefixes + edm_shapes).encode(),
    }


def rendition(view_id, title, kind, entry, parts, **annotations):
    return {
        "@id": view_id,
        "@type": ["CreativeWork", "hdm:Representation"],
        "name": title,
        "hdm:representationType": kind,
        "about": ref(SUBJECT),
        "mainEntity": ref(entry),
        "hasPart": [ref(k) for k in parts],
        **annotations,
    }


def build(stage):
    frame = {
        "name": "Synthetic relief tile frame",
        "units": "millimetre",
        "axes": {"x": "right", "y": "away", "z": "up"},
        "handedness": "right",
        "origin": "south-west base corner",
        "georeferenced": False,
    }
    payload = graph_files()
    payload["geometry/frame.json"] = json_bytes(frame)
    metadata = {
        "geometry/frame.json": {
            "id": "#frame",
            "mediaType": "application/json",
            "roles": ["documentation"],
        }
    }
    terms = {
        "@id": TEACHING_LICENSE,
        "@type": "CreativeWork",
        "name": "Creative Commons Attribution 4.0 International",
        "description": "Applies to the original synthetic graphs and geometry in this teaching deposit.",
    }
    entities = [
        terms,
        {"@id": SUBJECT, "@type": "Thing", "name": "Synthetic relief tile"},
    ]
    for level, grid in (("fine", (0, 50, 100)), ("coarse", (0, 100))):
        path = f"geometry/{level}/model.obj"
        payload[path] = surface(grid)
        view = f"#{level}-surface"
        entry = view + "-file"
        derived = (
            {"prov:wasDerivedFrom": ref("#fine-surface-file")}
            if level == "coarse"
            else {}
        )
        metadata[path] = {
            "id": entry,
            "name": f"{level.title()} relief mesh",
            "mediaType": "model/obj",
            "roles": ["geometry", "derivative" if derived else "source"],
            "requires": ["#frame"],
            "annotations": derived,
        }
        entities.extend(
            [
                {
                    "@id": view + "-level",
                    "@type": "PropertyValue",
                    "name": "Relief survey mesh level",
                    "propertyID": LEVEL,
                    "value": level,
                },
                {
                    "@id": view + "-triangles",
                    "@type": "PropertyValue",
                    "name": "Triangle count",
                    "propertyID": TRIANGLES,
                    "value": 2 * (len(grid) - 1) ** 2,
                    "unitText": "triangles",
                },
                rendition(
                    view,
                    f"{level.title()} relief surface",
                    "3d-surface",
                    entry,
                    [entry, "#frame"],
                    additionalProperty=[ref(view + "-level"), ref(view + "-triangles")],
                    **(
                        {"prov:wasDerivedFrom": ref("#fine-surface")}
                        if derived
                        else {"identifier": BASE + "mesh"}
                    ),
                ),
            ]
        )
    vocabularies = {
        "crm": CRM,
        "rdfs": RDFS.removesuffix("#"),
        "edm": EDM,
        "ore": ORE,
        "dc": DC,
    }
    for prefix, namespace in vocabularies.items():
        entities.append(
            {
                "@id": f"#vocabulary-{prefix}",
                "@type": "PropertyValue",
                "name": f"{prefix.upper()} vocabulary",
                "propertyID": VOCABULARY,
                "value": ref(namespace),
            }
        )
    for model, mime, filename, syntax in (
        ("crm", "text/turtle", "record.ttl", "turtle"),
        ("crm", "application/ld+json", "record.jsonld", "jsonld"),
        ("edm", "text/turtle", "record.ttl", "turtle"),
    ):
        view = f"#{model}-{syntax}"
        entry = view + "-file"
        vocabularies_used = ("crm", "rdfs") if model == "crm" else ("edm", "ore", "dc")
        metadata[f"graphs/{model}/{filename}"] = {
            "id": entry,
            "mediaType": mime,
            "roles": ["metadata"],
            "annotations": {"conformsTo": ref(PROFILES[model])},
        }
        shape = f"#{model}-constraints"
        entities.append(
            rendition(
                view,
                f"{model.upper()} record in {syntax}",
                "rdf-description",
                entry,
                [entry, shape],
                additionalProperty=[ref(f"#vocabulary-{v}") for v in vocabularies_used],
            )
        )
    for model, profile in PROFILES.items():
        shape = f"#{model}-constraints"
        metadata[f"profiles/{model}/check.ttl"] = {
            "id": shape,
            "name": f"{model.upper()} study constraints",
            "mediaType": "text/turtle",
            "roles": ["documentation", "validation-shapes"],
        }
        entities.append(
            {
                "@id": profile,
                "@type": ["CreativeWork", "Profile"],
                "name": f"Relief study {model.upper()} application profile, edition 1",
                "version": "1",
                "hasPart": [ref(shape)],
                "description": "The deposited SHACL graph defines this fixture's application constraints.",
            }
        )
    with ZipFile(stage / CARRIER, "x") as archive:
        for path, data in sorted(payload.items()):
            info = ZipInfo(path, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_STORED)
    plan = {
        CARRIER: {
            "roles": ["source-package"],
            "mediaType": "application/zip",
            "inventory": "complete",
            "memberMetadata": metadata,
        }
    }
    doc = build_package(
        stage,
        plan,
        name="Relief tile geometry and catalogue graphs",
        description="Two levels of mesh detail for a synthetic tile and three RDF descriptions of the same subject.",
        date_published="2026-12-02",
        license_id=TEACHING_LICENSE,
        metadata={
            "root": {"mainEntity": ref("#fine-surface"), "creditText": TEACHING_CREDIT},
            "entities": entities,
        },
    )
    write_manifest(stage, doc)
    verify_package(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare generated bytes with the checked-in deposit.",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work)
        build(stage)
        if args.check:
            generated = {p.name: p.read_bytes() for p in stage.iterdir()}
            saved = {p.name: p.read_bytes() for p in DESTINATION.iterdir()}
            if saved != generated:
                raise SystemExit(
                    "Generated relief deposit differs from the checked-in deposit."
                )
        else:
            DESTINATION.mkdir(exist_ok=True)
            for file in stage.iterdir():
                shutil.copyfile(file, DESTINATION / file.name)
    print("Relief tile deposit verified.")


if __name__ == "__main__":
    main()
