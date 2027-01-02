"""package: rebuild, apply the sale gates, copy the upload files."""
import json
import shutil
import tempfile
from pathlib import Path

from . import ROOT, Problem, build, promotion, review


def _promote(stage, out):
    """Preserve the existing package-specific promotion contract."""
    promotion.promote(stage, out, kind="package")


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
