"""Read-only historical build evidence. Never validates current source freshness or approval."""
import hashlib
import json
import re
import stat
from pathlib import Path

from . import ROOT, Problem, setfile

FULL_DIGEST = re.compile(r"[0-9a-f]{64}")
FOLDER_SUFFIX = re.compile(r"[0-9a-f]{12}")


def empty_report():
    return {"schema_version": 1, "command": "status", "scope": "historical_artifact",
            "status": "error", "ok": False, "project": None,
            "artifact": {"state": "not_checked", "folder": None, "digest": None,
                         "declared_files": None, "matched_files": None, "errors": []},
            "metadata_match": "not_checked",
            "review_hash": {"state": "not_checked", "digest": None, "errors": []},
            "input_freshness": "not_checked", "approval": "not_checked",
            "package_status": "not_checked", "errors": []}


def _local(path):
    # Lexical containment, not resolve(): resolving would follow a symlink.
    path = Path(path)
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        rel = path.relative_to(ROOT)
    except ValueError:
        raise Problem("status: path must be inside the local repository without '..'")
    if not rel.parts or ".." in rel.parts:
        raise Problem("status: path must be inside the local repository without '..'")
    return path, rel


def _safe(path, directory=False):
    """Check every path component before opening it; missing is distinct from unsafe."""
    _, rel = _local(path)
    current = ROOT
    for i, component in enumerate(rel.parts):
        current /= component
        is_dir = i < len(rel.parts) - 1 or directory
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            return False
        except OSError:
            raise Problem(f"status: cannot inspect local path {current.relative_to(ROOT).as_posix()}")
        expected = stat.S_ISDIR if is_dir else stat.S_ISREG
        if not expected(mode):
            kind = "directory" if is_dir else "regular file"
            raise Problem(f"status: unsafe local path {current.relative_to(ROOT).as_posix()}; "
                          f"expected {kind} (no symlinks)")
    return True


def _json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Problem(f"status: cannot read JSON from {path.relative_to(ROOT).as_posix()}")


def _hash_file(path):
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
    except OSError:
        raise Problem(f"status: cannot read local file {path.relative_to(ROOT).as_posix()}")
    return digest.hexdigest()


def _full_digest(value):
    return isinstance(value, str) and FULL_DIGEST.fullmatch(value) is not None


def _set_metadata(path, year, start_month):
    path, rel = _local(path)
    if not _safe(path):
        raise Problem(f"status: set file not found: {rel.as_posix()}")
    raw = _json(path)
    if not isinstance(raw, dict):
        raise Problem("set: must be a JSON object")
    if "theme" in raw and not isinstance(raw["theme"], dict):
        raise Problem("theme: must be an object")
    data = setfile.effective_set(raw, year, start_month)
    set_id = data.get("id")
    if not isinstance(set_id, str) or setfile.ID.fullmatch(set_id) is None:
        raise Problem("id: lowercase letters, digits and '-' only")
    if type(data["year"]) is not int or not 1900 <= data["year"] <= 2200:
        raise Problem("year: integer 1900..2200")
    if type(data["start_month"]) is not int or not 1 <= data["start_month"] <= 12:
        raise Problem("start_month: integer 1..12")
    return path, data


def _manifest(folder, prefix, project, requested_digest=None):
    path = folder / "manifest.json"
    if not _safe(path):
        raise Problem("artifact: selected build manifest is missing" if requested_digest is not None
                      else "artifact: latest build manifest is missing")
    duplicate = False

    def pairs(items):
        nonlocal duplicate
        value = dict(items)
        duplicate = duplicate or len(value) != len(items)
        return value

    # Finish decoding first: syntax/read failures and non-object roots keep
    # their existing diagnostics. Only generated historical manifests use
    # this member check; SET and review JSON keep their existing decoder.
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs)
    except (OSError, ValueError):
        raise Problem(f"status: cannot read JSON from {path.relative_to(ROOT).as_posix()}")
    if not isinstance(manifest, dict):
        raise Problem("manifest: must be an object")
    if duplicate:
        raise Problem("manifest: duplicate JSON field")
    digest = manifest.get("hash")
    if not _full_digest(digest):
        raise Problem("manifest.hash: must be a full lowercase SHA-256 digest")
    if requested_digest is not None:
        if digest != requested_digest:
            raise Problem("manifest.hash: does not match requested full digest")
    elif digest[:12] != prefix:
        raise Problem("manifest.hash: does not match latest folder suffix")
    if any(type(manifest.get(key)) is not type(value) or manifest.get(key) != value
           for key, value in project.items()):
        raise Problem("manifest: id/year/start_month do not match selected project")
    hashes = manifest.get("files")
    if not isinstance(hashes, dict) or not hashes:
        raise Problem("manifest.files: must be a nonempty object")
    for name, value in hashes.items():
        face = Path(name)
        if (face.name != name or face.suffix not in (".png", ".jpg")
                or setfile.ID_FILE.fullmatch(face.stem) is None):
            raise Problem(f"manifest.files: unsafe face name '{name}'")
        if not _full_digest(value):
            raise Problem(f"manifest.files: {name} must have a full lowercase SHA-256 digest")
    return digest, hashes


def _verify_faces(folder, hashes):
    files = folder / "files"
    try:
        if not _safe(files, directory=True):
            return "mismatch", 0, ["artifact: files directory is missing"]
        names = {p.name for p in files.iterdir()}
    except Problem as problem:
        return "invalid", 0, problem.items
    except OSError:
        return "invalid", 0, ["artifact: cannot list files directory"]
    want = set(hashes)
    errors = []
    if names != want:
        errors.append(f"files: missing {sorted(want - names)}, unexpected {sorted(names - want)}")
    matched, unsafe = 0, False
    for name in sorted(want & names):
        path = files / name
        try:
            if not _safe(path):
                errors.append(f"{name}: file is missing")
            elif _hash_file(path) != hashes[name]:
                errors.append(f"{name}: bytes do not match stored SHA-256")
            else:
                matched += 1
        except Problem as problem:
            unsafe = True
            errors.extend(problem.items)
    state = "invalid" if unsafe else "mismatch" if errors else "matches_manifest"
    return state, matched, errors


def _review_hash(path, digest):
    """Only compare the stored full hash field, not reviewer/date/notes/verdict."""
    result = {"state": "missing", "digest": None, "errors": []}
    try:
        if not _safe(path):
            return result
        sheet = _json(path)
        if not isinstance(sheet, dict) or not _full_digest(sheet.get("hash")):
            raise Problem("review: hash must be a full lowercase SHA-256 digest")
        value = sheet["hash"]
        result.update(state="matches" if value == digest else "mismatch", digest=value)
    except Problem as problem:
        result.update(state="invalid", errors=problem.items)
    return result


def inspect(path, year=None, start_month=None, *, requested_digest=None):
    """Compare stored file bytes and declared digest to effective metadata, no full loader/render."""
    if requested_digest is not None and not _full_digest(requested_digest):
        raise Problem("status: --digest must be a full lowercase SHA-256 digest")
    path, data = _set_metadata(path, year, start_month)
    project = {key: data[key] for key in ("id", "year", "start_month")}
    result = empty_report()
    result["project"] = project
    artifact = result["artifact"]
    parent = ROOT / "build" / f"{project['id']}-{project['year']}-{project['start_month']:02d}"
    try:
        if requested_digest is None:
            latest = parent / "latest"
            if not _safe(latest):
                artifact.update(state="missing", errors=["artifact: no latest build pointer"])
                return result
            try:
                prefix = latest.read_text(encoding="utf-8").strip()
            except (OSError, ValueError):
                raise Problem("artifact: cannot read latest build pointer")
            if FOLDER_SUFFIX.fullmatch(prefix) is None:
                raise Problem("artifact: latest must contain a 12-character lowercase hexadecimal folder suffix")
        else:
            # The prefix only locates the caller's folder. Never read latest
            # or search another folder; the manifest must match the full hash.
            prefix = requested_digest[:12]
        folder = parent / prefix
        artifact["folder"] = folder.relative_to(ROOT).as_posix()
        if requested_digest is not None and not _safe(folder, directory=True):
            artifact.update(state="missing", errors=["artifact: selected build folder is missing"])
            return result
        digest, hashes = _manifest(folder, prefix, project, requested_digest)
    except Problem as problem:
        artifact.update(state="invalid", errors=problem.items)
        return result

    state, matched, errors = _verify_faces(folder, hashes)
    artifact.update(state=state, digest=digest, declared_files=len(hashes),
                    matched_files=matched, errors=errors)
    # Identical expression to build.build's digest: declared hashes plus
    # *effective set JSON*. Does not include current source-file bytes.
    reconstructed = hashlib.sha256(json.dumps([hashes, data], sort_keys=True).encode()).hexdigest()
    result["metadata_match"] = "matches" if reconstructed == digest else "mismatch"
    if reconstructed != digest:
        result["errors"].append("metadata: current effective set does not reproduce stored full digest")
    result["review_hash"] = _review_hash(path.with_suffix(".review.json"), digest)
    # Missing/mismatched review is information, not a verdict or a readiness gate.
    ok = (state == "matches_manifest" and reconstructed == digest
          and result["review_hash"]["state"] != "invalid")
    result.update(status="ok" if ok else "error", ok=ok)
    return result
