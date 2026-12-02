"""Command line interface for producing and consuming a HDM package."""

from __future__ import annotations

import argparse
import codecs
import math
import json
import os
import sys
from pathlib import Path

from . import __version__, collection, legacy, package, zenodo
from ._package_io import regular_file
from .landing import render
from .reader import changes, representations
from .schema import validate_shacl


def descriptor(path):
    path = Path(path)
    return package.read_manifest(path / package.DESCRIPTOR if path.is_dir() else path)


def parser():
    cli = argparse.ArgumentParser(prog="hdm", description=__doc__)
    cli.add_argument("--version", action="version", version=__version__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name, usage, args in (
        ("build", "Build and verify a root descriptor from a plan", ["directory"]),
        (
            "verify",
            "Verify the graph, inventory and exact payload bytes",
            ["directory"],
        ),
        (
            "validate",
            "Validate the descriptor graph without payload bytes",
            ["manifest"],
        ),
        ("show", "List representations and entry dependencies", ["manifest"]),
        ("locate", "Resolve a file ID to a physical location", ["manifest", "asset"]),
        (
            "extract",
            "Copy one verified asset to a fresh file",
            ["directory", "asset", "destination"],
        ),
        ("diff", "Compare two declared inventories and graphs", ["before", "after"]),
        (
            "render",
            "Create a standalone landing page with verified files",
            ["directory", "destination"],
        ),
        (
            "discover",
            "Discover representations from an exact Zenodo record version",
            [],
        ),
        (
            "witness",
            "Verify one public asset response or supply saved bytes offline",
            ["asset"],
        ),
        ("snapshot", "Read a public Zenodo inventory or normalize saved API JSON", []),
        (
            "reconcile",
            "Compare this package with a saved Zenodo inventory",
            ["directory"],
        ),
        ("intake", "Prepare a private migration audit and editable plan", ["source"]),
        (
            "migrate",
            "Build a descriptor using an explicitly reviewed legacy plan",
            ["source", "directory"],
        ),
    ):
        sub = commands.add_parser(name, help=usage, description=usage)
        for arg in args:
            sub.add_argument(arg)
        if name in {"build", "migrate"}:
            sub.add_argument("--plan", required=True)
            sub.add_argument("--replace", action="store_true")
        if name == "validate":
            sub.add_argument(
                "--base-iri",
                help="Absolute package document IRI ending in /ro-crate-metadata.json",
            )
        if name in {"verify", "validate"}:
            sub.add_argument(
                "--shacl",
                action="store_true",
                help="Also check the expanded RDF with SHACL",
            )
        if name in {"show", "discover"}:
            sub.add_argument("--subject", help="Exact subject ID")
            sub.add_argument("--type", dest="kind", help="Exact rendition type")
            sub.add_argument("--media-type", help="Exact MIME type of the entry asset")
            sub.add_argument(
                "--profile", help="Declared conformsTo ID on the rendition or entry"
            )
            sub.add_argument(
                "--vocabulary",
                help="Declared RDF vocabulary IRI on the rendition or entry",
            )
            sub.add_argument(
                "--language",
                help="Declared inLanguage string or ID on the rendition or entry",
            )
            sub.add_argument(
                "--property",
                nargs=2,
                action="append",
                default=[],
                metavar=("ID", "VALUE"),
                help="Match a declared PropertyValue by propertyID and JSON scalar or plain text",
            )
        if name == "show":
            sub.add_argument("representation", nargs="?")
        if name in {"locate", "render", "reconcile"}:
            sub.add_argument("--snapshot", required=name == "reconcile")
        if name in {"discover", "witness"}:
            source = sub.add_mutually_exclusive_group(required=True)
            source.add_argument(
                "--record-id",
                help="Read a public version record and its deposited root descriptor",
            )
            source.add_argument(
                "--snapshot", help="Use a saved repository snapshot with --descriptor"
            )
            sub.add_argument(
                "--descriptor",
                help="Original descriptor bytes for a fully offline check",
            )
            if name == "discover":
                sub.add_argument(
                    "--representation",
                    help="Include the selected rendition and access candidates",
                )
            else:
                sub.add_argument(
                    "--sample", help="Saved response body, required with --snapshot"
                )
                sub.add_argument(
                    "--max-bytes",
                    type=int,
                    default=zenodo.MAX_JSON_BYTES,
                    help="Maximum selected response bytes (default 8 MiB)",
                )
            sub.add_argument("--host", choices=["zenodo.org", "sandbox.zenodo.org"])
        if name == "snapshot":
            sub.add_argument(
                "--observed-at",
                help="Timestamp with offset of the saved repository response's original capture",
            )
            source = sub.add_mutually_exclusive_group(required=True)
            source.add_argument("--record", help="Saved record API JSON")
            source.add_argument(
                "--record-id", help="Read this public version ID anonymously"
            )
            sub.add_argument(
                "--page",
                action="append",
                default=[],
                help="Saved file-list page in traversal order",
            )
            sub.add_argument(
                "--host",
                choices=["zenodo.org", "sandbox.zenodo.org"],
                default="zenodo.org",
            )
        if name in {"intake", "migrate"}:
            sub.add_argument(
                "--files-csv",
                help="Treat SOURCE as record CSV and supply the companion files CSV",
            )
        if name == "intake":
            sub.add_argument(
                "--output",
                required=True,
                help="Create this new private review JSON outside your deposit",
            )
    family = commands.add_parser(
        "collection", help="Produce and verify optional collection indexes"
    )
    actions = family.add_subparsers(dest="action", required=True)
    for name, usage, fields in (
        ("list", "Discover index declarations in the descriptor", ["manifest"]),
        ("verify", "Verify all indexed members and selectors", ["directory", "index"]),
        (
            "lookup",
            "Verify and optionally copy a selected item",
            ["directory", "index", "namespace", "identifier"],
        ),
        (
            "write",
            "Encode a presorted stream of NDJSON rows into a fresh index",
            ["source", "destination"],
        ),
    ):
        sub = actions.add_parser(name, help=usage)
        for field in fields:
            sub.add_argument(field)
        if name == "lookup":
            sub.add_argument(
                "--output",
                help="Write exact selected bytes to a new file outside the deposit",
            )
        if name == "write":
            sub.add_argument(
                "--gzip", action="store_true", help="Compress the new index with gzip"
            )
    return cli


def private_json(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise


def bounded_bytes(path, ceiling):
    with regular_file(Path(path)) as (stream, size):
        if size > ceiling:
            raise ValueError("File exceeds the configured byte limit.")
        data = stream.read(ceiling + 1)
        if len(data) != size:
            raise ValueError("File changed during the read.")
        return data


def find_renditions(doc, args):
    properties = []
    for key, text in args.property:
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            value = text
        if (
            not isinstance(value, (str, int, float))
            or isinstance(value, float)
            and not math.isfinite(value)
        ):
            raise ValueError("A property filter requires a string, number or boolean.")
        properties.append((key, value))
    return representations(
        doc,
        args.representation,
        subject=args.subject,
        kind=args.kind,
        media_type=args.media_type,
        profile=args.profile,
        vocabulary=args.vocabulary,
        language=args.language,
        properties=properties,
    )


def run(args):
    command = args.command
    if command == "collection":
        if args.action == "list":
            return collection.discover_indexes(descriptor(args.manifest))
        if args.action == "verify":
            return collection.verify_collection(args.directory, args.index)
        if args.action == "lookup":
            return collection.lookup_collection(
                args.directory,
                args.index,
                args.namespace,
                args.identifier,
                destination=args.output,
            )
        result = collection.write_index(
            args.destination, collection.read_rows(args.source), compressed=args.gzip
        )
        return {"index": str(result)}
    if command == "build":
        plan = package.read_manifest(args.plan)
        fields = {
            "name",
            "description",
            "datePublished",
            "license",
            "files",
            "metadata",
        }
        if not isinstance(plan, dict) or set(plan) - fields:
            raise ValueError(
                "Unexpected authoring plan fields. See the HDM authoring guide."
            )
        doc = package.build_package(
            args.directory,
            plan["files"],
            name=plan["name"],
            description=plan["description"],
            date_published=plan["datePublished"],
            license_id=plan["license"],
            metadata=plan.get("metadata"),
        )
        return {
            "descriptor": str(
                package.write_manifest(args.directory, doc, replace=args.replace)
            )
        }
    if command == "verify":
        doc = descriptor(args.directory)
        result = package.verify_package(args.directory, doc)
        if args.shacl:
            validate_shacl(doc)
            result["shacl"] = "passed"
        return result
    if command == "validate":
        doc = descriptor(args.manifest)
        package.validate_graph(doc, base_iri=args.base_iri)
        if args.shacl:
            validate_shacl(doc, base_iri=args.base_iri)
        return {"graph": "valid", "shacl": "passed" if args.shacl else "not-requested"}
    if command == "show":
        return find_renditions(descriptor(args.manifest), args)
    if command == "locate":
        return package.locate(
            descriptor(args.manifest),
            args.asset,
            snapshot=package.read_manifest(args.snapshot) if args.snapshot else None,
        )
    if command == "extract":
        return {
            "extracted": str(
                package.extract_asset(args.directory, args.asset, args.destination)
            )
        }
    if command == "diff":
        return changes(descriptor(args.before), descriptor(args.after))
    if command == "render":
        return {
            "landing": str(
                render(
                    args.directory,
                    args.destination,
                    snapshot=package.read_manifest(args.snapshot)
                    if args.snapshot
                    else None,
                )
            )
        }
    if command in {"discover", "witness"}:
        sample = getattr(args, "sample", None)
        if command == "witness" and not 1 <= args.max_bytes <= zenodo.MAX_WITNESS_BYTES:
            raise ValueError(
                "The witness byte limit must be at least 1 byte and at most 64 MiB."
            )
        if args.record_id:
            if args.descriptor or sample:
                raise ValueError("Saved inputs require a saved --snapshot.")
            snap = zenodo.fetch_snapshot(args.record_id, host=args.host or "zenodo.org")
            raw = None
        else:
            if (
                not args.descriptor
                or args.host
                or (command == "witness" and not sample)
            ):
                raise ValueError(
                    "Offline use requires --snapshot and --descriptor, plus --sample for witness. The snapshot identifies the host."
                )
            snap = package.read_manifest(args.snapshot)
            raw = bounded_bytes(args.descriptor, zenodo.MAX_JSON_BYTES)
        if command == "witness":
            return zenodo.witness(
                snap,
                args.asset,
                descriptor_bytes=raw,
                sample=bounded_bytes(sample, args.max_bytes) if sample else None,
                max_bytes=args.max_bytes,
            )
        checked = zenodo.discover(snap, raw)
        doc = checked["manifest"]
        found = find_renditions(doc, args)
        # Base discovery stays useful when an optional declaration is malformed.
        try:
            index_info = {"collectionIndexes": collection.discover_indexes(doc)}
        except ValueError as exc:
            index_info = {"collectionIndexError": str(exc)}
        if args.representation:
            ids = dict.fromkeys(
                a["id"]
                for r in found
                for a in [r["entry"], *r["dependencies"], *r["members"]]
            )
            return {
                "receipt": checked["receipt"],
                **index_info,
                "representations": found,
                "locations": {asset: zenodo.resolve(doc, asset, snap) for asset in ids},
            }
        return {
            "receipt": checked["receipt"],
            **index_info,
            "representations": [
                {k: v for k, v in r.items() if k not in {"dependencies", "members"}}
                for r in found
            ],
        }
    if command == "snapshot":
        if args.record_id:
            if args.page or args.observed_at:
                raise ValueError("--page and --observed-at require a saved --record.")
            return zenodo.fetch_snapshot(args.record_id, host=args.host)
        pages = [package.read_manifest(p) for p in args.page] or None
        return zenodo.snapshot(
            package.read_manifest(args.record),
            pages,
            host=args.host,
            observed_at=args.observed_at,
        )
    if command == "reconcile":
        directory = Path(args.directory)
        doc = descriptor(directory)
        package.verify_package(directory, doc)
        return zenodo.reconcile(
            doc,
            (directory / package.DESCRIPTOR).read_bytes(),
            package.read_manifest(args.snapshot),
            package_dir=directory,
        )
    if command in {"intake", "migrate"}:
        old = (
            legacy.read_csv(args.source, args.files_csv)
            if args.files_csv
            else package.read_manifest(args.source)
        )
        if command == "intake":
            private_json(args.output, legacy.intake(old))
            return {"review": args.output}
        plan = package.read_manifest(args.plan)
        doc = legacy.migrate(old, args.directory, approved_plan=plan.get("plan", plan))
        return {
            "descriptor": str(
                package.write_manifest(args.directory, doc, replace=args.replace)
            )
        }
    raise ValueError("Unknown command.")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = run(args)
    except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
        print(f"hdm: {exc}", file=sys.stderr)
        return 2
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(
        json.dumps(
            result, ensure_ascii=codecs.lookup(encoding).name != "utf-8", indent=2
        )
    )
    return 1 if args.command == "reconcile" and not result["ok"] else 0
