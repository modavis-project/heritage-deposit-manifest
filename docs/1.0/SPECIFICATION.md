# Heritage Deposit Manifest

**Version 1.0.0 · 2 December 2026**

HDM describes the files deposited with a particular cultural heritage record, the heritage subjects and renditions those files represent, and where each file can be obtained. It covers both loose files and regular members inside a transport ZIP. For example, a museum can identify the OBJ for a particular object, its material library and the relevant texture in a deposit containing models of several objects.

Heritage Deposit Manifest 1.0.0 is an application profile of RO-Crate 1.3. Its profile IRI is `https://modavis-project.github.io/heritage-deposit-manifest/1.0/`. The `hdm` prefix identifies terms in `https://modavis-project.github.io/heritage-deposit-manifest/vocab/#`. During the private release, use the bundled context, schema and vocabulary to resolve these identifiers locally. [Machine-readable Profile Crate](ro-crate-metadata.json) · [Vocabulary](../vocab/) · [JSON Schema](schema.json) · [JSON-LD context](context.jsonld) · [SHACL](shapes.ttl)

The [example catalogue](../index.html#examples) provides ten complete deposits as downloadable ZIPs, rendered landing pages and individual root descriptors. The [vessel deposit](../examples/vessel/deposit.zip) includes the entry mesh, its material dependency and the texture bytes at their declared locations.

## 1. Conformance and scope

Uppercase MUST, MUST NOT, SHOULD, SHOULD NOT and MAY have their BCP 14 meanings. This document defines the canonical writer form, its graph semantics and the contract with the deposited bytes. The JSON Schema describes the writer form. The context assigns RDF meanings. SHACL supplies executable checks on a subset of the graph rules. Coverage, filesystem safety and byte verification require access to the package. Report a conflict between these materials against the affected version. [BCP 14](https://www.rfc-editor.org/rfc/rfc8174.html) · [RO-Crate 1.3](https://w3id.org/ro/crate/1.3) · [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) · [SHACL](https://www.w3.org/TR/shacl/)

| Claim | Evidence required |
|---|---|
| Structure valid | Valid UTF-8 JSON with unique object keys, the pinned contexts, the supported profile identity, the prescribed writer fields and valid calendar dates. Validators MUST enable date and date-time format assertions. |
| Graph valid | Structure valid, plus unique entity and asset locations, resolved and correctly typed local relationships, reciprocal archive membership, and valid representation entry points. A SHACL pass alone does not establish this claim. |
| Package verified | Graph valid, plus reconciliation of every deposited file and declared complete ZIP with the inventory. Sizes and digests MUST match bytes read from the package. Report the scope of any supplementary checksum verification. |
| Remote access observed | An observation records the repository, exact version, locator, time, access scope and tested capability. It does not establish package verification, authorization for other users or future availability. |

A publisher claiming conformance for a deposit MUST produce a graph-valid manifest and verify the corresponding bytes before release. A reader with only the document MAY report structure or graph validity and MUST qualify its result accordingly. The repository adapter MAY record a trusted inventory or upload receipt as separate evidence. Hashes establish fixity relative to a trusted manifest; source authenticity requires an independent trust decision.

A loose file and a complete transport ZIP are supported by the required writer. A publisher MAY preserve an application-native compound file, an encrypted original, a nested archive or an unsupported container as one bitstream. This gives no claim about that bitstream's internal membership. Where independent member discovery is required, use a supported, verifiable carrier and retain any separately required original. Do not silently downgrade an explicitly requested complete inventory to an opaque one.

## 2. Envelope and record identity

The deposit MUST contain exactly one UTF-8 file named `ro-crate-metadata.json` in its top level. Its JSON object has exactly two keys: `@context` and `@graph`. Arrays of references are unordered unless an extension explicitly encodes ordered information. Writers SHOULD use a deterministic order for reproducible output. Readers MUST use identifiers rather than graph positions. JSON strings carry byte counts so large numbers survive interoperation with systems using IEEE 754 numbers.

```json
{
  "@context": [
    "https://w3id.org/ro/crate/1.3/context",
    "https://modavis-project.github.io/heritage-deposit-manifest/1.0/context.jsonld"
  ],
  "@graph": [
    {
      "@id": "ro-crate-metadata.json",
      "@type": "CreativeWork",
      "about": {"@id": "./"},
      "conformsTo": {"@id": "https://w3id.org/ro/crate/1.3"}
    }
  ]
}
```

This excerpt shows the **descriptor only**. A complete graph also contains exactly one root Dataset, one profile declaration and the record's license/terms entity. The following rules apply.

| Entity | Mandatory writer form |
|---|---|
| Descriptor | The node in the excerpt above. Its `conformsTo` identifies the base RO-Crate specification. It MUST NOT list or hash its own bytes. An implementation MAY retain its SHA-256 outside the package in a verification receipt. |
| Root | `@id: "./"`, `@type: "Dataset"`, `name`, `description`, `datePublished`, a single `license` reference, `hasPart` and a single `conformsTo` reference to the HDM profile. Its `hasPart` is an array listing every other physical top-level file exactly once. It MAY be empty. |
| Profile declaration | `@id` equal to the exact versioned profile IRI, `@type: ["CreativeWork","Profile"]`, and `name`. |
| License or terms | The root points to a described legal instrument or a described resource giving applicable terms, including a deposited license file. When the rights holder specifies contact terms, represent those terms. Writers MUST NOT manufacture an open license or grant. |

A date MUST be `YYYY-MM-DD` or an RFC 3339 timestamp with uppercase `T`, seconds and an explicit `Z` or numeric offset. Preserve the precision supplied by the source. A date without a time MUST NOT acquire an invented midnight timestamp. [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339)

The root identifies this package snapshot. A publisher SHOULD include the record-version PID and landing URL when known. A concept DOI or version family belongs in a separate contextual reference, e.g. `dct:isVersionOf`. A package can be prepared offline, before a DOI or repository ID exists. Local graph identifiers beginning with `#` resolve relative to the document base. A processor MUST check unique entity identities after resolving each ID against one logical document base. Compare the resolved IRIs of references as well as definitions. A consumer that knows the logical location MUST supply its absolute document IRI ending in `/ro-crate-metadata.json`, with no query or fragment. Resolve a repository API content URL to that logical location before validation. With no deployment binding, the reference tools use the fixed offline base `https://package.invalid/ro-crate-metadata.json`; this establishes no public hosting claim. Bind and recheck when a real base becomes known. Entity IDs MUST use their canonical deposited file ID, a fragment or an absolute IRI. Compact IRIs in `@id` and absolute aliases of local entities are forbidden. For example, `#take` and the absolute document URL followed by `#take` cannot define or refer to the same node under different spellings. A file locator contains the actual deposited name and, where applicable, the archive member path. Neither a fragment, a bare checksum nor a concept DOI supplies that locator.

The two `@context` entries above, in that order, are the only permitted context declarations. Readers SHOULD pin trusted copies. A graph MUST NOT supply nested contexts or redefine base IRIs. Extensions MAY use terms mapped by the pinned contexts, or properties and types expressed as absolute IRIs. Writers MUST use the prescribed spellings for profile fields, and MUST NOT provide aliases, even as the only spelling of a prescribed property, or multiple property names that expand to the same IRI on a node. Use `dct:requires` in the canonical JSON for its Dublin Core property. Full predicate IRIs remain equivalent in an independently expanded RDF graph. Use only `@id` and `@type` as JSON-LD keywords inside this compacted graph. Node references use objects of the form `{"@id":"…"}`. Each locally referenced fragment MUST resolve to one described entity. [RO-Crate profile declarations](https://www.researchobject.org/ro-crate/specification/1.3/profiles.html)

## 3. Files, names and fixity

Every physical payload file MUST have `@type: "File"`. For a raw deposit key, its `@id` MUST be the canonical URI encoding of that **single segment**. Encode the UTF-8 bytes with uppercase hexadecimal escapes and leave only ASCII letters, digits, hyphen, period, underscore and tilde unescaped. The `name` field is a human label and need not equal the original filename. A key literally named `A%2B.zip` has the ID `A%252B.zip`; the key `A+.zip` has the ID `A%2B.zip`. Percent-decode a physical ID once when looking up a raw key.

Both physical files and archive members require all of the following.

| Property | Meaning |
|---|---|
| `name` | Nonempty human-readable label. |
| `encodingFormat` | Lowercase media type in `type/subtype` form, without parameters. Prefer a registered and evidenced type, e.g. `model/gltf-binary`; use `application/octet-stream` for unidentified bytes. Track format-specific versions and evidence separately when available. |
| `contentSize` | Nonnegative decimal integer in a string. Zero is `"0"`. Leading zeros are forbidden. This is the size of the actual deposited file or the uncompressed regular member. |
| `sha256` | SHA-256 of those same bytes, in 64 lowercase hexadecimal characters. For a carrier hash the **whole archive**, including archive metadata. For a member hash only its uncompressed payload. |
| `hdm:roles` | A nonempty array of distinct role codes. A file can be both a derivative and a delivery copy. Preserve meaningful multiple roles. `other` is appropriate when a more specific role is unknown. |

Supplementary `hdm:hashes` is an array of objects containing `hdm:algorithm` and `hdm:value`, computed over the same byte stream. Lowercase hexadecimal is used for MD5 and SHA families. Each supplementary algorithm may appear once. An additional SHA-256 MUST equal `sha256`. A conflict is an error. MD5 alone does not satisfy this profile. A verifier MUST disclose or reject unsupported supplementary algorithms if a caller requests their verification. [IANA media types](https://www.iana.org/assignments/media-types/)

Role and representation-type codes are strings. An unprefixed code uses lowercase ASCII letters, digits and internal hyphen separators, e.g. `3d-access`. A qualified code uses a prefix declared in the pinned contexts, or an absolute HTTPS IRI. Qualified codes in these fields are literal identifiers; no term lookup or fetch is implied. Authors SHOULD publish definitions for exchanged institutional codes.

| Recommended file roles | Intended use |
|---|---|
| `source`, `source-package`, `capture` | Supplied input, packaged source, or sensor/field acquisition. |
| `master`, `preservation`, `preservation-master` | Master or designated preservation copy. |
| `derivative`, `delivery`, `access-copy`, `thumbnail` | Transformed version, distributed rendition, access copy, or representative image. A thumbnail MUST be an image. |
| `geometry`, `material`, `texture`, `calibration` | Geometric data, material assignment, surface imagery, or acquisition/calibration evidence. |
| `transcript`, `metadata`, `paradata`, `documentation`, `other` | Transcript, descriptive data, processing/interpretation rationale, supporting documentation, or unspecified function. |

### Transport archives

A physical file with `encodingFormat: "application/zip"` MUST carry `hdm:inventory`. Use `"complete"` with an array `hasPart` naming **every regular member exactly once**, including when there are zero members. Use `"opaque"` without `hasPart` to describe only the carrier. An opaque annotation is also available for other carrier formats. Complete inventories require a top-level ZIP. Format-native compounds such as DOCX, USDZ, GLB and GeoPackage MAY be treated as single files with their own media types. A representation dependency still needs recording when, for example, a GLB references an external texture.

A member MUST use a document-unique fragment and `@type: ["File","hdm:ArchiveMember"]`. It has exactly one `isPartOf` reference to its physical carrier and a string `hdm:memberPath` with the exact decoded name in that carrier. The carrier MUST list it. Per RO-Crate, the fragment identifies a contextual File. It does not assert that a sibling file exists when the package is unpacked. [RO-Crate file entities](https://www.researchobject.org/ro-crate/specification/1.3/data-entities.html)

A decoded member path is relative, slash-separated and case-sensitive. Spaces, Unicode characters, percent signs, plus signs and number signs are literal. A reader MUST NOT interpret encoded-looking text in a raw archive name as a URL. Directory entries belong to the carrier structure and MUST NOT appear as payload members. Reject duplicates, dot segments, empty segments, absolute paths, drive prefixes, backslashes, controls, symlinks, special files, file/directory conflicts and collisions after NFC/case folding that prevent safe portable resolution. Preserve original spelling for successful lookups. A reader MUST reject an unsafe or ambiguously encoded name before any extraction. Restrict resource consumption when inspecting compressed content. Keep an unsupported or uninspectable carrier opaque if the deposit policy permits it.

## 4. Objects, representations and dependencies

A local object, place, event or performance has a contextual identifier and an evidenced type, e.g. `Thing`, `Place` or `Event`. The physical subject and its digital representations have separate identities. A package MAY contain multiple subjects and any number of renditions. Each representation MUST have the following form.

| Field | Requirement |
|---|---|
| `@type`, `name` | Exactly `["CreativeWork","hdm:Representation"]` and a readable name. |
| `about` | One reference to a described subject. |
| `hdm:representationType` | Purpose or kind of rendition, for example `3d-master`, `3d-access`, `iiif-presentation`, `mets-mods`, `audio-master` or `oral-history-transcript`. |
| `mainEntity` | One reference to a physical file or archive member serving as entry point. |
| `hasPart` | Nonempty array of distinct deposited assets in this rendition, including its entry asset. |
| `thumbnail` | Optional single reference to a deposited image. |
| `mainEntityOfPage` | Optional single reference to a described contextual `WebPage` at an absolute HTTP(S) URL. The referenced page presents this particular rendition as its main entity. |

A root `mainEntity` can reference one or more primary representations. Consumers can discover the rest by their type and `about`. A file MAY list mandatory supporting assets as an array of distinct `dct:requires` references to other deposited assets. A node MUST NOT require itself. Traverse dependencies with a visited set. Archive membership, representation membership, derivation and a rendering dependency express different facts.

A consumer can select a particular rendition by its graph `@id` or by matching its subject and representation type. A rendered index SHOULD offer a link or stable HTML anchor for each rendition. Follow `mainEntityOfPage` for its human-facing page and `mainEntity` for its deposited entry asset. For example, an access model may point to a museum viewer as `mainEntityOfPage: {"@id":"https://museum.example/objects/24/model"}` and to its own GLB as `mainEntity`. Include a `WebPage` node for the viewer. A general record landing page can use `url` on the root. A representation may have a general `url`, but only `mainEntityOfPage` makes the more specific presentation assertion. An IIIF service endpoint belongs in a contextual service node or the deposited IIIF sidecar; its URL never establishes the existence of a deposited entry file. Readers should display the publisher’s external URL as a link and should verify viewer capabilities separately. [schema.org mainEntityOfPage](https://schema.org/mainEntityOfPage)

For a textured scan, a representation can name the OBJ as its entry point and include its MTL and PNG. The OBJ requires the MTL; the MTL requires the PNG. For a recorded performance the preservation master and an access video can share a subject, while each rendition retains its own entry file and rights. A transcript, motion stream and calibration sidecar can record the time base and offset. For a measured monument and a hypothetical reconstruction, preserve acquisition evidence, spatial reference system, units, transformations and interpretation rationale as appropriate to the represented assets. An external tiling or IIIF service can be linked contextually; its external resources MUST NOT be counted as deposited files. A classic schema.org `Dataset` at an absolute IRI would be an RO-Crate data entity: use a `CreativeWork` or `WebPage` for the external landing page, or a contextual `Dataset` with a fragment ID and an external `identifier`. [E-ARK 3D Heritage Model Data](https://3dhm.openpreservation.org/) · [glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)

## 5. Rights, provenance and changes across versions

| Concern | Guidance |
|---|---|
| Access, rights and consent | Set legal reuse terms with `license`. Use `dct:accessRights`, `usageInfo`, `copyrightNotice`, `creditText` and `hdm:rightsStatement` when needed. A `hdm:RightsStatement` MUST give at least a license, access description, usage condition, credit, copyright notice or description. Keep an institution's use policies and participant consent at their applicable scopes. Current repository permissions govern retrieval. |
| Provenance | A `prov:Activity` may reference `prov:used`, `prov:generated` and `prov:wasAssociatedWith`. `isBasedOn` expresses broad derivation. A production tool, source capture and responsible organization may be described separately. `hdm:humanReviewStatus`, `hdm:reviewer` and `hdm:confidence` can describe a review. All are optional. A confidence value in [0,1] needs an interpreted measure and does not establish independent verification. |
| Versioning | A single package snapshot MAY carry `version`, `hdm:versionSequence`, `hdm:versionStatus`, `hdm:manifestRevision`, `hdm:changeType` and `hdm:changeSummary`. Use `prov:wasRevisionOf` for a predecessor, `prov:specializationOf` for continuity of a logical entity, and `dct:replaces` or `dct:isReplacedBy` for supersession. `hdm:isLatestVersion` MUST be accompanied by `hdm:observedAt` and describes only that observation. Changes affecting fixity require a rebuilt inventory and renewed verification even if a repository retained its version identifier. |
| Signatures | An optional `hdm:SignatureObservation` describes a reported verification outcome with target `hdm:appliesTo`, `hdm:signatureType`, `hdm:verificationStatus`, `hdm:observedAt` and verifier `creator`. A consumer MUST NOT treat the source's status as its own cryptographic result. A detached receipt needs to identify the serialization and bytes signed. Avoid signing an inventory that contains its own signature's digest. |

Legacy manifests can express useful facts across all four areas. Migration SHOULD preserve corroborated roles, legal notices, versions, human review and sidecars without implying new evidence. A public URL, a reported checksum, a synthetic subject or a missing resource cannot be silently promoted to an independently verified asset. Private intake can retain unmatched legacy content without publishing it. [DCMI terms](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/) · [PROV-O](https://www.w3.org/TR/prov-o/)

## 6. Repository delivery

Discovery starts with the exact record version and the file listing supplied by its repository, or with a local directory. Look for the exact root filename. Use the actual top-level keys; an API URL ending in `/content` is not a suitable base for deriving sibling URLs. A resolver MAY derive repository-specific routes, but canonical identities, declared checksums and offline archive paths MUST remain usable without those routes.

For a public Zenodo ZIP, a supported route may expose `/records/{version-record-id}/files/{archive-key}/container/{member-path}`. The companion `/preview/` route serves a browser page. Obtain the raw archive key from the trusted listing. Percent-encode each raw URI path component once, maintaining the member path separators. Confirm download, browser preview, CORS and byte-range capabilities separately. Where authorized member access is unavailable, present the permitted archive download plus exact internal path and checksums. A redirect, a cached permission or a manifest-provided URL MUST NOT bypass the repository's current access policy. Credentials or expiring download tokens MUST NOT enter publicly distributed manifests.

A producer MUST reconcile the final staged/remote file list before publication, including uploaded and inherited version files, policy-approved generated derivatives and sidecars. Place the index in the deposit's own visibility scope. Keep restricted filenames, exact sensitive locations, credentials, personal metadata or participant consent documents outside public indexes where disclosure is unauthorized. A resolver or validator MUST NOT automatically fetch arbitrary extension IRIs or submit/publish repository records. [Zenodo records](https://help.zenodo.org/docs/deposit/about-records/)

## 7. Implementing the profile

The [JSON Schema](schema.json) and [SHACL shapes](shapes.ttl) can be used independently of WebHDP. Pin both contexts when validating RDF offline, preserve a meaningful document base, require an actual focus root and match assertions to the supported profile version. For scale, index node IDs, paths and reference targets by key. Stream payload bytes once per verification pass and bound decompression resources. Compare remote capability observations with the origin and visibility context in which they were obtained.

The [machine-readable Profile Crate](ro-crate-metadata.json) describes this **specification** using the base RO-Crate profile conventions. Deposit examples instead declare HDM conformance on their root Dataset. Before registration, the versioned profile IRI must resolve publicly to this specification, its Profile Crate and its validation artifacts. The maintainers should publish a cited, licensed version, run independent producer/consumer tests and document the review outcome. A published spec, persistent identifier, catalog entry and external endorsement are distinct events. [RO-Crate profile registration](https://www.researchobject.org/ro-crate/profiles)

The original specification prose is licensed under CC BY 4.0. Original software and machine-readable specification resources are licensed under Apache-2.0. Cite Dominik Ukolov, Digital Humanities, Friedrich-Schiller-University Jena. External standards, contexts and other third-party components retain their applicable notices and licenses. [Rights and credits](../credits.html)
