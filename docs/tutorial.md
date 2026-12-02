# Read a record, then build one

Start in the root of a local HDM checkout. Use Python 3.11 or newer. The first install downloads dependencies. The following example operations work offline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[rdf]'
hdm verify examples/vessel --shacl
hdm show examples/vessel '#source-view'
hdm locate examples/vessel '#clay'
```

The verifier reports two deposited files (69,507 bytes), four archived members (142,643 uncompressed bytes), and a passing SHACL result. The descriptor has a separate checksum in the receipt. Open the [worked vessel record](examples/vessel/index.html) to follow the same relationships visually.

## Retrieve the file you actually need

The vessel's entry file is an OBJ. Its material library requires a clay texture. The top-level PNG is a convenient preview. The returned locator for the texture is:

```json
{
  "key": "terracotta-vessel.zip",
  "memberPath": "vessel/export/geometry/images/clay.png"
}
```

Use a new directory for the output and extract the member after verifying the package. An independent Go program reads the representation without invoking the Python implementation.

```sh
work=$(mktemp -d)
hdm extract examples/vessel '#clay' "$work/clay.png"
go run ./readers/go examples/vessel '#source-view'
```

The Go reader prints the digest, label and size for the mesh, material and texture. It checks the uncompressed member bytes. The preview and catalogue CSV serve other purposes and fall outside this selection.

## Produce and display a deposit

A packager supplies a separate plan containing the record metadata, object references, entry files, dependency edges and actual raw file keys. Copy the two original files into a clean staging directory, then run:

```sh
mkdir "$work/staging"
cp examples/vessel/terracotta-vessel.zip examples/vessel/terracotta-vessel.png "$work/staging/"
hdm build "$work/staging" --plan examples/plans/vessel.json
hdm verify "$work/staging" --shacl > "$work/receipt.json"
hdm diff examples/vessel "$work/staging"
hdm render "$work/staging" "$work/site"
python -m http.server 8000 --bind 127.0.0.1 --directory "$work/site"
```

Open `http://127.0.0.1:8000/#source-view`. The diff has empty change lists. The standalone HTML page links to a `files/` directory containing the exact deposit, including its descriptor. An institution can host the page at its own record URL and link it to a repository DOI. GitHub Pages serves the same kind of page for the five teaching records. The Zenodo record landing page remains under Zenodo's control.

A rendered site contains copies of the input bytes and the complete inventory. Choose hosting with the same authorized audience. For an embargoed performance or sensitive excavation, use separately approved public catalogue metadata on the public landing page and keep the full export within the protected repository or access-controlled service. `render --snapshot` additionally requires successful reconciliation to an explicitly identified public edition.

## Choose a verification level

| Command | Question it answers |
| --- | --- |
| `validate MANIFEST [--shacl]` | Does the serialized graph identify a supported profile, unique assets and consistent relationships? |
| `verify DIRECTORY [--shacl]` | Does the complete flat package match the declared files and bytes, including every indexed member? |
| `show DIRECTORY [REPRESENTATION]` | Which subject, entry, parts and transitive dependencies describe this rendition? |
| `locate DIRECTORY ASSET` / `extract DIRECTORY ASSET DESTINATION` | Where are the bytes, and can a verified copy be written outside the package? |
| `diff BEFORE AFTER` | Which declared locations, bytes and descriptions changed between two valid graphs? Verify each package to establish actual byte changes. |
| `snapshot` / `reconcile` | Does the complete observed repository inventory agree with this package, including the actual descriptor bytes? |
| `intake` / `migrate` | What did a previous HDM document declare, and which of its claims can be carried into a verified deposit? |

Use `validate --base-iri https://museum.example/record/ro-crate-metadata.json` when testing relative and absolute identifiers at a specific document location. Supply the package document IRI representing its directory. A Zenodo download endpoint ending in `/content` does not provide that base.

Run `hdm COMMAND --help` for arguments. Successful commands write JSON to standard output. Failed commands return a nonzero exit code. Deposit manifests are created exclusively unless replacement is explicitly requested. Extraction, rendering and private intake each require a fresh destination. Store receipts and observations outside the deposit. [Authoring guide](authoring.md) · [Zenodo workflow](zenodo.md) · [Legacy migration](migration.md)

## Try repository resolution offline

The repository simulation includes a separate, edition-bound copy of the folios record and synthetic API responses. Its public inventory reconciles all three top-level keys, including the descriptor. Switching to its restricted observation suppresses direct downloads. The fictitious repository ID is only for local testing. [Run the offline simulation](../examples/repository/README.md)

Read the exact record version from its inventory and root descriptor alone. This offline command reads no scientific payload:

```sh
hdm discover --snapshot examples/repository/snapshot.json \
  --descriptor examples/repository/package/ro-crate-metadata.json \
  --representation '#north-reading'
```

The result identifies the north folio, its entry `north.txt`, and the repository route for the simulated edition. Without `--representation`, it lists the available renditions. For a future public record that actually carries this profile, use `hdm discover --record-id VERSION_RECORD_ID`. Discovery reads at most 8 MiB of descriptor data in the CLI. This limit is independent of the total scientific payload size. It checks the returned descriptor bytes against the repository inventory before interpreting its graph. Reading a representation's payload and verifying its own SHA-256 is a subsequent operation.


## Select a catalogue entry or survey tile

List the declared indexes before choosing one. The final space in the catalogue query below is part of the source identifier. The survey query selects the northern custodian's version of the tile. The same tile key in the coastal namespace selects a different PNG.

```sh
hdm collection list examples/collections/catalogue
hdm collection lookup examples/collections/catalogue records.jsonl.gz urn:example:catalogue:records 'A '
hdm collection verify examples/collections/catalogue records.jsonl.gz
hdm collection lookup examples/collections/scan-series tiles.jsonl urn:example:survey:north 'L02/東:0,1'
hdm show examples/collections/scan-series '#scan-view'
```

Add `--output PATH` to a lookup to save the verified bytes to a fresh file outside the deposit. The catalogue example returns a 48-byte JSONL line including its LF. The survey example returns a 268-byte PNG. Inspect `presentationPages` for the supplied Arabic, German and English viewer labels and the source's preferred page. The example.org presentation URLs illustrate the declaration. [Collection Index specification](collection-index.md) · [Partner pilot](partner-adoption.md)
