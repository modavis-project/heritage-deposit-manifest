"""Bounded, read-only inspection of top-level files and transport ZIPs."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import struct
import unicodedata
import zipfile
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

DESCRIPTOR = "ro-crate-metadata.json"
BLOCK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class Limits:
    """Independent local ceilings. All counts and byte ceilings apply per package."""

    max_files: int = 100_000
    max_total_bytes: int = 64 * 1024**3
    max_member_bytes: int = 32 * 1024**3
    max_expanded_bytes: int = 128 * 1024**3
    max_zip_directory_bytes: int = 64 * 1024**2
    max_expansion_ratio: int = 2_000
    max_manifest_bytes: int = 64 * 1024**2

    def __post_init__(self):
        if any(type(n) is not int or n <= 0 for n in vars(self).values()):
            raise ValueError("Package limits must be positive integers.")


def name_key(value):
    return unicodedata.normalize("NFC", value).casefold()


def safe_path(value, *, root=False):
    if not isinstance(value, str) or not value or len(value.encode("utf-8")) > 4096:
        raise ValueError(f"Invalid path length: {value!r}")
    parts = value.split("/")
    if (
        (root and len(parts) != 1)
        or len(parts) > 128
        or any(p in {"", ".", ".."} for p in parts)
        or "\\" in value
        or re.match(r"^[a-zA-Z]:", value)
        or any(unicodedata.category(c) in {"Cc", "Cs"} for c in value)
    ):
        raise ValueError(f"Unsafe package path: {value!r}")
    if root and name_key(value) == name_key(DESCRIPTOR):
        raise ValueError(f"Reserved descriptor filename: {value!r}")
    return value


class PathSet:
    def __init__(self):
        self.spellings = {}
        self.files = set()
        self.directories = set()
        self.explicit = set()

    def add(self, path, *, directory=False):
        safe_path(path)
        if path in self.explicit:
            raise ValueError(f"Duplicate path: {path!r}")
        self.explicit.add(path)
        prefix = []
        parts = path.split("/")
        for idx, part in enumerate(parts):
            prefix.append(part)
            current = "/".join(prefix)
            prior = self.spellings.setdefault(name_key(current), current)
            if prior != current:
                raise ValueError(
                    f"Case or Unicode path collision: {prior!r}, {current!r}"
                )
            if idx < len(parts) - 1 or directory:
                if current in self.files:
                    raise ValueError(f"Path is both directory and file: {current!r}")
                self.directories.add(current)
            else:
                if current in self.directories:
                    raise ValueError(f"Path is both directory and file: {current!r}")
                self.files.add(current)


def root_files(directory, expected):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected a regular package directory.")
    names = set()
    for path in directory.iterdir():
        if path.is_symlink() or not path.is_file():
            raise ValueError(
                f"Flat packages contain regular top-level files only: {path.name!r}"
            )
        if path.name != DESCRIPTOR:
            names.add(safe_path(path.name, root=True))
    if names != set(expected):
        raise ValueError(
            f"Physical inventory differs: missing {sorted(set(expected) - names)!r}, unexpected {sorted(names - set(expected))!r}"
        )


@contextmanager
def regular_file(path: Path):
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    if path.is_symlink():
        raise ValueError(f"Symbolic links cannot supply package bytes: {path.name!r}")
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise ValueError(f"Cannot open package file: {path.name!r}") from exc
    with os.fdopen(fd, "rb") as stream:
        initial = os.fstat(fd)
        if not stat.S_ISREG(initial.st_mode):
            raise ValueError(f"Expected a regular file: {path.name!r}")
        yield stream, initial.st_size
        final = os.fstat(fd)
        linked = path.lstat()
        if (initial.st_dev, initial.st_ino) != (linked.st_dev, linked.st_ino) or (
            initial.st_size,
            initial.st_mtime_ns,
            initial.st_ctime_ns,
        ) != (final.st_size, final.st_mtime_ns, final.st_ctime_ns):
            raise ValueError(f"File changed during verification: {path.name!r}")


def stream_hash(source, size, algorithms=(), destination=None):
    hashes = {}
    for algorithm in {"sha256", *algorithms}:
        if algorithm not in {"md5", "sha1", "sha256", "sha384", "sha512"}:
            raise ValueError(f"No verifier for checksum algorithm {algorithm!r}.")
        hashes[algorithm] = hashlib.new(algorithm, usedforsecurity=False)
    total = 0
    while block := source.read(min(BLOCK_SIZE, size - total + 1)):
        total += len(block)
        if total > size:
            raise ValueError("Stream exceeded declared length.")
        for digest in hashes.values():
            digest.update(block)
        if destination is not None:
            destination.write(block)
    if total != size:
        raise ValueError("Stream ended before declared length.")
    return {key: value.hexdigest() for key, value in hashes.items()}


def zip_directory_bounds(stream, length, limits):
    """Bound ZipFile's central-directory allocation before loading any member metadata."""
    tail_start = max(0, length - 65557)
    stream.seek(tail_start)
    tail = stream.read(length - tail_start)
    pos = len(tail)
    while True:
        pos = tail.rfind(b"PK\x05\x06", 0, pos)
        if pos < 0:
            raise ValueError("ZIP lacks a complete end-of-central-directory record.")
        if pos + 22 <= len(tail) and pos + 22 + int.from_bytes(
            tail[pos + 20 : pos + 22], "little"
        ) == len(tail):
            break
    if pos != tail.rfind(b"PK\x05\x06"):
        raise ValueError("Ambiguous ZIP end record in archive comment.")
    disk, cd_disk, local, count, cd_length, offset = struct.unpack_from(
        "<HHHHII", tail, pos + 4
    )
    eocd = tail_start + pos
    cd_end = eocd
    if eocd >= 20:
        stream.seek(eocd - 20)
        locator = stream.read(20)
        if locator[:4] == b"PK\x06\x07":
            disk64, start, disks = struct.unpack_from("<IQI", locator, 4)
            if disk64 or disks != 1 or start + 56 != eocd - 20:
                raise ValueError("Unsupported split or malformed ZIP64 archive.")
            stream.seek(start)
            header = stream.read(56)
            cd_end = start
            if (
                header[:4] != b"PK\x06\x06"
                or int.from_bytes(header[4:12], "little") != 44
            ):
                raise ValueError("ZIP64 central-directory record is missing.")
            disk, cd_disk, local, count, cd_length, offset = struct.unpack_from(
                "<IIQQQQ", header, 16
            )
    if disk or cd_disk or local != count or cd_length > length or offset > length:
        raise ValueError("Unsupported split or invalid ZIP archive.")
    if count > limits.max_files or cd_length > limits.max_zip_directory_bytes:
        raise ValueError("ZIP central directory exceeds configured limits.")
    start = cd_end - cd_length
    if start < 0:
        raise ValueError("Invalid ZIP central-directory bounds.")
    stream.seek(start)
    # Count the actual directory records before ZipFile constructs ZipInfo objects.
    central = stream.read(cd_length)
    cursor = 0
    actual = 0
    while cursor < len(central):
        if cursor + 46 > len(central) or central[cursor : cursor + 4] != b"PK\x01\x02":
            raise ValueError("Invalid ZIP central-directory entry.")
        actual += 1
        if actual > count:
            raise ValueError("ZIP contains additional undeclared directory entries.")
        name, extra, comment = struct.unpack_from("<HHH", central, cursor + 28)
        cursor += 46 + name + extra + comment
    if actual != count or cursor != cd_length:
        raise ValueError("ZIP directory count or length is inconsistent.")
    stream.seek(0)


@contextmanager
def inspected_zip(stream, length, limits):
    zip_directory_bounds(stream, length, limits)
    try:
        with zipfile.ZipFile(stream) as archive:
            names = PathSet()
            members = {}
            entries = archive.infolist()
            if len(entries) > limits.max_files:
                raise ValueError("ZIP entry count exceeds configured limit.")
            expanded = 0
            for info in entries:
                original = info.orig_filename
                if original != info.filename or info.flag_bits & 1:
                    raise ValueError(
                        "Encrypted entries or ambiguous ZIP names cannot be indexed."
                    )
                directory = info.is_dir()
                member_type = stat.S_IFMT(info.external_attr >> 16)
                if member_type not in (
                    {0, stat.S_IFDIR} if directory else {0, stat.S_IFREG}
                ):
                    raise ValueError(
                        f"Expected a regular ZIP file or directory: {original!r}"
                    )
                if directory and info.file_size:
                    raise ValueError(f"ZIP directory contains data: {original!r}")
                path = original[:-1] if directory else original
                names.add(path, directory=directory)
                if directory:
                    continue
                if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                    raise ValueError(
                        "Transport ZIPs require stored or deflate compression."
                    )
                expanded += info.file_size
                if (
                    info.file_size > limits.max_member_bytes
                    or expanded > limits.max_expanded_bytes
                    or info.file_size
                    > limits.max_expansion_ratio * max(1, info.compress_size)
                ):
                    raise ValueError(
                        f"ZIP expansion exceeds configured limits: {path!r}"
                    )
                members[path] = info
            yield archive, members
    except (
        zipfile.BadZipFile,
        NotImplementedError,
        RuntimeError,
        EOFError,
        zlib.error,
        UnicodeError,
    ) as exc:
        raise ValueError("ZIP bytes are corrupt or unsupported.") from exc
