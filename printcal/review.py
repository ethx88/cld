"""Independent review: a blank sheet for someone else, and the verdict bound to one build."""
import json
import re
import stat
from datetime import date
from pathlib import Path

from . import ROOT, Problem

QUESTIONS = {
    "pictures": "Every month picture suits the month and the set, with nothing important under the coil or hole.",
    "rights": "No picture copies a protected work, brand or real person; the rights text is believable.",
    "grid": "Month grids are readable at print size and leave room to write.",
    "holidays": "Spot-checked holidays and events against an outside source; wording is right.",
    "text": "Cover, captions and back read correctly (spelling, year, months).",
    "evidence": "The research pages were opened and say what the set file claims.",
}


def name(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def blank(manifest):
    return {"hash": manifest["hash"], "reviewer": "", "date": "",
            "answers": {key: {"question": q, "ok": None, "note": ""} for key, q in QUESTIONS.items()}}


def structural_problems(sheet):
    """Malformed JSON shapes cannot be recorded as a review verdict."""
    if not isinstance(sheet, dict):
        return ["review: sheet must be an object"]
    bad = []
    answers = sheet.get("answers", {})
    if not isinstance(answers, dict):
        bad.append("review.answers: must be an object")
    else:
        for key in QUESTIONS:
            if key in answers and not isinstance(answers[key], dict):
                bad.append(f"review.{key}: answer must be an object")

    # Keep missing, blank, noncanonical and future dates on the existing
    # semantic verdict path. A canonical-looking but impossible date is
    # malformed rather than a real review date.
    value = sheet.get("date")
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            date.fromisoformat(value)
        except ValueError:
            bad.append("review: date must be a real calendar date")
    return bad


def problems(sheet, data, digest):
    bad = structural_problems(sheet)
    if bad:
        return bad
    if sheet.get("hash") != digest:
        bad.append("review: it was written for a different build; review the current one")
    mine, theirs = name(data["written_by"]), name(str(sheet.get("reviewer", "")))
    if not theirs or theirs in mine or mine in theirs:
        bad.append("review: reviewer must be named and differ from written_by")
    if not re.match(r"^\d{4}-\d\d-\d\d$", str(sheet.get("date"))) or sheet["date"] > date.today().isoformat():
        bad.append("review: date must be YYYY-MM-DD, not in the future")
    notes = []
    for key in QUESTIONS:
        answer = sheet.get("answers", {}).get(key, {})
        note = str(answer.get("note", "")).strip()
        notes.append(note)
        if not re.search(r"\w", note):
            bad.append(f"review.{key}: write what you saw")
        elif answer.get("ok") is not True:
            bad.append(f"review.{key}: not passed ({note})")
    if len(set(notes)) == 1:
        bad.append("review: the same note on every question is not a review")
    return bad


def record(path, sheet_path, data, manifest):
    """Stores the sheet next to the set file, passed or not."""
    try:
        sheet = json.loads(sheet_path.read_text())
    except (OSError, ValueError) as error:
        raise Problem(f"{sheet_path}: {error}")
    # Reject malformed input before touching a previously stored verdict.
    bad = structural_problems(sheet)
    if bad:
        raise Problem(bad)
    target = path.with_suffix(".review.json")
    target.write_text(json.dumps(sheet, indent=1, ensure_ascii=False))
    return target, problems(sheet, data, manifest["hash"])


def stored(path, data, digest):
    target = path.with_suffix(".review.json")
    if not target.is_file():
        return ["review: nobody has reviewed this set (pcal.py review, then verdict)"]
    return problems(json.loads(target.read_text()), data, digest)


def inspect_submitted_sheet(path, expected_digest):
    """Read one local sheet's structure and caller-supplied digest, not a verdict."""
    if not isinstance(expected_digest, str) or re.fullmatch(r"[0-9a-f]{64}", expected_digest) is None:
        raise Problem("review-check: --digest must be a full lowercase SHA-256 digest")

    # Lexical containment: do not resolve() or follow a symlink to inspect it.
    path = Path(path)
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        rel = path.relative_to(ROOT)
    except ValueError:
        raise Problem("review-check: path must be inside the local repository without '..'")
    if not rel.parts or ".." in rel.parts:
        raise Problem("review-check: path must be inside the local repository without '..'")
    current = ROOT
    for index, component in enumerate(rel.parts):
        current /= component
        directory = index < len(rel.parts) - 1
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            raise Problem(f"review-check: sheet not found: {rel.as_posix()}")
        except OSError:
            raise Problem(f"review-check: cannot inspect local path {current.relative_to(ROOT).as_posix()}")
        expected = stat.S_ISDIR if directory else stat.S_ISREG
        if not expected(mode):
            kind = "directory" if directory else "regular file"
            raise Problem(f"review-check: unsafe local path {current.relative_to(ROOT).as_posix()}; "
                          f"expected {kind} (no symlinks)")

    try:
        sheet = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Problem(f"review-check: cannot read JSON from {rel.as_posix()}")
    bad = structural_problems(sheet)
    if bad:
        raise Problem(bad)
    digest = sheet.get("hash")
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise Problem("review: hash must be a full lowercase SHA-256 digest")

    # Presence/type only: False is a populated answer, and a populated note
    # says nothing about evidence, identity, or a real independent review.
    def has_text(value):
        return isinstance(value, str) and bool(value.strip())

    unfilled = [key for key in ("reviewer", "date") if not has_text(sheet.get(key))]
    answers = sheet.get("answers", {})
    for key in QUESTIONS:
        answer = answers.get(key, {})
        if type(answer.get("ok")) is not bool:
            unfilled.append(f"answers.{key}.ok")
        if not has_text(answer.get("note")):
            unfilled.append(f"answers.{key}.note")

    matches = digest == expected_digest
    return {"sheet": rel.as_posix(), "expected_digest": expected_digest, "sheet_digest": digest,
            "digest_match": "matches" if matches else "mismatch", "unfilled_fields": unfilled,
            "status": "ok" if matches else "error", "ok": matches,
            "errors": [] if matches else ["review: sheet hash differs from expected digest"]}
