# Conformance evidence

The 1.0.0 release includes executable writer, graph, RDF, byte-validation, resolver and reader checks. The archived and loose files in the ten teaching deposits are actual fixture bytes. Use this evidence to reproduce a result and distinguish the scope of each claim.

## Reproduce the checks

```sh
uv sync --frozen --extra dev
uv run pytest -q
go test ./...
uv run python tools/build_pages.py --check
uv run hdm verify examples/vessel --shacl
go run ./readers/go examples/vessel '#source-view'
```

The pinned environment includes the RDF verifier. To use pip and a virtual environment, install `.[dev]` instead. The Python and Go tests require no Zenodo account, network access or WebHDP services. The Pages check regenerates each HTML landing page and compares every delivered file with the checked-in site. The Python package bundles both the HDM resources and the exact offline RO-Crate 1.3 context.


## Fixture results

| Deposit | Physical files | Indexed ZIP members | Result |
| --- | ---: | ---: | --- |
| Terracotta vessel | 2 | 4 | The mesh, material and texture resolve across two dependency steps. All four members, the original ZIP and the optional preview match their digests. |
| Two recorded takes | 4 | 2 | A repeated Unicode member name resolves to distinct WAV bytes in each archive. The document records which take and which timing sidecars apply. |
| Survey reference grid | 3 | 0 | The PLY and frame accompany an opaque capture ZIP. Only the ZIP bitstream has a checksum claim. |
| Architectural folios | 2 | 0 | Distinct subjects have their own transcriptions and entry points. Both link to the same described editorial process through its outputs. |
| Catalogue record | 0 | 0 | The graph is valid and an empty local payload is verified. |
| Music catalogue and evidence | 2 | 0 | Optional index selects six exact JSONL lines from two members of one opaque ZIP. |
| Shared survey calibration tiles | 3 | 2 | Optional index verifies five PNG tiles across complete and opaque ZIPs, including visually similar keys and shared local identifiers. |
| Piano roll and mechanical disc | 1 | 6 | Surface evidence and symbolic MIDI interpretation retain separate identities. |
| Sound, speech and disk images | 11 | 0 | Six renditions distinguish playback, scientific measurement, synthesis, extraction and transcription. |
| Relief tile and linked data | 1 | 8 | Three semantic descriptions and two levels of geometry share one ZIP. |

All ten fixtures pass graph, offline RDF/SHACL and package verification. Local file counts omit the mandatory root descriptor. A reader of the vessel rendition verifies three selected files. The fourth member, a catalogue CSV, is covered by package verification.

## Dense inventory

A reproducible, offline fixture puts the same 128 member paths in each of eight ZIP carriers. The writer gave all 1,024 members distinct locations and verified the complete inventory. On one Apple Silicon macOS run with Python 3.13, the 118,080 deposited bytes produced a 638,297-byte descriptor. Build and verified installation took 0.69 seconds. A separate disk verification took 0.34 seconds. The payload is small text, so this measures inventory overhead and the cost of many entries. Multi-gigabyte scan archives need throughput measurements using their actual compression and storage.

```sh
uv run python tools/check_dense_inventory.py
```

## Partner collection lookup

Python and Go independently recovered the exact bytes for all 11 positive lookup vectors, and each rejected the three absent keys without leaving an output file. The two readers share the input deposits and published expectations. One selected JSONL line is 48 bytes; its containing JSONL member is 234 bytes. In the survey the northern and coastal versions of the same local tile key have different SHA-256 digests. Both are 268 bytes. The base package, full optional index and selected-item operations each produce receipts for their own scope. [Portable vectors](../conformance/collection-vectors.json) · [Partner exchange kit](conformance/partner-kit.zip)

The separately supplied openMusiXplora corpus exercises 221,004 native members. Its measured root, index and storage sizes, whole-collection check, independent single-item lookup and reproduction instructions are in the [collection evaluation](collection-deposits.md).

## Independent base-profile checks

The CRS4 RO-Crate Validator 0.14.0 passed all 63 applicable required checks on each teaching deposit and on the specification's own Profile Crate. Three upstream checks were skipped per package, including remote availability. Recommended-level runs produced advisory findings, including singleton arrays, local path recommendations for archive members, and a preference for a public rights URL on crates that carry locally described pending terms. The record-by-record table, counterexamples and exact reproduction command are available in the [independent validation report](upstream-validation.md).

## Adverse cases

The suite exercises disagreeing digests and sizes, missing and additional files, ambiguous members, stale version observations, duplicate or unsafe paths, conflicting identifiers, unsupported profile or context definitions, unknown access, zero-byte files, opaque packages and incomplete listings. A package verifier must reject false completeness even if the corresponding JSON document is structurally valid. Two documents can describe unchanged bytes while differing in roles, rights or provenance. The diff reports those changes separately. A remote MD5 match and a local SHA-256 fixation describe the evidence actually available at each endpoint.

The record-ID reader was also exercised against the public flint record. It found the version inventory and reported the absence of the exact root descriptor. For the positive case the suite uses the edition-bound simulated record, verified descriptor bytes and mocked transport. It checks that discovery requests just the metadata, inventory and root descriptor and that a restricted snapshot yields no public download. Public routes for the new profile can be retested after an adopter deposits its first conforming record.

Four historical HDM 1.1 documents were exercised through intake. Ten public files from one of them were recovered and checked against both declared algorithms and sizes. The existing public record contains the original data. It does not carry the newly constructed local descriptor, and reconciliation detects that exact omission. [Migration results](migration.md)

This edition establishes reproducibility for the shipped tools and fixtures. It does not certify third-party readers, curatorial judgments, authenticity of a source, consent, permanent access to remote services, or future repository behavior. External implementations can report the edition, command, fixture digest, observed result and their own software version in a conformance submission.

The media and rendition trials include domain-level negative controls, independent Go extraction, external RO-Crate checks and separately reproducible native-format tests. [Detailed media evaluation](media-evaluation.md)
