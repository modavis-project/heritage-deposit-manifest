# Independent RO-Crate validation

On 2 December 2026 the CRS4 RO-Crate Validator 0.14.0 checked the ten HDM deposit examples and the specification's Profile Crate as local attached RO-Crates. All eleven passed the applicable **required** checks against the independently implemented `ro-crate-1.3` profile. The run used the local manifests and the exact bundled JSON-LD contexts. The offline test cache maps the 1.0 context IRI to the bundled context bytes. [Upstream validator](https://github.com/crs4/rocrate-validator) · [Versioned distribution](https://pypi.org/project/roc-validator/0.14.0/) · [Offline validation](https://rocrate-validator.readthedocs.io/en/stable/5_offline_mode/)

| Package | Required checks passed | Required findings | Recommended findings |
|---|---:|---:|---:|
| Catalogue record, empty inventory | 63 | 0 | 1 |
| Architectural folios | 63 | 0 | 10 |
| Two recorded takes | 63 | 0 | 11 |
| Survey reference grid | 63 | 0 | 7 |
| Terracotta vessel | 63 | 0 | 18 |
| Music catalogue and evidence blocks | 63 | 0 | 5 |
| Consortium survey calibration tiles | 63 | 0 | 12 |
| Piano roll and mechanical disc | 63 | 0 | 20 |
| Sound, speech and disk images | 63 | 0 | 26 |
| Relief tile and linked data | 63 | 0 | 40 |
| Specification's Profile Crate | 63 | 0 | 21 |

Each required run listed 66 checks. The upstream report marked three checks skipped, concerning downloadable `cite-as` targets, detached-crate entities and remote data availability. The examples are attached packages and remote availability checking was explicitly disabled. No named base requirement was excluded with a custom skip list. The recommended column counts issue instances, so a separate occurrence on each file or organization contributes to the total. The stricter recommended-level run returns a nonzero result for each package.

## Interpreting the findings

- The base checker recommends a scalar for singleton arrays. HDM's writer uses arrays for file roles, membership and dependencies even when they have one value. A generic JSON-LD reader sees the corresponding RDF relationships. A plain JSON reader can expect the array shapes defined by the HDM schema.
- The base checker recommends a possible `localPath` for fragment-identified files. An HDM member is a contextual file with a carrier and an exact member path. Adding a bare loose path could point to a different file or collide across carriers. A consumer that presents individual members must interpret both fields.
- Additional advisory findings concern publisher details, per-file or license descriptions, organizational identifiers/contacts and contextual typing. Publishers should include evidenced information when available. The Profile Crate also receives recommendations about artifact sizes, identifiers and prior web-access dates. It describes a private release. The tests supply no observation that a public host has already served its artifacts.
- The checker can recommend an absolute license URL for the root (`ro-crate-1.3_85.0`). The Profile Crate uses a described local rights statement to explain the two license scopes and supplies a canonical license URL on each artifact. The teaching deposits declare CC BY 4.0 at the root and retain any separate terms at file scope. [Project rights and credits](credits.html)
- The upstream validator checks the base. On a disposable copy we changed the descriptor's root reference to a nonexistent node. Both tools rejected it. In another disposable copy we replaced the image's SHA-256 with 64 zeros, preserving all files. The base checker passed it. The HDM byte verifier rejected the changed digest and named the affected PNG. Applications that promise verified bytes need the HDM package check.

## Reproduce

From the repository root, build the Pages materials as described in the README so the Profile Crate's local data entities exist. Run the independent comparison with the pinned external tool:

```sh
uv run --no-project --with roc-validator==0.14.0 python tools/check_upstream_profile.py
```

Dependency installation may require network access once. The test itself preloads an isolated temporary HTTP cache with the two bundled contexts and invokes the upstream CLI with the equivalent of `validate --offline --no-auto-profile -p ro-crate-1.3 --skip-availability-check`. It runs each package at `required` and `recommended` severity, prints the result and upstream check IDs as JSON lines, then removes the cache. An applicable required failure makes the comparison command fail. Recommended findings remain visible in its output.

The versioned profile page at `/1.0/` has a machine-discoverable HTML `link` with `rel="describedby"`, media type `application/ld+json`, and relative target `ro-crate-metadata.json`. Its target identifies the versioned profile as both `Dataset` and `Profile`, and lists the human specification, context, schema and SHACL alongside the vocabulary. A static host can supply these documents without media-type negotiation. Before a public registry submission, repeat these tests and confirm profile discovery and content types at the authorized public origin. These local runs establish interoperability with one published validator; repository deployment and registry acceptance require their own checks. [RO-Crate Profile Crate conventions](https://www.researchobject.org/ro-crate/specification/1.3/profiles.html) · [Portal submission procedure](https://github.com/eScienceLab/RO-Crate-Profile-Portal#submitting-a-profile-to-the-portal)


## Lessons from the media fixtures

The external validator rejected a raw, unmapped VoID predicate key in an otherwise valid RDF graph. For this fixed-context edition the interoperable authoring form uses a described `PropertyValue` node with the VoID property IRI in `propertyID` and the vocabulary IRI in a `value` reference. The reader can also recognize an explicitly asserted direct VoID relationship. The upstream validator independently required `version` and `url` for a described `SoftwareApplication`. The acoustic deposit identifies its packaged synthesis source, which can run offline. Both corrected deposits passed all applicable required checks. [RO-Crate JSON-LD compaction and extension terms](https://www.researchobject.org/ro-crate/specification/1.3/appendix/jsonld.html) · [Media evaluation](media-evaluation.md)

To check one of your own packages under the same baseline, pass its directory to `tools/check_upstream_profile.py` in the reproduction command above. Each repository-specific or domain-specific profile still requires its own applicable checks.
