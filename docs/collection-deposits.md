# From one rendition to a collection of 221,004 records

An edition can give each scholar a stable way to cite a catalogue item while distributing the underlying records in a few large archives. HDM puts the edition, its subject, the available representations, their rights and the physical file inventory in the root. When a representation needs item-level access, its entry file can be a versioned Collection Index. An application can discover this from the deposit alone. The publisher chooses whether another representation, domain-specific selector or search service is also appropriate. [Collection Index specification](collection-index.md)

## A trial with openMusiXplora Edition 1

The local trial on 2 December 2026 used the source inventory at openMusiXplora revision `66fb0e3`, an edition locator, and 31 original native catalogue ZIPs recovered from a retained Portable distribution. Every input component used from that distribution matched its entry in the separately pinned edition inventory. The enclosing Portable distribution is an older build. Its other contents and the edition's other distributions fall outside this trial.

The producer kept the 31 ZIPs byte-for-byte, wrote a gzip-compressed index, and built a deposit root with the native catalogue as its primary rendition. For each original catalogue row it copied the source ID, raw carrier key, exact member path, decoded size and SHA-256. All carriers are opaque to the base profile. The optional verifier opened them, verified every listed whole member and produced a separate receipt. The package and verification receipts were generated locally without publishing the data.

| Measurement | Observed |
| --- | ---: |
| Native ZIP carriers / stored bytes | 31 / 396,307,341 |
| Unique keys / distinct verified native members | 221,004 / 221,004 |
| Uncompressed member bytes checked | 2,531,182,704 |
| HDM root with the primary rendition | 18,344 bytes |
| Additional gzip collection index | 11,448,678 bytes |
| Python full verification after package creation | 7.18 s |
| Python lookup of item `4013925` in a separate call | 1.40 s |

The times describe one local run with warmed filesystem caches on an Apple M5, macOS arm64, CPython 3.13.13 and Go 1.26.5. The verification timings exclude package preparation and network transfer. The whole reproduction command, including input checks, projection, exhaustive verification and byte-for-byte comparison of the two readers’ selected outputs, took 16.96 seconds. macOS `/usr/bin/time -l` reported a maximum resident set size of 80,805,888 bytes for the command. [Recorded trial result](../conformance/openmusixplora-edition1-result.json)

A lookup verifies the stored index, scans all keys and checks the selected carrier and member. Repeated individual calls therefore incur a scan for each key. A receiving institution serving frequent queries can build a local keyed cache tied to the exact descriptor, index and carrier digests and access decision. A full verification uses temporary disk. Test the local service's resources with its own packages, cache policy and storage.

For catalogue ID `4013925` in the trial namespace `urn:example:openmusixplora:edition:1:record`, Python and an independently written Go reader selected `records/e1/4013925.json` in `records-0011.zip`. Both returned 465,842 bytes with SHA-256 `a286b17d1d48de759d2226769af97750e7f2bf563cbfc81d2a06071cb66e24e8`. The two readers share the package and wire contract and use different parsing and extraction code. This comparison checks one selected authentic item in Go. Python performed the exhaustive pass.

## What should change in a source project?

| Producer or service | Integration decision |
| --- | --- |
| openMusiXplora | A successor edition can publish the HDM root alongside its existing record locator and indexes. Generate the interoperable index from the same authoritative build, compare each carrier and selected record with the existing resolver, and pin the new descriptor outside the deposit. Keep the existing catalogue identities, scholarly evidence, native JSON, CIDOC CRM and other RDF renditions, Portable block/range access, and edition-specific citation routes. Historical editions retain their original inventories and access methods. |
| WebHDP | When constructing a record, create the root after the final filenames, container layout and byte digests are known. A normal model, texture, recording or transcription can use the base profile alone. Emit a Collection Index when an authoritative item-to-byte mapping is available and the audience needs it. Run both verification scopes before staging the root. After authorized deposit, reconcile the returned edition and inventory. Record separate observations for direct download, ranges and browser access. |
| A survey consortium | Each custodian can retain its own versioned package and namespace. Two institutions may use an identical local tile key for different bytes. Record the provider namespace and the exact key. Offer approved language-specific viewer pages for the same rendition. A coordinating catalogue can link the partner deposits without assuming custody of their files. |
| Community or controlled-access archive | Publish only the inventory authorized for that audience. Keep protected identifiers, exact coordinates, paths and labels in an authorized package. A restricted service can verify its local copy. Its private receipt and access rules stay under the custodian's control. |

Native source inventories with an “all files” assertion need an explicit scope before adding a new descriptor. If two documents hash each other's serialized bytes, their build has a circular dependency. Define the source inventory's scope independently or archive the legacy inventory as historical evidence, then hash the finished root from a receipt held outside the package. Generic clients can download an original specialist index listed in a representation even when they cannot interpret its selectors. A conforming Collection Index points to exact stored members or indexed JSONL lines. Range offsets, generated database queries, on-demand RDF transformations and external object services require their respective contracts.

## Repeat the trials

The redistributable repository fixtures use small synthetic data. The catalogue example selects exact JSONL lines, including a trailing-space identifier and escaped JSON Pointer tokens. The survey example retrieves whole PNG tiles with duplicate local spellings across institutions and distinct Unicode spellings within one namespace. Both are included in the offline exchange kit. [Partner pilot](partner-adoption.md) · [Conformance evidence](conformance.md)

To repeat the full native trial, supply the matching edition inventory and Portable ZIP with its original `version/1/` layout. Set the two environment variables below to the authorized local files. The program checks the inventory SHA-256 `d306d073cfd0524016374095d445ea41e3a69e326f64a274f26612aa88883651`, verifies the recovered files, and creates a temporary projection. The source inputs are never modified. The source corpus is available separately from this repository.

```sh
go build -o /tmp/hdm-read ./readers/go
python tools/check_openmusixplora_collection.py "$EDITION_FILES_JSON" "$PORTABLE_ZIP" --go-reader /tmp/hdm-read
```

The example namespace is provisional. Neither a source project's adoption of HDM nor availability on a public origin follows from the offline results.
