"""Generate and round-trip one sentence of offline speech and its sentence-level transcripts."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import wave
from importlib.metadata import version
from pathlib import Path

from hdm.package import build_package, extract_asset, verify_package, write_manifest
from hdm.reader import representations

SENTENCE = "The museum bell rings twice."
SYNTH_OPTIONS = ["-D", "-v", "en-us", "-s", "150", "-p", "50", "-a", "100", "-b", "1"]
WEBVTT = "https://www.w3.org/TR/webvtt1/"


def ref(identifier):
    return {"@id": identifier}


def rendition(identifier, title, kind, entry, *other):
    return {
        "@id": identifier,
        "@type": ["CreativeWork", "hdm:Representation"],
        "name": title,
        "about": ref("#utterance"),
        "inLanguage": "en-US",
        "hdm:representationType": kind,
        "mainEntity": ref(entry),
        "hasPart": [ref(f) for f in (entry, *other)],
    }


def activity(identifier, title, inputs, output):
    return {
        "@id": identifier,
        "@type": "prov:Activity",
        "name": title,
        "prov:used": [ref(f) for f in inputs],
        "prov:generated": ref(output),
    }


def transcript_asset(activity_id):
    return {
        "mediaType": "text/vtt",
        "roles": ["orthographic-transcription"],
        "annotations": {
            "inLanguage": "en-US",
            "conformsTo": ref(WEBVTT),
            "prov:wasDerivedFrom": ref("speech.wav"),
            "prov:wasGeneratedBy": ref(activity_id),
        },
    }


def cue_text(text, milliseconds):
    minutes, rest = divmod(milliseconds, 60_000)
    seconds, fraction = divmod(rest, 1000)
    return f"WEBVTT\n\n00:00:00.000 --> 00:{minutes:02d}:{seconds:02d}.{fraction:03d}\n{text}\n".encode()


def word_edits(reference, hypothesis):
    correct = re.findall(r"[a-z]+", reference.lower())
    recognized = re.findall(r"[a-z]+", hypothesis.lower())
    row = list(range(len(recognized) + 1))
    for i, word in enumerate(correct, 1):
        next_row = [i]
        for j, candidate in enumerate(recognized, 1):
            next_row.append(
                min(row[j] + 1, next_row[-1] + 1, row[j - 1] + (word != candidate))
            )
        row = next_row
    return row[-1], len(correct)


def recognize(path, ffmpeg):
    from pocketsphinx import Decoder

    pcm = subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "pipe:1",
        ],
        check=True,
        capture_output=True,
    ).stdout
    # Default US-English acoustic/dictionary/language model. The decoder sees only audio.
    decoder = Decoder()
    decoder.start_utt()
    decoder.process_raw(pcm, False, True)
    decoder.end_utt()
    hypothesis = decoder.hyp()
    if hypothesis is None or not hypothesis.hypstr:
        raise ValueError("The recognizer returned no hypothesis.")
    return hypothesis.hypstr


def evaluate(engine, ffmpeg, work):
    stage = work / "deposit"
    stage.mkdir()
    engine_info = subprocess.run(
        [engine, "--version"], capture_output=True, check=True, text=True
    ).stdout
    match = re.search(r"text-to-speech:\s*(\S+)", engine_info)
    if not match:
        raise ValueError("Unable to identify the eSpeak NG version.")
    engine_version = match[1]
    (stage / "script.txt").write_bytes((SENTENCE + "\n").encode())
    subprocess.run(
        [
            engine,
            *SYNTH_OPTIONS,
            "-w",
            str(stage / "speech.wav"),
            "-f",
            str(stage / "script.txt"),
        ],
        capture_output=True,
        check=True,
    )
    with wave.open(str(stage / "speech.wav"), "rb") as audio:
        frames, rate = audio.getnframes(), audio.getframerate()
        if (
            audio.getsampwidth() != 2
            or audio.getnchannels() != 1
            or not any(audio.readframes(frames))
        ):
            raise ValueError("Expected non-silent mono 16-bit PCM speech.")
    end_ms = frames * 1000 // rate
    (stage / "reference.vtt").write_bytes(cue_text(SENTENCE, end_ms))
    files = {
        "script.txt": {
            "roles": ["synthesis-input"],
            "annotations": {"inLanguage": "en-US"},
        },
        "speech.wav": {
            "mediaType": "audio/vnd.wave",
            "roles": ["synthesized-speech"],
            "annotations": {
                "inLanguage": "en-US",
                "prov:wasGeneratedBy": ref("#render"),
            },
        },
        "reference.vtt": transcript_asset("#align"),
    }
    entities = [
        {
            "@id": "#terms",
            "@type": "CreativeWork",
            "name": "Temporary trial materials, terms pending",
        },
        {
            "@id": "#utterance",
            "@type": "CreativeWork",
            "name": "Museum bell announcement",
        },
        {"@id": WEBVTT, "@type": "CreativeWork", "name": "WebVTT text track format"},
        {
            "@id": "#synth",
            "@type": "SoftwareApplication",
            "name": "eSpeak NG",
            "version": engine_version,
            "url": "https://github.com/espeak-ng/espeak-ng",
        },
        {
            **activity(
                "#render",
                "Synthesize the English source sentence",
                ["script.txt", "#synth"],
                "speech.wav",
            ),
            "description": "Engine options: " + " ".join(SYNTH_OPTIONS),
        },
        activity(
            "#align",
            "Align the known source sentence to the rendered waveform",
            ["script.txt", "speech.wav"],
            "reference.vtt",
        ),
        rendition(
            "#speech",
            "Connected synthetic speech",
            "synthesized-speech",
            "speech.wav",
            "script.txt",
        ),
        rendition(
            "#reference",
            "Source-script sentence aligned to the waveform",
            "orthographic-transcription",
            "reference.vtt",
            "speech.wav",
            "script.txt",
        ),
    ]
    report = {
        "engine": "eSpeak NG",
        "engineVersion": engine_version,
        "voice": "en-us",
        "sourceText": SENTENCE,
        "frames": frames,
        "sampleRateHz": rate,
        "sentenceCueMilliseconds": [0, end_ms],
    }
    if ffmpeg:
        hypothesis = recognize(stage / "speech.wav", ffmpeg)
        (stage / "recognized.vtt").write_bytes(cue_text(hypothesis, end_ms))
        files["recognized.vtt"] = transcript_asset("#decode")
        recognizer_version = version("pocketsphinx")
        entities.extend(
            [
                {
                    "@id": "#recognizer",
                    "@type": "SoftwareApplication",
                    "name": "PocketSphinx",
                    "version": recognizer_version,
                    "url": "https://pocketsphinx.readthedocs.io/",
                },
                activity(
                    "#decode",
                    "Automatic transcription using the default US-English recognizer",
                    ["speech.wav", "#recognizer"],
                    "recognized.vtt",
                ),
                rendition(
                    "#automatic",
                    "Unreviewed automatic sentence transcript",
                    "automatic-transcription",
                    "recognized.vtt",
                    "speech.wav",
                ),
            ]
        )
        errors, words = word_edits(SENTENCE, hypothesis)
        report.update(
            recognizerVersion=recognizer_version,
            automaticHypothesis=hypothesis,
            wordEdits=errors,
            referenceWords=words,
        )
    doc = build_package(
        stage,
        files,
        name="Connected synthetic speech trial",
        description="Sentence-level reference and documented derivation from generated English speech.",
        license_id="#terms",
        date_published="2026-12-02",
        metadata={"root": {"mainEntity": ref("#speech")}, "entities": entities},
    )
    write_manifest(stage, doc)
    report["filesVerified"] = verify_package(stage)["files"]
    # Recover the exact selected entries through their representation types.
    digests = {}
    kinds = ["synthesized-speech", "orthographic-transcription"]
    if ffmpeg:
        kinds.append("automatic-transcription")
    for kind in kinds:
        (selected,) = representations(doc, kind=kind, language="en-US")
        entry = selected["entry"]
        path = extract_asset(stage, entry["id"], work / f"selected-{kind}")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry["sha256"] or data != (stage / entry["id"]).read_bytes():
            raise ValueError("Recovered bytes differ from the selected asset.")
        if kind == "synthesized-speech":
            with wave.open(str(path), "rb") as recovered:
                frames, rate = recovered.getnframes(), recovered.getframerate()
        else:
            cue = re.fullmatch(
                r"WEBVTT\n\n00:00:00.000 --> 00:(\d{2}):(\d{2})\.(\d{3})\n(.+)\n",
                data.decode(),
            )
            if not cue:
                raise ValueError("Invalid sentence track in recovered bytes.")
            minute, second, millis = (int(value) for value in cue.groups()[:3])
            timestamp = (60 * minute + second) * 1000 + millis
            expected_text = (
                SENTENCE
                if kind == "orthographic-transcription"
                else report["automaticHypothesis"]
            )
            if (
                cue[4] != expected_text
                or not 0 <= 1000 * frames - timestamp * rate < rate
            ):
                raise ValueError(
                    "Cue text or end time differs from the recovered reference."
                )
        digests[kind] = {"bytes": len(data), "sha256": digest}
    report["selected"] = digests
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--recognize",
        action="store_true",
        help="Also run optional offline ASR with FFmpeg and PocketSphinx",
    )
    args = parser.parse_args()
    engine = shutil.which("espeak-ng")
    if not engine:
        parser.error("Install eSpeak NG with support for -D deterministic mode.")
    ffmpeg = shutil.which("ffmpeg") if args.recognize else None
    if args.recognize and not ffmpeg:
        parser.error("Install FFmpeg for the independent transcription check.")
    if args.recognize:
        from importlib.util import find_spec

        if not find_spec("pocketsphinx"):
            parser.error(
                "Install the optional pocketsphinx Python package for --recognize."
            )
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(evaluate(engine, ffmpeg, Path(work)), indent=2))


if __name__ == "__main__":
    main()
