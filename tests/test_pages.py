"""Every local hyperlink and fragment on the published Pages tree must resolve."""

from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

DOCS = Path(__file__).resolve().parents[1] / "docs"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.anchors = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.anchors.add(attrs["id"])
        for attr in ("href", "src"):
            if attr in attrs:
                self.refs.append(attrs[attr])


@lru_cache
def parse(path):
    page = Page()
    page.feed(path.read_text(encoding="utf-8"))
    return page


def test_local_site_links_and_anchors():
    for path in DOCS.rglob("*.html"):
        for ref in parse(path).refs:
            url = urlsplit(ref)
            if url.scheme or url.netloc:
                continue
            target = (path.parent / unquote(url.path)).resolve() if url.path else path
            assert target.is_relative_to(DOCS), (path, ref)
            if target.is_dir():
                target = target / "index.html"
            assert target.is_file(), (path, ref)
            if target.suffix == ".html" and url.fragment:
                assert unquote(url.fragment) in parse(target).anchors, (path, ref)


def test_published_machine_files_match_installed_copies():
    resources = DOCS.parent / "src/hdm/resources"
    for filename in ("schema.json", "shapes.ttl", "context.jsonld", "vocab.ttl"):
        section = "vocab" if filename == "vocab.ttl" else "1.0"
        assert (resources / filename).read_bytes() == (
            DOCS / section / filename
        ).read_bytes()


def test_downloadable_records_contain_the_exact_physical_package():
    from zipfile import ZipFile

    for package in (DOCS / "examples").rglob("deposit.zip"):
        source = DOCS.parent / package.parent.relative_to(DOCS)
        with ZipFile(package) as archive:
            payload = {path.name: path for path in source.iterdir()}
            assert sorted(archive.namelist()) == sorted(payload)
            assert all(
                archive.read(name) == path.read_bytes()
                for name, path in payload.items()
            )


def test_published_collection_kit():
    from zipfile import ZipFile

    schema = "collection-index.schema.json"
    assert (DOCS / "collection-index/1.0" / schema).read_bytes() == (
        DOCS.parent / "src/hdm/resources" / schema
    ).read_bytes()
    with ZipFile(DOCS / "conformance/partner-kit.zip") as kit:
        for name in kit.namelist():
            if name == "SHA256SUMS":
                import hashlib

                for line in kit.read(name).decode().splitlines():
                    digest, member = line.split("  ", 1)
                    assert hashlib.sha256(kit.read(member)).hexdigest() == digest
            else:
                assert kit.read(name) == (DOCS.parent / name).read_bytes()
        assert "conformance/collection-vectors.json" in kit.namelist()
        assert (
            sum(
                name.startswith("examples/") and name.endswith("ro-crate-metadata.json")
                for name in kit.namelist()
            )
            == 2
        )
