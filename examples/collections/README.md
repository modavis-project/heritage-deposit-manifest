# Collection index examples

Each subdirectory is a complete, offline deposit with a root `ro-crate-metadata.json`, a collection index and its referenced ZIPs. All records, images, identifiers and partner names used here are synthetic. The original examples use Creative Commons Attribution 4.0 International. The illustrative language-specific page URLs use reserved example domains. No remote service or museum account is needed.

| Deposit | Representation | Index | What to retrieve |
| --- | --- | --- | --- |
| [Catalogue](catalogue/ro-crate-metadata.json) | `#catalogue-view` | `records.jsonl.gz` | Five instrument-catalogue and documentation records and one evidence entry in two shared JSONL blocks in one ZIP. |
| [Scan series](scan-series/ro-crate-metadata.json) | `#scan-view` | `tiles.jsonl` | Five calibration tiles in two partner archives. Each PNG contains an 8 × 8 synthetic RGB pattern with a distinct control pixel. |

## Catalogue records and evidence

This example illustrates how a catalogue with separate source evidence, such as openMusiXplora, can retain its original keys and record layout. The outer ZIP has an opaque base inventory. Its optional index supplies a locator for each catalogue or evidence entry. The namespace distinguishes the catalogue record `A` from the evidence row `A`. The catalogue also contains `A ` (a trailing ASCII space), `a`, `العود` and `笙`. Preserve these strings exactly, including their whitespace and case.

With the reference tools installed, run the following from the repository root. The quotes around the ID preserve its trailing space. The Go reader emits a JSON receipt. To save the verified bytes, add `--output` followed by a fresh path outside the deposit.

```sh
hdm collection verify examples/collections/catalogue records.jsonl.gz
go run ./readers/go collection examples/collections/catalogue records.jsonl.gz urn:example:catalogue:records 'A '
```

The selected bytes are the second line of `records/musical.jsonl`, including its final LF.

```json
{"profile":{"id":"A "},"label":"Handbell case"}
```

The selected line has 48 bytes and SHA-256 `414f17129c38d248d0c39a9cd08f68e5c942f427bde86d37318c7c9414944f95`. The complete 234-byte member has SHA-256 `261732930de646aff4889f55ec64b8d172c8026a46dfc2947e8fa6fc40ad817f`. The catalogue selector uses JSON Pointer `/profile/id`. The evidence selector uses `/source~1key/~0id` to address the literal keys `source/key` and `~id`.

## Distributed survey imagery

The coastal and northern surveys reuse the same tile key `L02/東:0,1` and ZIP member path `tiles/L02/0,1.png`. Both surveys can publish that key because their namespaces differ. North gives its ZIP an opaque inventory. Coast also describes every member in the root descriptor. For the coastal ZIP, its index and root member claims must agree. Each tile locator selects the entire original PNG.

```sh
hdm collection verify examples/collections/scan-series tiles.jsonl
go run ./readers/go collection examples/collections/scan-series tiles.jsonl urn:example:survey:north 'L02/東:0,1'
go run ./readers/go collection examples/collections/scan-series tiles.jsonl urn:example:survey:coast 'L02/東:0,1'
```

The northern PNG has SHA-256 `e5947ac18f99a6fdcd200ee62d88c56fb12be5eff4c0fa16f3873cdc0e6ab281`. The red and green channels of its upper-left pixel both have value 85. The coastal PNG has value 45 in those channels. Two other northern identifiers differ only in the Unicode encoding of É, one U+00C9, the other U+0045 followed by U+0301. Both keys select different tiles. The keys are opaque even when they resemble levels and coordinates. ZIP member paths and deposited filenames have their own portability and safety rules.

The representation's preferred landing page is English. German and Arabic WebPage entities point back to the same representation with `mainEntity`. Each has a title in the indicated language and one `inLanguage` value. The `https://example.org/museum/scan-series/…` addresses illustrate the links a host institution would supply. The deposit and its index are usable offline.

## Check the examples

```sh
python examples/collections/build_examples.py --check
python tools/check_partner_vectors.py
go test ./readers/go
```

The [shared lookup vectors](../../conformance/collection-vectors.json) cover every positive example, plus exact keys absent in the requested namespace. The Python and Go readers can run the same vectors independently. A selected-item receipt covers the stored index, scanned key order, selected carrier, uncompressed member and returned bytes. The Python full-index verifier additionally checks all referenced carriers, members and selectors. [Collection index specification](../../docs/collection-index.md)
