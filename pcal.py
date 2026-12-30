#!/usr/bin/env python3
"""Print-on-demand calendar files: new, check, build, review, verdict, package."""
import argparse
import json
import sys
from pathlib import Path

from printcal import ROOT, Problem, build, package, review, setfile

STARTER_PALETTE = {"placeholder": "hills"}


def starter(set_id):
    return {"id": set_id, "title": "Untitled Calendar", "template": "1368", "size": "11x8.5", "provider": "99",
            "year": 2027, "start_month": 1, "week_start": "sunday", "holidays": ["us"], "events": [],
            "written_by": "", "cover": {"title": "Untitled Calendar", "subtitle": "", "art": STARTER_PALETTE},
            "months": [{"art": STARTER_PALETTE, "caption": ""} for _ in range(12)], "back": {},
            "research": {"buyer": "", "user": "", "evidence": [], "selection": None}}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="pcal.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("new").add_argument("id")
    for command in ("check", "build", "review", "verdict", "package"):
        p = sub.add_parser(command)
        p.add_argument("file", type=Path)
        p.add_argument("--year", type=int)
        p.add_argument("--start-month", type=int)
        if command == "verdict":
            p.add_argument("sheet", type=Path)
        if command == "package":
            p.add_argument("--draft", action="store_true", help="skip sale gates and mark the package not for sale")
    args = parser.parse_args(argv)
    try:
        if args.command == "new":
            path = ROOT / "sets" / f"{args.id}.json"
            if not setfile.ID.match(args.id) or path.exists():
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
                sheet = folder / "review-blank.json"
                sheet.write_text(json.dumps(review.blank(manifest), indent=1))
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
