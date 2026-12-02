# Piano rolls and mechanical music discs

A Mechanical Music Information Carrier (MMIC) is a physical object such as a perforated piano roll or a mechanical music disc. The object can have several scans, competing readings and recordings of different playbacks. Give the physical object its own subject identity. Give each deposited rendition an entry file, its own identifier and a link to that subject. The MMIC vocabulary supplies `PhysicalCarrier` for the object and distinguishes states, model assignments and interpretations. In the native application, the continuing digital object, catalogue description, immutable file realization and packaging release also have distinct identities. Preserve those identifiers wherever the custodian supplies them. [VAO MMIC 1.0.0 profile](https://github.com/modavis-project/vao-standard/blob/v0.6.0/Docs/VAO_MMIC_PROFILE_1.0.0.md) · [Mechanical-music vocabulary](https://github.com/modavis-project/vao-standard/blob/v0.6.0/Profiles/MMIC/1.0.0/mechanical-music.ttl)

## Choosing renditions

| Source evidence or derived output | How to represent it |
| --- | --- |
| Piano roll surface | Give the musical surface its own asset. Identify separately acquired leaders, trailers, backs, labels and tiles by their actual roles and coverage. State the orientation, tracker-bar assignment, units, image registration, scan order and longitudinal transport or tempo assumptions in source documentation. |
| Image-derived MIDI | Put the Standard MIDI File in its own rendition with its actual media type. Identify the scan, tracker model, timing decisions and software through provenance. Put the files needed to understand or reproduce the reading in its rendition. An SMF player can play a self-contained export without fetching the original scan. |
| Sound recording or audio-derived transcription | Describe the recording session or performance when known. A microphone capture, MIDI estimated from that capture, MIDI decoded from the image and a synthesized realization can all have different content, time bases, rights and authors. Record alignments, model versions and corrections as separate evidence. |
| Mechanical disc | Record material and mechanism where evidenced. Perforations read pneumatically, relief projections operating a comb and a grooved sound recording involve different forms of readout. Use separate files for each observed face, geometry and registration. Distinguish the drawing's clockwise angle convention from the physical disc's direction and speed. |
| Missing sector or uncertain interpretation | Preserve source coverage, seam location, centre, track radii, known direction, censored events and competing assignments in the appropriate domain sidecars. A complete byte inventory can legitimately describe an incomplete scan. Missing source data carries no evidence of a silent interval. |
| Other meanings of “disc” | A phonographic record can have two sides, groove or stylus measurements and separate lossless transfers. Identify the side, speed or equalization evidence and transfer activity at the relevant scope. A computer disk image can be inventoried as an opaque byte stream with checksums and a forensic acquisition report. Contents of a proprietary image need a compatible reader or a separate verified extraction. |

## A six-file example

The portable `examples/media/roll-disc` deposit contains two synthetic subjects, one complete ZIP and three renditions. Both surface images have the basename `surface.png`. Their exact archive paths are `roll/surface.png` and `disc/surface.png`. Each representation has a different graph ID and names the relevant physical carrier. The example uses the released MMIC class to identify a subject. Its teaching sidecars have a local format.

| Query | Expected and observed result |
| --- | --- |
| Select `#roll-reading` | `roll/image-derived.mid` is the 49-byte entry. Its interpretation activity used the roll image and two-channel tracker model. The static Go reader recovered SHA-256 `64543b7fd4b526d89f4bfa0a6235390e49b1bb8f2cc113167d9d64dfa613c7ef`. |
| Inspect the selected MIDI and scan | An independent MIDI parser (Mido) found note 60 from tick 48 to 96 and note 64 from tick 144 to 180, at 96 ticks per quarter note. Pillow read dark rows 4–7 on tracker column 8 and 12–14 on column 24. At eight rows per quarter these observations yield the fixture's stated intervals. |
| Select `#disc-surface` | The 1,190-byte entry is a 33 × 33 grayscale PNG. `disc/registration.json` states the centre and angular frame. `disc/coverage.json` describes the unknown wedge spanning the zero-degree seam. Its missing-source value is 128. No disc-pitch assignment or timing has been supplied. |
| Verify the deposit | The complete ZIP is 3,896 bytes. All six members (3,196 decoded bytes in total) passed hash verification and the graph passed offline SHACL. The standalone MIDI and disc PNG matched the independent Go reader. |

From a checkout with the development dependencies installed, run the following commands. For byte extraction, use a fresh path outside the deposit.

```sh
python examples/media/build_roll_disc.py --check
hdm verify examples/media/roll-disc --shacl
hdm show examples/media/roll-disc '#roll-reading'
hdm extract examples/media/roll-disc '#roll-midi' selected-reading.mid
go run ./readers/go examples/media/roll-disc '#disc-surface'
```

## Preserving an existing HMSM Studio deposit

The inspected Studio implementation uses the deposited `deposition.json` and the domain schema identified by `urn:mmic:deposit-profile:1.0.0`. It validates an exact filename set and embedded leaf digests, including references to checksum wrappers. Its own `ro-crate-metadata.json` uses draft conventions with `dateCreated`. Native base RO-Crate certification is deferred until a publication date exists. A private draft also retains the custodian’s access and approval requirements.

A receiver can preserve that existing deposit as one ZIP, with its relative names and original bytes intact. The new outer descriptor can expose the native inventory and its exact member path. The inner profile can then discover its own scientific payload and interpret its own identities. The recorded trial used a complete outer ZIP so it could also select the original `.vao` bootstrap by its precise location. Compact native deposits contain further archives. Their own reader handles those internal locators. For a successor jointly authored by both systems, specify which root owns each checksum and draft/publication statements before computing the final inventories. A temporary trial package has its own fixture date. Historical or pending source deposits retain their actual dates and terms.

On 2 December 2026 three authorized research deposits from interactive-hmsm were checked locally. Each passed its Studio deposition validator before wrapping. HDM verified the outer ZIP and every member. After recovery into a fresh directory, Studio again verified its file set and outer checksums. The native VAO 0.6.0 reader then verified the separately extracted bootstrap against the MMIC 1.0.0 rules it declared. The test also replaced the inner root descriptor on a disposable recovered copy; Studio rejected all three changed packages.

| Input | Original files | Original bytes verified | Bootstrap bytes | Native MMIC levels verified |
| --- | ---: | ---: | ---: | --- |
| Compact mechanical disc deposit | 23 | 14,005,277 | 829,603 | Documentation |
| Compact piano-roll deposit | 25 | 809,239,128 | 1,999,409 | Documentation and decoding |
| Flat piano-roll deposit | 52 | 986,496,722 | 1,217,281 | Documentation and decoding |
| **Total** | **100** | **1,809,741,127** | | |

These are digital package and native-format results. Source classification, the historical performance, acoustical calibration and curatorial approval require their own evidence. The research inputs and their restricted locators remain with their custodians.

To reproduce the round trip, supply a trusted interactive-hmsm working copy with its deposition consumer, its installed Studio dependencies, and a complete local flat-file directory authorized for the trial. The tested Studio worktree was based at `17c97ae` and included a working-copy implementation of the deposition consumer. The source copy of `scripts/mmic_deposition.py` had SHA-256 `840f98c5c7270430e053a34d6c8c6e50f582bed02fa6c8245b395ce4b0a42c82`. The native validator pins VAO commit `9d477213eab90defa75bef0f44e0d292a83e68d9`. The probe uses a temporary ZIP and temporary restored copy, requiring approximately twice the source directory's size in scratch space. It reports aggregate results and operates offline.

```sh
python tools/check_mmic_deposit.py "$STUDIO_CHECKOUT" "$AUTHORIZED_DEPOSIT_FILES" \
  --studio-python "$STUDIO_PYTHON"
```

### Public reproduction with the reference carriers

Reproducing the three research-deposit totals requires the authorized source bytes and the working-copy Studio deposit validator. For unrestricted interoperation testing, VAO v0.6.0 publishes complete synthetic roll and disc preservation carriers. An independent anonymous download of its pinned release files on 2 December 2026 matched the corresponding reference digests in Studio. The deposited and recovered roll had **196,173 bytes** (SHA-256 `74075ea61d7bc977715d38e0ea4a0fe3eb1941a9afc6c52898c86b3f001e6037`), and the disc had **170,563 bytes** (SHA-256 `4c09e302e7fbe91365ba5244b7ad18b6d918c048dfcb7f0c5ce3e409b1c1d365`). These public fixtures carry original VAO example and bundled software terms. [Published roll fixture](https://github.com/modavis-project/vao-standard/blob/9d477213eab90defa75bef0f44e0d292a83e68d9/Fixtures/MMIC/1.0.0/roll/preservation-closure.vao) · [Published disc fixture](https://github.com/modavis-project/vao-standard/blob/9d477213eab90defa75bef0f44e0d292a83e68d9/Fixtures/MMIC/1.0.0/disc/preservation-closure.vao)

Run this test from the manifest repository with Git, the installed Python reader and an unused destination for the separate VAO checkout. The first command obtains the public release. The second runs offline, verifies both source pins, inventories the two `application/vnd.modavis.vao+zip` carriers as opaque files in a temporary deposit, and compares the extracted bytes with the pins. These results cover complete native carrier bytes. The domain validation of research-deposit bootstraps is reported separately in the table above.

```sh
git clone --depth 1 --branch v0.6.0 https://github.com/modavis-project/vao-standard.git vao-0.6.0
python examples/media/build_roll_disc.py --check-vao vao-0.6.0
```
