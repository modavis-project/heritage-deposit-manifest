# Migrating CHRFM 1.1 packages

A nested `chrfm.jsonld` and the paired record/files CSV templates are intake formats. The migration tool writes and validates a separate Heritage Deposit Manifest 1.0.0 descriptor named `ro-crate-metadata.json` using RO-Crate 1.3. Keep the old source, the private review plan, and a complete copy of the input payloads. Original file and directory names can reveal restricted subjects. Keep all review artifacts outside the staged deposit.

## Run the migration offline

1. Put the intended top-level payloads in a new staging directory. Record who approved the material and how rights or consent were checked according to your institution’s practices.
2. Run `hdm intake old/chrfm.jsonld --output private/review.json`. For CSV use `hdm intake old/record.csv --files-csv old/files.csv --output private/review.json`. Keep both CSV tables unchanged, including any locally added columns.
3. Review the `plan` object in that file. Supply the record name, description, publication date and license from reliable sources. The record URL can identify a package without identifying a cultural object. Supply a separate `about` subject when documenting a rendition. Review roles, MIME, rights, contribution and version claims. Use the source’s license URI when its terms are known. Where the rights holder has deferred a decision, the reviewed plan may identify a described local rights statement that accurately records that status. Keep a package with undecided permissions within its authorized scope.
4. For every legacy ID in `legacyMap`, identify either a real uploaded root key or a container and its exact internal path. Express new archive layout in the plan's `files`. A path such as `views/model.glb` alone cannot distinguish which of two ZIP files contains it. For each transport ZIP explicitly choose `complete` or `opaque`; member placements require `complete`. Verify that the plan matches the full staging directory, including nonlegacy preservation companions deliberately added to the new edition.
5. Run `hdm migrate old/chrfm.jsonld staging --plan private/review.json` then `hdm verify staging`. With CSV, pass the same `--files-csv` used for intake. The writer streams actual bytes, computes SHA-256, checks supported imported digest and size claims, and writes the new descriptor only after validation. Run `hdm verify staging --shacl` when the RDF extra is installed.

For example, a formerly loose file might now have this review mapping:

```json
{
  "legacyMap": {"#f/photo": {"key": "release.zip", "memberPath": "data/tone.txt"}},
  "files": {
    "release.zip": {
      "mediaType": "application/zip", "roles": ["delivery"], "inventory": "complete",
      "memberMetadata": {"data/tone.txt": {"mediaType": "text/plain", "roles": ["metadata", "delivery"]}}
    }
  }
}
```

This excerpt replaces the two named fields in the complete plan. Migration rewrites the representation's entry point and any imported provenance reference to the resulting member ID. It preserves empty files with `contentSize` equal to `"0"`. A missing path, conflicting digest, incomplete rights decision, reused source ID or unresolved member placement stops the conversion. The synthetic regression exercises both the loose-file and ZIP-member routes from original bytes. [Migration regression](../tests/test_legacy.py)

## What survives and where

| Legacy information | Treatment during migration |
| --- | --- |
| `chrfm:record`, concept family, succession | The root describes the edition. Source record identifier, creator, version label, sequence/status, change reason and links to family and predecessors are projected where supplied. The family has a separate node. The source fingerprint and audit retain the original edition and descriptor version. A historical “latest” flag needs a dated repository observation. |
| Files, fixity and roles | The reviewed plan maps each legacy stable ID to its new physical identity. Roles and MIME start with the supplied claims. Exact size and standard digest claims must agree with staged bytes. Unknown digest algorithms stay in the audit. The original source holds legacy locators, including URLs that no longer resolve. |
| Objects and representations | Each identified subject remains distinct. `aboutObject` maps to `about`, `entryFile` to `mainEntity`, and `memberFiles` to `hasPart`. The legacy plain-METS token projects to `mets`, leaving the distinct `mets-mods` token for packages that include MODS. Membership can include an optional thumbnail. Dependency links such as `dct:requires` need separate evidence. |
| Rights, provenance and service derivatives | The graph preserves referenced rights statements, attribution, selected usage/access observations, agents and activities using mapped terms. `used` and `generated` map to PROV. A service-generated external resource can remain an activity output. It does not become an uploaded file. A historical rights observation never grants repository access. |
| Unrecognized fields, formatting, signatures, custom namespace details, other profile-specific claims | Preserve the untouched source as evidence. The private audit indexes every JSON pointer and hashes its parsed value, including extensions. The producer projects a defined subset into the new graph. A reviewer can add other known facts through `metadata`, with explicit terms and source evidence. A prior signature does not verify the new descriptor. |

The semantic source fingerprint is SHA-256 of sorted-key compact UTF-8 JSON. For CSV it covers the normalized intake, including nonempty extra columns. Keep original input bytes separately when signatures, exact whitespace or table formatting matter. The intake audit never uploads files, fetches context URLs or turns descriptive claims into successful conformance checks. The `plan` contains proposed descriptive content and identifiers and is private. Session URLs and nested context definitions are excluded from projected graph metadata.

## Evaluation on four historical snapshots

The intake was run against four independently maintained CHRFM 1.1 examples. Counts refer to their source documents. Synthetic inputs, empty cases and the new record format can be tested without access to those examples.

| Snapshot | Files | Objects | Representations | Activities | Agents | Rights nodes | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Minimum inventory | 2 | 0 | 0 | 0 | 0 | 0 | Intake succeeded. Both subdirectory paths need physical placement and the edition needs publication metadata. |
| Extended first edition | 11 | 2 | 3 | 6 | 9 | 2 | Intake succeeded. Its 11 relative paths need explicit binding to the target deposit layout. |
| Versioned extended edition | 9 | 2 | 3 | 5 | 8 | 2 | Intake succeeded. Retained version 2, sequence 2, metadata-correction reason and predecessor. Nine paths need binding. |
| Świeciechów flint | 10 | 1 | 6 | 5 | 3 | 1 | Ten actual root keys allowed a complete offline migration after acquiring the public payload bytes. |

The source record identifies CC BY 4.0 as its license. Migration retains that historical license and its attribution statement alongside the files. For the flint case the source contains GLB and USDZ renditions, five PNG views, and EDM, METS and IIIF files. Ten read-only downloads totaling **77,398,650 bytes** matched the recorded file lengths, SHA-256 and repository MD5 values. The new graph retained 28 file-role assignments and six representations. The five historical tiling activities remained provenance rather than new files. The migrated graph passed the offline SHACL check. Independent package verification read all ten files again. The historical byte-level trial used the previous CHRFM namespace. The shipped synthetic tests exercise migration, original-byte recovery and validation with the issued Heritage Deposit Manifest identifiers. Reconciliation against the existing published record reported exactly one missing key, `ro-crate-metadata.json`. The new descriptor was generated locally. [Source record](https://zenodo.org/records/18966774) · [Published file inventory](https://zenodo.org/api/records/18966774/files)

The aggregate evaluation covers source intake for four snapshots and complete byte recovery for one. It does not demonstrate adoption by another producer or reader. The original historical snapshots and museum payloads are outside the distributed test corpus.


## Moving from the prior RO-Crate draft to 1.0.0

For a deposit produced using an earlier development checkout, rebuild `ro-crate-metadata.json` from its reviewed plan. In the plan, replace the draft `chrfm:` property and type names with their `hdm:` forms and use the versioned 1.0 profile IRI for Collection Index declarations. Recheck custom references and vocabulary terms before rebuilding. Retain the original deposit and any receipts you need for its custody history. Regenerated descriptor bytes require new checksums and repository observations. The `intake` and `migrate` commands accept the earlier nested CHRFM 1.1 input format and the companion legacy CSV tables. [Authoring guide](authoring.md)
