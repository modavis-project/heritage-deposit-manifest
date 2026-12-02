"""Reproduce the external RO-Crate 1.3 baseline using the project's pinned contexts."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from requests import Request
from requests.structures import CaseInsensitiveDict
from requests_cache.models import CachedRequest, CachedResponse
from rocrate_validator.utils.http import HttpRequester

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "src/hdm/resources"
CONTEXTS = {
    "https://w3id.org/ro/crate/1.3/context": RESOURCES / "ro-crate-1.3-context.jsonld",
    "https://modavis-project.github.io/heritage-deposit-manifest/1.0/context.jsonld": RESOURCES / "context.jsonld",
}


def seed_contexts(cache_path):
    """Supply exact context bytes at their canonical IRIs in an isolated offline cache."""
    http = HttpRequester(cache_path=str(cache_path), offline=True)
    for url, path in CONTEXTS.items():
        req = http.session.prepare_request(Request("GET", url))
        response = CachedResponse(
            content=path.read_bytes(), request=CachedRequest.from_request(req),
            status_code=200, url=url, headers=CaseInsensitiveDict({"Content-Type": "application/ld+json"}),
        )
        http.session.cache.responses[http.session.cache.create_key(req)] = response
        assert http.get(url).from_cache


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="*", type=Path,
                        help="Check just these local package directories. Defaults to all teaching deposits and the Profile Crate.")
    args = parser.parse_args()
    binary = Path(sys.executable).with_name("rocrate-validator.exe" if sys.platform == "win32" else "rocrate-validator")
    targets = sorted(p.parent for p in (ROOT / "examples").glob("*/ro-crate-metadata.json"))
    targets.extend(sorted(p.parent for p in (ROOT / "examples/collections").glob("*/ro-crate-metadata.json")))
    targets.extend(sorted(p.parent for p in (ROOT / "examples/media").glob("*/ro-crate-metadata.json")))
    targets.append(ROOT / "docs/1.0")
    if args.packages:
        targets = [p.resolve() for p in args.packages]
    failed_required = False
    with tempfile.TemporaryDirectory() as work:
        cache_path = Path(work) / "cache"
        seed_contexts(cache_path)
        for folder in targets:
            for severity in ("required", "recommended"):
                report = Path(work) / "result.json"
                report.unlink(missing_ok=True)
                command = [
                    str(binary), "validate", "--offline", "--cache-path", str(cache_path),
                    "--no-auto-profile", "--profile-identifier", "ro-crate-1.3",
                    "--requirement-severity", severity, "--skip-availability-check",
                    "--output-format", "json", "--output-file", str(report), str(folder),
                ]
                process = subprocess.run(command, capture_output=True, text=True)
                if not report.is_file():
                    raise RuntimeError(f"Upstream validation failed: {process.stderr or process.stdout}")
                data = json.loads(report.read_text())
                counts = Counter(i["check"]["identifier"] for i in data["issues"])
                print(json.dumps({
                    "package": folder.relative_to(ROOT).as_posix() if folder.is_relative_to(ROOT) else folder.name, "severity": severity, "passed": data["passed"],
                    "checksPassed": data["statistics"]["total_passed_checks"], "skipped": data["skipped_checks"],
                    "findings": sum(counts.values()), "findingsByCheck": dict(sorted(counts.items()))
                }))
                failed_required |= severity == "required" and not data["passed"]
    return int(failed_required)


if __name__ == "__main__":
    sys.exit(main())
