"""Domain checks of the sample deposit, independent of the fixture generator."""

import json
import math
import re
import struct
import wave
from pathlib import Path
from xml.etree import ElementTree

import pytest

from hdm.package import DESCRIPTOR, read_manifest, verify_package
from hdm.reader import representations

DEPOSIT = Path(__file__).resolve().parents[1] / "examples/media/acoustics"


def read_audio(name):
    with wave.open(str(DEPOSIT / name), "rb") as source:
        frames = source.getnframes()
        assert source.getsampwidth() == 2
        samples = struct.unpack(
            f"<{source.getnchannels() * frames}h", source.readframes(frames)
        )
        return source.getframerate(), source.getnchannels(), frames, samples


def test_recover_distinct_kinds_and_required_assets():
    doc = read_manifest(DEPOSIT / DESCRIPTOR)
    receipt = verify_package(DEPOSIT, doc)
    assert (receipt["files"], receipt["members"], receipt["opaqueFiles"]) == (11, 0, 1)
    views = {r["id"]: r for r in representations(doc)}
    selected = representations(
        doc,
        kind="acoustic-impulse-response",
        media_type="audio/vnd.wave",
        properties=[("sample-rate", 8000)],
    )
    assert [r["id"] for r in selected] == ["#response"]
    assert [
        r["id"] for r in representations(doc, profile="https://www.w3.org/TR/webvtt1/")
    ] == ["#transcription"]
    assert len(views) == 6
    waves = {
        r["type"] for r in views.values() if r["entry"]["mediaType"] == "audio/vnd.wave"
    }
    assert waves == {
        "synthesized-speech",
        "audio-transfer",
        "acoustic-impulse-response",
    }
    assert [a["id"] for a in views["#response"]["dependencies"]] == [
        "response-axes.json"
    ]
    assert views["#speech"]["dependencies"] == []
    assert views["#speech"]["subjectId"] == views["#transcription"]["subjectId"]
    assert views["#image"]["subjectId"] != views["#side"]["subjectId"]
    nodes = {n["@id"]: n for n in doc["@graph"]}
    renderer = nodes["#synthesizer"]
    assert renderer["version"] == "1"
    assert renderer["url"]["@id"] == "vowel_renderer.py"
    assert (DEPOSIT / renderer["url"]["@id"]).is_file()
    assert nodes["vowels.vtt"]["prov:wasDerivedFrom"] == {"@id": "vowels.wav"}
    assert {r["@id"] for r in nodes["#synthesis"]["prov:used"]} == {
        "speech-recipe.json",
        "vowels.ssml",
        "#synthesizer",
    }
    assert nodes["vowels.wav"]["hdm:rightsStatement"]["@id"] == "#voice-terms"


def fit_cues(source):
    text = (DEPOSIT / "vowels.vtt").read_text(encoding="utf-8").split("\n\n")
    assert text[0] == "WEBVTT"
    rate, channels, frames, samples = read_audio(source)
    assert channels == 1
    cues = []
    for cue in text[1:]:
        timing, label = cue.strip().splitlines()
        milliseconds = re.fullmatch(r"00:00:00\.(\d{3}) --> 00:00:00\.(\d{3})", timing)
        start, end = [int(x) * rate // 1000 for x in milliseconds.groups()]
        if not 0 <= start < end <= frames:
            raise ValueError("Cue lies outside the bound waveform.")
        cues.append((start, end, label))
    return cues, samples


def test_cues_recover_the_declared_vowels_from_the_right_waveform():
    cues, samples = fit_cues("vowels.wav")
    score = ElementTree.parse(DEPOSIT / "vowels.ssml").getroot()
    labels = [node.attrib["ph"] for node in score if node.tag.endswith("}phoneme")]
    assert [c[2] for c in cues] == labels == ["a", "i", "u"]
    assert [(s, e) for s, e, _ in cues] == [(0, 1600), (2400, 4000), (4800, 6400)]
    assert not any(samples[1600:2400]) and not any(samples[4000:4800])
    # Inspect one stable 64-sample period within each cue. The strongest two
    # harmonics identify the formants used by this particular teaching model.
    for (start, _, label), formants in zip(cues, [(6, 10), (2, 18), (2, 6)]):
        period = samples[start + 128 : start + 192]

        def energy(h, period=period):
            angles = [2 * math.pi * h * j / 64 for j in range(64)]
            real = sum(v * math.cos(angle) for v, angle in zip(period, angles))
            imag = sum(v * math.sin(angle) for v, angle in zip(period, angles))
            return real * real + imag * imag

        assert tuple(sorted(range(1, 32), key=energy, reverse=True)[:2]) == formants, (
            label
        )
    with pytest.raises(ValueError, match="outside"):
        fit_cues("side-a.wav")


def test_acoustic_channel_geometry_and_units():
    axis = json.loads((DEPOSIT / "response-axes.json").read_bytes())
    rate, channels, frames, samples = read_audio("response.wav")
    assert (rate, channels, frames) == (
        axis["sampleRateHz"],
        len(axis["receivers"]),
        axis["frames"],
    )
    assert axis["amplitudeUnit"] == "dimensionless linear gain"
    assert axis["absolutePressureCalibration"] is None
    for idx, receiver in enumerate(axis["receivers"]):
        channel = samples[idx::channels]
        distance = math.dist(axis["sourceXYZ"], receiver["xyz"])
        assert receiver["channel"] == idx + 1
        assert next(i for i, v in enumerate(channel) if v) == round(
            distance / 320 * rate
        )
        assert [i for i, v in enumerate(channel) if v] == (
            [40, 100] if idx == 0 else [48, 108]
        )


def test_filesystem_extraction_matches_the_separately_deposited_label():
    # Locate the directory and file from the BPB and entry, independent of
    # the fixed position assigned by the writer; no image mounting is needed.
    image = (DEPOSIT / "carrier.img").read_bytes()
    sector_bytes, cluster_sectors, reserved, fat_count, root_entries, total = (
        struct.unpack_from("<HBHBHH", image, 11)
    )
    fat_sectors = struct.unpack_from("<H", image, 22)[0]
    assert image[510:512] == bytes.fromhex("55 aa") and total * sector_bytes == len(
        image
    )
    first_fat = reserved * sector_bytes
    second_fat = first_fat + fat_sectors * sector_bytes
    root = (reserved + fat_count * fat_sectors) * sector_bytes
    assert image[first_fat:second_fat] == image[second_fat:root]
    assert image[root : root + 11] == b"LABEL   TXT"
    cluster, length = struct.unpack_from("<HI", image, root + 26)
    fat_offset = first_fat + (3 * cluster // 2)
    fat_pair = int.from_bytes(image[fat_offset : fat_offset + 2], "little")
    assert (fat_pair >> 4 if cluster % 2 else fat_pair & 0xFFF) >= 0xFF8
    root_sectors = (root_entries * 32 + sector_bytes - 1) // sector_bytes
    data = root + (root_sectors + (cluster - 2) * cluster_sectors) * sector_bytes
    assert image[data : data + length] == (DEPOSIT / "label.txt").read_bytes()
