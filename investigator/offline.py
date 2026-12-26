"""Narrow offline npm package-lock v3 materializer; never executes package scripts.

Only a small flat, registry-only, pure-JS dependency graph is supported.
Integrity is content identity, not independent package authenticity.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

from .snapshot import Snapshot, _canonical, validate_archive

MAX_BUNDLE = 8 * 1024 * 1024
MAX_TARBALL = 4 * 1024 * 1024
MAX_PACKAGES = 32
MAX_FILES = 2000
MAX_DESCRIPTOR = 512 * 1024
NAME = re.compile(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*")
VERSION = re.compile(r"\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?")
FORBIDDEN = ("devDependencies", "optionalDependencies", "peerDependencies", "workspaces", "bundledDependencies", "bundleDependencies", "os", "cpu", "libc")
LIFECYCLE = ("preinstall", "install", "postinstall", "prepare", "preprepare", "postprepare")


@dataclass(frozen=True)
class DependencyBundle:
    path: Path
    manifest: dict


def _object(data: bytes, label: str) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key in {label}")
            result[key] = value
        return result
    value = json.loads(data, object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError(f"Invalid {label}")
    return value


def _dependencies(value: dict) -> dict:
    if any(value.get(key) for key in FORBIDDEN):
        raise ValueError("Only a flat mandatory runtime dependency graph is supported")
    dependencies = value.get("dependencies", {})
    if not isinstance(dependencies, dict) or any(not NAME.fullmatch(name) or not isinstance(spec, str)
                                                or not spec or len(spec) > 128 or ":" in spec or "/" in spec
                                                for name, spec in dependencies.items()):
        raise ValueError("Unsupported dependency specification")
    return dependencies


def _read_descriptors(snapshot: Snapshot) -> tuple[dict, dict | None]:
    found = {}
    with tarfile.open(snapshot.path, "r:") as archive:
        for member in archive:
            if "node_modules" in member.name.split("/"):
                raise ValueError("Vendored node_modules is not supported in isolated Node mode")
            if member.name in ("package.json", "package-lock.json"):
                if not member.isfile() or member.size > MAX_DESCRIPTOR:
                    raise ValueError("Invalid root dependency descriptor")
                with archive.extractfile(member) as stream:
                    data = stream.read(MAX_DESCRIPTOR + 1)
                expected = next((item["sha256"] for item in snapshot.manifest["dependency_files"] if item["path"] == member.name), None)
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError("Snapshot descriptor digest does not match")
                found[member.name] = _object(data, member.name)
    return found.get("package.json", {}), found.get("package-lock.json")


def _integrity(value: object) -> str:
    if not isinstance(value, str) or not value.startswith("sha512-"):
        raise ValueError("Package integrity must be SHA-512 SRI")
    try:
        digest = base64.b64decode(value[7:], validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid SHA-512 integrity") from exc
    if len(digest) != 64:
        raise ValueError("Invalid SHA-512 digest length")
    return digest.hex()


def _plan(root: dict, lock: dict | None) -> dict:
    requested = _dependencies(root)
    if lock is None:
        if requested:
            raise ValueError("Root dependencies require a package-lock.json v3")
        return {}
    if lock.get("lockfileVersion") != 3 or not isinstance(lock.get("packages"), dict):
        raise ValueError("Only package-lock.json v3 is supported")
    packages = lock["packages"]
    if not isinstance(packages.get(""), dict) or _dependencies(packages[""]) != requested:
        raise ValueError("Root package and lock dependencies differ")
    if len(packages) > MAX_PACKAGES + 1:
        raise ValueError("Dependency count exceeds offline budget")
    plan = {}
    for path, info in packages.items():
        if path == "":
            continue
        if not path.startswith("node_modules/") or not NAME.fullmatch(path[len("node_modules/"):]):
            raise ValueError("Only flat node_modules registry packages supported")
        name = path[len("node_modules/"):]
        if not isinstance(info, dict) or any(info.get(key) for key in ("dev", "devOptional", "optional", "link", "inBundle", "hasInstallScript", "bin")):
            raise ValueError("Unsupported optional/development/native/script/link package")
        version, resolved = info.get("version"), info.get("resolved")
        if not isinstance(version, str) or not VERSION.fullmatch(version) or not isinstance(resolved, str) or not re.fullmatch(r"https://registry\.npmjs\.org/[A-Za-z0-9@._%/-]+\.tgz", resolved):
            raise ValueError("Only versioned npm registry tarballs supported")
        plan[name] = {"name": name, "version": version, "sha512": _integrity(info.get("integrity")),
                      "dependencies": _dependencies(info)}
    required, todo = set(), list(requested)
    while todo:
        name = todo.pop()
        if name in required:
            continue
        if name not in plan:
            raise ValueError("Locked dependency graph is incomplete")
        required.add(name)
        todo.extend(plan[name]["dependencies"])
    if required != set(plan):
        raise ValueError("Lock contains unreachable packages")
    return plan


def _package_files(cache: Path, package: dict) -> list[tuple[str, bytes]]:
    path = cache / (package["sha512"] + ".tgz")
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_TARBALL:
        raise ValueError(f"Missing or oversized cached tarball for {package['name']}")
    with path.open("rb") as stream:
        compressed = stream.read(MAX_TARBALL + 1)
    if len(compressed) > MAX_TARBALL or hashlib.sha512(compressed).hexdigest() != package["sha512"]:
        raise ValueError("Cached tarball integrity does not match lock")
    # Bounded decompression before tar parsing: no unbounded gzip expansion.
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        data = stream.read(MAX_BUNDLE + 1)
    if len(data) > MAX_BUNDLE:
        raise ValueError("Expanded package exceeds offline budget")
    files, seen, explicit = [], {}, set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for index, member in enumerate(archive, 1):
            if index > MAX_FILES:
                raise ValueError("Package file count exceeds budget")
            if member.name == "package" and member.isdir():
                continue
            if not member.name.startswith("package/") or not (member.isfile() or member.isdir()) or member.issparse():
                raise ValueError("Unsafe package archive member")
            name = member.name[len("package/"):]
            canonical = _canonical(name)
            if canonical in explicit or "node_modules" in name.split("/") or name.lower().endswith((".node", ".so", ".dll", ".dylib")):
                raise ValueError("Duplicate path, vendored or native package member")
            explicit.add(canonical)
            parts = name.split("/")
            for i in range(1, len(parts) + 1):
                prefix = "/".join(parts[:i])
                kind = "file" if i == len(parts) and member.isfile() else "directory"
                if seen.setdefault(_canonical(prefix), (prefix, kind)) != (prefix, kind):
                    raise ValueError("Colliding package paths")
            if member.isfile():
                if not 0 <= member.size <= MAX_TARBALL:
                    raise ValueError("Large package file")
                with archive.extractfile(member) as stream:
                    files.append((name, stream.read(MAX_TARBALL + 1)))
    metadata = next((data for name, data in files if name == "package.json"), None)
    if metadata is None or len(metadata) > MAX_DESCRIPTOR:
        raise ValueError("Package manifest missing or oversized")
    manifest = _object(metadata, "package manifest")
    scripts = manifest.get("scripts", {})
    if (manifest.get("name") != package["name"] or manifest.get("version") != package["version"]
            or _dependencies(manifest) != package["dependencies"] or manifest.get("bin") or manifest.get("gypfile")
            or not isinstance(scripts, dict) or any(key in scripts for key in LIFECYCLE)):
        raise ValueError("Package metadata, dependencies or lifecycle policy mismatch")
    return files


def prepare_dependencies(snapshot: Snapshot, cache: Path | None, destination: Path) -> DependencyBundle | None:
    """Materialize a deterministic regular-file tar from pre-provisioned cache."""
    root, lock = _read_descriptors(snapshot)
    plan = _plan(root, lock)
    if not plan:
        return None
    if cache is None:
        raise ValueError("Offline dependency cache is required for this lockfile")
    cache = cache.resolve(strict=True)
    if not cache.is_dir():
        raise ValueError("Offline cache must be a directory")
    total, count = 0, 0
    # deterministic order and fixed mode/mtime/ownership; no install or shell.
    with destination.open("xb") as stream, tarfile.open(fileobj=stream, mode="w") as archive:
        for name, package in sorted(plan.items()):
            for member_name, contents in sorted(_package_files(cache, package)):
                total += len(contents)
                count += 1
                if total > MAX_BUNDLE or count > MAX_FILES:
                    raise ValueError("Offline bundle exceeds content budget")
                item = tarfile.TarInfo(f"node_modules/{name}/{member_name}")
                item.mode, item.size = 0o644, len(contents)
                archive.addfile(item, io.BytesIO(contents))
                if stream.tell() > MAX_BUNDLE - 10240:
                    raise ValueError("Offline bundle exceeds tar byte budget")
    if destination.stat().st_size > MAX_BUNDLE:
        raise ValueError("Offline bundle exceeds tar byte budget")
    checked = validate_archive(destination)
    lock_sha256 = next(item["sha256"] for item in snapshot.manifest["dependency_files"] if item["path"] == "package-lock.json")
    return DependencyBundle(destination, {
        "policy": "npm-lock-v3-flat-offline-v1", "archive_sha256": checked["archive_sha256"],
        "archive_bytes": checked["archive_bytes"], "file_count": checked["file_count"],
        "lock_sha256": lock_sha256,
        "packages": [{key: package[key] for key in ("name", "version", "sha512")} for _, package in sorted(plan.items())],
    })
