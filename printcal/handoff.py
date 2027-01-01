"""Verify a delayed upload handoff against a caller's saved package receipt.

Only the declared upload faces and exact captured manifest are checked. This
is not a freshness, approval, authenticity, or whole-package check.
"""
import hashlib
import json
import re
import stat
from pathlib import Path

from . import ROOT, Problem

_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
_FACE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.(?:png|jpg)")
_DIGEST = re.compile(r"[0-9a-f]{64}")


def _stop(message):
    raise Problem("handoff: " + message)


def _full_digest(value):
    return isinstance(value, str) and _DIGEST.fullmatch(value) is not None


def _object_pairs(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate key")
        result[name] = value
    return result


def _invalid_constant(_value):
    raise ValueError("invalid JSON constant")


def _receipt(receipt):
    if (not isinstance(receipt, dict) or type(receipt.get("schema_version")) is not int
            or receipt["schema_version"] != 1 or receipt.get("command") != "package"
            or receipt.get("status") != "ok" or receipt.get("ok") is not True
            or receipt.get("mode") not in ("normal", "draft")
            or receipt.get("approval") != "not_checked" or receipt.get("errors") != []):
        _stop("a successful schema-1 package receipt is required")
    draft = receipt["mode"] == "draft"
    if (receipt.get("review_checked") is not (not draft)
            or receipt.get("package_status") != ("draft_not_for_sale" if draft else "ready_for_owner_approval")):
        _stop("receipt mode and result are inconsistent")
    project, package = receipt.get("project"), receipt.get("package")
    if not isinstance(project, dict) or not isinstance(package, dict):
        _stop("receipt project and package must be objects")
    name, year, month = (project.get("id"), project.get("year"), project.get("start_month"))
    if (not isinstance(name, str) or _ID.fullmatch(name) is None
            or type(year) is not int or not 1900 <= year <= 2200
            or type(month) is not int or not 1 <= month <= 12
            or any(not isinstance(project.get(k), str) or not project[k].strip()
                   for k in ("printer", "template", "size"))):
        _stop("invalid receipt project")
    folder = f"out/{name}-{year}-{month:02d}" + ("-draft" if draft else "")
    expected_paths = {"folder": folder, "manifest": folder + "/manifest.json",
                      "upload_dir": folder + "/upload", "open": folder + "/OPEN.txt",
                      "contact": folder + "/preview/contact.png",
                      "contact_guides": folder + "/preview/contact-guides.png"}
    if any(package.get(k) != v for k, v in expected_paths.items()):
        _stop("receipt paths do not match the package key")
    if (not _full_digest(package.get("digest")) or type(package.get("file_count")) is not int
            or package["file_count"] < 1):
        _stop("receipt requires a full digest and positive file count")
    return project, package, folder


def _captured(receipt, project, package, captured_manifest_bytes):
    if not isinstance(captured_manifest_bytes, bytes):
        _stop("captured manifest bytes are required")
    try:
        manifest = json.loads(captured_manifest_bytes.decode("utf-8"),
                              object_pairs_hook=_object_pairs, parse_constant=_invalid_constant)
    except (ValueError, RecursionError):
        _stop("captured manifest is not valid JSON")
    if not isinstance(manifest, dict):
        _stop("captured manifest must be an object")
    if (manifest.get("hash") != package["digest"]
            or any(type(manifest.get(k)) is not type(project[k]) or manifest[k] != project[k]
                   for k in ("id", "year", "start_month", "printer", "size"))
            or type(manifest.get("template")) not in (str, int)
            or str(manifest["template"]) != project["template"]):
        _stop("captured manifest does not match receipt project and full digest")
    for manifest_key, receipt_key in (("warnings", "warnings"), ("not_ready", "readiness_gaps")):
        value = manifest.get(manifest_key)
        if (not isinstance(value, list) or any(not isinstance(item, str) for item in value)
                or value != receipt.get(receipt_key)):
            _stop("captured manifest does not match receipt findings")
    files = manifest.get("files")
    if not isinstance(files, dict) or len(files) != package["file_count"]:
        _stop("captured manifest does not match receipt file count")
    if any(_FACE.fullmatch(name) is None or not _full_digest(digest)
           for name, digest in files.items()):
        _stop("captured manifest contains unsafe face names or invalid hashes")
    return files


def _require(path, directory):
    try:
        mode = path.lstat().st_mode
    except (OSError, ValueError):
        _stop("required local package path is missing or inaccessible")
    if not (stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode)):
        _stop("unsafe local package path (no symlinks or nonregular files)")


def _sha(path):
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
    except OSError:
        _stop("cannot read declared upload face")
    return digest.hexdigest()


def verify_upload(receipt, captured_manifest_bytes, *, root=ROOT):
    """Return ordered absolute face paths, or raise Problem, without writing.

    The caller must retain the trusted parsed successful receipt and exact
    manifest bytes immediately at package time, before any subsequent writer.
    Root is a caller-selected ordinary absolute local workspace, not taken
    from the receipt. Verify and use the paths in that single-writer workspace;
    this is not protection against concurrent path replacement.
    """
    project, package, relative = _receipt(receipt)
    hashes = _captured(receipt, project, package, captured_manifest_bytes)
    try:
        root = Path(root)
    except (TypeError, ValueError):
        _stop("root must be an ordinary absolute local workspace")
    if not root.is_absolute() or ".." in root.parts or root == Path(root.anchor):
        _stop("root must be an ordinary absolute local workspace")
    # Walk every component before accessing any file. Do not resolve a
    # receipt-supplied path, follow a symlink or search for an alternative.
    for ancestor in reversed((root, *root.parents)):
        _require(ancestor, directory=True)
    _require(root / "out", directory=True)
    folder = root / relative
    _require(folder, directory=True)
    manifest = folder / "manifest.json"
    _require(manifest, directory=False)
    try:
        current = manifest.read_bytes()
    except OSError:
        _stop("cannot read current package manifest")
    if current != captured_manifest_bytes:
        _stop("current manifest differs from captured manifest")
    upload = folder / "upload"
    _require(upload, directory=True)
    try:
        names = {child.name for child in upload.iterdir()}
    except OSError:
        _stop("cannot list declared upload directory")
    if names != set(hashes):
        _stop("upload file set differs from captured manifest")
    result = tuple(upload / name for name in sorted(hashes))
    for path in result:
        _require(path, directory=False)
        if _sha(path) != hashes[path.name]:
            _stop("upload face bytes differ from captured manifest")
    return result
