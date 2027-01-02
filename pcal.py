#!/usr/bin/env python3
"""Print-on-demand calendar files: catalog, status, review-check, new, check, build, review, verdict, package."""
import argparse
import json
import re
import sys
import traceback
from pathlib import Path

from printcal import ROOT, Problem, build, dates, package, review, setfile, status

STARTER_PALETTE = {"placeholder": "hills"}


def starter(set_id):
    return {"id": set_id, "title": "Untitled Calendar", "template": "1368", "size": "11x8.5", "provider": "99",
            "year": 2027, "start_month": 1, "week_start": "sunday", "holidays": ["us"], "events": [],
            "written_by": "", "cover": {"title": "Untitled Calendar", "subtitle": "", "art": STARTER_PALETTE},
            "months": [{"art": STARTER_PALETTE, "caption": ""} for _ in range(12)], "back": {},
            "research": {"buyer": "", "user": "", "evidence": [], "selection": None}}


def explicit_starter(set_id, printer, template_id, size, provider=None):
    """Return a validated local starter; never choose a provider or write a file."""
    if setfile.ID.fullmatch(set_id) is None:
        raise Problem("new: id must use lowercase letters, digits and '-'")
    template, _ = setfile.starter_template(printer, template_id, size)
    if provider is not None:
        if not provider.strip():
            raise Problem(f"provider: '{provider}' does not offer {size}; see data/printers/{printer}/{template_id}.json")
        setfile.check_provider(template, printer, template_id, size, provider)
    data = starter(set_id)
    data.update(printer=printer, template=template_id, size=size)
    if provider is None:
        del data["provider"]
    else:
        data["provider"] = provider
    return data


def check_json(args):
    """Run the existing read-only check with a versioned, complete JSON report."""
    include_span = getattr(args, "date_span", False)
    report = {
        "schema_version": 2 if include_span else 1, "command": "check", "status": "error", "ok": False,
        "project": None, "spec": None, "warnings": None, "readiness_gaps": None,
        "errors": [], "review_checked": False, "package_status": "not_checked",
        "next_action": "fix_errors",
    }
    if include_span:
        report["date_span"] = None
    try:
        data, template, spec, base = setfile.load_set(args.file, args.year, args.start_month)
        build.check(data)
        warnings = build.check_layout(data, spec, base)
        gaps = build.readiness(data)
        span = dates.date_span(data) if include_span else None
        # Do not publish partial success if a later check fails.
        report.update(
            status="ok", ok=True,
            project={"id": data["id"], "year": data["year"], "start_month": data["start_month"],
                     "printer": template["printer"]["id"], "template": str(data["template"]),
                     "size": data["size"]},
            spec={"format": spec["format"], "file_count": len(spec["pages"]),
                  "canvas_px": spec["canvas_px"], "dpi": spec["dpi"]},
            warnings=warnings, readiness_gaps=gaps,
            next_action="resolve_readiness" if warnings or gaps else "build_and_review",
        )
        if include_span:
            report["date_span"] = span
    except Problem as problem:
        report["errors"] = problem.items
    except Exception:
        # Keep debugging details off machine-readable stdout.
        report.update(status="internal_error", errors=["Unexpected check failure; see stderr."],
                      next_action="inspect_error")
        traceback.print_exc(file=sys.stderr)
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def build_json(args):
    """Report the result of one explicit build, not a review or approval."""
    report = {
        "schema_version": 1, "command": "build", "status": "error", "ok": False,
        "project": None, "artifact": None, "warnings": None, "readiness_gaps": None,
        "errors": [], "review_checked": False, "package_status": "not_checked",
    }
    try:
        data, template, spec, base = setfile.load_set(args.file, args.year, args.start_month)
        folder, manifest = build.build(data, template, spec, base)
        # Use the result just returned, not latest or any second filesystem scan.
        relative = folder.relative_to(ROOT).as_posix()
        report.update(
            status="ok", ok=True,
            project={"id": manifest["id"], "year": manifest["year"],
                     "start_month": manifest["start_month"], "printer": manifest["printer"],
                     "template": str(manifest["template"]), "size": manifest["size"]},
            artifact={"folder": relative, "manifest": relative + "/manifest.json",
                      "files_dir": relative + "/files",
                      "contact": relative + "/preview/contact.png",
                      "contact_guides": relative + "/preview/contact-guides.png",
                      "digest": manifest["hash"], "file_count": len(manifest["files"])},
            warnings=manifest["warnings"], readiness_gaps=manifest["not_ready"],
        )
    except Problem as problem:
        report["errors"] = problem.items
    except Exception:
        # This reports a failure, not rollback of possible build side effects.
        report.update(status="internal_error", errors=["Unexpected build failure; see stderr."])
        traceback.print_exc(file=sys.stderr)
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def write_blank_review(folder, manifest):
    """The existing explicit review action creates (or resets) a blank sheet."""
    sheet = folder / "review-blank.json"
    sheet.write_text(json.dumps(review.blank(manifest), indent=1))
    return sheet


def review_json(args):
    """Return the exact new blank-sheet handoff, not a review judgment."""
    report = {
        "schema_version": 1, "command": "review", "status": "error", "ok": False,
        "project": None, "artifact": None, "review_sheet": None,
        "warnings": None, "readiness_gaps": None, "errors": [],
        "review_checked": False, "package_status": "not_checked",
    }
    try:
        data, template, spec, base = setfile.load_set(args.file, args.year, args.start_month)
        folder, manifest = build.build(data, template, spec, base)
        sheet = write_blank_review(folder, manifest)
        # Success describes this completed write and returned artifact only.
        relative = folder.relative_to(ROOT).as_posix()
        report.update(
            status="ok", ok=True,
            project={"id": manifest["id"], "year": manifest["year"],
                     "start_month": manifest["start_month"], "printer": manifest["printer"],
                     "template": str(manifest["template"]), "size": manifest["size"]},
            artifact={"folder": relative, "manifest": relative + "/manifest.json",
                      "files_dir": relative + "/files",
                      "contact": relative + "/preview/contact.png",
                      "contact_guides": relative + "/preview/contact-guides.png",
                      "digest": manifest["hash"], "file_count": len(manifest["files"])},
            review_sheet={"path": sheet.relative_to(ROOT).as_posix(),
                          "digest": manifest["hash"], "state": "blank"},
            warnings=manifest["warnings"], readiness_gaps=manifest["not_ready"],
        )
    except Problem as problem:
        report["errors"] = problem.items
    except Exception:
        # A reporting or sheet-write failure does not roll back a completed build.
        report.update(status="internal_error", errors=["Unexpected review failure; see stderr."])
        traceback.print_exc(file=sys.stderr)
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def _safe_verdict_findings(findings):
    """Return only known review rule messages; never return note or reviewer values."""
    fixed = {
        "review: it was written for a different build; review the current one",
        "review: reviewer must be named and differ from written_by",
        "review: date must be YYYY-MM-DD, not in the future",
        "review: the same note on every question is not a review",
        *(f"review.{key}: write what you saw" for key in review.QUESTIONS),
    }
    result = []
    for finding in findings:
        if finding in fixed:
            result.append(finding)
            continue
        # The legacy message embeds the submitted note. Only keep its known
        # question ID and the fixed failure phrase, not any submitted text.
        for key in review.QUESTIONS:
            safe = f"review.{key}: not passed"
            if finding.startswith(safe + " (") and finding.endswith(")"):
                result.append(safe)
                break
        else:
            result.append("review: unclassified finding")
    return result


def _safe_verdict_input_errors(items):
    """Structural diagnostics are fixed; sheet read errors may contain private paths."""
    fixed = {
        "review: sheet must be an object",
        "review.answers: must be an object",
        "review: date must be a real calendar date",
        *(f"review.{key}: answer must be an object" for key in review.QUESTIONS),
    }
    return [item if item in fixed else "review: cannot read submitted sheet" for item in items]


def verdict_json(args):
    """Report one explicit existing verdict, not a new review or approval."""
    report = {
        "schema_version": 1, "command": "verdict", "status": "error", "ok": False,
        "project": None, "artifact": None, "verdict": None,
        "warnings": None, "readiness_gaps": None, "findings": None, "errors": [],
        "review_checked": False, "approval": "not_checked", "package_status": "not_checked",
    }
    phase = "load"

    def internal_failure():
        # Exception messages and traces can contain submitted text or paths.
        # No complete result does not mean a completed build/write rolled back.
        report.update(status="internal_error", errors=["Unexpected verdict failure; see stderr."])
        print(f"Unexpected verdict failure during {phase}; no complete result.", file=sys.stderr)

    try:
        data, template, spec, base = setfile.load_set(args.file, args.year, args.start_month)
        phase = "build"
        folder, manifest = build.build(data, template, spec, base)
        phase = "record"
        target, bad = review.record(args.file, args.sheet, data, manifest)
        phase = "report"
        relative = folder.relative_to(ROOT).as_posix()
        findings = _safe_verdict_findings(bad)
        # The record may have a stale submitted hash. This is the digest of the
        # actual build checked by the existing record operation, not its claim.
        report.update(
            status="rejected" if bad else "ok", ok=not bad,
            project={"id": manifest["id"], "year": manifest["year"],
                     "start_month": manifest["start_month"], "printer": manifest["printer"],
                     "template": str(manifest["template"]), "size": manifest["size"]},
            artifact={"folder": relative, "manifest": relative + "/manifest.json",
                      "files_dir": relative + "/files",
                      "contact": relative + "/preview/contact.png",
                      "contact_guides": relative + "/preview/contact-guides.png",
                      "digest": manifest["hash"], "file_count": len(manifest["files"])},
            verdict={"record_path": str(target), "state": "rejected" if bad else "accepted",
                     "checked_build_digest": manifest["hash"]},
            warnings=manifest["warnings"], readiness_gaps=manifest["not_ready"],
            findings=findings, review_checked=True,
        )
    except Problem as problem:
        if phase == "record":
            report["errors"] = _safe_verdict_input_errors(problem.items)
        elif phase in ("load", "build"):
            # Existing technical Problems occur before the submitted sheet read.
            report["errors"] = problem.items
        else:
            internal_failure()
    except Exception:
        internal_failure()
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def _safe_package_errors(items, spec):
    """Keep existing known gate labels, not arbitrary Problem or review text."""
    fixed = {
        "(use --draft for a package that is clearly marked not for sale)",
        "review: nobody has reviewed this set (pcal.py review, then verdict)",
        "review: sheet must be an object",
        "review.answers: must be an object",
        "review: date must be a real calendar date",
        *(f"review.{key}: answer must be an object" for key in review.QUESTIONS),
        "research.buyer: who is it", "research.user: who is it",
        *(f"research.evidence: no '{kind}' evidence" for kind in ("use", "buyer", "counter")),
        "research.evidence: need at least two different pages",
        "research.selection: the owner has not chosen this idea",
        "set: must be a JSON object",
        "start_month: integer 1..12",
        "size: use an exact text key from the local catalog",
        "research.evidence: must be an array",
        "holidays: use a list of local holiday IDs, or [] for no holidays",
        "id: lowercase letters, digits and '-' only",
        "back: must be an object", "cover.title: text", "cover.subtitle: text",
        "back.title: text", "back.note: text",
        *(f"months[{i}].caption: text" for i in range(12)),
    }
    art_fields = ["cover.art", *(f"months[{i}].art" for i in range(12))]
    for field in art_fields:
        fixed.add(f"{field}: placeholder art")
        fixed.add(f"{field}.rights: say who made the picture and why it may be sold")
        fixed.add(f"{field}.focus: two numbers 0..1")
        fixed.add(f"{field}.file: path text")
    # A source-DPI warning may name one of the selected template's validated
    # page IDs. Keep the ID and the rule, never an arbitrary finding string.
    pages = spec.get("pages", []) if isinstance(spec, dict) else []
    pages = pages if isinstance(pages, list) else []
    positions = {page["position"] for page in pages
                 if isinstance(page, dict) and isinstance(page.get("position"), str)
                 and setfile.ID_FILE.fullmatch(page["position"])}
    result = []
    for item in items:
        if not isinstance(item, str):
            result.append("package: local check or gate failed")
        elif item in fixed:
            result.append(item)
        elif item.startswith(("review:", "review.")):
            result.extend(_safe_verdict_findings([item]))
        elif item.startswith("events: ") and item.endswith(" is not a date (MM-DD or YYYY-MM-DD)"):
            result.append("events: invalid date (MM-DD or YYYY-MM-DD)")
        elif re.fullmatch(r"events\[[0-9]+\]\.label: non-empty text", item):
            result.append(item)
        elif re.fullmatch(r"research\.evidence\[(?:0|[1-9][0-9]*)\]: must be an object", item):
            result.append(item)
        elif re.fullmatch(r"research\.evidence\[[0-9]+\]: needs https source, date, observation, limitation", item):
            result.append("research.evidence: needs https source, date, observation, limitation")
        else:
            match = re.fullmatch(r"([A-Za-z0-9_-]+): art is only [0-9]+ dpi at print size", item)
            if match is not None and match.group(1) in positions:
                result.append(f"{match.group(1)}: source artwork DPI below threshold")
            else:
                result.append("package: local check or gate failed")
    return result


def package_json(args):
    """Report only the promoted result of this explicit package invocation."""
    mode = "draft" if args.draft else "normal"
    report = {
        "schema_version": 1, "command": "package", "mode": mode,
        "status": "error", "ok": False, "project": None, "package": None,
        "warnings": None, "readiness_gaps": None, "errors": [],
        "review_checked": False, "approval": "not_checked", "package_status": "not_completed",
    }
    phase = "load"
    spec = None
    encoded = None

    def internal_failure():
        # Exception values and paths can contain private submitted review text.
        # A null receipt does not roll back a build or a promoted output.
        report.update(status="internal_error", errors=["Unexpected package failure; see stderr."])
        print(f"Unexpected package failure during {phase}; no complete result.", file=sys.stderr)

    try:
        data, template, spec, base = setfile.load_set(args.file, args.year, args.start_month)
        phase = "package"
        out, manifest = package.package(args.file, data, template, spec, base, args.draft)
        phase = "report"
        # Do not look up a same-name old out directory or build/latest after an
        # error. Use only this invocation's returned, already promoted result.
        relative = out.relative_to(ROOT).as_posix()
        completed = dict(
            report, status="ok", ok=True,
            project={"id": manifest["id"], "year": manifest["year"],
                     "start_month": manifest["start_month"], "printer": manifest["printer"],
                     "template": str(manifest["template"]), "size": manifest["size"]},
            package={"folder": relative, "manifest": relative + "/manifest.json",
                     "upload_dir": relative + "/upload",
                     "contact": relative + "/preview/contact.png",
                     "contact_guides": relative + "/preview/contact-guides.png",
                     "open": relative + "/OPEN.txt", "digest": manifest["hash"],
                     "file_count": len(manifest["files"])},
            warnings=manifest["warnings"], readiness_gaps=manifest["not_ready"],
            review_checked=not args.draft,
            package_status="draft_not_for_sale" if args.draft else "ready_for_owner_approval",
        )
        # Finish serialization before publishing success; a late reporting
        # failure still leaves the original null result.
        encoded = json.dumps(completed, ensure_ascii=True)
        report = completed
    except Problem as problem:
        if phase == "report":
            internal_failure()
        else:
            try:
                report["errors"] = _safe_package_errors(problem.items, spec)
            except Exception:
                internal_failure()
    except Exception:
        internal_failure()
    print(encoded if encoded is not None else json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def catalog_json():
    """Report only local template configuration, not live provider or project readiness."""
    report = {"schema_version": 1, "command": "catalog", "scope": "local_config",
              "status": "error", "ok": False, "entries": [], "errors": []}
    try:
        entries = setfile.catalog_entries()
        ok = all(entry["status"] == "valid" for entry in entries)
        report.update(status="ok" if ok else "error", ok=ok, entries=entries)
    except Problem as problem:
        report["errors"] = problem.items
    except Exception:
        report.update(status="internal_error", entries=None,
                      errors=["Unexpected catalog failure; see stderr."])
        traceback.print_exc(file=sys.stderr)
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def status_json(args):
    """Read historical local artifact evidence, never render or evaluate approval."""
    report = status.empty_report()
    try:
        requested_digest = getattr(args, "digest", None)
        if requested_digest is None:
            report = status.inspect(args.file, args.year, args.start_month)
        else:
            report = status.inspect(args.file, args.year, args.start_month, requested_digest=requested_digest)
    except Problem as problem:
        report["errors"] = problem.items
    except Exception:
        report.update(status="internal_error", errors=["Unexpected status failure; see stderr."])
        traceback.print_exc(file=sys.stderr)
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def review_check_json(args):
    """Inspect an explicit local sheet without building, recording or judging it."""
    report = {
        "schema_version": 1, "command": "review-check", "scope": "submitted_sheet",
        "status": "error", "ok": False, "sheet": None, "expected_digest": None,
        "sheet_digest": None, "digest_match": "not_checked", "unfilled_fields": None,
        "review_checked": False, "approval": "not_checked", "package_status": "not_checked",
        "errors": [],
    }
    try:
        report.update(review.inspect_submitted_sheet(args.sheet, args.digest))
    except Problem as problem:
        report["errors"] = problem.items
    except Exception:
        report.update(status="internal_error", errors=["Unexpected review-check failure; see stderr."])
        traceback.print_exc(file=sys.stderr)
    print(json.dumps(report, ensure_ascii=True))
    return 0 if report["ok"] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pcal.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("catalog", help="discover local printer templates and sizes").add_argument(
        "--json", action="store_true", required=True, help="emit one versioned JSON catalog")
    p = sub.add_parser("status", help="inspect historical local artifact evidence without building")
    p.add_argument("file", type=Path)
    p.add_argument("--year", type=int)
    p.add_argument("--start-month", type=int)
    p.add_argument("--digest", help="select an exact retained full lowercase SHA-256 digest instead of latest")
    p.add_argument("--json", action="store_true", required=True, help="emit one versioned JSON status report")
    p = sub.add_parser("review-check", help="inspect a local submitted review sheet without judging it")
    p.add_argument("sheet", type=Path)
    p.add_argument("--digest", required=True, help="expected full lowercase SHA-256 digest supplied by caller")
    p.add_argument("--json", action="store_true", required=True, help="emit one versioned JSON sheet report")
    new_parser = sub.add_parser("new")
    new_parser.add_argument("id")
    new_parser.add_argument("--stdout", action="store_true", help="emit a validated starter JSON without writing a file")
    new_parser.add_argument("--printer", help="explicit local printer id (with --stdout)")
    new_parser.add_argument("--template", help="explicit local template id (with --stdout)")
    new_parser.add_argument("--size", help="explicit local size (with --stdout)")
    new_parser.add_argument("--provider", help="explicit local provider id, if chosen (with --stdout)")
    for command in ("check", "build", "review", "verdict", "package"):
        p = sub.add_parser(command)
        p.add_argument("file", type=Path)
        p.add_argument("--year", type=int)
        p.add_argument("--start-month", type=int)
        if command == "check":
            check_parser = p
            p.add_argument("--json", action="store_true", help="emit one versioned JSON check report")
            p.add_argument("--date-span", action="store_true",
                           help="include informational date coverage (with --json, schema 2)")
        if command == "build":
            p.add_argument("--json", action="store_true", help="emit one versioned JSON build result")
        if command == "review":
            p.add_argument("--json", action="store_true", help="emit one versioned blank review result")
        if command == "verdict":
            p.add_argument("sheet", type=Path)
            p.add_argument("--json", action="store_true", help="emit one versioned verdict result")
        if command == "package":
            p.add_argument("--draft", action="store_true", help="skip sale gates and mark the package not for sale")
            p.add_argument("--json", action="store_true", help="emit one versioned package result")
    args = parser.parse_args(argv)
    if args.command == "catalog":
        return catalog_json()
    if args.command == "status":
        return status_json(args)
    if args.command == "review-check":
        return review_check_json(args)
    if args.command == "check":
        if args.date_span and not args.json:
            check_parser.error("--date-span requires --json")
        if args.json:
            return check_json(args)
    if args.command == "build" and args.json:
        return build_json(args)
    if args.command == "review" and args.json:
        return review_json(args)
    if args.command == "verdict" and args.json:
        return verdict_json(args)
    if args.command == "package" and args.json:
        return package_json(args)
    try:
        if args.command == "new":
            selectors = (args.printer, args.template, args.size)
            if args.stdout:
                if any(value is None for value in selectors):
                    new_parser.error("--stdout requires --printer, --template and --size")
                data = explicit_starter(args.id, *selectors, args.provider)
                print(json.dumps(data, ensure_ascii=True))
                return 0
            if any(value is not None for value in (*selectors, args.provider)):
                new_parser.error("--printer, --template, --size and --provider require --stdout")
            path = ROOT / "sets" / f"{args.id}.json"
            if setfile.ID.fullmatch(args.id) is None or path.exists():
                raise Problem("new: need an unused id of lowercase letters, digits and '-'")
            path.write_text(json.dumps(starter(args.id), indent=1))
            print(path)
            return 0
        data, template, spec, base = setfile.load_set(args.file, args.year, args.start_month)
        if args.command == "check":
            build.check(data)
            warnings = build.check_layout(data, spec, base)
            print(f"OK: {data['id']}, {len(spec['pages'])} files at {spec['canvas_px'][0]}x{spec['canvas_px'][1]} px")
            for warning in warnings:
                print(f"  warning: {warning}")
            for gap in build.readiness(data):
                print(f"  before package: {gap}")
        elif args.command == "package":
            out, manifest = package.package(args.file, data, template, spec, base, args.draft)
            print(f"Packaged {len(manifest['files'])} files: {out}")
        else:
            folder, manifest = build.build(data, template, spec, base)
            if args.command == "build":
                print(f"Built {len(manifest['files'])} files: {folder}")
                print(f"Preview: {folder / 'preview' / 'contact.png'}")
                for warning in manifest["warnings"]:
                    print(f"  warning: {warning}")
            elif args.command == "review":
                sheet = write_blank_review(folder, manifest)
                print(f"Look at {folder / 'preview'} and {folder / 'files'}; fill in {sheet}")
            else:
                target, bad = review.record(args.file, args.sheet, data, manifest)
                if bad:
                    raise Problem(bad + [f"(verdict saved to {target})"])
                print(f"Accepted: {target}")
        return 0
    except Problem as problem:
        for item in problem.items:
            print(f"ERROR: {item}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
