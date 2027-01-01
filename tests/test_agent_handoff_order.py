"""Upload byte identity versus local configured order, source-only tile/date proof.

Fresh synthetic named byte fixtures are not PNG renders or print output.
The real helper and local template resolver run; paint/bitmap boundaries
are mocked to observe preview grouping and renderer metadata only.
"""
import copy
import hashlib
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from printcal import ROOT, Problem, dates, preview, render, setfile
from printcal.handoff import verify_upload

MONTHS = ("january", "february", "march", "april", "may", "june",
          "july", "august", "september", "october", "november", "december")
EXPECTED_PERIOD = [(2028, m) for m in (7, 8, 9, 10, 11, 12)] + [(2029, m) for m in (1, 2, 3, 4, 5, 6)]
CASES = {
    "dreamship": ("dreamship", "desk-calendar", "10x5", "dreamship-desk-2027.json"),
    "printify": ("printify", "1368", "11x8.5", "sample-2027.json"),
}


def literal_positions(case):
    if case == "dreamship":
        return ["cover_10"] + [f"pg{i}_10" for i in range(1, 13)] + ["back_10"]
    return ["front_cover"] + [v for m in MONTHS for v in (m, m + "_grid")] + ["back_cover"]


def literal_groups(case):
    if case == "dreamship":
        return [[p] for p in literal_positions(case)]
    return [["front_cover"]] + [[m, m + "_grid"] for m in MONTHS] + [["back_cover"]]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root):
    result = {}
    for p in sorted(root.rglob("*")):
        mode = p.lstat().st_mode
        assert stat.S_ISDIR(mode) or stat.S_ISREG(mode)
        row = {"mode": oct(stat.S_IMODE(mode)), "kind": "dir" if stat.S_ISDIR(mode) else "file"}
        if stat.S_ISREG(mode):
            row.update(size=p.stat().st_size, sha256=sha(p))
        result[p.relative_to(root).as_posix()] = row
    return result


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n")


def local_template_order(faces, captured_spec):
    # This is a test-local recipe, not a new product helper or vendor map.
    by_name = {path.name: path for path in faces}
    expected_names = [entry["position"] + "." + captured_spec["format"]
                      for entry in captured_spec["pages"]]
    if (len(by_name) != len(faces) or len(expected_names) != len(set(expected_names))
            or set(expected_names) != set(by_name)):
        raise Problem("Captured template and verified face names differ")
    ordered_for_local_preview = tuple(by_name[name] for name in expected_names)
    return ordered_for_local_preview


def source_metadata(spec, data, expected_period):
    # The actual render() role dispatch runs, but not a single image/paint
    # operation, grid raster or real source artwork read is performed.
    page = mock.Mock()
    page.size = tuple(spec["canvas_px"])
    page.box.side_effect = lambda: [0, 0, 100, 100]
    fake_picture = object()
    info = {}
    with mock.patch.object(render, "Page", return_value=page) as make_page, \
         mock.patch.object(render.art, "picture", return_value=(fake_picture, 300)) as picture, \
         mock.patch.object(render, "grid", return_value=[]) as grid, \
         mock.patch.object(render, "title_panel") as title, \
         mock.patch.object(render, "tag"), \
         mock.patch.object(render, "back") as back:
        for entry in spec["pages"]:
            obj, meta = render.render(entry, data, spec, ROOT / "sets", {}, expected_period, {})
            assert obj is page
            role = entry["role"]
            assert meta["role"] == role and meta["position"] == entry["position"]
            if role in ("grid", "month"):
                assert (meta["year"], meta["month"]) == EXPECTED_PERIOD[entry["month"]]
                assert meta["cells"] == []
            else:
                assert "year" not in meta and "month" not in meta and "cells" not in meta
            # Same metadata projection as build.build; this is a synthetic
            # manifest, not the result of actually calling the builder.
            info[entry["position"]] = {k: v for k, v in meta.items() if k not in ("position", "cells")}
        assert make_page.call_count == len(spec["pages"])
        assert picture.call_count == 13 and grid.call_count == 12
        assert title.call_count == back.call_count == 1
        assert [tuple(c.args[2:4]) for c in grid.call_args_list] == EXPECTED_PERIOD
    return info


def source_contact_grouping(spec, info, case):
    # Run the real preview grouping dispatch, substituting drawing work.
    # No contact PNG, Image pixels, guides, fonts or coil is rendered.
    expected = literal_groups(case)
    labels = [" + ".join(unit) for unit in expected]
    flattened = [p for unit in expected for p in unit]
    reports = []
    for guides in (False, True):
        sheet, draw = mock.Mock(), mock.Mock()
        thumbs = {}
        for pos in literal_positions(case):
            thumb = mock.Mock()
            thumb.resize.return_value = pos
            thumbs[pos] = thumb
        with mock.patch.object(preview.Image, "new", return_value=sheet) as new_image, \
             mock.patch.object(preview.ImageDraw, "Draw", return_value=draw), \
             mock.patch.object(preview, "font", return_value=object()), \
             mock.patch.object(preview, "_guides", side_effect=lambda thumb, *_: thumb) as guide, \
             mock.patch.object(preview, "_coil") as coil:
            result = preview._sheet(spec, info, thumbs, guides)
        assert result is sheet and new_image.call_count == 1
        got_labels = [c.args[1] for c in draw.text.call_args_list]
        pasted = [c.args[0] for c in sheet.paste.call_args_list]
        assert got_labels == labels and pasted == flattened
        assert all(thumb.resize.call_count == 1 for thumb in thumbs.values())
        assert guide.call_count == (len(flattened) if guides else 0)
        assert coil.call_count == (12 if case == "printify" else 0)
        reports.append({"guideVariant": guides, "labels": got_labels, "pastedPositionKeys": pasted,
                        "tileCount": len(got_labels), "faceCount": len(pasted),
                        "pairedUnits": coil.call_count, "paintBoundariesMocked": True})
    return reports


def run_case(root, case, evidence=None):
    root.mkdir()
    printer, template_id, size, set_name = CASES[case]
    template, spec = setfile.load_template(printer, template_id, size)
    positions = [p["position"] for p in spec["pages"]]
    assert positions == literal_positions(case)
    assert len(set(positions)) == len(positions) == (14 if case == "dreamship" else 26)
    data = json.loads((ROOT / "sets" / set_name).read_text())
    data["id"] = "qa-order-" + case
    effective = setfile.effective_set(data, 2028, 7)
    periods = [dates.month_of(effective["year"], effective["start_month"], i) for i in range(12)]
    assert periods == EXPECTED_PERIOD
    meta = source_metadata(spec, effective, periods)
    grouping = source_contact_grouping(spec, meta, case)
    project = {"id": effective["id"], "year": 2028, "start_month": 7,
               "printer": printer, "template": template_id, "size": size}
    folder = f"out/{project['id']}-2028-07-draft"
    out = root / folder
    upload = out / "upload"
    upload.mkdir(parents=True)
    names = [p + "." + spec["format"] for p in positions]
    # Opaque deterministic bytes under the declared filenames, deliberately
    # not actual PNG/JPG file formats or a renderer/physical-print fixture.
    for name in reversed(names):
        (upload / name).write_bytes(("QA identity-only synthetic non-image bytes: " + name + "\n").encode())
    hashes = {name: sha(upload / name) for name in reversed(names)}
    digest = hashlib.sha256(json.dumps([hashes, effective], sort_keys=True).encode()).hexdigest()
    # Reverse object insertion order on purpose; neither manifest.files nor
    # manifest.pages is an ordering contract. The array in captured spec is.
    manifest = dict(project, hash=digest, files=hashes,
                    pages={name: meta[name] for name in reversed(positions)},
                    warnings=[], not_ready=["QA synthetic identity fixture only"])
    capture = json.dumps(manifest, indent=1).encode()
    (out / "manifest.json").write_bytes(capture)
    receipt = {"schema_version": 1, "command": "package", "mode": "draft",
               "status": "ok", "ok": True, "project": project,
               "package": {"folder": folder, "manifest": folder + "/manifest.json",
                           "upload_dir": folder + "/upload", "contact": folder + "/preview/contact.png",
                           "contact_guides": folder + "/preview/contact-guides.png",
                           "open": folder + "/OPEN.txt", "digest": digest, "file_count": len(names)},
               "warnings": [], "readiness_gaps": manifest["not_ready"], "errors": [],
               "review_checked": False, "approval": "not_checked", "package_status": "draft_not_for_sale"}
    before = snapshot(root)
    faces = verify_upload(receipt, capture, root=root)
    lexical = [path.name for path in faces]
    assert lexical == sorted(names)
    assert all(sha(p) == hashes[p.name] for p in faces)
    mismatch = [[i, name, actual] for i, (name, actual) in enumerate(zip(names, lexical)) if name != actual]
    assert len(mismatch) == len(names)
    ordered = local_template_order(faces, spec)
    assert [p.name for p in ordered] == names
    assert {p.name: p for p in faces} == {p.name: p for p in ordered}
    # Wrong template sequence shape must never pair by index or guess.
    wrong = copy.deepcopy(spec)
    wrong["pages"][0]["position"] = wrong["pages"][1]["position"]
    try:
        local_template_order(faces, wrong)
    except Problem:
        pass
    else:
        raise AssertionError("duplicate template name should abort")
    wrong = copy.deepcopy(spec)
    wrong["pages"].pop()
    try:
        local_template_order(faces, wrong)
    except Problem:
        pass
    else:
        raise AssertionError("missing template name should abort")
    if case == "printify":
        slots = [("january", "january_grid", 2028, 7),
                 ("july", "july_grid", 2029, 1),
                 ("december", "december_grid", 2029, 6)]
        for art_key, grid_key, y, m in slots:
            assert "year" not in meta[art_key] and "month" not in meta[art_key]
            assert (meta[grid_key]["year"], meta[grid_key]["month"]) == (y, m)
    else:
        slots = [("pg1_10", "pg1_10", 2028, 7),
                 ("pg7_10", "pg7_10", 2029, 1),
                 ("pg12_10", "pg12_10", 2029, 6)]
        for _, key, y, m in slots:
            assert (meta[key]["year"], meta[key]["month"]) == (y, m)
    after = snapshot(root)
    assert before == after
    assert not (out / "preview").exists() and not (out / "OPEN.txt").exists()
    proof = {"case": case, "configuredPositions": positions, "configuredNames": names,
             "verifiedBasenames": lexical, "zipMismatches": mismatch,
             "orderedByBasenameForLocalPreview": [p.name for p in ordered],
             "effectivePeriod": periods, "monthExamples": slots, "sourceMetadata": meta,
             "sourceContactGrouping": grouping, "fileCount": len(names), "tileCount": 14,
             "negativeTemplateControls": ["duplicate", "missing"], "digest": digest,
             "noWriteExact": True, "syntheticReceiptAndNonImageBytes": True,
             "noCalendarRenderOrPreviewFile": True, "noApprovalOrVendorMapping": True}
    if evidence is not None:
        evidence.mkdir()
        dump(evidence / "captured-spec.json", spec)
        dump(evidence / "effective.json", effective)
        dump(evidence / "receipt.json", receipt)
        (evidence / "captured-manifest.json").write_bytes(capture)
        dump(evidence / "before-tree.json", before)
        dump(evidence / "after-tree.json", after)
        dump(evidence / "proof.json", proof)
    return proof


class AgentHandoffOrder(unittest.TestCase):
    def test_dreamship_verified_name_order_is_not_local_page_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_case(Path(tmp).resolve() / "desk", "dreamship")

    def test_printify_contact_pairs_and_display_period_are_not_filename_month(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_case(Path(tmp).resolve() / "wall", "printify")
