# Heritage Deposit Manifest 1.0.2

The Zenodo adapter recognizes `text/plain` responses for the exact root descriptor. A production Zenodo download used that media type for the deposited JSON-LD. The reader still checks the exact file key, public access, response length and repository digest before validating the descriptor as UTF-8 JSON-LD and binding it to the record edition. [Zenodo discovery](zenodo.md)

The 1.0.0 project snapshot was issued to collaborators. Reference software and documentation 1.0.1 was the first public release. The deposits and validators in reference release 1.0.2 use Heritage Deposit Manifest profile 1.0.0 and Collection Index 1.0.0. [First public release](https://github.com/modavis-project/heritage-deposit-manifest/releases/tag/v1.0.1) · [Zenodo archive of 1.0.1](https://doi.org/10.5281/zenodo.24748248)

Heritage Deposit Manifest 1.0.0 defines how a depositor describes the digital representations, files and ZIP members of a versioned cultural heritage deposit. It uses a RO-Crate 1.3 root descriptor and supplies a JSON Schema, a JSON-LD context, SHACL constraints and executable reference checks.

The accompanying **Collection Index 1.0.0** is an optional convention for selecting an entire ZIP member or an exact JSONL line using a namespace and item identifier. The reader checks the index bytes and verifies the selected content against the deposit. [Deposit profile](1.0/index.html) · [Collection Index specification](collection-index.md)

Zenodo also supplies both specification texts as standalone files. They match the corresponding members of the verified documentation ZIP, so readers can retrieve the texts even when the repository’s direct ZIP-member route is unavailable.

## Included in this edition

- The `hdm` command builds and validates manifests, lists renditions and dependencies, locates and extracts verified assets, renders standalone deposit landing pages and checks public Zenodo responses.
- Rendition discovery uses declared subject, purpose, entry-file format, profile, RDF vocabulary, language and measured properties. Examples distinguish same-format WAVs, alternate RDF descriptions and geometric detail levels.
- The independent Go reader verifies selected asset bytes and supports Collection Index lookup. The exchange kit supplies example deposits, expected-byte vectors, and SHA-256 checksums for its contents.
- The documentation explains authoring, retrieval, migration, partner adoption, community custody and access decisions. It includes examples for 3D, mechanical carriers, acoustics, transcription, synthesized speech, archival disk images and linked data.
- The evaluation records a full 221,004-member collection trial, offline RO-Crate conformance checks, independent verification and scoped domain tests. [Collection trial](collection-deposits.md) · [Media evaluation](media-evaluation.md) · [Conformance results](conformance.md)

## Release artifacts and citation

The public release supplies the source distribution, Python wheel, offline documentation site, exchange kit and checksums. Cite **Dominik Ukolov**, Digital Humanities, Friedrich-Schiller-University Jena, *Heritage Deposit Manifest*, public release 1.0.2. For a derived result, also cite the deposit’s exact version and record the representation or item used. [Version 1.0.2 release](https://github.com/modavis-project/heritage-deposit-manifest/releases/tag/v1.0.2) · [Zenodo archive](https://doi.org/10.5281/zenodo.24748435)

## Licensing

Apache-2.0 covers original software and machine-readable specification resources. CC BY 4.0 covers original specification prose, documentation and synthetic example data. The grant applies to original materials in the public release and the earlier tagged 1.0.0 snapshot. The 1.0.0 downloads retain the bytes supplied to collaborators for reproducible citation. [Current rights and credits](credits.html)
