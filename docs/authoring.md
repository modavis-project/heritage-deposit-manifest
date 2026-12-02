# Author an HDM deposit

Start with a staging directory for **one deposit version**. Copy in the files approved for delivery to the repository. Keep the authoring plan, validation logs, draft receipts and credentials outside this directory. The reference writer compares the actual top-level files with the plan. A blank plan is valid for a metadata-only package.

## Build the Terracotta Vessel example

The complete authoring plan describes the vessel, credits its creator, and identifies the OBJ, material library and clay texture. The top-level files and their bytes come from the WebHDP training collection. [Vessel plan](../examples/plans/vessel.json) · [Example files](../examples/vessel/)

From the repository root, copy the example to a new staging directory and apply the plan with the installed Python library.

```python
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from hdm.package import build_package, verify_package, write_manifest

plan = json.loads(Path('examples/plans/vessel.json').read_text(encoding='utf-8'))
with TemporaryDirectory() as work:
    stage = Path(work)
    for key in plan['files']:
        shutil.copyfile(Path('examples/vessel') / key, stage / key)
    manifest = build_package(
        stage, plan['files'], name=plan['name'], description=plan['description'],
        date_published=plan['datePublished'], license_id=plan['license'], metadata=plan['metadata'],
    )
    write_manifest(stage, manifest)
    print(verify_package(stage))
```

The result contains two physical files and four ZIP members. Every file and member receives its byte size, media type and SHA-256 digest. The writer emits the descriptor as UTF-8 JSON with a final newline and keeps its checksum outside the graph. Use the same input bytes, plan and writer version to reproduce the descriptor. Editing a ZIP timestamp can change the archive digest while preserving the member digests.

## Declare names, roles and dependencies

In the plan's `files` object, use the literal repository file key, including any spaces, percent signs or Unicode characters. Under `memberMetadata`, use the exact member name from the ZIP. Names are case-sensitive. The writer escapes top-level keys into single URI segments and keeps member paths as original names. Do not pre-encode the input names.

Each entry accepts a human-readable `name`, `mediaType`, an array of `roles` and a list of file IDs in `requires`. The writer uses a fixed suffix table for familiar types and `application/octet-stream` for unknown types. Inspect the source format before overriding a media type. For example, an OBJ and its material library use `model/obj` and `model/mtl`. The material file declares the texture in its own `requires` list. A role such as `thumbnail` describes how the image is used. It says nothing about whether a particular browser can decode it.

Choose a short fragment ID such as `#mesh` for an archive member that another node references. Without an explicit ID, the writer derives one from the exact outer key and member path. A relocation or rename therefore changes the default ID. Use `hdm.package.member_id(outer_key, member_path)` when constructing a plan programmatically. Physical file IDs are always the canonical encoded root keys. A file with an additional expected checksum can carry `hashes` with an entry such as `{"hdm:algorithm":"md5","hdm:value":"…"}`. Supply the actual lowercase hexadecimal digest. The writer recalculates it and always calculates SHA-256 separately.

## Describe the heritage record

1. Under `metadata.entities`, describe each cultural subject with its own `@id`, type and name. A subject can be an object, a site or an event. Identify uncertain attributions and avoid exposing restricted locations or personal details through descriptive text and filenames.
2. Add a representation node with types `CreativeWork` and `hdm:Representation`. Link `about` to the subject, `mainEntity` to its entry asset, and `hasPart` to its component assets, including the entry. A textured master, a lighter access copy and an interview can have separate entry assets. Use `dct:requires` on file nodes for resources needed to interpret or render them. The writer can verify that the declared endpoints exist. Check the original media or a format-specific validator for agreement with internal references, units and coordinate systems.
3. Link the root `mainEntity` to the representations the reader should discover. Set `creator`, `creditText` and other supported descriptive terms under `metadata.root`. An explicit contextual entity with the selected license IRI can provide its title and description. Use `metadata.entities` for provenance, rights, version-family and predecessor entities when the evidence supports them. Describe only the files in this record as physical assets.
4. Review the project-specific roles and relationships before writing the descriptor. `validate_graph(manifest)` checks graph structure and typed references. `verify_package(stage, manifest)` independently hashes payloads and checks the physical inventory. Optional RDF checks are documented in the [command guide](tutorial.md).

## Choose how a container is delivered

| Delivery choice | Authoring plan | Consequence |
| --- | --- | --- |
| Transport ZIP | `inventory` set to `complete` on a file typed `application/zip` | All regular members are inventoried and hashed. The reader can select an individual member. |
| Preserved ZIP delivered as one file | `inventory` set to `opaque` | The archive itself is hashed. Its contents are outside the declared inventory. |
| Format-native compound such as USDZ | Use the format's media type and leave out `inventory` | Applications receive the native file intact. |
| Nested or unsupported archive | Keep it as an opaque file or repackage approved assets in a top-level transport ZIP | The reference profile exposes one member level. |

A complete ZIP includes stored or deflate-compressed regular files with distinct portable paths. Empty directory entries are omitted from `hasPart`. Archives with ambiguous names, links, unsupported storage methods or encryption need an explicit packaging decision. The writer never silently changes a complete inventory to an opaque one. For a restricted deposit, review whether even the filenames can be disclosed and give the descriptor the required repository access policy.

## Verify and extract

`verify_package(directory)` reads the installed descriptor, checks that the directory contains exactly the declared top-level files, then checks byte counts and digests. For every complete archive it compares the declared paths with the actual directory and verifies decompressed member bytes and CRC. `locate(manifest, asset_id)` returns a raw top-level key and an optional member path. A repository resolver can use those values with a separately verified edition and access state. `extract_asset(directory, asset_id, destination)` verifies the package and writes the selected bytes to a new file outside it. Use a fresh destination. The writer and extractor install completed files atomically. Stage a stable copy or hold your deployment's project-level lock while building, verifying and uploading.

The reference implementation streams long files in 1 MiB blocks. Its default ceilings are 100,000 combined physical files and ZIP directory entries, 64 GiB of physical payloads, 32 GiB per expanded member, 128 GiB of expanded members across the package, 64 MiB per ZIP central directory, a maximum expansion ratio of 2,000 per member and a 64 MiB descriptor. An application can pass a `hdm.package.Limits` instance to set its own local bounds. The ceilings govern the reference tools. They do not describe repository quotas.

A successful verification of an installed package returns an external receipt with a UTC `verifiedAt` time, the descriptor's key, length and SHA-256, the algorithms actually checked, the counts of complete archives and explicitly opaque files, and separate physical and expanded-member byte totals. The descriptor digest covers the exact installed UTF-8 bytes, including whitespace. Verification of a proposed graph before the descriptor is written returns `payload-verified` and `descriptor: null`. Keep receipts outside the deposit when the aim is to reproduce its original file inventory.

## Annotate an individual file or member

Use `annotations` on a physical file's plan entry or on one exact `memberMetadata` entry when a fact applies to that asset. For example, a museum may supply an open mesh while a photographer sets separate terms for a texture. Attach the photographer's credit and terms to the texture. Keep the root license accurate for the package and add any referenced local rights, agent and activity nodes under `metadata.entities`.

```json
{
  "vessel/export/geometry/images/clay.png": {
    "id": "#clay",
    "roles": ["texture"],
    "annotations": {
      "creator": {"@id": "#photographer"},
      "license": {"@id": "#texture-terms"},
      "creditText": "Digital Humanities Jena",
      "prov:wasGeneratedBy": {"@id": "#texture-capture"}
    }
  }
}
```

A standards export can identify its target with `conformsTo`. A derivative can link to its source with `prov:wasDerivedFrom` or `isBasedOn`. Use canonical descriptive properties in the plan's annotation object. The Python API exposes the supported names in `hdm.package.ASSET_ANNOTATIONS`. Location, entry relationships, roles, format, size, hashes and identifiers used for graph identity come from dedicated plan fields or verified bytes. A plan containing a structural annotation or alternate property spelling fails before the descriptor is written.

## Describe a selectable media rendition

Declare the file's serialization or media type separately from its rendition's purpose. A producer can attach `additionalType` and `additionalProperty` through the asset plan's `annotations`. The portable form points to separate described entities using `{"@id": "…"}`. For a property, supply a `PropertyValue` with a stable `propertyID`, a typed `value`, and units or a scheme where appropriate. Put asserted profiles on the exact rendition or File they cover. A claim on one ZIP member does not extend to its siblings. [Authoring patterns, selection commands and verification limits](media-evaluation.md)
