"""Cross-period verdict slot regression; synthetic fixture, no printer renderer.

Only loader/builder boundary is stubbed. The parser, effective metadata,
review record/check, historical status, package gate/copy/verification and
receipt-bound upload helper are real. QA manifest gaps are empty solely to
isolate the review gate, not evidence of real rights or owner approval.
"""
import contextlib
import hashlib
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image
import pcal
from printcal import build, package, review, setfile, status
from printcal.handoff import verify_upload

HASH_MISMATCH = "review: it was written for a different build; review the current one"
NEGATIVE = "review.grid: not passed"
DRAFT_HINT = "(use --draft for a package that is clearly marked not for sale)"
PERIODS = {"A": (2027, 1), "B": (2028, 7)}
TEMPLATE = {"printer": {"id": "qa-fixture", "name": "QA fixture"},
            "product": "Synthetic small image contract only", "assumptions": ["No physical proof"]}
SPEC = {"format": "png", "pages": [{"position": "cover"}, {"position": "month"}],
        "canvas_px": [16, 16], "dpi": 300, "max_bytes": 4096, "variant_ids": [1]}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root):
    result = {}
    for path in sorted(root.rglob("*")):
        mode = path.lstat().st_mode
        assert stat.S_ISDIR(mode) or stat.S_ISREG(mode)
        row = {"mode": oct(stat.S_IMODE(mode)), "kind": "dir" if stat.S_ISDIR(mode) else "file"}
        if stat.S_ISREG(mode):
            row.update(size=path.stat().st_size, sha256=sha(path))
        result[path.relative_to(root).as_posix()] = row
    return result


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n")


def changed(before, after):
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))


def subset(rows, prefix):
    return {k: v for k, v in rows.items() if k == prefix or k.startswith(prefix + "/")}


def seed(root, distinct):
    root.mkdir()
    (root / "sets").mkdir()
    (root / "sheets").mkdir()
    fixtures = {}
    for tag, (year, month) in PERIODS.items():
        name = "qa-window-" + tag.lower() if distinct else "qa-window"
        path = root / "sets" / (name + ".json")
        raw = {"id": name, "title": "SYNTHETIC QA not a product",
               "template": "qa-fixture", "size": "qa-tiny", "written_by": "qa-author",
               "year": 2027, "start_month": 1, "events": []}
        if not path.exists():
            dump(path, raw)
        else:
            assert json.loads(path.read_text()) == raw
        effective = setfile.effective_set(raw, year, month)
        parent = root / "build" / f"{name}-{year}-{month:02d}"
        # Produce tiny valid RGB PNGs solely as synthetic already-built input.
        # No calendar renderer or printer config is exercised by this stub.
        parts = parent / "fixture-parts"
        parts.mkdir(parents=True)
        colors = ((20, 40, 60), (70, 90, 100)) if tag == "A" else ((190, 40, 60), (70, 180, 100))
        for page, color in zip(SPEC["pages"], colors):
            Image.new("RGB", (16, 16), color).save(parts / (page["position"] + ".png"), dpi=(300, 300))
        hashes = {p.name: sha(p) for p in sorted(parts.iterdir())}
        digest = hashlib.sha256(json.dumps([hashes, effective], sort_keys=True).encode()).hexdigest()
        folder = parent / digest[:12]
        folder.mkdir()
        parts.rename(folder / "files")
        preview = folder / "preview"
        preview.mkdir()
        for f in ("contact.png", "contact-guides.png"):
            Image.new("RGB", (8, 8), colors[0]).save(preview / f)
        manifest = {"id": name, "title": raw["title"], "printer": TEMPLATE["printer"]["id"],
                    "template": raw["template"], "size": raw["size"], "provider": None,
                    "variant_ids": SPEC["variant_ids"], "year": year, "start_month": month,
                    "hash": digest, "files": hashes, "warnings": [], "not_ready": [],
                    "assumptions": TEMPLATE["assumptions"], "pages": {}}
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=1))
        (parent / "latest").write_text(folder.name)
        sheet = review.blank(manifest)
        sheet.update(reviewer="qa-independent-fixture", date="2020-01-01")
        for question, answer in sheet["answers"].items():
            answer.update(ok=not(tag == "B" and question == "grid"),
                          note=f"QA fixture only {tag} {question}")
        sheet_path = root / "sheets" / f"{tag}-completed.json"
        dump(sheet_path, sheet)
        assert not review.structural_problems(sheet)
        fixtures[tag] = {"path": path, "sheet_path": sheet_path, "effective": effective,
                         "folder": folder, "manifest": manifest, "sheet": sheet,
                         "target": path.with_suffix(".review.json"),
                         "package": root / "out" / f"{name}-{year}-{month:02d}"}
    assert fixtures["A"]["manifest"]["hash"] != fixtures["B"]["manifest"]["hash"]
    assert (fixtures["A"]["target"] != fixtures["B"]["target"]) is distinct
    return fixtures


def run_workflow(root, distinct, evidence=None):
    """Actual CLI dispatch with a controlled already-built synthetic boundary."""
    fixtures = seed(root, distinct)
    A, B = fixtures["A"], fixtures["B"]
    original = snapshot(root)
    rows = []
    if evidence is not None:
        evidence.mkdir()
        dump(evidence / "initial-tree.json", original)
        dump(evidence / "fixtures.json", {tag: {"set": f["path"].relative_to(root).as_posix(),
             "folder": f["folder"].relative_to(root).as_posix(), "manifest": f["manifest"],
             "effective": f["effective"], "sheet": f["sheet"],
             "record": f["target"].relative_to(root).as_posix()} for tag, f in fixtures.items()})

    def load_stub(path, year, month):
        pick = next(f for f in fixtures.values() if f["path"] == path and
                    (f["effective"]["year"], f["effective"]["start_month"]) == (year, month))
        data = setfile.effective_set(json.loads(path.read_text()), year, month)
        assert data == pick["effective"]
        return data, TEMPLATE, SPEC, root

    def build_stub(data, template, spec, base, *args):
        pick = next(f for f in fixtures.values() if f["effective"] == data)
        assert template == TEMPLATE and spec == SPEC and base == root
        assert len(args) in (0, 2) and (not args or args[0] == root)
        return pick["folder"], pick["manifest"]

    def call(label, action, tag, expected_exit, mutation):
        f = fixtures[tag]
        year, month = PERIODS[tag]
        if action == "review-check":
            argv = [action, str(f["sheet_path"]), "--digest", f["manifest"]["hash"], "--json"]
        else:
            argv = [action, str(f["path"])]
            if action == "verdict":
                argv.append(str(f["sheet_path"]))
            argv += ["--year", str(year), "--start-month", str(month), "--json"]
        out, err = io.StringIO(), io.StringIO()
        before = snapshot(root)
        original_package = package.package
        defaults = original_package.__defaults__
        # Isolated fixture root injection only; actual package implementation
        # continues to execute, including verify_files, stored and copy logic.
        with contextlib.ExitStack() as stack:
            for module in (pcal, review, status):
                stack.enter_context(mock.patch.object(module, "ROOT", root))
            stack.enter_context(mock.patch.object(original_package, "__defaults__", (defaults[0], root, defaults[2])))
            calls = {
                "loader": stack.enter_context(mock.patch.object(setfile, "load_set", side_effect=load_stub)),
                "builder": stack.enter_context(mock.patch.object(build, "build", side_effect=build_stub)),
                "record": stack.enter_context(mock.patch.object(review, "record", wraps=review.record)),
                "stored": stack.enter_context(mock.patch.object(review, "stored", wraps=review.stored)),
                "verify": stack.enter_context(mock.patch.object(build, "verify_files", wraps=build.verify_files)),
                "package": stack.enter_context(mock.patch.object(package, "package", wraps=original_package)),
                "blank": stack.enter_context(mock.patch.object(review, "blank", wraps=review.blank)),
            }
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = pcal.main(argv)
            counts = {key: value.call_count for key, value in calls.items()}
        raw, stderr = out.getvalue(), err.getvalue()
        if evidence is not None:
            (evidence / (label + ".stdout")).write_text(raw)
            (evidence / (label + ".stderr")).write_text(stderr)
            dump(evidence / (label + ".before.json"), before)
            dump(evidence / (label + ".after.json"), snapshot(root))
        assert rc == expected_exit and stderr == "" and raw.isascii() and raw.count("\n") == 1, (label, rc, stderr)
        value = json.loads(raw)
        assert value["command"] == action and value["schema_version"] == 1, label
        assert counts == {"loader": int(action in ("verdict", "package")),
                          "builder": int(action in ("verdict", "package")),
                          "record": int(action == "verdict"), "stored": int(action == "package"),
                          "verify": int(action == "package" and rc == 0),
                          "package": int(action == "package"), "blank": 0}, (label, counts)
        after = snapshot(root)
        delta = changed(before, after)
        if mutation == "record":
            assert delta == [f["target"].relative_to(root).as_posix()], (label, delta)
            assert f["target"].read_bytes() == json.dumps(f["sheet"], indent=1, ensure_ascii=False).encode()
        elif mutation == "package":
            prefix = f["package"].relative_to(root).as_posix()
            assert all(k == "out" or k == prefix or k.startswith(prefix + "/") for k in delta), (label, delta)
        else:
            assert not delta, (label, delta)
        row = {"label": label, "action": action, "tag": tag, "argv": argv,
               "rawExit": rc, "calls": counts, "changed": delta, "report": value}
        if evidence is not None:
            row.update(stdoutSHA=sha(evidence / (label + ".stdout")), stderrSHA=sha(evidence / (label + ".stderr")))
        rows.append(row)
        if evidence is not None:
            dump(evidence / "ledger.json", rows)
        return value

    def verdict(tag, value, accepted):
        f = fixtures[tag]
        assert value["status"] == ("ok" if accepted else "rejected")
        assert value["ok"] is accepted and value["review_checked"] is True
        assert value["verdict"] == {"record_path": str(f["target"]),
                                    "state": "accepted" if accepted else "rejected",
                                    "checked_build_digest": f["manifest"]["hash"]}
        assert value["findings"] == ([] if accepted else [NEGATIVE])
        assert value["approval"] == value["package_status"] == "not_checked"

    def history(tag, value, reviewed_tag):
        f, rf = fixtures[tag], fixtures[reviewed_tag]
        assert value["status"] == "ok" and value["ok"] is True
        assert value["artifact"] == {"state": "matches_manifest", "folder": f["folder"].relative_to(root).as_posix(),
                                     "digest": f["manifest"]["hash"], "declared_files": 2,
                                     "matched_files": 2, "errors": []}
        assert value["metadata_match"] == "matches"
        assert value["review_hash"] == {"state": "matches" if tag == reviewed_tag else "mismatch",
                                       "digest": rf["manifest"]["hash"], "errors": []}
        assert value["input_freshness"] == value["approval"] == value["package_status"] == "not_checked"

    def blocked(value, findings):
        assert value["status"] == "error" and value["ok"] is False
        assert value["package"] is None and value["project"] is None
        assert value["errors"] == findings + [DRAFT_HINT]
        assert value["review_checked"] is False and value["approval"] == "not_checked"
        assert value["package_status"] == "not_completed"

    verdict("A", call("01-A-verdict", "verdict", "A", 0, "record"), True)
    receipt = call("02-A-package", "package", "A", 0, "package")
    assert receipt["package_status"] == "ready_for_owner_approval" and receipt["approval"] == "not_checked"
    assert receipt["package"]["digest"] == A["manifest"]["hash"] and receipt["package"]["file_count"] == 2
    capture = (root / receipt["package"]["manifest"]).read_bytes()
    old_A = subset(snapshot(root), A["package"].relative_to(root).as_posix())
    assert len(old_A) == 9
    history("A", call("03-A-status", "status", "A", 0, "none"), "A")
    # Structurally valid, filled B with false answer is not a real approval.
    checked_B = call("04-B-review-check", "review-check", "B", 0, "none")
    assert checked_B["digest_match"] == "matches" and checked_B["unfilled_fields"] == []
    assert checked_B["review_checked"] is False and checked_B["approval"] == "not_checked"
    verdict("B", call("05-B-verdict", "verdict", "B", 1, "record"), False)
    assert json.loads(B["target"].read_text()) == B["sheet"]
    assert json.loads(A["target"].read_text()) == (A["sheet"] if distinct else B["sheet"])
    history("A", call("06-A-status-after-B", "status", "A", 0, "none"), "A" if distinct else "B")
    history("B", call("07-B-status-negative", "status", "B", 0, "none"), "B")
    checked_A = call("08-A-original-sheet", "review-check", "A", 0, "none")
    assert checked_A["digest_match"] == "matches" and checked_A["review_checked"] is False
    if distinct:
        later = call("09-A-package-after-B", "package", "A", 0, "package")
        assert later == receipt
    else:
        blocked(call("09-A-package-after-B", "package", "A", 1, "none"), [HASH_MISMATCH, NEGATIVE])
    blocked(call("10-B-package", "package", "B", 1, "none"), [NEGATIVE])
    # Even while normal A is blocked by today's slot, old receipt identity can
    # still match. The helper never claims current approval or restores a record.
    before = snapshot(root)
    faces = verify_upload(receipt, capture, root=root)
    assert [p.name for p in faces] == sorted(A["manifest"]["files"])
    assert all(sha(p) == A["manifest"]["files"][p.name] for p in faces)
    assert snapshot(root) == before
    assert subset(before, A["package"].relative_to(root).as_posix()) == old_A
    assert not B["package"].exists()
    for key, value in original.items():
        assert before.get(key) == value, key
    result = {"distinctSetIdsAndPaths": distinct, "sameRecordedSlot": not distinct,
              "Ahash": A["manifest"]["hash"], "Bhash": B["manifest"]["hash"],
              "AoldPackageExact": True, "AoldReceiptStillVerifies": True,
              "ApackageBlockedAfterB": not distinct, "BpackageBlocked": True,
              "originalArtifactsAndSheetsExact": True, "rows": rows,
              "fixtureBoundary": "loader/build stub only; tiny saved synthetic PNGs; no full renderer/real approval"}
    if evidence is not None:
        dump(evidence / "final-tree.json", before)
        dump(evidence / "old-A-package.json", old_A)
        dump(evidence / "receipt-A.json", receipt)
        (evidence / "captured-A-manifest.json").write_bytes(capture)
        dump(evidence / "proof.json", result)
    return result


class AgentReviewSlots(unittest.TestCase):
    def test_same_set_different_periods_share_one_record_and_reject_normal_A(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_workflow(Path(tmp).resolve() / "same", False)

    def test_distinct_set_ids_and_paths_keep_A_record_after_B_negative(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_workflow(Path(tmp).resolve() / "distinct", True)
