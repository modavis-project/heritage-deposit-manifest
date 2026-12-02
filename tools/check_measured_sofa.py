"""Round-trip the pinned MIT KEMAR normal-pinna SOFA file through a temporary deposit."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from hdm.package import build_package, extract_asset, verify_package, write_manifest
from hdm.reader import representations

SIZE = 1171764
DIGEST = "e7035994f5fd754058424c061380ee92b1d5ed58fccef2887a4266916616acdf"
MEMBER = "measurements/mit_kemar_normal_pinna.sofa"
CONVENTION = "https://sofacoustics.org/mediawiki/index.php/SimpleFreeFieldHRIR"
SOURCE = "https://sound.media.mit.edu/resources/KEMAR.html"


def ref(identifier):
    return {"@id": identifier}


def evaluate(source, ncdump, work):
    with source.open("rb") as stream:
        raw = stream.read(SIZE + 1)
    if len(raw) != SIZE or hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("This evaluation requires the pinned KEMAR normal-pinna SOFA.")
    deposit = work / "deposit"
    deposit.mkdir()
    with ZipFile(deposit / "measurements.zip", "x", ZIP_STORED) as archive:
        info = ZipInfo(MEMBER, (2026, 12, 2, 0, 0, 0))
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        archive.writestr(info, raw)
    member = {
        "id": "#sofa",
        "mediaType": "audio/sofa",
        "roles": ["spatial-impulse-response"],
        "annotations": {
            "license": ref(SOURCE),
            "creditText": "Bill Gardner and Keith Martin, MIT Media Laboratory. "
            "SOFA conversion by Piotr Majdak and Michael Mihocic, Acoustics Research Institute, OeAW.",
        },
    }
    profile = {
        "@id": "#file-convention",
        "@type": "CreativeWork",
        "name": "SimpleFreeFieldHRIR",
        "version": "1.0",
        "url": CONVENTION,
    }
    doc = build_package(
        deposit,
        {
            "measurements.zip": {
                "inventory": "complete",
                "memberMetadata": {MEMBER: member},
            }
        },
        name="KEMAR acoustic-file evaluation",
        description="Temporary projection of an original measurement file.",
        date_published="2026-12-02",
        license_id="#trial-terms",
        metadata={
            "root": {"mainEntity": ref("#response")},
            "entities": [
                {
                    "@id": "#trial-terms",
                    "@type": "CreativeWork",
                    "name": "Original trial description, terms pending",
                },
                {
                    "@id": SOURCE,
                    "@type": "CreativeWork",
                    "name": "MIT measurement source, credits and reuse terms",
                },
                {
                    "@id": "#listener",
                    "@type": "IndividualProduct",
                    "name": "KEMAR microphone with normal pinna",
                },
                profile,
                {
                    "@id": "#response",
                    "@type": ["CreativeWork", "hdm:Representation"],
                    "name": "Binaural head-related impulse responses",
                    "about": ref("#listener"),
                    "hdm:representationType": "spatial-impulse-response",
                    "conformsTo": ref("#file-convention"),
                    "mainEntity": ref("#sofa"),
                    "hasPart": [ref("#sofa")],
                },
            ],
        },
    )
    write_manifest(deposit, doc)
    receipt = verify_package(deposit)
    selected = representations(doc, "#response")[0]["entry"]
    extracted = extract_asset(deposit, selected["id"], work / "selected.sofa")
    if selected["mediaType"] != "audio/sofa" or extracted.read_bytes() != raw:
        raise ValueError("Selected measurement bytes or media type differ.")
    # ncdump reads the recovered native file independently of the manifest.
    header = subprocess.run(
        [ncdump, "-v", "Data.SamplingRate", str(extracted)],
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout
    expected = [
        r"^\s*M = 710 ;",
        r"^\s*R = 2 ;",
        r"^\s*N = 512 ;",
        r"^\s*double Data\.IR\(M, R, N\) ;",
        r"^\s*Data\.SamplingRate = 44100 ;",
        r':SOFAConventions = "SimpleFreeFieldHRIR" ;',
        r':SOFAConventionsVersion = "1.0" ;',
        r'SourcePosition:Units = "degree, degree, metre" ;',
        r'ReceiverPosition:Units = "metre" ;',
    ]
    if any(
        re.search(pattern, header, flags=re.MULTILINE) is None for pattern in expected
    ):
        raise ValueError(
            "Recovered SOFA dimensions, native convention or units differ."
        )
    return {
        "files": receipt["files"],
        "verifiedMembers": receipt["members"],
        "selectedBytes": SIZE,
        "selectedSha256": DIGEST,
        "sourcePositions": 710,
        "receivers": 2,
        "samplesPerResponse": 512,
        "sampleRateHz": 44100,
        "nativeConvention": "SimpleFreeFieldHRIR 1.0",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Local copy of mit_kemar_normal_pinna.sofa"
    )
    args = parser.parse_args()
    ncdump = shutil.which("ncdump")
    if ncdump is None:
        parser.error(
            "Install the netCDF ncdump utility for the native measurement check."
        )
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(evaluate(args.source, ncdump, Path(work)), indent=2))


if __name__ == "__main__":
    main()
