"""package: rebuild, apply the sale gates, copy the upload files."""
import json
import shutil
import stat
import tempfile
from pathlib import Path

from . import ROOT, Problem, build, review


def _promote(stage, out):
    """Promote a checked stage, retaining a recovery path on failed restoration.

    This handles synchronous local I/O errors, not crashes or concurrent writers.
    """
    try:
        mode = out.lstat().st_mode
    except FileNotFoundError:
        stage.rename(out)
        return
    if not stat.S_ISDIR(mode):
        raise OSError(f"package: destination is not a regular directory: {out}")

    # Separate from the staging TemporaryDirectory: its cleanup must never
    # destroy the prior package while it may still need manual recovery.
    backup = Path(tempfile.mkdtemp(prefix=".previous-package-", dir=out.parent))
    previous = backup / out.name
    try:
        out.rename(previous)
    except OSError as error:
        try:
            backup.rmdir()  # only remove an empty container; never prior data
        except OSError:
            raise OSError(f"package: could not move prior output; inspect recovery path {previous}") from error
        raise

    try:
        stage.rename(out)
    except OSError as error:
        # Observe absence, including dangling links. This is not an atomic
        # no-replace rename; the caller must exclude concurrent writers.
        try:
            out.lstat()
        except FileNotFoundError:
            try:
                previous.rename(out)
            except OSError as recovery_error:
                raise OSError(f"package: restoration failed; inspect recovery path {previous}") from recovery_error
        except OSError as inspection_error:
            raise OSError(f"package: cannot inspect destination; prior output retained at {previous}") from inspection_error
        else:
            raise OSError(f"package: destination occupied; prior output retained at {previous}") from error
        try:
            backup.rmdir()
        except OSError:
            error.add_note(f"package: restored prior output; could not remove empty backup directory {backup}")
        raise  # the original promotion error, including errno and arguments

    try:
        shutil.rmtree(backup)
    except OSError as error:
        # New output is already promoted; a partially deleted backup is not
        # a valid source for rollback. Report failure, retaining what remains.
        raise OSError(f"package: new output promoted; prior backup cleanup failed at {previous}") from error


def package(path, data, template, spec, base, draft=False, root=ROOT, log=lambda text: None):
    folder, manifest = build.build(data, template, spec, base, root, log)
    if not draft:
        gaps = manifest["not_ready"] + manifest["warnings"] + review.stored(path, data, manifest["hash"])
        if gaps:
            raise Problem(gaps + ["(use --draft for a package that is clearly marked not for sale)"])
    name = f"{data['id']}-{data['year']}-{data['start_month']:02d}" + ("-draft" if draft else "")
    out = root / "out" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".package-", dir=out.parent) as work:
        stage = Path(work) / name
        stage.mkdir()
        shutil.copytree(folder / "files", stage / "upload")
        shutil.copytree(folder / "preview", stage / "preview")
        shutil.copy(folder / "manifest.json", stage)
        bad = build.verify_files(stage / "upload", spec, manifest["files"])
        if bad:
            raise Problem(bad)
        lines = ["DRAFT - NOT FOR SALE" if draft else "Ready for the owner's approval (not approved, not published)", "",
                 f"{data['title']}: {template['printer']['name']} {template['product']}, {data['size']}, "
                 + (f"provider {data.get('provider') or 'not chosen'}, " if template.get("providers") else "")
                 + f"variant ids {spec['variant_ids']}",
                 f"Upload each file in upload/ to the print area with the same name ({len(manifest['files'])} files).", ""]
        if draft:
            lines += ["Open items:"] + [f"- {g}" for g in manifest["not_ready"] + manifest["warnings"]] + ["- no accepted review checked", ""]
        lines += ["Assumptions to confirm on a physical proof:"] + [f"- {a}" for a in manifest["assumptions"]]
        (stage / "OPEN.txt").write_text("\n".join(lines) + "\n")
        # Only a complete, checked package may replace the prior output.
        _promote(stage, out)
    return out, manifest
