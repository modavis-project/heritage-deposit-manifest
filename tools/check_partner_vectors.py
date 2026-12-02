"""Check the published exact-byte lookup vectors against Python and optionally an independent Go binary."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from hdm.collection import lookup_collection

ROOT = Path(__file__).resolve().parents[1]


def verify_case(root, case, destination, go_reader=None):
    directory = root / case["deposit"]
    args = [case[k] for k in ("index", "namespace", "id")]
    if go_reader:
        result = subprocess.run(
            [
                str(go_reader.resolve()),
                "collection",
                str(directory),
                *args,
                "--output",
                str(destination),
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        receipt = json.loads(result.stdout) if result.returncode == 0 else None
        failure = result.stderr
    else:
        try:
            receipt = lookup_collection(directory, *args, destination=destination)
            failure = ""
        except ValueError as exc:
            receipt, failure = None, str(exc)
    expected = case["expected"]
    if expected is None:
        if (
            receipt is not None
            or "collection key absent from verified index" not in failure.lower()
            or destination.exists()
        ):
            raise ValueError(f"Missing key incorrectly returned data: {args!r}")
        return
    if receipt is None:
        raise ValueError(f"Fixture lookup failed: {args!r}: {failure}")
    raw = destination.read_bytes()
    actual_digest = hashlib.sha256(raw).hexdigest()
    if (
        actual_digest != expected["selectedSha256"]
        or len(raw) != expected["selectedBytes"]
        or receipt["selectedSha256"] != actual_digest
        or int(receipt["selectedBytes"]) != len(raw)
    ):
        raise ValueError(f"Expected output bytes or receipt differ for {args!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kit",
        type=Path,
        default=ROOT,
        help="Repository root or extracted partner kit",
    )
    parser.add_argument("--go-reader", type=Path)
    args = parser.parse_args()
    path = Path("conformance/collection-vectors.json")
    expected_vectors = json.loads((ROOT / path).read_bytes())
    supplied_vectors = json.loads((args.kit / path).read_bytes())
    if supplied_vectors != expected_vectors:
        raise ValueError(
            "The supplied kit does not contain this edition's lookup vectors."
        )
    vectors = expected_vectors["cases"]
    readers = [("Python", None)]
    if args.go_reader:
        readers.append(("Go", args.go_reader))
    for label, reader in readers:
        with tempfile.TemporaryDirectory() as work:
            for n, case in enumerate(vectors):
                verify_case(args.kit, case, Path(work) / str(n), reader)
        print(
            json.dumps(
                {
                    "implementation": label,
                    "matched": sum(r["expected"] is not None for r in vectors),
                    "absent": sum(r["expected"] is None for r in vectors),
                }
            )
        )


if __name__ == "__main__":
    main()
