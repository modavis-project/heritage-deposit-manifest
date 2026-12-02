# Can the manifest distinguish a physical carrier, a signal and its interpretation?

**Yes, when the producer describes what each rendition represents.** Three offline deposits exercise fourteen renditions. They include mechanical music carriers, a sound-disc transfer, a filesystem image, acoustic measurements, transcriptions, synthesized speech, multiple RDF graphs and two mesh resolutions. The original deposit profile already had distinct entities for a subject, a rendition, its entry file and its dependencies. The release-candidate reader now exposes and searches the declarations needed to choose between files with identical media types.

## What was recovered and checked

| Question | Test and observed outcome |
| --- | --- |
| Can a piano roll and a mechanical disc retain their domain-specific evidence? | Three authorized HMSM Studio deposits retained all 100 original files and 1,809,741,127 bytes. The recovered native deposits passed Studio validation. Both roll bootstraps passed native MMIC decoding checks. The disc passed documentation checks. Studio rejected replacement of its own root descriptor in each disposable test copy. Use an outer ZIP when adopting an existing deposit with its own root and checksum rules. [Mechanical-media evaluation and public reproduction](mechanical-media.md) |
| Can a reader distinguish three meanings of “disc”? | The mechanical disc exposes its observed surface and missing sector. The grooved sound-disc example exposes a WAVE transfer and its transfer log. The storage-disk example preserves a FAT12 image as one byte stream and separately describes a file recovered from it. Its bytes agreed with an independent filesystem read. Each case has a different subject or rendition type and a different method of interpretation. [Mechanical carriers](mechanical-media.md) · [Sound and storage disks](acoustic-media.md) |
| Can an acoustic measurement survive an archive transfer? | A real 1,171,764-byte MIT KEMAR SOFA file was extracted byte-for-byte. An independent netCDF reader confirmed 710 source positions, two receivers and 512 samples per response at 44,100 Hz. In the teaching deposit the same WAVE MIME type also occurs on a sound-disc transfer and on synthetic vowels. Only the measurement qualifies for the impulse-response query. [Acoustic measurements](acoustic-media.md) |
| Can a transcript point to a particular signal? | The phonetic fixture associates WebVTT cues with the exact synthetic waveform. In a separate connected-speech test, a script-based reference and an automatic transcript were each linked to the same rendered sentence at sentence-level timing. The recognizer produced three word errors across five reference words. Both outputs retained their provenance and exact bytes. [Transcripts and speech synthesis](acoustic-media.md) |
| Can one ZIP contain different linked-data models and serializations? | Two files called `record.ttl` resolved to different members. One contained a seven-triple CRM graph and the other an eight-triple EDM graph. A JSON-LD alternative was isomorphic to the CRM Turtle. All three passed their own deposited application constraints; applying the wrong model’s shapes failed in both directions. [Semantic models and serializations](model-graphs.md) |
| Can one subject have different 3D levels of detail? | Two OBJ files with the same MIME type and coordinate frame had two and eight triangles. Only the finer mesh preserved a 20 mm rise. A separate 1,208-byte GLB bundled both levels. The manifest verified that one file, and a native glTF loader selected the two internal levels from the same bytes. [Geometry and embedded levels](model-graphs.md) |

## What a producer should declare

| Meaning | Where it belongs | Example or consequence |
| --- | --- | --- |
| Physical thing, event or utterance | A separately identified subject linked from `about` | A paper roll, a recording session and the speech generated from a script can be different subjects. |
| Purpose of the rendition | `hdm:representationType` on a representation | A waveform can be an `audio-transfer`, an `acoustic-impulse-response` or `synthesized-speech`. Publish the definitions of shared type codes when exchanging packages. |
| Format and location of the bytes | `encodingFormat`, the entry File ID, carrier and case-sensitive member path | Two archives may contain a member with the same name. An ambiguous extension such as `.img` needs source evidence or a generic media type. |
| Application profile and RDF vocabulary | `conformsTo` on the pertinent entry or rendition; a linked `PropertyValue` for each RDF vocabulary used | Give the vocabulary property the ID `http://rdfs.org/ns/void#vocabulary` and an IRI-valued `value`. A declared profile is a publisher assertion. A separate parser and applicable constraints can test it. [VoID](https://www.w3.org/TR/void/#vocabularies) · [DCAT distribution properties](https://www.w3.org/TR/vocab-dcat-3/#Class:Distribution) |
| Level, physical measurement or other discriminator | `additionalProperty` referencing a described `PropertyValue` with `propertyID`, `value` and applicable units | Publish the level scheme or metric definition. An OBJ triangle count, point-cloud spacing, geometric error and texture resolution are different properties. An instrument's amplitude samples also need units, timebase and channel definitions. [PropertyValue](https://schema.org/PropertyValue) |
| Interpretation, derivation and reuse | `prov:wasDerivedFrom`, `prov:wasGeneratedBy`, activity descriptions, rights statements and supporting evidence | Cite the source capture, transcript or synthesis script at its actual scope. Use `dct:requires` for data needed to use an entry. Model provenance separately from playback dependencies and document human review and access where evidenced. [Provenance vocabulary](https://www.w3.org/TR/prov-o/) |

The writer recognizes Standard MIDI and uncompressed or compressed MusicXML by their usual extensions. A symbolic performance or score remains distinguishable from its synthesized audio realization through its rendition type and production activity. Producers can override the MIME declaration when the actual bytes require it. [Standard MIDI File format](https://www.loc.gov/preservation/digital/formats/fdd/fdd000119.shtml) · [MusicXML media types and packaging](https://www.w3.org/2021/06/musicxml40/tutorial/compressed-mxl-files/)

## Choose a rendition

Use the same filters on local `show` and edition-bound `discover`. Criteria combine with AND. Subject and rendition type refer to the rendition. MIME refers to its entry file. Profile, vocabulary, language and property filters inspect only the rendition and its entry. An unrelated archive member or a dependency cannot qualify the selection. Discovery results retain the declaration on the entity that supplied it. Base discovery reads the descriptor; a separate byte check covers the selected material.

```sh
hdm show examples/media/model-graphs --media-type text/turtle --vocabulary http://www.europeana.eu/schemas/edm/
hdm show examples/media/model-graphs --type 3d-surface --property https://example.org/survey/properties/mesh-level fine
hdm show examples/media/acoustics --media-type audio/vnd.wave --type acoustic-impulse-response
hdm show examples/media/roll-disc --subject '#roll' --type symbolic-transcription
```

Selectors match declared identifiers exactly. The property filter accepts JSON numbers and booleans or text and can be repeated. Quote a numeric-looking JSON string explicitly to distinguish it from a number, for example `--property accession '"007"'`. Unit conversion, comparison of geometric accuracy and cross-institution mapping of level schemes require explicit domain conventions. Language tags compare case-insensitively; language entity IRIs preserve their spelling. Entry media types use the producer's declared value. Existing deposits may use several historical WAVE media-type spellings. [Library of Congress WAVE format description](https://www.loc.gov/preservation/digital/formats/fdd/fdd000001.shtml)

## Verification boundaries

Byte verification checks the bytes and their locations. A changed triangle-count annotation still passed package verification; parsing the mesh exposed the false count. A transcript can hash correctly and contain recognition errors. A complete inventory of an incomplete roll scan can pass every byte check. Preserve acquisition gaps, methods, units, domain validations and review decisions alongside the material.

The round trips ran locally. Each downloadable example uses synthetic data. Authorized historical MMIC inputs, the public measured SOFA file and runtime-generated speech have separate reproduction instructions in their respective reports. The source projects and public deposits retain their existing formats. Repository-specific member routes, rights to redistribute source media and public hosting require their own evidence.


## Release checks

All ten example deposits and the specification's Profile Crate passed the 63 applicable required CRS4 RO-Crate 1.3 checks per package. Three upstream checks were skipped per package during the offline run. The three media deposits had 22, 27 and 41 recommended-level findings for mechanical media, acoustics and model/graph data respectively. The Python suite passed 225 tests. The independent Go suite verified the entry bytes and dependencies of every shipped rendition, including all fourteen introduced in this evaluation. [Upstream results and reproduction](upstream-validation.md)
