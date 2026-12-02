# A partner pilot for cultural heritage deposits

A collecting institution can adopt HDM for one deposit on an existing repository. Its partner can use an independently written reader to discover a representation and recover the same bytes. This guide describes a pilot a museum, community archive, data aggregator or preservation network can run with a local directory, a static delivery service or a supported repository. Record the base profile and any optional index edition in the pilot report. The project notice describes reuse of original materials. Public hosting is a separate publication decision. [Rights and credits](credits.html)

## Agree on a small exchange

Choose one cultural subject with two usable renditions, such as a preservation scan and a documented access model. A second institution brings its own source catalogue or viewing application. Agree on the source identifiers, the exact version to exchange, who may see the full inventory, and which user task will demonstrate success. An example task is to recover a scan's geometry and coordinate-frame documentation and open the approved French or Arabic presentation page.

| Participant | Supplies | Checks |
| --- | --- | --- |
| Source institution or community custodian | An authorized public or controlled projection, local identifiers, creators and rights information, and any approved translations | Correct subject and rendition, culturally appropriate labels and visibility at the intended destination |
| Packaging partner | The exact proposed deposit bytes, the root descriptor and any external-to-package verification receipt | Physical coverage, carrier and member digests, representation entry points, index binding if present |
| Receiving partner | Its own repository adapter or reader, with its normal locale and resource limits | Independent discovery, byte retrieval, display and failure behavior within the reported scope |
| Aggregator or preservation service, when involved | Edition-specific links or verified replicas of the deposits under its responsibility | Custody, provenance, authority to serve the bytes and what happens when an origin is unavailable |

For example, a museum may deposit the instrument scan and a sound archive may deposit an authorized performance. Give each release its own root and version identifier. The coordinating catalogue can keep the museum’s instrument identifier and reference both releases with the supplied relationship and credit. To play the recording, a recipient resolves the sound archive’s version, selects its audio rendition and verifies that edition’s files. A temporary outage at the sound archive leaves the locally verified scan usable and the recording’s current availability unobserved.

Preserve separate versioned deposits where partners retain custody of different payloads. A coordinating catalogue can link the published deposit versions as contextual resources. Each root inventory covers its own deposited files. To claim a verified replica, compare the pinned descriptor and payload digests for the particular release. A partner's remote thumbnail service or uninspected private holding can be described where permitted. Its presence in a catalogue gives the packager no verified local bytes.

## Identifiers and languages across institutions

Two museums can both use accession `A 07`. Preserve the exact string in each institution's namespace and use an evidenced subject IRI when available. Resolve the item within its source and edition. Keep distinctions such as uppercase and lowercase, leading zeros, accents and significant spaces. A deposit PID identifies the release. A human-readable title can change when a curator supplies a better translation without changing the source identifier.

Use the source's preferred name where disclosure is authorized. The base profile requires a string for the canonical `name` field. Preserve full multilingual catalogue labels and their attribution in a deposited source document such as a IIIF Presentation manifest or EDM description. IIIF's language maps support multiple labels and script-specific BCP 47 tags. Keep that structure when preserving the IIIF bytes. [IIIF Presentation 3 language rules](https://iiif.io/api/presentation/3.0/#44-language-of-property-values) · [W3C guidance on language tags](https://www.w3.org/International/articles/language-tags/)

For an available translated presentation, describe its actual `WebPage` URL with the page's localized `name`, a single `inLanguage` BCP 47 tag and a `mainEntity` reference to the rendition. A representation can use `mainEntityOfPage` to identify its preferred presentation page. The language of a webpage and the languages spoken in an archived recording are separate claims. Readers can compare user preferences with the pages offered, identify the fallback language and let the visitor choose. Offer approved captions, transcripts or audio description as distinct assets when available. Preserve right-to-left labels and test selection with the user's locale. A translated URL, title or community-approved name needs a source.

## Coordinate access, consent and community authority

Before export, the depositor and relevant custodians decide which people, places, titles, filenames, thumbnails, paths and source relationships can be disclosed to that audience. Make a separate approved package when a public projection and a fuller controlled holding serve different audiences. A complete inventory of an authorized public selection says nothing about the extent of the protected collection. Even a digest or local identifier can allow someone to recognize a known sensitive file.

Keep the applicable reuse terms at the scope of the record, rendition, file or community statement. Preserve the source and date of an access decision where participants can disclose them. The serving repository enforces current access. Check the visibility of the descriptor, secondary index, viewer, previews and extracted members on the intended service. Revisit mirrors and cached packages through the custodian's agreed process when access changes. An openly visible catalogue page cannot grant reuse of its linked media.

For Indigenous heritage, work with the authority identified by the community on decisions about description, circulation and reuse. The CARE Principles offer a framework for considering collective benefit, authority, responsibility and ethics. When a community supplies a Local Contexts TK Label, follow its instructions on association, attribution and display and preserve the community-supplied reference where authorized. Community protocols, licenses and repository permissions have separate purposes. A software conformance check establishes none of these decisions. [Global Indigenous Data Alliance CARE Principles](https://www.gida-global.org/careprinciples) · [Local Contexts Traditional Knowledge Labels](https://localcontexts.org/labels/traditional-knowledge-labels/)

## Keep the domain record and preservation package usable

| Source or service | HDM use in a partner exchange |
| --- | --- |
| Europeana Data Model | Preserve the identifiers and relationships for the `edm:ProvidedCHO`, each `edm:WebResource`, and the provider's `ore:Aggregation`. A deposited EDM/RDF file can serve as one rendition. Attach the HDM physical locator to its actual file. [Europeana core classes](https://europeana.atlassian.net/wiki/spaces/EF/pages/987758622/EDM+Core+classes) |
| IIIF | Use a deposited Presentation manifest as the entry to a viewing rendition where appropriate. Its Canvases, language maps and referenced services retain their IIIF meanings. Inventory the actual local image files if deposited. An external image service requires its own access check. [IIIF Presentation 3](https://iiif.io/api/presentation/3.0/) |
| E-ARK transfer or preservation | Retain the package and its internal METS, PREMIS and representation structure according to its chosen profile. A verified outer archive can be a HDM asset. Supply the E-ARK profile and its own validation outcome separately if a partner needs both claims. [DILCIS specifications](https://www.dilcis.eu/specifications) · [Common Specification for Information Packages](https://csip.openpreservation.org/) |
| Consortium catalogue, map, tile set or evidence collection | Keep a compact root and an optional deposited collection index when a reader needs to select individual items at scale. Keep the exact selector, its namespace and the carrier binding. A base-only reader can recover the verified index and carriers. Record extension support and its verification scope separately. [Collection index](collection-index.md) |

## Exercise the receiving end

Run the following offline baseline from the repository root in an environment with the reference tools installed. The independent Go reader takes the same deposit as the Python verifier.

```sh
hdm verify examples/vessel --shacl
hdm show examples/vessel '#source-view'
go run ./readers/go examples/vessel '#source-view'
```

The Python verifier should find two physical payload files and four archived members. The selected OBJ, material library and texture should also pass the Go reader's digest checks. A partner now repeats that discovery using its own code or service and an approved local sample. Identify the language of each implementation and any shared writer or locator libraries so partners can judge independence. [Command tutorial](tutorial.md) · [Conformance evidence](conformance.md)

| Acceptance question | What to exercise |
| --- | --- |
| Can the reader start from one record? | Find the root descriptor, declared profile, subject, rendition and entry file using the exact edition. Recover identical bytes after moving the package to another directory or authorized origin. |
| Does it handle optional indexes and large volumes? | Run one small interoperable fixture first. Exercise a partner-sized sample under declared resource limits. Report descriptor bytes, index bytes, carriers, logical keys, peak memory or its measurement method, and elapsed time. Select two institution-scoped identifiers with the same local spelling. Check a verified fallback for a reader that only supports the base. |
| Which errors does it detect? | On a disposable copy change one byte while preserving file length, remove a required asset, or pair a current locator with an older carrier. Record which operation rejects it. For remote routes record whether the server supported a direct fetch or a byte range and whether a consumer could verify the selected bytes. |
| Is the presentation appropriate for both audiences? | Select the same rendition from different language preferences, confirm the language of the chosen page, verify alternate titles against the source, and check transcript access where applicable. Use synthetic data for restricted access tests and confirm that a public response or error does not reveal the protected locator. |
| Is the evidence transferable? | Record the source and receiving software versions, feature editions, dataset or approved fixture ID, test scope and outcome. Separate verified package bytes, selected bytes, untested paths and time-bound observations of a repository. Preserve an external receipt and release digest with the partner's archive. |

Record **passed**, **failed**, **unsupported** or **unobserved** per operation, with a reason. A recipient can report a useful successful base implementation alongside an unsupported optional index. Cross-institution trials should state who ran each side and which evidence may be shared. The repository's implementation report template accepts sanitized results and can also be used offline. The local fixtures document tested implementation behaviour. External adoption and repository availability need evidence from the participating organizations.


## Exchange the same test kit

Download the [offline partner kit](conformance/partner-kit.zip), or use the two deposits in the repository. The kit includes the complete physical packages, its instructions and 14 [machine-readable lookup vectors](../conformance/collection-vectors.json). Implementations can compare the returned bytes directly with the supplied lengths and digests. Eleven selections succeed and three keys are absent. A maintainer can run both reference readers from the checkout with the following commands. Use `--kit PATH` on the second command to test an unpacked copy of the kit.

```sh
go build -o /tmp/hdm-read ./readers/go
python tools/check_partner_vectors.py --go-reader /tmp/hdm-read
```
