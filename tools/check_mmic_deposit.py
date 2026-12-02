"""Round-trip one authorized HMSM Studio MMIC draft through a temporary HDM package."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from hdm.package import (
    build_package,
    extract_asset,
    member_id,
    verify_package,
    write_manifest,
)

OUTER = "mmic-deposit.zip"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def studio_checks(
    studio, interpreter, files, temporary, max_bytes, *, expect_rejection=False
):
    # Use the caller's trusted checkout and environment. The deposit supplies only data.
    env = {
        "PATH": os.defpath,
        "LANG": "C",
        "HMSM_DATA_DIR": str(temporary / "studio-data"),
    }
    args = [
        str(interpreter),
        "-B",
        "-I",
        str(studio / "scripts/mmic_deposition.py"),
        "verify",
        "--directory",
        str(files),
        "--max-bytes",
        str(max_bytes),
    ]
    run = subprocess.run(
        args, cwd=studio, env=env, capture_output=True, timeout=600, check=False
    )
    if expect_rejection:
        check(
            run.returncode == 1 and json.loads(run.stderr).get("status") == "failed",
            "Studio accepted the changed inner descriptor or the negative control did not run.",
        )
        return
    check(run.returncode == 0, "Studio rejected the deposit's native file closure.")
    receipt = json.loads(run.stdout)
    check(
        receipt["valid"] and receipt["network_access"] is False,
        "Missing offline Studio verification.",
    )
    return receipt


def native_bootstrap(studio, interpreter, recovered, temporary):
    launcher = (
        "import json,sys; sys.path.insert(0,sys.argv[1]); "
        "from backend.studio.vao_contract import validate; print(json.dumps(validate(sys.argv[2])))"
    )
    env = {
        "PATH": os.defpath,
        "LANG": "C",
        "HMSM_DATA_DIR": str(temporary / "studio-data"),
    }
    result = subprocess.run(
        [str(interpreter), "-B", "-I", "-c", launcher, str(studio), str(recovered)],
        cwd=studio,
        env=env,
        capture_output=True,
        timeout=120,
        check=False,
    )
    check(result.returncode == 0, "Unable to run the pinned Studio VAO/MMIC reader.")
    receipt = json.loads(result.stdout)
    check(
        receipt["reference"]["offline"]
        and not receipt["reference"]["executesPackageCode"],
        "A native receipt describing offline validation is required.",
    )
    return receipt


def ref(identifier):
    return {"@id": identifier}


def run(studio, interpreter, files, work, max_bytes):
    before = studio_checks(studio, interpreter, files, work, max_bytes)
    manifest = json.loads((files / "deposition.json").read_bytes())
    artifacts = manifest["artifacts"]
    entry = manifest["entrypoints"]["machine"]
    vao = manifest["entrypoints"]["vao"]
    members = {a["filename"]: {"mediaType": a["media_type"]} for a in artifacts}
    package = work / "outer"
    package.mkdir()
    with ZipFile(package / OUTER, "x", compression=ZIP_STORED) as target:
        for name in sorted(members):
            # The native verifier enforces flat filenames. Preserve every leaf and wrapper.
            check(
                name == Path(name).name and not (files / name).is_symlink(),
                "Invalid native file.",
            )
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.file_size = (files / name).stat().st_size
            with (files / name).open("rb") as source, target.open(info, "w") as out:
                shutil.copyfileobj(source, out, 1024**2)
    selected_id = member_id(OUTER, entry)
    graph = build_package(
        package,
        {
            OUTER: {
                "inventory": "complete",
                "memberMetadata": members,
                "mediaType": "application/zip",
            }
        },
        name="Local mechanical-music interoperability trial",
        description="Temporary wrapping of a supplied immutable authorization-scoped deposit.",
        license_id="#terms",
        date_published="2026-12-02",
        metadata={
            "root": {"mainEntity": ref("#view")},
            "entities": [
                {
                    "@id": "#terms",
                    "@type": "CreativeWork",
                    "name": "Source deposit access and terms apply",
                },
                {
                    "@id": "#source",
                    "@type": "CreativeWork",
                    "name": "Supplied MMIC deposit",
                },
                {
                    "@id": "#view",
                    "@type": ["CreativeWork", "hdm:Representation"],
                    "name": "Native deposit inventory",
                    "about": ref("#source"),
                    "mainEntity": ref(selected_id),
                    "hdm:representationType": "deposit-inventory",
                    "hasPart": [ref(selected_id), ref(OUTER)],
                },
            ],
        },
    )
    write_manifest(package, graph)
    verified = verify_package(package)
    check(
        verified["members"] == len(members),
        "Outer archive failed to cover the source inventory.",
    )
    # Recover the complete original flat directory for its own, stricter native validator.
    received = work / "received"
    received.mkdir()
    with ZipFile(package / OUTER) as archive:
        for name in members:
            with archive.open(name) as source, (received / name).open("xb") as local:
                shutil.copyfileobj(source, local, 1024**2)
    after = studio_checks(studio, interpreter, received, work, max_bytes)
    check(before == after, "Source and recipient closure verification disagree.")
    # Test the normal HDM entry-point extraction separately from whole-archive recovery.
    recovered = work / "selected.vao"
    extract_asset(package, member_id(OUTER, vao), recovered)
    bootstrap = next(a for a in artifacts if a["filename"] == vao)
    with recovered.open("rb") as stream:
        check(
            hashlib.file_digest(stream, "sha256").hexdigest() == bootstrap["sha256"],
            "Recovered bootstrap disagrees with the source MMIC manifest.",
        )
    native = native_bootstrap(studio, interpreter, recovered, work)
    check(
        native["coreValid"] and native["valid"] and native["mmic"]["status"] == "valid",
        "Pinned native validator did not verify the selected bootstrap.",
    )
    # Replacing the native root invalidates its checksum wrappers. Only change the
    # disposable receiving copy, after both independent positive checks succeeded.
    shutil.copyfile(
        package / "ro-crate-metadata.json", received / "ro-crate-metadata.json"
    )
    studio_checks(studio, interpreter, received, work, max_bytes, expect_rejection=True)
    # Report aggregate observations only. Restricted filenames and record IDs stay with the source.
    return {
        "sourceMediaProfile": before["media_profile"],
        "nativeFiles": len(members),
        "nativePayloadBytes": before["verified_local_bytes"],
        "outerZipBytes": (package / OUTER).stat().st_size,
        "verifiedArchiveMembers": verified["members"],
        "selectedBootstrapBytes": recovered.stat().st_size,
        "nativeDepositRoundTrip": "verified",
        "replacedInnerRoot": "rejected",
        "bootstrapVao": native["reference"]["version"],
        "bootstrapMmicLevels": native["mmic"]["levels"],
        "historicalAccuracy": "unassessed",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path, help="Trusted interactive-hmsm checkout")
    parser.add_argument(
        "directory", type=Path, help="Complete authorized flat MMIC deposit directory"
    )
    parser.add_argument(
        "--studio-python",
        type=Path,
        help="Interpreter with the native Studio dependencies",
    )
    parser.add_argument(
        "--max-bytes", type=int, default=2 * 1024**3, help="Native deposit byte budget"
    )
    args = parser.parse_args()
    interpreter = args.studio_python or Path(sys.executable)
    with tempfile.TemporaryDirectory() as work:
        result = run(
            args.studio.resolve(),
            interpreter.absolute(),
            args.directory.resolve(),
            Path(work).resolve(),
            args.max_bytes,
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
