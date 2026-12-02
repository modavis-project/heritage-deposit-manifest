# Collection Index 1.0.0

A collection can deposit millions of item descriptions, tile images or sound segments under a single edition identifier. This optional HDM convention lets a reader start at the edition's root descriptor, discover a secondary index, supply an exact local identifier and recover the corresponding bytes. It supports a regular file in a top-level ZIP and a particular JSONL record inside such a file. Existing applications can keep their scholarly catalogue, retrieval formats and subject identifiers.

The file convention identifier is `https://modavis-project.github.io/heritage-deposit-manifest/collection-index/1.0/`. The private release bundles the schema and documentation for offline conformance. The project rights notice covers the specification prose and row schema. The convention extends the **file** that serves as an index. The deposit root declares its base HDM profile as usual. The requirement words MUST, SHOULD and MAY have their BCP 14 meanings. [Row schema](collection-index/1.0/collection-index.schema.json) · [Requirements language](https://www.rfc-editor.org/rfc/rfc8174)

## Discover the index

The index MUST be a top-level HDM `File` with its exact stored byte count, SHA-256, canonical encoded file ID and root `hasPart` membership. It MUST meet all of these conditions.

| Property | Requirement |
| --- | --- |
| `conformsTo` | One JSON-LD reference object with the exact convention identifier. |
| `hdm:roles` | The array contains `collection-index`. Other evidenced roles may be included. |
| `encodingFormat` | `application/x-ndjson` for plain UTF-8 NDJSON, or `application/gzip` for a gzip stream whose decoded content is this NDJSON. These are the wire spellings accepted by this convention. |
| `about` | An array of unique `{"@id":"…"}` references to permitted top-level ZIP carriers in the same graph. Each carrier has `encodingFormat` equal to `application/zip` and a HDM `complete` or `opaque` inventory. An empty array permits an empty index. |

A consumer discovers every file declaring the supported convention IRI. The publisher SHOULD also give the collection a normal representation with this index as its `mainEntity`. This lets a core reader display the representation even without lookup support. A client verifies or offers a download of the index and its named carrier files when the index format or carrier codec is unsupported. In that case it makes no individual-item verification claim.

For example, the index stored as `tiles.jsonl` can carry the following fields in addition to its ordinary physical file metadata. The graph encodes the carrier filenames in URI segments. Rows carry the original filenames.

```json
{
  "conformsTo": {"@id": "https://modavis-project.github.io/heritage-deposit-manifest/collection-index/1.0/"},
  "hdm:roles": ["collection-index"],
  "encodingFormat": "application/x-ndjson",
  "about": [{"@id": "coastal%20%2B%20west.zip"}, {"@id": "north%20%232.zip"}]
}
```

A reader MUST bind a lookup to a specific descriptor or trusted descriptor receipt, the selected index file and its stored SHA-256, and the declared SHA-256 of each carrier it uses. These hashes cover the original stored bytes, including ZIP packing and gzip headers. A mirror is interchangeable for a given asset only when it supplies the same bytes. An index is scoped to its descriptor. An original ID used across successive editions does not prove that the edition, representation, archive layout or record bytes stayed the same.

## Write the row stream

One JSON object occupies each physical line. A writer MUST use UTF-8 without a BOM and a final LF after every object, with no raw carriage returns or blank lines. An empty stream is valid. A gzip file MUST consist entirely of one or more complete RFC 1952 members. Their outputs concatenate in order, and any extra padding or trailing data is invalid. Readers MUST reject duplicate JSON object keys, malformed UTF-8, unpaired surrogate escapes in strings, invalid JSON and nonfinite numeric literals. Every row and selector has exactly the fields defined below. The per-row JSON Schema checks structural details. Ordering, uniqueness, unsigned sizes, graph binding, pointer evaluation and fixity also require procedural checks. [JSON](https://www.rfc-editor.org/rfc/rfc8259) · [gzip](https://www.rfc-editor.org/rfc/rfc1952)

| Required row field | Meaning |
| --- | --- |
| `namespace` | A namespace beginning with lowercase `https://` or `urn:` under the syntax below. It identifies a naming authority or scheme and does not require network access. |
| `id` | A nonempty string of Unicode scalar values. Preserve leading zeros, leading and trailing spaces, case and character composition. |
| `carrier` | Raw, single-segment, case-sensitive deposited ZIP key. It MUST exactly match a file authorized through this index's `about` array. Percent signs, spaces and Unicode are literal. |
| `member` | Exact raw slash-separated path of a regular member. Apply the HDM path, uniqueness and portability requirements within each carrier, including for previously opaque carriers. Never derive paths from the item ID. |
| `memberBytes` | Uncompressed member length as a canonical unsigned decimal string, zero through 18446744073709551615, without extra leading zeros. |
| `memberSha256` | SHA-256 of the entire uncompressed member, using 64 lowercase hexadecimal digits. Without a selector, these are the returned bytes. |

An HTTPS namespace MUST have a host, optionally followed by a decimal port from 1 through 65535. Use a domain name, IPv4 address or bracketed IPv6 address. User information, percent escapes in the host and interface-local IPv6 zone identifiers are prohibited. A URN namespace MUST have a 2–32 character RFC 8141 namespace identifier, with ASCII letters or digits at both ends and only ASCII letters, digits or hyphens inside, followed by a colon and a nonempty namespace-specific string. Projects SHOULD use an HTTPS namespace under their control or a URN assigned under a suitable registered namespace; syntax validation alone cannot establish naming authority. Both forms exclude whitespace, control characters, malformed percent escapes and the characters `<`, `>`, `"`, `{`, `}`, `|`, backslash, caret and backtick. [URN syntax](https://www.rfc-editor.org/rfc/rfc8141)

Rows MUST be strictly ascending by the pair `(namespace, id)`, comparing each UTF-8 byte sequence lexicographically as unsigned bytes. A repeated pair in the same index is invalid. Equal IDs in different namespaces, separate editions or separate indexes remain independent. Two locators may refer to the same member. They MUST agree on the member's size and digest. A publisher MAY cover a selected subset of the carrier's members. Each indexed member in a carrier with a complete root inventory MUST agree with the corresponding root graph entry. For an opaque carrier, optional locator checks verify the indicated bytes and keep the base inventory policy intact.

The caller supplies the index ID as well as both parts of the lookup key. Comparing translated labels or constructing an ID from a filename changes the query. A whole-member digest checks the bytes bound by the publisher. An application that needs an embedded catalogue identity can additionally run its domain validator.

## Select one JSONL record

The only optional row field in this edition is `selector`. Its presence declares that the member itself is LF-terminated, UTF-8 NDJSON and that every line is a valid JSON object under the same framing and duplicate-key rules as the index. The selector has exactly four fields.

| Selector field | Requirement |
| --- | --- |
| `line` | A one-based line number written as a positive JSON integer without fractional or exponent syntax. The largest value is 9007199254740991. |
| `pointer` | A nonempty JSON Pointer in the RFC 6901 string form, starting with `/`. Evaluate escaped tokens on the object from that line. Decimal array indexes follow the RFC's canonical grammar. The final value MUST be a string exactly equal to the row's `id`. |
| `bytes` | Positive canonical decimal string. This is the length of the exact selected line **including its LF**, and MUST be at most `memberBytes`. |
| `sha256` | Lowercase SHA-256 of those same line bytes, including LF. |

The line number and pointer provide a deterministic selection without executing code, following URLs or defining a project-specific expression language. The identifier need only match at the specified line and pointer. A separate evidence namespace can use a different pointer in the same package. A partner requiring a different record syntax can continue using its existing format through a distinct file convention. [JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901)

For instance, a record ID stored under `profile.id` uses `/profile/id`. A key literally named `source/id` uses `/source~1id`. To produce a digest, hash the deposited UTF-8 line directly. Re-encoding the parsed object, removing its final LF or normalizing its text can yield different bytes. For a PNG asset, omit the selector and hash its entire uncompressed file.

## Verification and coverage

| Operation | Evidence a reader can report |
| --- | --- |
| Discovery | A graph-valid base manifest identifies a supported index, its storage encoding and permitted carriers. |
| Index scan | The exact stored index bytes match the descriptor; the complete decoded row stream has valid shape, order and unique keys. All referenced carriers are allowed. A verified scan establishes whether a key occurs in this index. |
| Selected lookup | In addition to a verified scan, the selected carrier matches its declared bytes and digest. The reader validates the ZIP directory and checks its member names and sizes against any complete root inventory. It verifies the selected regular member and its whole uncompressed digest, plus the designated JSONL line and embedded ID when present. It releases bytes only after all checks succeed. |
| Full collection-index verification | Every row passes the preceding checks. Each referenced carrier and distinct indexed member is inspected. Conflicting claims for the same member are rejected. This establishes coverage of the rows the publisher declared. |
| Full deposit verification | The base package verifier covers every deposited file and every member of each base-declared complete archive. Running both verifiers establishes both coverage scopes. |

A verifier MUST fail its claimed scope on any malformed input, unsupported requirement, digest mismatch, missing carrier or missing selected member. It MUST enforce maximum sizes and bounded decompression before and during archive access. Readers MAY cache verification only against the exact descriptor/index/carrier fingerprints and the same access context. Expiring URLs, ranges, CORS or public download availability need separate observations. Provider-specific acceleration may offer options such as requesting a ZIP byte range; a range or sampled direct-member result alone does not establish a whole-carrier verification receipt. Verify the complete carrier or use separately trusted evidence covering that exact carrier and explicitly report the source and scope of such evidence.

The reference verifier scans the index once after checking its stored bytes. For a full verification it stages work in a temporary SQLite database, processes each carrier and distinct member once and discards the database after use. This supports a logical key order different from the physical archive order. A selected cold lookup scans the index and verifies only its chosen carrier and member. Configure quotas for temporary disk, total bytes and expanded data in the deployment. Default reference ceilings include two million rows, one GiB of stored index, two GiB decoded, 64 KiB per index line and 64 MiB per line in a JSONL record member. Core ZIP path/format and per-carrier directory ceilings apply to each touched carrier. These operating limits can vary between implementations; a reader that reaches a limit must surface an incomplete verification.

The root index and locator may disclose names, locations or personal identifiers even if the media are restricted. Apply the audience and rights of each component to the index and receipts themselves. Keep edition-level public metadata and restricted inventories in their respective authorized scopes. Hash comparison alone establishes byte integrity relative to a trusted declaration.

## Run the reference implementation

From a repository checkout with the HDM reader installed, run the following commands.

```sh
hdm collection list examples/collections/catalogue
hdm collection verify examples/collections/catalogue records.jsonl.gz
hdm collection verify examples/collections/scan-series tiles.jsonl
```

A producer can validate and encode an ordered plain NDJSON stream with `hdm collection write input.ndjson records.jsonl.gz --gzip`. Include the stored output in the frozen file plan with its file-scoped declaration and carrier references, then run the ordinary package writer and both verifiers. Create the descriptor after the locator and ZIPs are final to avoid circular hashes.

The Python API offers `discover_indexes`, `read_rows`, `write_index`, `verify_collection` and `lookup_collection` in `hdm.collection`. Passing `destination=` to lookup writes the exact selected bytes atomically to a fresh path outside the package. Its receipt includes the descriptor and index digests, carrier digests, scanned row count, number of members and selectors verified, selected size/digest and verification time. An absent key in a valid index means that this edition's index does not identify it. It makes no claim about other editions or collections.
