"""Reproduce the static GitHub Pages site and verify its checked-in distribution."""

from __future__ import annotations

import argparse
import filecmp
import hashlib
import shutil
import tempfile
from html import escape
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import markdown

from hdm.landing import render

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PROFILE = "1.0"
RES = ROOT / "src/hdm/resources"
RECORDS = {
    "vessel": (
        "Terracotta vessel",
        "A textured OBJ with a material library, a texture and a loose preview.",
    ),
    "performance": (
        "Two recorded takes",
        "Distinct audio tracks with identical member names in separate archives.",
    ),
    "survey": (
        "Survey reference grid",
        "A point cloud, its coordinate frame and an opaque capture archive.",
    ),
    "folios": (
        "Architectural folios",
        "Two subjects with separate transcriptions and a shared editorial activity.",
    ),
    "collections/catalogue": (
        "Catalogue records and evidence",
        "Two namespaces select exact records inside shared JSONL blocks.",
    ),
    "collections/scan-series": (
        "Shared survey calibration tiles",
        "Two institutions publish independently identified tiles and three language-specific presentation pages.",
    ),
    "media/roll-disc": (
        "Piano roll and mechanical disc",
        "A scan, perforation evidence and a MIDI interpretation preserve their own identities.",
    ),
    "media/acoustics": (
        "Sound, speech and disk images",
        "Distinguish a disc transfer, an impulse response, synthetic vowels, a timed transcription and a disk image.",
    ),
    "media/model-graphs": (
        "Relief tile and linked data",
        "Select a geometric level, RDF vocabulary or serialization inside a single ZIP.",
    ),
    "empty": (
        "Catalogue record",
        "A deposit that explicitly declares an empty payload inventory.",
    ),
}
GUIDES = {
    "tutorial": "tutorial",
    "media-evaluation": "media-evaluation",
    "acoustic-media": "acoustic-media",
    "model-graphs": "model-graphs",
    "mechanical-media": "mechanical-media",
    "collection-index": "collection-index",
    "partner-adoption": "partner-adoption",
    "collection-deposits": "collection-deposits",
    "release-notes": "release-notes",
    "authoring": "authoring",
    "zenodo": "zenodo",
    "migration": "migration",
    "interoperability": "interop",
    "conformance": "conformance",
    "upstream-validation": "upstream-validation",
}


def page(title, content, *, prefix="", article=False, extra=""):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · Heritage Deposit Manifest</title><link rel="stylesheet" href="{prefix}assets/site.css">{extra}</head>
<body><header><div class="row"><a class="mast" href="{prefix}index.html" aria-label="Heritage Deposit Manifest overview">Heritage Deposit Manifest</a>
<nav aria-label="Main"><a href="{prefix}{PROFILE}/index.html">Specification</a><a href="{prefix}tutorial.html">Implement</a><a href="{prefix}index.html#examples">Examples</a></nav></div></header>
<main{' class="article"' if article else ""}>{content}</main><footer><div class="row"><span>Heritage Deposit Manifest · 1.0.0</span>
<div><a href="{prefix}governance.html">Governance</a> <a href="{prefix}credits.html">Licenses and credits</a></div></div></footer></body></html>
"""


def write_zip(path, files):
    with ZipFile(path, "x") as archive:
        for name, file in sorted(files):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, file.read_bytes())


def write_site(out):
    def write(path, content):
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")

    def guide(path):
        source = path.read_text(encoding="utf-8")
        for stem, target in GUIDES.items():
            source = source.replace("](" + stem + ".md)", "](" + target + ".html)")
        # The Markdown sources in the repository also serve readers outside Pages.
        source = (
            source.replace("](docs/1.0/", "](1.0/")
            .replace("](LICENSES/", "](licenses/")
            .replace("](LICENSE)", "](licenses/Apache-2.0.txt)")
            .replace("](CITATION.cff)", "](sources/CITATION.cff)")
            .replace("](NOTICE.md)", "](credits.html)")
        )
        source = source.replace("](../examples/plans/", "](examples/plans/").replace(
            "](../examples/vessel/)", "](examples/vessel/index.html)"
        )
        source = source.replace(
            "](../tests/test_legacy.py)", "](sources/test_legacy.py)"
        )
        source = source.replace(
            "](../examples/repository/README.md)", "](repository-simulation.html)"
        )
        source = source.replace(
            "](../../tests/test_zenodo_fixture.py)", "](sources/test_zenodo_fixture.py)"
        )
        source = source.replace(
            "](readers/go/ucd/LICENSE.txt)", "](licenses/Unicode-3.0.txt)"
        )
        source = source.replace(
            "](src/hdm/resources/RO-Crate-LICENSE.txt)",
            "](licenses/RO-Crate-LICENSE.txt)",
        )
        source = source.replace(
            "](../examples/vessel/ro-crate-metadata.json)",
            "](examples/vessel/files/ro-crate-metadata.json)",
        )
        source = source.replace(
            "](../conformance/collection-vectors.json)",
            "](conformance/collection-vectors.json)",
        )
        source = source.replace(
            "](../conformance/openmusixplora-edition1-result.json)",
            "](conformance/openmusixplora-edition1-result.json)",
        )
        return markdown.markdown(
            source, extensions=["tables", "fenced_code", "sane_lists", "toc"]
        )

    rows = []
    for slug, (label, description) in RECORDS.items():
        dest = out / "examples" / slug
        dest.parent.mkdir(exist_ok=True, parents=True)
        render(ROOT / "examples" / slug, dest)
        write_zip(
            dest / "deposit.zip", [(f.name, f) for f in (dest / "files").iterdir()]
        )
        url = f"examples/{slug}/"
        rows.append(
            f'<div class="record"><div class="record-name"><a href="{url}index.html">{label}</a></div><p>{description}</p>'
            f'<div class="record-nav"><a href="{url}index.html" aria-label="Open {label}">Record ↗</a><a href="{url}files/ro-crate-metadata.json" aria-label="{label} manifest">JSON-LD</a><a href="{url}deposit.zip" download aria-label="Download complete {label} deposit">ZIP</a></div></div>'
        )
    overview = (
        (ROOT / "tools/site/overview.html")
        .read_text(encoding="utf-8")
        .replace("{{records}}", "\n".join(rows))
    )
    write("index.html", page("Heritage Deposit Manifest", overview))
    for stem, target in GUIDES.items():
        path = DOCS / (stem + ".md")
        write(
            target + ".html",
            page(
                path.read_text(encoding="utf-8").splitlines()[0].lstrip("# "),
                guide(path),
                article=True,
            ),
        )
    for src, target in [
        ("GOVERNANCE.md", "governance"),
        ("NOTICE.md", "credits"),
        ("examples/repository/README.md", "repository-simulation"),
    ]:
        path = ROOT / src
        write(
            target + ".html",
            page(
                path.read_text(encoding="utf-8").splitlines()[0].lstrip("# "),
                guide(path),
                article=True,
            ),
        )
    link = '<link rel="describedby" type="application/ld+json" href="ro-crate-metadata.json">'
    write(
        PROFILE + "/index.html",
        page(
            "Deposit profile",
            guide(DOCS / PROFILE / "SPECIFICATION.md"),
            article=True,
            prefix="../",
            extra=link,
        ),
    )
    for folder, sources in [
        (PROFILE, ["context.jsonld", "schema.json", "shapes.ttl"]),
        ("vocab", ["vocab.ttl"]),
    ]:
        (out / folder).mkdir(exist_ok=True)
        for name in sources:
            shutil.copyfile(RES / name, out / folder / name)
    ext = "collection-index/1.0"
    spec = guide(DOCS / "collection-index.md").replace(
        'href="collection-index/1.0/collection-index.schema.json"',
        'href="collection-index.schema.json"',
    )
    write(
        ext + "/index.html",
        page(
            "Collection Index 1.0.0",
            spec,
            prefix="../../",
            article=True,
            extra='<link rel="describedby" type="application/ld+json" href="profile.jsonld">',
        ),
    )
    write(
        ext + "/SPECIFICATION.md",
        (DOCS / "collection-index.md")
        .read_text(encoding="utf-8")
        .replace(
            "](collection-index/1.0/collection-index.schema.json)",
            "](collection-index.schema.json)",
        ),
    )
    shutil.copyfile(
        RES / "collection-index-profile.jsonld", out / ext / "profile.jsonld"
    )
    shutil.copyfile(
        RES / "collection-index.schema.json", out / ext / "collection-index.schema.json"
    )
    shutil.copytree(ROOT / "conformance", out / "conformance")
    kit_files = [
        (f.relative_to(ROOT).as_posix(), f)
        for f in (ROOT / "conformance").iterdir()
        if f.is_file()
    ]
    for slug in ("catalogue", "scan-series"):
        kit_files.extend(
            (f.relative_to(ROOT).as_posix(), f)
            for f in (ROOT / "examples/collections" / slug).iterdir()
        )
    kit_files.extend([(name, ROOT / name) for name in ("LICENSE", "NOTICE", "NOTICE.md", "CITATION.cff", "LICENSES/CC-BY-4.0.txt")])
    kit_files.extend(
        (name, ROOT / name)
        for name in (
            "docs/collection-index.md",
            "docs/1.0/SPECIFICATION.md",
            "docs/1.0/ro-crate-metadata.json",
            "src/hdm/resources/context.jsonld",
            "src/hdm/resources/ro-crate-1.3-context.jsonld",
            "src/hdm/resources/schema.json",
            "src/hdm/resources/shapes.ttl",
            "src/hdm/resources/vocab.ttl",
            "src/hdm/resources/RO-Crate-LICENSE.txt",
            "src/hdm/resources/collection-index.schema.json",
            "src/hdm/resources/collection-index-profile.jsonld",
        )
    )
    kit_files.extend(
        (f"docs/{ext}/{leaf}", out / ext / leaf)
        for leaf in ("collection-index.schema.json", "profile.jsonld")
    )
    kit_files.extend(
        (f"docs/{name}", out / name)
        for name in (
            f"{PROFILE}/schema.json",
            f"{PROFILE}/context.jsonld",
            f"{PROFILE}/shapes.ttl",
            "vocab/vocab.ttl",
        )
    )
    sums = "".join(
        f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {name}\n"
        for name, f in sorted(kit_files)
    )
    write("conformance/SHA256SUMS", sums)
    write_zip(
        out / "conformance/partner-kit.zip",
        [*kit_files, ("SHA256SUMS", out / "conformance/SHA256SUMS")],
    )
    shutil.copytree(ROOT / "LICENSES", out / "licenses")
    shutil.copyfile(ROOT / "LICENSE", out / "licenses/Apache-2.0.txt")
    shutil.copyfile(RES / "RO-Crate-LICENSE.txt", out / "licenses/RO-Crate-LICENSE.txt")
    shutil.copytree(ROOT / "examples/plans", out / "examples/plans")
    (out / "sources").mkdir()
    shutil.copyfile(ROOT / "CITATION.cff", out / "sources/CITATION.cff")
    for test in ("test_legacy.py", "test_zenodo_fixture.py"):
        shutil.copyfile(ROOT / "tests" / test, out / "sources" / test)
    shutil.copyfile(
        ROOT / "readers/go/ucd/LICENSE.txt", out / "licenses/Unicode-3.0.txt"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--archive", type=Path, help="Write an offline ZIP of the checked documentation"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        write_site(out)
        created = {path.relative_to(out) for path in out.rglob("*") if path.is_file()}
        # Generated directory trees are closed sets. Stale files must not survive there.
        extra = set()
        for directory in ("examples", "licenses", "conformance", "collection-index"):
            extra.update(
                f.relative_to(DOCS)
                for f in (DOCS / directory).rglob("*")
                if f.is_file() and f.relative_to(DOCS) not in created
            )
        if args.check:
            stale = extra | {
                p
                for p in created
                if not (DOCS / p).is_file()
                or not filecmp.cmp(out / p, DOCS / p, shallow=False)
            }
            if stale:
                raise SystemExit("Pages differ: " + ", ".join(map(str, sorted(stale))))
        else:
            for path in extra:
                (DOCS / path).unlink()
            for path in created:
                (DOCS / path).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(out / path, DOCS / path)
        print(
            f"{len(created)} generated site files {'verified' if args.check else 'built'}."
        )

    if args.archive:
        write_zip(
            args.archive,
            [
                (f.relative_to(DOCS).as_posix(), f)
                for f in DOCS.rglob("*")
                if f.is_file()
            ],
        )


if __name__ == "__main__":
    main()
