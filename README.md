# Heritage Deposit Manifest

**Profile 1.0.0 · RO-Crate 1.3 · Reference software 1.0.1**

The Heritage Deposit Manifest gives a versioned cultural heritage deposit a machine-readable landing point. A reader can identify the heritage subject, select a digital rendition and locate the exact files it needs. Each file has a declared media type, byte length and SHA-256 digest. The same discovery process works when payload files are loose or stored as members of a ZIP.

The manifest lives at the deposit root as `ro-crate-metadata.json`. Its JSON-LD graph identifies the heritage object, event or collection separately from the meshes, recordings, transcripts or RDF graphs that represent it. An optional **Collection Index** locates individual items using their exact namespace and identifier. The index can select a complete ZIP member or a particular JSONL record inside one. [Deposit profile](docs/1.0/SPECIFICATION.md) · [Collection Index specification](docs/collection-index.md)

## Documentation

The documentation site describes the data model, authoring and retrieval workflow, and complete example deposits. For offline use, download the documentation ZIP from the release and open `index.html`. To preview the site from a checkout, run `python -m http.server 8000 --bind 127.0.0.1 --directory docs` and open `http://127.0.0.1:8000/`. The reference tools use bundled JSON-LD contexts for offline validation. [Documentation site](https://modavis-project.github.io/heritage-deposit-manifest/) · [Release 1.0.1](https://github.com/modavis-project/heritage-deposit-manifest/releases/tag/v1.0.1)

- [Authoring a deposit](docs/authoring.md) and [command-line walkthrough](docs/tutorial.md)
- [Zenodo workflow and WebHDP integration](docs/zenodo.md)
- [Collection-scale openMusiXplora trial](docs/collection-deposits.md)
- [Evaluation of mechanical media, acoustics, transcripts, RDF and 3D models](docs/media-evaluation.md)
- [Partner pilot and acceptance criteria](docs/partner-adoption.md) · [Offline exchange kit](docs/conformance/partner-kit.zip)
- [Conformance evidence](docs/conformance.md) and [independent RO-Crate validation](docs/upstream-validation.md)
- [Governance](GOVERNANCE.md) · [Rights and credits](NOTICE.md) · [Release notes](docs/release-notes.md)

## Try a complete deposit

From a checkout or unpacked source distribution with Python 3.11 or newer:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[rdf]'
hdm show examples/vessel '#source-view'
hdm verify examples/vessel --shacl
hdm extract examples/vessel '#clay' /tmp/vessel-clay.png
```

The example contains the terracotta vessel source ZIP and thumbnail from the WebHDP teaching collection. The selected rendition starts at the OBJ mesh and follows its links to the material and texture. The extraction command verifies the selected texture and requires a fresh destination. [Complete example ZIP](docs/examples/vessel/deposit.zip)

## Use cases

| Deposit | What a reader can select |
| --- | --- |
| 3D and spatial survey | A mesh, its material and textures, a point cloud with a coordinate frame, or a specific geometry rendition |
| Mechanical music and audio | A piano-roll scan, a MIDI interpretation, a transfer of a disc side, a timing sidecar or an acoustic measurement |
| Speech and transcripts | A recorded or synthesized waveform and the timed transcription aligned to those bytes |
| Linked data | A CIDOC CRM or EDM description, distinguished by vocabulary, application profile and serialization |
| Large collections | An exact catalogue ID or tile identifier within its custodian’s namespace |

The independent Go reader verifies entries and dependencies using only its standard library. The Python suite checks authored structure, graph semantics, complete byte inventories, selected bytes and repository observations within their declared scopes. The local openMusiXplora trial exercised **221,004 native members across 31 ZIPs**. The media evaluation tested distinct 3D levels, multiple RDF exports in one archive and native-format verification. [Collection trial](docs/collection-deposits.md) · [Multimodal evaluation](docs/media-evaluation.md)

## Reproduce the checks

```sh
python -m pip install -e '.[dev]'
python -m pytest -q
go test ./...
go build -o /tmp/hdm-read ./readers/go
python tools/check_partner_vectors.py --go-reader /tmp/hdm-read
python tools/build_pages.py --check
```

The source distribution includes the examples, both readers, tests, documentation and exchange kit. The wheel contains the installable library, command and machine-readable resources. For a pinned environment, use `uv sync --frozen --extra dev` and run Python commands through `uv run`.

## Citation and reuse

Cite **Dominik Ukolov**, Digital Humanities, Friedrich-Schiller-University Jena, *Heritage Deposit Manifest*, public release 1.0.1. Identify profile 1.0.0 and, where used, Collection Index 1.0.0. Include the deposit’s own version identifier when citing its contents. [Citation metadata](CITATION.cff) · [Version 1.0.1 release](https://github.com/modavis-project/heritage-deposit-manifest/releases/tag/v1.0.1) · [Zenodo archive](https://doi.org/10.5281/zenodo.24748248)

Original software and machine-readable specification resources are licensed under **Apache-2.0**. Original specification prose, documentation and synthetic example data are licensed under **CC BY 4.0**. These grants cover original materials in the public release and the earlier tagged 1.0.0 snapshot. The project notice lists third-party terms by source. [Rights and credits](NOTICE.md)
