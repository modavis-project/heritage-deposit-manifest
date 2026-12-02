# Multiple RDF descriptions and levels of 3D detail

A curator can select the EDM description of a tile even when its archive also contains a CIDOC CRM description with the same filename and media type. A researcher can select a geometric rendition by an explicitly declared level and triangle count even when both meshes have the same OBJ media type. The synthetic relief study exercises both selections in a single ZIP. Its root identifies one subject and five renditions. The complete inventory covers all eight regular members.

## Three semantic descriptions in one archive

All three descriptions use the subject IRI `https://example.org/study/relief`. The two CRM serializations describe the object, its identifier and production. The EDM rendition describes the supplied heritage object, its web resource, and the aggregation that relates them. Its example web-resource IRI is the identifier of the fine-mesh rendition. The example.org IRIs identify synthetic entities. Local retrieval starts from the actual member in the manifest. [CIDOC CRM 7.1.3 classes and properties](https://cidoc-crm.org/html/cidoc_crm_v7.1.3.html) · [Europeana core classes](https://europeana.atlassian.net/wiki/spaces/EF/pages/987758622/EDM+Core+classes)

| Selection | Exact member in `relief study.zip` | Serialization | Retrieved result |
| --- | --- | --- | --- |
| `#crm-turtle` | `graphs/crm/record.ttl` | `text/turtle` | 613 bytes, 7 triples |
| `#crm-jsonld` | `graphs/crm/record.jsonld` | `application/ld+json` | 698 bytes, 7 triples |
| `#edm-turtle` | `graphs/edm/record.ttl` | `text/turtle` | 593 bytes, 8 triples |

Each graph rendition links to `PropertyValue` nodes through `additionalProperty`. A `propertyID` of `http://rdfs.org/ns/void#vocabulary` identifies the meaning of the field. Its `value` points to the vocabulary IRI through `@id`. This arrangement uses terms already mapped by the profile’s pinned RO-Crate contexts. Writing the raw VoID predicate as a JSON key passed local JSON-LD/SHACL checks but failed the upstream RO-Crate compact-key requirement. The shipped PropertyValue form passed all applicable upstream required checks. A domain export can emit the direct VoID relationship. The entry File's `conformsTo` points to the specific local application profile asserted for that serialization. Each profile is a described entity with a version and a `hasPart` link to its deposited SHACL constraints. A client can therefore select by vocabulary, profile and MIME type independently. DCAT 3 likewise distinguishes a distribution’s conformance target and its media type. These profiles test small, stated constraints for this particular study. An actual Europeana ingest or CIDOC CRM application profile needs its own validation and rights evidence. [VoID vocabulary declarations](https://www.w3.org/TR/void/#vocabularies) · [DCAT distribution conformance](https://www.w3.org/TR/vocab-dcat-3/#Property:distribution_conforms_to) · [SHACL](https://www.w3.org/TR/shacl/)

The package test extracted the three members by ID and parsed their bytes with RDFLib. The CRM graphs were isomorphic despite their different serializations and SHA-256 values. The EDM graph described the same subject through different statements. Each graph passed its declared shapes. Applying the CRM shapes to the EDM graph, or the EDM shapes to the CRM graph, failed. Both shape sets explicitly target the fixture's subject IRI, so an unrelated graph cannot pass simply by omitting the target class. The byte verifier also checked the exact deposited shape bytes. A Turtle suffix, declared prefix or verified SHA-256 alone establishes no model-level validation. [RDF graph comparison](https://www.w3.org/TR/rdf11-concepts/#graph-isomorphism)

For another deposit, publish the applicable profile version or a stable vocabulary IRI at the scope of each rendition or file. Multiple vocabularies may occur in one graph. The JSON-LD example embeds its context, so parsing needs no network. If another rendition relies on an external context or imported shapes, preserve the authorized context or shapes as a verified asset when possible, declare that dependency, and configure the domain parser to resolve the original IRI to those exact bytes. For a dataset with named graphs, preserve its dataset-capable syntax and graph names. A named graph within a TriG file shares the file's physical locator. Selecting it requires an RDF dataset reader and its graph identifier. The Collection Index convention supports whole members and declared JSONL records. Arbitrary RDF query results require separate interpretation. [RDF datasets](https://www.w3.org/TR/rdf11-concepts/#section-dataset)

## Two meshes with the same MIME type

Both `#fine-surface` and `#coarse-surface` use `hdm:representationType` equal to `3d-surface` and `encodingFormat` equal to `model/obj` on their entry files. Each rendition references two `PropertyValue` nodes through `additionalProperty`. Their `propertyID` values define a producer-scoped mesh level and triangle count. The identifiers in this example are `https://example.org/survey/properties/mesh-level` and `https://example.org/survey/properties/triangle-count`. Consumers comparing counts must know what is counted and how. Both meshes contain a single triangular surface primitive set. [PropertyValue and property identifiers](https://schema.org/PropertyValue)

| Selected level | Exact member | Retrieved size | Vertices / triangles | Local Z extent |
| --- | --- | ---: | ---: | ---: |
| `fine` | `geometry/fine/model.obj` | 195 bytes | 9 / 8 | 0–20 mm |
| `coarse` | `geometry/coarse/model.obj` | 96 bytes | 4 / 2 | 0–0 mm |

The fine surface has a raised central vertex. The coarse surface retains the four base corners, which removes this rise. Both meshes depend on `geometry/frame.json` for metric interpretation. It records millimetres, a right-handed local frame, axis directions and the origin. Both cover 100 × 100 mm in the local XY plane. The coarse mesh and its rendition link to their fine sources through `prov:wasDerivedFrom`. An independent import into trimesh 5.2.1 confirmed both sets of vertices, triangles and bounds. The Go reader verified all five selected renditions and the meshes’ frame dependency. Its fine mesh had SHA-256 `d8a009f89f89285c76d569cd2d724880ada471c4af1b5a504900cfbe1a98cab4`. The frame sidecar contained 224 bytes. In a negative control a descriptor declared eight triangles for the unchanged coarse file. Package verification still passed, while parsing the file returned two triangles. [Wavefront OBJ](https://www.loc.gov/preservation/digital/formats/fdd/fdd000507.shtml)

A level label needs its scheme. The same level number can denote different geometric or semantic criteria across projects. For CityGML, cite the applicable CityGML edition and preserve its domain model. For hierarchical 3D Tiles, use the tileset as the representation's entry point, preserve the tile relationships, refinement mode and geometric-error values in the source files, and inventory the tiles actually deposited. For several levels embedded in one container, identify the container as the physical file. Use a documented format-specific selector where a reader needs an internal level. A polygon count, file size or detail label by itself gives no measured reconstruction accuracy. Record quantitative accuracy with its units, reference surface and method when available. [OGC CityGML](https://www.ogc.org/standards/citygml/) · [OGC 3D Tiles](https://www.ogc.org/standards/3DTiles/)

## Native refinement inside one GLB

A separate smoke test combines the same two relief surfaces into a self-contained glTF 2.0 binary, converting local millimetres and Z-up axes to glTF metres and Y-up. Both meshes live inside one `model/gltf-binary` entry. The default scene points to the fine node. Its `MSFT_lod.ids` array refers to the coarse node. HDM recovered the exact 1,208-byte entry with SHA-256 `b6068bed408e739f598265b3832efea44bc10ebff67d1315438f941e20656503`. The package receipt covered one file and zero ZIP members. Both levels share that file locator and digest. [glTF 2.0 binary and coordinate conventions](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html) · [MSFT_lod node semantics](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Vendor/MSFT_lod/README.md)

The native rendering test gave Babylon.js 8.0.0 the same recovered bytes twice. With its extension loader limited to one stage, the scene contained the coarse mesh with four vertices and two triangles. With two stages, the loader reported stages zero and one and the final scene contained the fine mesh with nine vertices and eight triangles. Both imports used the headless NullEngine. Khronos glTF Validator 2.0.0-dev.3.10 reported zero errors and zero warnings. Its two informational findings identified the unsupported vendor extension and the apparently unused lower-detail node. The Babylon.js test supplies independent evidence for the actual refinement behavior. An application can only promise native level selection for a format and extension its loader implements. [Babylon.js glTF loader](https://doc.babylonjs.com/typedoc/classes/BABYLON.GLTFFileLoader) · [Khronos glTF Validator](https://github.com/KhronosGroup/glTF-Validator)

## Reproduce the local checks

Run from the repository root with the development dependencies installed. The fixture generator and tests work offline.

```sh
python examples/media/build_model_graphs.py --check
hdm verify examples/media/model-graphs --shacl
hdm show examples/media/model-graphs --vocabulary http://www.europeana.eu/schemas/edm/ --media-type text/turtle
hdm show examples/media/model-graphs --media-type model/obj --property https://example.org/survey/properties/triangle-count 2
go run ./readers/go examples/media/model-graphs '#fine-surface'
python -m pytest -q tests/test_model_graphs.py
```


To repeat the GLB trial, install the pinned JavaScript packages in a scratch directory once. The two check commands use local input and run offline after setup. The first takes a fresh output filename. The second requires Node.js and the directory containing the installed packages.

```sh
trial=$(mktemp -d)
npm install --prefix "$trial" --no-audit --no-fund --ignore-scripts babylonjs@8.0.0 babylonjs-loaders@8.0.0 gltf-validator@2.0.0-dev.3.10
python tools/check_embedded_mesh_levels.py "$trial/relief.glb"
node tools/check_glb_refinement.cjs "$trial" "$trial/relief.glb"
```
