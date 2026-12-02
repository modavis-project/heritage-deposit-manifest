"""Render the vowel test score to PCM. Requires only the Python standard library."""

import argparse
import io
import json
import struct
import wave
from pathlib import Path
from xml.etree import ElementTree

RATE = 8000
# Fixed integer sine table. The oscillator repeats at 125 Hz at the chosen rate.
QUARTER = (
    0,
    98,
    195,
    290,
    383,
    471,
    556,
    634,
    707,
    773,
    831,
    882,
    924,
    957,
    981,
    995,
    1000,
)
HALF = QUARTER + QUARTER[-2:0:-1]
CYCLE = HALF + tuple(-v for v in HALF)


def wav(samples, channels=1):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as target:
        target.setparams((channels, 2, RATE, 0, "NONE", "not compressed"))
        target.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return stream.getvalue()


def render_vowels(ssml, recipe):
    samples = []
    count, ramp = recipe["vowelSamples"], recipe["rampSamples"]
    for element in ElementTree.fromstring(ssml):
        if element.tag.endswith("}break"):
            milliseconds = int(element.attrib["time"].removesuffix("ms"))
            samples.extend([0] * (RATE * milliseconds // 1000))
            continue
        harmonics = recipe["formantHarmonics"][element.attrib["ph"]]
        for n in range(count):
            value = CYCLE[n % 64] + sum(
                weight * CYCLE[(n * harmonic) % 64]
                for harmonic, weight in zip(harmonics, recipe["weights"])
            )
            samples.append(value * min(n, count - 1 - n, ramp) // ramp)
    return wav(samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ssml", type=Path)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("wave_output", type=Path)
    args = parser.parse_args()
    rendered = render_vowels(
        args.ssml.read_bytes(), json.loads(args.recipe.read_bytes())
    )
    with args.wave_output.open("xb") as target:
        target.write(rendered)


if __name__ == "__main__":
    main()
