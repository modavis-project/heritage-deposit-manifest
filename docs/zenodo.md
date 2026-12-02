# Using HDM with Zenodo

The standalone descriptor is a regular deposit file at the record root. Additional files may be loose or packaged. Use HDM member locations to recover data from an archive, including when a repository has no archive browser. When Zenodo supports a direct ZIP-member route, readers can offer a link without modifying the deposited ZIP.

## Offline and public reads

Record the **numeric edition record ID**, host and actual version DOI when supplied. A concept DOI identifies a family that may gain later versions. Resolve a DOI through the repository and inspect its explicit version metadata. Embed the version landing URL or version DOI in root `identifier` to bind exported links to an edition, including when preparing a draft with an allocated version identity. Use the host and ID returned by the draft API. [Zenodo versions](https://help.zenodo.org/docs/deposit/manage-versions/) · [DOI reservation](https://help.zenodo.org/docs/deposit/describe-records/reserve-doi/)

```sh
hdm snapshot --record-id 18966774 > observations.json
hdm snapshot --record record-response.json --page files-page-1.json > observations-offline.json
hdm locate staging/ro-crate-metadata.json 'model.glb' --snapshot observations.json
hdm reconcile staging --snapshot observations.json
```

Store inventory observations outside the staged package. `snapshot --record-id` makes anonymous GET requests to the public API on the selected production or Sandbox host. The offline alternative reads local metadata only. For paginated inventories supply every page in traversal order with repeated `--page`. Record metadata alone can support discovery. Public download links require a complete saved file listing. Exact reconciliation requires the complete linked file listing. The adapter limits response size, follows only this host and record's supported pagination links, and declines redirects. A live snapshot records UTC completion time in `observedAt` and the origin of that timestamp in `observationSource`. Saved responses retain an unknown capture time unless you supply the documented original capture timestamp with `--observed-at` (RFC 3339, including timezone). Normalization time cannot stand in for capture time. The normalized file rows omit actionable URLs. Only the edition-bound resolver constructs links. A failed or partial inventory is grounds to retry later. The reference adapter cannot inspect an authenticated draft. A WebHDP service with authority over that draft can compare the staged package through its own client before submission.

Access is the effective published file visibility. A public landing page, a license, a filename, an available preview, or an archive containing mixed subject matter cannot establish it. An explicit restriction or active embargo blocks public links. Unknown access or an unknown edition binding also suppresses direct links. A known conflicting edition is an error. Cached observations can age. Recheck before offering links or publishing an index elsewhere. A private manifest is subject to the same repository access controls as the other files. Do not copy restricted inventories into public HTML. [Zenodo file visibility](https://help.zenodo.org/docs/deposit/manage-files/)

A packaged [offline example](../examples/repository/README.md) includes public and restricted snapshots of the same simulated deposition and exercises reconciliation without a Zenodo account.

## Discovering the descriptor without a local payload copy

Use the version record ID to discover a deposited root descriptor. The anonymous reader first obtains the record’s file inventory, checks the exact case-sensitive key `ro-crate-metadata.json`, then retrieves only that file. A qualifying row must be public and completed, with a known positive byte size and at least one supported digest. The downloader uses an exact HTTPS content endpoint on the selected Zenodo host, accepts raw JSON, octet-stream and `text/plain` delivery for that exact key, and rejects redirects, partial responses, size conflicts or other media types. The media type describes the transport. The downloaded bytes still need to match the inventory digest and parse as the edition-bound Heritage Deposit Manifest. The default descriptor transfer limit is 8 MiB. A caller may explicitly increase it within the package metadata ceiling.

For a published record use `hdm discover --record-id ID`. Add `--host sandbox.zenodo.org` to select Sandbox. To select a representation, pass `--representation '#id'`. To inspect the supplied folio example offline, run:

```sh
hdm discover --snapshot examples/repository/snapshot.json --descriptor examples/repository/package/ro-crate-metadata.json --representation '#north-reading'
```

The same operation can use original descriptor bytes and saved API observations in Python. This runnable example reads neither of the folio transcription files:

```python
import json
from pathlib import Path

from hdm.zenodo import discover

example = Path("examples/repository")
snapshot = json.loads((example / "snapshot.json").read_bytes())
original_bytes = (example / "package" / "ro-crate-metadata.json").read_bytes()
result = discover(snapshot, original_bytes)
receipt = result["receipt"]
assert receipt["status"] == "descriptor-verified"
assert receipt["editionBinding"] == "bound"
assert receipt["payloadsVerified"] is False
print([n["name"] for n in result["manifest"]["@graph"]
       if "hdm:Representation" in n.get("@type", [])])
```

For a conforming published record, use `discover_record(version_record_id, host="zenodo.org")`. When the record lacks this descriptor, the reader reports the absence without downloading scientific payloads. A missing file, unavailable permissions, incomplete listing, malformed UTF-8/JSON, failed graph validation or conflict with the selected edition all prevent a positive discovery receipt. Exact archive members or separately linked sidecars cannot substitute for the root descriptor.

The receipt records the repository’s digest algorithms and values, the locally calculated descriptor SHA-256, observation time where supplied, verification time and scope. A match against a repository-reported MD5 supports checking transport errors; it does not supply an independently published SHA-256 or digital signature. Each payload's hash remains a claim until those payload bytes are recovered and checked. [Checked public and restricted simulations](../examples/repository/README.md)

## Resolving an archive member

The portable locator is **specific edition + exact container key + exact member path**. Package validation rejects unsafe or ambiguous paths. Render route paths by percent-encoding each UTF-8 segment once. A plus sign in a filename is a literal plus; spaces, percent signs and number signs also require encoding. Preserve spelling and case. A deposited ZIP containing `models/Flöte #1.obj` and another ZIP containing the same path identify different assets.

The public adapter can build `/records/{id}/files/{zip}/container/{member}` for downloading and the corresponding `/records/{id}/preview/{zip}/container/{member}` for a possible HTML preview. It returns these candidates only for a public, edition-bound record with that exact key, compatible observed size/fixity, and a matching ZIP name and MIME type. Unsupported containers and unsuccessful native access fall back to the deposited bytes using `/api/records/{id}/files/{key}/content` plus the original member path. When an archive is declared opaque there are no independently inventoried member assets. Derived responses distinguish uncached validation, byte-range and CORS capabilities. A download route is insufficient evidence that a browser can seek in video, stream a point cloud or load dependent files. [InvenioRDM 14 archive access](https://invenio-software.org/blog/2026-08-07-invenio-rdm-14/)

Two public examples illustrate this distinction. The OMARO ZIP's Markdown member returned 8,428 bytes, and the Tulix Mul ZIP's material definition returned 214 bytes. Each direct download matched the locally decompressed member. On these observations the member routes returned HTTP 200 on bounded range requests without cross-origin permission. The respective top-level ZIP content routes accepted bounded ranges. Provider-advertised API container listing can fail independently of the browser route. Check the actual target and retain whole-archive retrieval. [OMARO file](https://zenodo.org/records/21442777/files/omaro-v0.1.0-source.zip/container/omaro-v0.1.0/MODAVIS_VAO_INTEROPERABILITY.md) · [Tulix Mul material file](https://zenodo.org/records/3337767/files/TulixMul_1.zip/container/TulixMul_1.mtl)

## Checking the bytes returned for one asset

`hdm witness` compares the complete bytes of one loose file or one directly addressable ZIP member with the SHA-256 and size in an edition-bound descriptor. Use an asset's graph identifier, such as `north.txt` or `#clay`. A representation may have several required files. A separate witness covers each file selected for checking.

Try the saved folio deposit from the repository root. Both the original descriptor and the full sample are local, so this command works offline.

```sh
hdm witness north.txt --snapshot examples/repository/snapshot.json \
  --descriptor examples/repository/package/ro-crate-metadata.json \
  --sample examples/repository/package/north.txt --max-bytes 31
```

The receipt identifies Sandbox version `90000000000000000011`, records `scope: "top-level-file"` and reports 31 bytes with SHA-256 `ec954f33576d2b9b4998bcec2f1876e496948178e9076bbfc69056e8dd73ee0c`. With `source: "supplied-bytes"` and `routeObserved: false`, the download URL is a candidate derived from that inventory. The receipt timestamps the local check in `verifiedAt`. The time of the inventory capture is unknown in this fixture and appears as `observedAt: null`.

For a public edition that contains a HDM descriptor, use `hdm witness 'ASSET' --record-id ID`, substituting the exact asset and numeric version record ID. Add `--host sandbox.zenodo.org` for Sandbox. A successful live check records `source: "public-download"` and `routeObserved: true` only after a full anonymous identity-encoded GET returns matching bytes. The descriptor has a separate `descriptorSource` and `descriptorSha256`. A redirect, partial response, size or digest conflict, unconfirmed access, or unsupported member route stops the check. The witness never substitutes a preview or downloads a whole archive on a member's behalf.

For example, the vessel test selects `#clay` at `vessel/export/geometry/images/clay.png`. Its receipt reports the **24,022 member bytes**, their SHA-256 `483d88fa03d6a4ea0a042c0e132d559ce9f84f383c50688ac2b522c125b2b6ad`, and the separate declared SHA-256 of `terracotta-vessel.zip` in `carrierDeclaredSha256`. Here `carrierBytesVerified` is false. A check of the deposited ZIP as a top-level file would cover the carrier bytes. A live check records the supplied HTTP media type separately from the descriptor’s declared format. Saved bytes have no observed response media type. Range and browser CORS remain `untested` in both receipts. [Vessel package](../examples/vessel/ro-crate-metadata.json)

The selected-response cap defaults to 8 MiB. Set `--max-bytes` to an integer from 1 byte to 64 MiB, inclusive. A zero-byte declared file can be checked with any positive cap. The reader checks the declaration before requesting the payload, bounds the response, and requires its exact size. A two-byte change to an archive can alter its container digest while leaving a selected member unchanged. Keep both identities when recording evidence. For larger transfers or complete deposits, use local package verification and the inventory reconciliation below.

## Reconciliation and WebHDP integration

An exact reconciliation compares **every** planned top-level key, including `ro-crate-metadata.json`, with the complete repository inventory. It compares sizes and reported checksums. If Zenodo supplies only MD5, use the verified staging directory to compute both local SHA-256 and MD5 over the same file. The descriptor is compared against its actual serialized bytes. Extra, missing, incomplete, unverified or conflicting files make the receipt unsuccessful. A receipt identifies the host, numeric version record and version DOI when supplied, SHA-256 of the exact descriptor serialization, repository observation time or unknown, and the separate local verification time. `inventoryMatches` records a complete matching observation; `ok` additionally requires binding to this exact edition. A successful comparison is a match to repository metadata. Full end-to-end cryptographic verification requires re-reading returned bytes and comparing their SHA-256. Minor post-publication corrections can retain a DOI, so retain checksums and re-run reconciliation after corrections. [Zenodo correction policy](https://help.zenodo.org/docs/deposit/manage-files/#modify-files-after-publication)

WebHDP's Alpha-5 publication service already has draft creation, upload, publish, version and recovery points. In Alpha-6, generate the descriptor after the final selection of files and LOD exports, from exactly the staged bytes. Include it in the upload set and current deposit quota. After every rewrite or upsert, reconcile the uploaded keys before allowing the existing publish operation to proceed. Keep receipts, credential references and failed or private review evidence outside public deposit files. One final prepublish check should account for disabled exports, owner changes to the draft, retry state and any incompletely uploaded files. [WebHDP draft and upload service](https://github.com/Digital-Humanities-Jena/webhdp/blob/v0.1.0-alpha.5/services/hdpc_zenodo_service.py#L952) · [File upload](https://github.com/Digital-Humanities-Jena/webhdp/blob/v0.1.0-alpha.5/services/hdpc_zenodo_service.py#L1297)

On ambiguous network outcomes, first retrieve the already known deposition or published-record ID and compare the file set. Continue the recorded operation only when the observed state justifies it. Substantive changes belong in a new version and a new descriptor built against that version's identity. Cataloguing an older record can remain a local read-only activity. Do not patch historical files to create the appearance of an original manifest. The HDM adapter itself creates, uploads and publishes nothing. [WebHDP remote recovery](https://github.com/Digital-Humanities-Jena/webhdp/blob/v0.1.0-alpha.5/services/hdpc_zenodo_service.py#L332) · [Version creation](https://github.com/Digital-Humanities-Jena/webhdp/blob/v0.1.0-alpha.5/services/hdpc_zenodo_service.py#L1880)

Zenodo documents a default maximum of 100 files and 50 GB for a deposit. Reserve one file slot and space for the index, plus any required discipline-specific companions. Direct-member extraction has different instance-specific limits. A multi-GB archive may remain appropriate for preservation while a separate small root GLB or other self-contained rendition supports interactive access. [File limits](https://help.zenodo.org/docs/deposit/manage-files/) · [Additional quota](https://help.zenodo.org/docs/deposit/manage-quota/)
