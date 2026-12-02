# Contributing to HDM

Producers, readers, collection custodians, repository operators, translators and researchers can contribute. Name the profile or optional index edition you used. If a partner cannot share its collection, a synthetic fixture or a short description of the observed result is sufficient for review.

## Submit a finding

- **Interoperability report.** Identify the software and versions at both ends, the feature tested, fixture or approved manifest digest, expected and observed behavior, and the check that established the result. A reader in another language or on a different storage system is especially helpful. Use the [partner pilot guide](docs/partner-adoption.md) and [implementation report template](.github/ISSUE_TEMPLATE/implementation-report.md). The same headings work in a private or offline report.
- **Change or erratum.** Cite the requirement and edition, and give the smallest example that distinguishes the current and proposed meanings. Include acceptance and rejection cases, migration impact, and which claim a verifier can support. State whether core readers can still locate and verify the underlying files. [Review process](GOVERNANCE.md)
- **Translation or terminology.** Give the source edition and section, language tag and source wording. For a disputed rendering, explain which distinction the proposed wording preserves. Keep source record identifiers and canonical JSON keys unchanged.
- **Rights or disclosure concern.** Contact the responsible collection custodian or maintainer through an agreed private channel. Supply a public summary only after clearance. Use synthetic paths for sensitive locations, people or titles. Omit private links, credentials and access tokens.

Institutional attribution is optional. Identify third-party sources and the reuse terms accompanying any files included in a contribution. The project notice gives the license scope for original material and records third-party attribution. [Rights and credits](NOTICE.md)

## Validate a change

Make code and schema changes in their source locations and regenerate checked-in Pages after changing their inputs. From the repository root, install the development dependencies and use the same commands as the test workflow.

```sh
python -m pip install -e '.[dev]'
python -m pytest -q
go test ./...
python tools/build_pages.py
python tools/build_pages.py --check
```

Include the test command, scope and outcome in the change report. Use the documented upstream baseline for changes affecting RO-Crate compatibility. Run optional feature tests when changing their schemas, fixtures or readers. Network availability observations should name the tested date, version and operation.
