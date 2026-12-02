# Heritage Deposit Manifest 1.0.0

Heritage Deposit Manifest 1.0.0 defines how a depositor describes the digital representations, files and ZIP members of a versioned cultural heritage deposit. It uses a RO-Crate 1.3 root descriptor and supplies a JSON Schema, a JSON-LD context, SHACL constraints and executable reference checks.

The accompanying **Collection Index 1.0.0** is an optional convention for selecting an entire ZIP member or an exact JSONL line using a namespace and item identifier. The reader checks the index bytes and verifies the selected content against the deposit. [Deposit profile](1.0/index.html) · [Collection Index specification](collection-index.md)

## Included in this edition

- The `hdm` command builds and validates manifests, lists renditions and dependencies, locates and extracts verified assets, renders standalone deposit landing pages and checks public Zenodo responses.
- Rendition discovery uses declared subject, purpose, entry-file format, profile, RDF vocabulary, language and measured properties. Examples distinguish same-format WAVs, alternate RDF descriptions and geometric detail levels.
- The independent Go reader verifies selected asset bytes and supports Collection Index lookup. The exchange kit supplies example deposits, expected-byte vectors, and SHA-256 checksums for its contents.
- The documentation explains authoring, retrieval, migration, partner adoption, community custody and access decisions. It includes examples for 3D, mechanical carriers, acoustics, transcription, synthesized speech, archival disk images and linked data.
- The evaluation records a full 221,004-member collection trial, offline RO-Crate conformance checks, independent verification and scoped domain tests. [Collection trial](collection-deposits.md) · [Media evaluation](media-evaluation.md) · [Conformance results](conformance.md)

## Release artifacts and citation

The private release supplies the source distribution, Python wheel, offline documentation site, exchange kit and checksums. Cite **Dominik Ukolov**, Digital Humanities, Friedrich-Schiller-University Jena, *Heritage Deposit Manifest*, version 1.0.0, with the release permalink. For a derived result, also cite the deposit’s exact version and record the representation or item used. [Version 1.0.0 release](https://github.com/modavis-project/heritage-deposit-manifest/releases/tag/v1.0.0)


## Licensing

Apache-2.0 covers original software and machine-readable specification resources. CC BY 4.0 covers original specification prose, documentation and synthetic example data. The grant applies to the original material in the tagged 1.0.0 downloads. Those downloads retain their original bytes for reproducible citation. [Current rights and credits](credits.html)
