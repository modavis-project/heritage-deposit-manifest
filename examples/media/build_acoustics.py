"""Reproduce the acoustic-media example using the standard library and the HDM writer."""

from __future__ import annotations

import argparse
import json
import shutil
import struct
import tempfile
from pathlib import Path

import vowel_renderer
from vowel_renderer import CYCLE, RATE, render_vowels, wav

from hdm.package import build_package, verify_package, write_manifest

EXAMPLE = Path(__file__).resolve().parent / "acoustics"
FORMANT_HARMONICS = {"a": (6, 10, 20), "i": (2, 18, 24), "u": (2, 6, 18)}
SSML = """<speak xmlns="http://www.w3.org/2001/10/synthesis" version="1.1" xml:lang="en-US">
  <phoneme alphabet="ipa" ph="a">ah</phoneme><break time="100ms"/>
  <phoneme alphabet="ipa" ph="i">ee</phoneme><break time="100ms"/>
  <phoneme alphabet="ipa" ph="u">oo</phoneme>
</speak>
"""
LABEL = b"Teaching disc, side A. Two reference tones.\r\n"
WEBVTT = "https://www.w3.org/TR/webvtt1/"
TEACHING_LICENSE = "https://creativecommons.org/licenses/by/4.0/"
TEACHING_CREDIT = (
    "Original teaching materials by Dominik Ukolov, Digital Humanities, "
    "Friedrich-Schiller-University Jena."
)
SOURCE_LICENSE = "https://www.apache.org/licenses/LICENSE-2.0"
SSML_PROFILE = "https://www.w3.org/TR/speech-synthesis11/"


def ref(identifier):
    return {"@id": identifier}


def fat12_image():
    """128 sectors: boot, two one-sector FATs, root directory and data."""
    image = bytearray(128 * 512)
    image[:11] = b"\xeb\x3c\x90EXAMPLE "
    # BPB: bytes/sector, sectors/cluster, reserved, FATs, root entries,
    # total sectors, media descriptor, sectors/FAT, track/head geometry.
    struct.pack_into(
        "<HBHBHHBHHHII", image, 11, 512, 1, 1, 2, 16, 128, 0xF8, 1, 16, 1, 0, 0
    )
    struct.pack_into("<BBB I", image, 36, 0x80, 0, 0x29, 0x20261202)
    image[43:62] = b"NO NAME    FAT12   "
    image[510:512] = b"\x55\xaa"
    for sector in (1, 2):
        image[sector * 512 : sector * 512 + 5] = bytes.fromhex("f8 ff ff ff 0f")
    directory = 3 * 512
    image[directory : directory + 11] = b"LABEL   TXT"
    image[directory + 11] = 0x20
    struct.pack_into("<H", image, directory + 24, ((2026 - 1980) << 9) | (12 << 5) | 2)
    struct.pack_into("<HI", image, directory + 26, 2, len(LABEL))
    image[4 * 512 : 4 * 512 + len(LABEL)] = LABEL
    return bytes(image)


def node(identifier, kind, name, **fields):
    return {"@id": identifier, "@type": kind, "name": name, **fields}


def rendition(identifier, name, kind, subject, entry, *supporting, **fields):
    return node(
        identifier,
        ["CreativeWork", "hdm:Representation"],
        name,
        **{
            "hdm:representationType": kind,
            "about": ref(subject),
            "mainEntity": ref(entry),
            "hasPart": [ref(f) for f in (entry, *supporting)],
            **fields,
        },
    )


def build(directory):
    def write_json(name, data):
        (directory / name).write_bytes(
            (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
        )

    shutil.copyfile(vowel_renderer.__file__, directory / "vowel_renderer.py")
    (directory / "vowels.ssml").write_bytes(SSML.encode())
    cues = (
        "WEBVTT\n\n00:00:00.000 --> 00:00:00.200\na\n\n"
        "00:00:00.300 --> 00:00:00.500\ni\n\n00:00:00.600 --> 00:00:00.800\nu\n"
    )
    (directory / "vowels.vtt").write_bytes(cues.encode())
    write_json(
        "speech-recipe.json",
        {
            "engine": "fixture-harmonic-vowels",
            "version": "1",
            "sampleRateHz": RATE,
            "fundamentalHz": 125,
            "vowelSamples": 1600,
            "rampSamples": 80,
            "formantHarmonics": FORMANT_HARMONICS,
            "weights": [5, 3, 1],
            "input": "vowels.ssml",
            "output": "vowels.wav",
            "voice": "mathematical additive vowel model",
        },
    )
    recipe = json.loads((directory / "speech-recipe.json").read_bytes())
    (directory / "vowels.wav").write_bytes(
        render_vowels((directory / "vowels.ssml").read_bytes(), recipe)
    )
    side = [
        5 * CYCLE[(n * (2 if n < 1800 else 4)) % 64] if n < 1600 or n >= 1800 else 0
        for n in range(3200)
    ]
    (directory / "side-a.wav").write_bytes(wav(side))
    write_json(
        "side-a-transfer.json",
        {
            "subject": "Teaching grooved disc, side A",
            "capture": "simulated transfer",
            "sourceSignal": "250 Hz and 500 Hz tones with intervening silence",
            "sampleRateHz": RATE,
            "channels": 1,
            "pcmBits": 16,
            "durationFrames": 3200,
            "replaySpeedRpm": None,
            "stylus": None,
            "equalization": None,
            "note": "The signal is generated directly. This fixture has no physical playback chain.",
        },
    )
    response = []
    receivers = ((40, 100, 16384, 4096), (48, 108, 12288, 3072))
    for n in range(128):
        for direct, reflected, level, echo in receivers:
            response.append(level if n == direct else echo if n == reflected else 0)
    (directory / "response.wav").write_bytes(wav(response, channels=2))
    write_json(
        "response-axes.json",
        {
            "kind": "simulated impulse response",
            "sampleRateHz": RATE,
            "frames": 128,
            "timeOrigin": "frame 0 is excitation",
            "samples": "signed 16-bit PCM divided by 32768",
            "amplitudeUnit": "dimensionless linear gain",
            "absolutePressureCalibration": None,
            "referenceFrame": "local right-handed Cartesian coordinates; x forward, y left, z up",
            "positionUnit": "metre",
            "sourceXYZ": [0, 0, 1],
            "receivers": [
                {"channel": 1, "xyz": [1.60, 0, 1]},
                {"channel": 2, "xyz": [1.92, 0, 1]},
            ],
            "model": "Two paths per channel, constant sound speed 320 metres per second.",
        },
    )
    (directory / "carrier.img").write_bytes(fat12_image())
    # This fixture has a single contiguous file. Its provenance points to these image bytes.
    image = (directory / "carrier.img").read_bytes()
    cluster, length = struct.unpack_from("<HI", image, 3 * 512 + 26)
    offset = (4 + cluster - 2) * 512
    (directory / "label.txt").write_bytes(image[offset : offset + length])
    files = {
        "side-a.wav": {
            "mediaType": "audio/vnd.wave",
            "roles": ["audio", "transfer"],
            "annotations": {
                "prov:wasGeneratedBy": ref("#transfer"),
                "duration": "PT0.4S",
            },
        },
        "side-a-transfer.json": {"roles": ["documentation"]},
        "response.wav": {
            "mediaType": "audio/vnd.wave",
            "roles": ["impulse-response"],
            "requires": ["response-axes.json"],
        },
        "response-axes.json": {"roles": ["calibration", "metadata"]},
        "vowel_renderer.py": {
            "mediaType": "text/plain",
            "roles": ["software-source"],
            "annotations": {"license": ref(SOURCE_LICENSE)},
        },
        "vowels.ssml": {
            "mediaType": "application/ssml+xml",
            "roles": ["synthesis-input"],
            "annotations": {"inLanguage": "en-US", "conformsTo": ref(SSML_PROFILE)},
        },
        "speech-recipe.json": {"roles": ["documentation", "settings"]},
        "vowels.wav": {
            "mediaType": "audio/vnd.wave",
            "roles": ["audio", "synthesized-speech"],
            "annotations": {
                "prov:wasGeneratedBy": ref("#synthesis"),
                "duration": "PT0.8S",
                "hdm:rightsStatement": ref("#voice-terms"),
            },
        },
        "vowels.vtt": {
            "mediaType": "text/vtt",
            "roles": ["phonetic-transcription"],
            "annotations": {
                "prov:wasDerivedFrom": ref("vowels.wav"),
                "conformsTo": ref(WEBVTT),
            },
        },
        "carrier.img": {
            "mediaType": "application/octet-stream",
            "roles": ["disk-image"],
            "inventory": "opaque",
            "annotations": {
                "description": "Sector image of the synthetic 128-sector FAT12 volume."
            },
        },
        "label.txt": {
            "mediaType": "text/plain",
            "roles": ["logical-extraction"],
            "annotations": {
                "prov:wasDerivedFrom": ref("carrier.img"),
                "prov:wasGeneratedBy": ref("#extract"),
            },
        },
    }
    entities = [
        node("#disc", "IndividualProduct", "Teaching grooved disc, side A"),
        node("#disk", "IndividualProduct", "Teaching digital storage disk"),
        node("#room", "Place", "Simulated room for a two-receiver experiment"),
        node("#utterance", "CreativeWork", "Three sustained vowel sounds"),
        node(
            TEACHING_LICENSE, "CreativeWork", "Creative Commons Attribution 4.0 International",
            description="Applies to the original synthetic media and data in this teaching deposit.",
        ),
        node(SOURCE_LICENSE, "CreativeWork", "Apache License 2.0"),
        node(
            "#rate",
            "PropertyValue",
            "Sample rate",
            propertyID="sample-rate",
            value=RATE,
            unitText="hertz",
        ),
        node(
            "#voice-terms",
            "hdm:RightsStatement",
            "Artificial vocal source",
            description="This fixture uses three mathematically generated vowels. It contains no recording of a person.",
        ),
        node(SSML_PROFILE, "CreativeWork", "Speech Synthesis Markup Language 1.1"),
        node(WEBVTT, "CreativeWork", "WebVTT text track format"),
        node(
            "#synthesizer",
            "SoftwareApplication",
            "Fixture harmonic vowel renderer",
            version="1",
            url=ref("vowel_renderer.py"),
            license=ref(SOURCE_LICENSE),
        ),
        node(
            "#synthesis",
            "prov:Activity",
            "Render three synthetic vowels",
            **{
                "prov:used": [
                    ref("vowels.ssml"),
                    ref("speech-recipe.json"),
                    ref("#synthesizer"),
                ],
                "prov:generated": ref("vowels.wav"),
            },
        ),
        node(
            "#transfer",
            "prov:Activity",
            "Simulate sound-disc transfer",
            **{
                "prov:generated": [ref("side-a.wav"), ref("side-a-transfer.json")],
            },
        ),
        node(
            "#extract",
            "prov:Activity",
            "Extract label from the FAT12 root directory",
            description="LABEL.TXT, first cluster 2, data begins at sector 4 of 128, 512 bytes per sector.",
            **{"prov:used": ref("carrier.img"), "prov:generated": ref("label.txt")},
        ),
        rendition(
            "#side",
            "Sound disc, side A (simulated transfer)",
            "audio-transfer",
            "#disc",
            "side-a.wav",
            "side-a-transfer.json",
        ),
        rendition(
            "#response",
            "Two-channel room impulse response (simulation)",
            "acoustic-impulse-response",
            "#room",
            "response.wav",
            "response-axes.json",
            additionalProperty=ref("#rate"),
        ),
        rendition(
            "#speech",
            "Synthesized vowels",
            "synthesized-speech",
            "#utterance",
            "vowels.wav",
            "vowels.ssml",
            "speech-recipe.json",
            "vowel_renderer.py",
            **{"hdm:rightsStatement": ref("#voice-terms")},
        ),
        rendition(
            "#transcription",
            "Timed phonetic transcription of the synthetic speech",
            "phonetic-transcription",
            "#utterance",
            "vowels.vtt",
            "vowels.wav",
            conformsTo=ref(WEBVTT),
            description="Cues are seconds from frame zero of vowels.wav; the cue text uses IPA.",
        ),
        rendition(
            "#image", "Complete raw disk image", "disk-image", "#disk", "carrier.img"
        ),
        rendition(
            "#label",
            "Extracted disk label file",
            "logical-extraction",
            "#disk",
            "label.txt",
        ),
    ]
    doc = build_package(
        directory,
        files,
        name="Acoustic and carrier study",
        description="Synthetic examples of disc transfer, acoustic response, phonetic transcription, "
        "speech synthesis and digital storage media.",
        date_published="2026-12-02",
        license_id=TEACHING_LICENSE,
        metadata={
            "root": {"mainEntity": ref("#side"), "creditText": TEACHING_CREDIT},
            "entities": entities,
        },
    )
    write_manifest(directory, doc)
    verify_package(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare regenerated bytes to the checked-in deposit",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work)
        build(stage)
        if args.check:
            expected = {p.name: p.read_bytes() for p in EXAMPLE.iterdir()}
            actual = {p.name: p.read_bytes() for p in stage.iterdir()}
            if actual != expected:
                raise SystemExit(
                    "Acoustic deposit differs from the deterministic build."
                )
            print("Acoustic deposit reproduced.")
        else:
            EXAMPLE.mkdir(exist_ok=True)
            for path in stage.iterdir():
                shutil.copyfile(path, EXAMPLE / path.name)


if __name__ == "__main__":
    main()
