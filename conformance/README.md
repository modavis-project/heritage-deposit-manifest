# Collection lookup exchange kit

This kit contains the deposit and index specifications, offline schemas and contexts, two complete synthetic deposits, and versioned lookup vectors for the HDM Collection Index 1.0.0. Each case supplies a package path relative to the kit root, a physical index file ID and an exact pair of Unicode strings, `namespace` and `id`. Read the JSON as UTF-8. Retain all characters, including trailing spaces and combining marks.

For each positive case, return the selected bytes and compare their exact byte length and lowercase SHA-256 with `expected`. For a selected JSONL row the final LF is part of the result. For a PNG tile hash the whole uncompressed member. A null `expected` denotes a key absent from that verified index. An implementation should report that absence and leave no extracted file. Some cases produce different bytes for the same item spelling in two namespaces or for two visually similar spellings in one namespace.

The fixture expectations were calculated directly from the ZIP members and selected lines. Any implementation language can run the vectors. A partner can send its fixture version, implementation version, scope and pass/fail report to the maintainers. Distribution terms for original project materials are pending. The unmodified deposits can be verified with the base HDM reader.

In the downloadable ZIP, `SHA256SUMS` covers the kit contents. From the extracted root, run `shasum -a 256 -c SHA256SUMS` or `sha256sum -c SHA256SUMS`. An institution that needs an independently trusted release pin can retain the digest of the complete kit through its agreed channel.
