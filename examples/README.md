# Reference deposits

Each record subdirectory has the layout of a complete deposit. The authoring plans live separately in `plans/`, so they do not accidentally become payload. IDs beginning with a hash are scoped to one descriptor.

| Record | Entry-point ID | Question answered |
| --- | --- | --- |
| [Terracotta vessel](vessel/ro-crate-metadata.json) | `#source-view` | Which OBJ opens the model, which texture does it need, and which thumbnail is optional? |
| [Recorded takes](performance/ro-crate-metadata.json) | `#take-A`, `#take-B` | Which carrier holds each distinct recording when both members have the same Unicode filename? |
| [Survey](survey/ro-crate-metadata.json) | `#points` | Which coordinate frame makes the point data interpretable, and which original remains opaque? |
| [Architectural folios](folios/ro-crate-metadata.json) | `#north-reading`, `#south-reading` | How can two subjects in one record have independent entry points and share an editorial activity? |
| [Catalogue](empty/ro-crate-metadata.json) | none | Can a record with no deposited scientific payload still have a valid landing document? |

Original teaching materials use Creative Commons Attribution 4.0 International. The deposited acoustic renderer source uses Apache License 2.0. The vessel payload is CC0 and comes from Digital Humanities Jena’s WebHDP Alpha-5 quick-publication collection. [Credits](../NOTICE.md). The two audio files are synthesized tones, and the coordinates use an arbitrary training grid. The examples describe no real performance, archaeological location or individual.
