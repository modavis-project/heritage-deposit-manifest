"""Offline conformance, reproducibility and failure recovery of package operations."""

import copy
import hashlib
import stat
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from hdm.package import (
    Limits,
    build_package,
    extract_asset,
    locate,
    member_id,
    read_manifest,
    validate_graph,
    verify_package,
    write_manifest,
)


class PackageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.stage = self.work / "deposit"
        self.stage.mkdir()
        self.key = "Vessel 100%#.zip"
        self.mesh = "model exports/é# 100%.obj"
        self.material = "model exports/vase.mtl"
        self.payload = b"mtllib vase.mtl\nv 0 0 0\n"
        self.archive([(self.mesh, self.payload), (self.material, b"newmtl Ochre\n")])
        self.title = {
            "name": "Clay vessel",
            "description": "Synthetic training model.",
            "date_published": "2026-12-01",
            "license_id": "https://creativecommons.org/publicdomain/zero/1.0/",
        }

    def archive(self, entries):
        with (
            zipfile.ZipFile(
                self.stage / self.key, "w", compression=zipfile.ZIP_DEFLATED
            ) as z,
            warnings.catch_warnings(),
        ):
            warnings.simplefilter("ignore", UserWarning)
            for name, value in entries:
                z.writestr(name, value)

    def build(self, opts=None, **extra):
        return build_package(self.stage, {self.key: opts or {}}, **self.title, **extra)

    def test_explicit_bytes_and_stable_tree(self):
        plan = {
            "memberMetadata": {
                self.mesh: {
                    "roles": ["geometry"],
                    "requires": [member_id(self.key, self.material)],
                    "hashes": [
                        {
                            "hdm:algorithm": "md5",
                            "hdm:value": hashlib.md5(self.payload).hexdigest(),
                        }
                    ],
                }
            }
        }
        doc = self.build(plan)
        self.assertEqual(self.build(plan), doc)
        self.assertEqual(
            locate(doc, member_id(self.key, self.mesh)),
            {"key": self.key, "memberPath": self.mesh},
        )
        parent = next(n for n in doc["@graph"] if n["@type"] == "File")
        self.assertEqual(parent["@id"], "Vessel%20100%25%23.zip")
        path = write_manifest(self.stage, doc)
        self.assertEqual(read_manifest(path), doc)
        self.assertEqual(verify_package(self.stage)["members"], 2)
        destination = extract_asset(
            self.stage, member_id(self.key, self.mesh), self.work / "vessel.obj"
        )
        self.assertEqual(destination.read_bytes(), self.payload)
        with self.assertRaises(ValueError):
            extract_asset(self.stage, parent["@id"], destination)
        with self.assertRaises(ValueError):
            write_manifest(self.stage, doc)
        self.assertEqual(write_manifest(self.stage, doc, replace=True), path)

    def test_file_tampering_and_unexpected_file(self):
        doc = self.build()
        (self.stage / "unexpected.txt").write_text("extra")
        with self.assertRaises(ValueError):
            verify_package(self.stage, doc)
        (self.stage / "unexpected.txt").unlink()
        self.archive(
            [(self.mesh, self.payload + b"change"), (self.material, b"newmtl Ochre\n")]
        )
        with self.assertRaises(ValueError):
            verify_package(self.stage, doc)
        (self.stage / self.key).unlink()
        with self.assertRaises(ValueError):
            verify_package(self.stage, doc)

    def test_incomplete_or_forged_bytes(self):
        doc = self.build()
        parent = next(n for n in doc["@graph"] if n["@type"] == "File")
        child = parent["hasPart"].pop()["@id"]
        doc["@graph"] = [n for n in doc["@graph"] if n["@id"] != child]
        validate_graph(doc)
        with self.assertRaises(ValueError):
            verify_package(self.stage, doc)
        doc = self.build()
        member = next(
            n for n in doc["@graph"] if n.get("hdm:memberPath") == self.mesh
        )
        member["hdm:hashes"] = [{"hdm:algorithm": "md5", "hdm:value": "0" * 32}]
        validate_graph(doc)
        with self.assertRaises(ValueError):
            verify_package(self.stage, doc)
        member["hdm:hashes"] = [
            {"hdm:algorithm": "sha256", "hdm:value": "0" * 64}
        ]
        with self.assertRaises(ValueError):
            validate_graph(doc)
        member["hdm:hashes"] = [
            {"hdm:algorithm": "md5", "hdm:value": "0" * 32}
        ] * 2
        with self.assertRaises(ValueError):
            validate_graph(doc)

    def test_opaque_format_native(self):
        path = self.stage / "asset.usdz"
        path.write_bytes((self.stage / self.key).read_bytes())
        (self.stage / self.key).unlink()
        doc = build_package(self.stage, {path.name: {}}, **self.title)
        self.assertEqual(verify_package(self.stage, doc)["members"], 0)
        node = next(n for n in doc["@graph"] if n["@type"] == "File")
        self.assertEqual(node["encodingFormat"], "model/vnd.usdz+zip")
        self.assertNotIn("hasPart", node)

    def test_opaque_transport_and_empty_dataset(self):
        doc = self.build({"inventory": "opaque"})
        self.assertEqual(verify_package(self.stage, doc)["members"], 0)
        (self.stage / self.key).unlink()
        doc = build_package(self.stage, [], **self.title)
        self.assertEqual(verify_package(self.stage, doc)["files"], 0)

    def test_path_policy(self):
        cases = [
            ["x", "x"],
            ["../x"],
            ["x\\y"],
            ["/x"],
            ["a", "a/b"],
            ["X/f", "x/g"],
            ["xé", "xe\u0301"],
        ]
        for paths in cases:
            with self.subTest(paths=paths):
                self.archive([(v, b"a") for v in paths])
                with self.assertRaises(ValueError):
                    self.build()
        with self.assertRaises(ValueError):
            self.build({"memberMetadata": {"absent": {}}})

    def test_symbolic_entries_and_workspace_links(self):
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.archive([(link, b"target")])
        with self.assertRaises(ValueError):
            self.build()
        (self.stage / self.key).unlink()
        (self.stage / self.key).symlink_to(self.work / "missing")
        with self.assertRaises(ValueError):
            self.build()

    def test_limits_and_malformed_zip(self):
        for limits in [
            Limits(max_files=2),
            Limits(max_zip_directory_bytes=10),
            Limits(max_total_bytes=20),
            Limits(max_member_bytes=10),
            Limits(max_expanded_bytes=20),
        ]:
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.build(limits=limits)
        (self.stage / self.key).write_bytes(b"broken")
        with self.assertRaises(ValueError):
            self.build()

    def test_typed_graph_and_closure(self):
        doc = self.build()
        mesh = member_id(self.key, self.mesh)
        nodes = {n["@id"]: n for n in doc["@graph"]}
        nodes["./"]["mainEntity"] = {"@id": "#rep"}
        doc["@graph"].extend(
            [
                {"@id": "#subject", "@type": "Thing", "name": "Training vessel"},
                {
                    "@id": "#rep",
                    "@type": ["CreativeWork", "hdm:Representation"],
                    "name": "Mesh",
                    "about": {"@id": "#subject"},
                    "mainEntity": {"@id": mesh},
                    "hasPart": [{"@id": mesh}],
                    "hdm:representationType": "3d-model",
                },
            ]
        )
        validate_graph(doc)
        for key, value in [
            ("about", {"@id": mesh}),
            ("mainEntity", {"@id": "#absent"}),
            ("hasPart", []),
            ("thumbnail", {"@id": mesh}),
        ]:
            bad = copy.deepcopy(doc)
            bad["@graph"][-1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_graph(bad)
        nodes["./"]["hasPart"] = []
        with self.assertRaises(ValueError):
            validate_graph(doc)

    def test_descriptor_input_and_no_in_place_extraction(self):
        doc = self.build()
        write_manifest(self.stage, doc)
        with self.assertRaises(ValueError):
            extract_asset(
                self.stage, member_id(self.key, self.mesh), self.stage / "extra.obj"
            )
        path = self.stage / "ro-crate-metadata.json"
        path.write_text('{"@graph":[],"@graph": []}')
        with self.assertRaises(ValueError):
            read_manifest(path)
        with self.assertRaises(ValueError):
            build_package(self.stage, [self.key, path.name], **self.title)

    def test_external_receipt_uses_installed_serialization(self):
        import json
        from datetime import datetime

        doc = self.build()
        pending = verify_package(self.stage, doc)
        self.assertEqual(pending["status"], "payload-verified")
        self.assertIsNone(pending["descriptor"])
        path = write_manifest(self.stage, doc)
        original = verify_package(self.stage)
        raw = json.dumps(doc, separators=(",", ":")).encode("utf-8")
        path.write_bytes(raw)
        receipt = verify_package(self.stage, doc)
        self.assertEqual(receipt["status"], "verified")
        self.assertIsNotNone(datetime.fromisoformat(receipt["verifiedAt"]).tzinfo)
        self.assertEqual(receipt["checksums"], ["sha256"])
        self.assertEqual(receipt["completeArchives"], 1)
        self.assertEqual(
            receipt["descriptor"],
            {
                "key": "ro-crate-metadata.json",
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            },
        )
        self.assertNotEqual(
            receipt["descriptor"]["sha256"], original["descriptor"]["sha256"]
        )
        self.assertNotIn(
            "sha256",
            next(n for n in doc["@graph"] if n["@id"] == "ro-crate-metadata.json"),
        )
        changed = copy.deepcopy(doc)
        next(n for n in changed["@graph"] if n["@id"] == "./")["name"] = (
            "A revised title"
        )
        with self.assertRaises(ValueError):
            verify_package(self.stage, changed)
        write_manifest(self.stage, changed, replace=True)
        self.assertEqual(verify_package(self.stage, changed)["status"], "verified")

    def test_explicit_digests_and_ancillary_context(self):
        doc = self.build(
            {
                "hashes": [
                    {
                        "hdm:algorithm": "md5",
                        "hdm:value": hashlib.md5(
                            (self.stage / self.key).read_bytes()
                        ).hexdigest(),
                    }
                ]
            }
        )
        self.assertEqual(
            verify_package(self.stage, doc)["checksums"], ["md5", "sha256"]
        )
        descriptor = next(
            n for n in doc["@graph"] if n["@id"] == "ro-crate-metadata.json"
        )
        descriptor["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            validate_graph(doc)
        del descriptor["sha256"]
        node = next(n for n in doc["@graph"] if n["@id"] == "./")
        node["license"] = {"@id": "https://example.org/missing-license"}
        with self.assertRaises(ValueError):
            validate_graph(doc)

    def test_corruption_in_declared_zip_members(self):
        self.archive([("model.obj", b"a" * 1000)])
        data = bytearray((self.stage / self.key).read_bytes())
        # Alter a stored CRC declaration; the central directory still parses.
        pos = data.index(b"PK\x01\x02")
        data[pos + 16] ^= 0x80
        (self.stage / self.key).write_bytes(data)
        with self.assertRaisesRegex(ValueError, "corrupt"):
            self.build()

    def test_preserve_exact_keys_across_two_carriers(self):
        extra = "A%2B.zip"
        (self.stage / extra).write_bytes((self.stage / self.key).read_bytes())
        doc = build_package(self.stage, [extra, self.key], **self.title)
        verify_package(self.stage, doc)
        ids = {n["@id"] for n in doc["@graph"]}
        self.assertIn("A%252B.zip", ids)
        self.assertIn(member_id(extra, self.mesh), ids)
        self.assertIn(member_id(self.key, self.mesh), ids)
        for n in doc["@graph"]:
            if n["@id"] == "A%252B.zip":
                n["@id"] = "%41%252B.zip"
            if n["@id"] == "./":
                n["hasPart"] = [
                    {"@id": "%41%252B.zip"} if f["@id"] == "A%252B.zip" else f
                    for f in n["hasPart"]
                ]
        with self.assertRaises(ValueError):
            validate_graph(doc)

    def test_scoped_asset_annotations(self):
        rights = "https://example.org/terms/photo"
        asset_id = member_id(self.key, self.mesh)
        opts = {
            "annotations": {"creditText": "Rights holder of the carrier"},
            "memberMetadata": {
                self.mesh: {
                    "annotations": {
                        "license": {"@id": rights},
                        "prov:wasGeneratedBy": {"@id": "#capture"},
                        "conformsTo": {"@id": "https://example.org/formats/obj"},
                    }
                }
            },
        }
        doc = self.build(
            opts,
            metadata={
                "entities": [
                    {"@id": "#capture", "@type": "prov:Activity", "name": "Capture"},
                    {
                        "@id": rights,
                        "@type": "CreativeWork",
                        "name": "Image-specific terms",
                    },
                ]
            },
        )
        by_id = {n["@id"]: n for n in doc["@graph"]}
        self.assertEqual(by_id[asset_id]["license"]["@id"], rights)
        self.assertEqual(by_id[asset_id]["prov:wasGeneratedBy"]["@id"], "#capture")
        self.assertNotIn("creditText", by_id[asset_id])
        self.assertNotIn("prov:wasGeneratedBy", by_id["./"])
        self.assertEqual(verify_package(self.stage, doc)["members"], 2)
        for field in (
            "@type",
            "encodingFormat",
            "sha256",
            "hdm:inventory",
            "hasPart",
            "isPartOf",
            "hdm:memberPath",
            "hdm:hashes",
            "dct:requires",
            "http://schema.org/sha256",
            "http://schema.org/hasPart",
            "https://modavis-project.github.io/heritage-deposit-manifest/vocab/#inventory",
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.build(
                    {"memberMetadata": {self.mesh: {"annotations": {field: "bogus"}}}}
                )
        with self.assertRaises(ValueError):
            self.build({"annotations": {"http://schema.org/license": {"@id": rights}}})
