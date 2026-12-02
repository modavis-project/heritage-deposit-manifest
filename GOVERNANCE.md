# Stewardship and publication

Heritage Deposit Manifest gives producers and readers a common contract for locating and checking deposited cultural heritage data. The MODAVIS project maintains the profile, reference tools and public documentation. The 1.0.0 project tag records the initial collaborator snapshot. Release 1.0.1 is the first public release of the reference software and documentation for the 1.0.0 deposit profile and Collection Index. Institutions, repositories and community authorities make their own adoption and data-release decisions. Dominik Ukolov, Digital Humanities, Friedrich-Schiller-University Jena, is the named author and licensor for original project material. [Rights and credits](NOTICE.md)

## Participation and responsibility

A museum can contribute a failure case, a repository can test retrieval, and a community or rights holder can identify a disclosure problem. A proposal can arrive as a repository issue or as an account-free written report passed to a maintainer. Record the submitter's preferred language, attribution and permission to publish their report. Partners may submit a redacted or synthetic case when their material requires controlled access.

| Responsibility | Work and evidence |
| --- | --- |
| Depositor and relevant custodians | Decide authority to describe, disclose and license each part of a deposit. Record any public terms at the scope they govern. Identify a local contact for corrections or changes in access. |
| Implementers and reviewers | Exercise the producer and reader independently. Report the edition, features tested, expected and observed behavior, and the boundaries of verification. Attribute results to an institution only with its permission. |
| Specification editors | Maintain versioned text, machine resources, fixtures and errata together. Invite review from a domain representative and an independent implementer for changes to semantics. Publish decisions and their rationale. |
| Publishing steward | Maintain resolvable identifiers, contact routes, archives and redirects, appoint release maintainers and arrange continuity when responsibility moves. Record who controls the domain, archive and repository and who can recover them. |

These are roles for shared work. The repository records release decisions. Send implementation feedback, proposed changes and non-sensitive errata through the public issue tracker. For stewardship transfer, maintain the issued URLs, release archives, domain access and public feedback channel, and record the handover in this guide. Technical conformance concerns a version and declared feature set. Consortium membership, use of a logo and institutional endorsement each require their own authorization. [Public issue tracker](https://github.com/modavis-project/heritage-deposit-manifest/issues)

## Changes, objections and errata

1. **Propose.** Identify the affected normative section or vocabulary IRI, the observed interoperability problem and the expected behavior. Supply a minimal example and counterexample. Record the impact on existing deposits, readers, translations, access conditions and migration.
2. **Review.** An editor identifies affected producers, readers and custodians. Circulate a candidate with a stated comment deadline and allow written or asynchronous feedback across time zones. Seek independent implementation evidence for changes to the wire format or checksum scope.
3. **Decide.** The editor records accepted alternatives, outstanding objections, reasons, tests and the release affected in the issue or decision note. A participant can request reconsideration with evidence. A material unresolved objection about interoperability or cultural disclosure goes back for scoped review. An optional experiment can continue in its own versioned convention while the base remains available.
4. **Publish the disposition.** Link the resolution from the release notes or errata and identify any changed artifact or implementation behavior. Where a concern involves restricted material, publish a sanitized description and let the responsible custodian retain the private evidence.

The English text and machine artifacts in the versioned profile are the review baseline for this edition. Welcome translations of the specification and examples. Identify the source edition, language, reviewer, date and translation status. Send a disagreement between texts to that edition's editors. Keep property IRIs, required JSON keys and case-sensitive identifiers identical across languages. Record titles, community names and localized presentation pages can retain the depositor's or community's chosen language.

## Versions and identifier continuity

The base deposit profile is **1.0.0**. The optional collection index has its own **1.0.0** edition, declared on the deposited index file. The reference software and each partner's deposited record have separate versions. The earlier unpublished CHRFM 1.1 nested serialization remains an intake format. A reader can support the base without implementing the optional index.

- Declare the versioned HDM profile on the deposit root Dataset through `conformsTo`. The CreativeWork descriptor declares the base RO-Crate specification. Keep a versioned processing contract for an optional index separate from the root profile.
- Give each public edition an immutable profile IRI and retain its context, schema, shapes, specification and test materials. Preserve stable vocabulary terms and document replacements and deprecated terms. Archive earlier documents and redirects through a stewardship transfer.
- Use a new major edition for incompatible meanings, wire formats or required fields. An additive compatible feature can receive a minor edition. A clarification that changes an interpretation requires a new edition. An editorial erratum identifies the affected section, date and correction.
- Record a deposit version PID and a manifest revision independently. Repackaging a carrier can change its digest, offsets and locator index while preserving the original member bytes. Preserve independently pinned evidence for each released snapshot.

## Publishing and registering an edition

| Work | Practice |
| --- | --- |
| Stewardship and rights | The MODAVIS project maintains the specification and its releases. The issue tracker is the public contact route for technical feedback. The project notice defines the Apache-2.0 and CC BY 4.0 scopes and records the applicable terms for imported resources. |
| Persistent identity | The canonical 1.0 profile and artifact IRIs use `https://modavis-project.github.io/heritage-deposit-manifest/`. Keep versioned profile and context paths working across hosting changes. Verify the served content types and the digests of released resources. |
| Interoperability evidence | Use the partner pilot in the adoption guide to collect reports from independently maintained implementations and different custody or hosting arrangements. Clearly identify local tests, external trials and real repository observations. Publish each partner's permitted scope and known failures with the release. |
| Publication | For a public release, tag the exact source commit, archive the release artifacts, publish the static site and record the version DOI when assigned. Fetch the profile, Profile Crate, context, schemas and examples anonymously from the chosen host. Check the descriptor's discovery link, HTTP media types and working download paths. GitHub Pages can serve the checked-in `docs/` directory. |
| Discovery and registration | Serve the issued profile, context, vocabulary and Collection Index IRIs. An HTTPS redirect service such as w3id can supply long-lived discovery aliases. Add the public Profile Crate URL to the RO-Crate Profile Portal's `scripts/profile_urls.txt` via pull request and await the portal's checks and review. Search FAIRsharing for a prior record, then create or update a Standard record under Model/format with the actual steward, readiness, specification and implementation evidence. Record assigned catalog identifiers and distinguish a registry record DOI from the specification's edition DOI. |

RO-Crate's conventions require a publicly resolvable profile IRI. The RO-Crate portal and FAIRsharing each control their listings. A repository community may cite a published profile in its deposition or curation guidance once it adopts it. [Profile Crate](docs/1.0/ro-crate-metadata.json) · [RO-Crate publication requirements](https://www.researchobject.org/ro-crate/specification/1.3/profiles.html) · [Portal submission procedure](https://github.com/eScienceLab/RO-Crate-Profile-Portal#submitting-a-profile-to-the-portal) · [FAIRsharing submission and maintenance](https://fairsharing.gitbook.io/fairsharing)

## Registry submission metadata

| Field | Submission value |
| --- | --- |
| Title | Heritage Deposit Manifest (HDM) |
| Resource type | Cultural heritage metadata application profile and exchange format |
| Scope | Digital representations, entry files, dependencies, physical locations, edition-bound fixity, optional indexed collection access |
| Base and resources | RO-Crate 1.3, JSON-LD 1.1, JSON Schema 2020-12 and SHACL |
| Maturity | First public reference release 1.0.1 implementing deposit profile 1.0.0 and Collection Index 1.0.0 |
| Evidence to provide | Normative artifacts, conformance fixtures, producer and reader reports, package verification results and observed repository capabilities |
| Maintainer and contact | MODAVIS Project. Use the public issue tracker for feedback. |
