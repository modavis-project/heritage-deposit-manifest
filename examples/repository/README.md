# Offline Zenodo record simulation

This fixture adds one deliberately simulated edition identifier to a copy of the folios package. Its root declares Creative Commons Attribution 4.0 International for the original teaching material. The public and restricted API inputs below are synthetic. No Zenodo record, DOI or reservation exists for the fixture. The test ID exceeds the signed 64-bit integer range. Run only the saved-response commands below.

```sh
hdm verify examples/repository/package
hdm snapshot --host sandbox.zenodo.org --record examples/repository/record.json --page examples/repository/files.json > public-snapshot.json
hdm reconcile examples/repository/package --snapshot public-snapshot.json
hdm locate examples/repository/package/ro-crate-metadata.json north.txt --snapshot public-snapshot.json
```

Reconciliation should succeed for three keys, including the descriptor. The reader should return an edition-bound simulated download URL. Do not visit it. The checked-in `snapshot.json` is the same normalized model produced by the second command. Its repository observation timestamp is null because this is an offline simulation. Reconciliation records its own execution time and the SHA-256 of the supplied descriptor.

```sh
hdm snapshot --host sandbox.zenodo.org --record examples/repository/restricted-record.json --page examples/repository/files.json > private-snapshot.json
hdm locate examples/repository/package/ro-crate-metadata.json north.txt --snapshot private-snapshot.json
```

The latter lookup keeps the physical location and reports restricted repository access. Download, preview and archive fallback links are withheld. Public reconciliation fails on restricted observations and landing-page generation with that snapshot is refused. When the original payloads or even their names are sensitive, keep staging, observations, logs and any local preview within the authorized environment. Check access again when preparing a public page.

All examples use the same local `north.txt` and `south.txt` bytes. The regression reconstructs the bound descriptor from the original folios plan and checks the sizes, digests and complete inventory against the API simulation. [Regression](../../tests/test_zenodo_fixture.py)
