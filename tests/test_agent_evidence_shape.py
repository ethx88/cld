"""Evidence shape is separate from evidence content and approval."""
import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pcal
from printcal import ROOT, Problem, art, build, package, review, setfile

ARRAY = "research.evidence: must be an array"
GENERIC = "package: local check or gate failed"
def row(i): return f"research.evidence[{i}]: must be an object"

THEME = {"paper":"#FBF8F2","ink":"#22262B","accent":"#2F5D50","rule":"#8C918C","holiday":"#8A3B12"}
def research(value): return {"buyer":"","user":"","selection":None,"evidence":value}

class AgentEvidenceShape(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "set.json"
        self.record = self.path.with_suffix(".review.json")
        self.sheet = self.root / "sheet.json"
        self.record.write_bytes(b"synthetic prior verdict")
        self.sheet.write_bytes(b"synthetic completed sheet")
        self.raw = json.loads((ROOT / "sets/dreamship-desk-2027.json").read_text())
        self.raw.update(id="qa-evidence-shape", holidays=[], events=[])
        self.raw["cover"].update(title="Hills", subtitle="2027")

    def save(self, raw):
        self.path.write_text(json.dumps(raw, ensure_ascii=True))
        return self.path.read_bytes()

    def problem(self, raw, expected):
        before = self.save(raw)
        with self.assertRaises(Problem) as cm:
            setfile.load_set(self.path)
        self.assertEqual(cm.exception.items, expected)
        self.assertEqual(self.path.read_bytes(), before)

    def test_array_and_all_row_shapes_without_echo(self):
        for value in (None, False, True, 0, 7, 1.5, "QA_PRIVATE_VALUE", {"private":"QA_PRIVATE_VALUE"}):
            self.problem({**self.raw, "research":research(value)}, [ARRAY])
        for value in (None, False, 7, 0.5, "QA_PRIVATE_VALUE", []):
            self.problem({**self.raw, "research":research([value])}, [row(0)])
        self.problem({**self.raw, "research":research([{}, None, "QA_PRIVATE_VALUE", {}, False])},
                     [row(1), row(2), row(4)])

    def test_earlier_findings_and_other_content_failures_preserved(self):
        raw = {**self.raw, "research":research(None)}
        for key, value, finding in (("id", False, "id: lowercase letters, digits and '-' only"),
                                    ("start_month", True, "start_month: integer 1..12"),
                                    ("size", [], "size: use an exact text key from the local catalog"),
                                    ("holidays", None, "holidays: use a list of local holiday IDs, or [] for no holidays"),
                                    ("events", [{"date":"2027-02-29","label":"QA"}], "events: '2027-02-29' is not a date (MM-DD or YYYY-MM-DD)")):
            self.problem({**raw, key:value}, [finding])
        bad_text = copy.deepcopy(raw)
        bad_text["cover"]["subtitle"] = []
        self.problem(bad_text, ["cover.subtitle: text"])
        for value, error in (("QA outside research shape", AttributeError),
                             (research([{"source":[],"kind":"use"}]), TypeError),
                             ({**research([]),"selection":[{}]}, AttributeError)):
            before = self.save({**self.raw,"research":value})
            loaded = setfile.load_set(self.path)[0]
            self.assertEqual(loaded["research"], value)
            with self.assertRaises(error):
                build.readiness(loaded)
            self.assertEqual(self.path.read_bytes(), before)

    def test_legacy_empty_incomplete_and_ordered_rows_keep_digest_and_readiness(self):
        omitted=copy.deepcopy(self.raw)
        omitted.pop("research")
        empty_gap = ["research.buyer: who is it","research.user: who is it",
            *(f"research.evidence: no '{kind}' evidence" for kind in ("use","buyer","counter")),
            "research.evidence: need at least two different pages",
            "research.selection: the owner has not chosen this idea","cover.art: placeholder art",
            *(f"months[{i}].art: placeholder art" for i in range(12))]
        empties = (omitted, *({**self.raw,"research":value} for value in
                   (None, False, 0, "", [], {}, {"buyer":"","user":"","selection":None},
                    research([]),research(""),research({}))))
        marker={"cover.png":hashlib.sha256(b"opaque synthetic face").hexdigest()}
        digests=[]
        for raw in empties:
            before=self.save(raw)
            data=setfile.load_set(self.path)[0]
            expected={**raw,"theme":THEME}
            self.assertEqual(json.dumps(data,sort_keys=True),json.dumps(expected,sort_keys=True))
            got=hashlib.sha256(json.dumps([marker,data],sort_keys=True).encode()).hexdigest()
            self.assertEqual(got,hashlib.sha256(json.dumps([marker,expected],sort_keys=True).encode()).hexdigest())
            digests.append(got)
            self.assertEqual(build.readiness(data),empty_gap)
            self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(len(set(digests)),len(empties))
        rows=[{"kind":"counter"}, {}, {"kind":"use"}, {"kind":"counter"}]
        raw={**self.raw,"research":research(rows)}
        before=self.save(raw);data=setfile.load_set(self.path)[0]
        self.assertEqual(data["research"]["evidence"],rows)
        gaps=build.readiness(data)
        self.assertIn("research.evidence: no 'buyer' evidence",gaps)
        self.assertNotIn("research.evidence: no 'counter' evidence",gaps)
        self.assertEqual([x for x in gaps if "needs https" in x],
                         [f"research.evidence[{i}]: needs https source, date, observation, limitation" for i in range(4)])
        self.assertEqual(self.path.read_bytes(),before)

    def test_parser_action_boundaries_and_safe_canonical_package_labels(self):
        actions=((build,"check"),(build,"check_layout"),(build,"readiness"),(art,"picture"),
                 (build,"build"),(package,"package"),(review,"record"),(pcal,"write_blank_review"))
        for value, findings in ((None,[ARRAY]),([{},None,"QA_PRIVATE_VALUE",False],[row(1),row(2),row(3)])):
            before=self.save({**self.raw,"research":research(value)})
            for cmd,opts in (("check",[]),("check",["--date-span"]),("build",[]),("review",[]),
                             ("verdict",[str(self.sheet)]),("package",[]),("package",["--draft"])):
                for machine in (False,True):
                    if not machine and opts==["--date-span"]: continue
                    argv=[cmd,str(self.path),*opts]+(["--json"] if machine else [])
                    out,err=io.StringIO(),io.StringIO()
                    with self.subTest(argv=argv),contextlib.ExitStack() as stack:
                        spies=[stack.enter_context(mock.patch.object(o,m,side_effect=AssertionError("no action"))) for o,m in actions]
                        stack.enter_context(contextlib.redirect_stdout(out));stack.enter_context(contextlib.redirect_stderr(err))
                        self.assertEqual(pcal.main(argv),1)
                        for spy in spies:spy.assert_not_called()
                    if machine:
                        text=out.getvalue();self.assertTrue(text.isascii() and text.count("\n")==1)
                        r=json.loads(text)
                        self.assertEqual((r["status"],r["ok"],r["errors"],err.getvalue()),("error",False,findings,""))
                        self.assertIsNone(r["project"]);self.assertIs(r["review_checked"],False)
                        for k in ("artifact","review_sheet","verdict","package","date_span"):
                            if k in r:self.assertIsNone(r[k])
                        self.assertNotIn("QA_PRIVATE_VALUE",text)
                    else:self.assertEqual((out.getvalue(),err.getvalue()),("", "".join("ERROR: "+v+"\n" for v in findings)))
            self.assertEqual(self.path.read_bytes(),before)
        ok=[ARRAY,row(0),row(123)]
        bad=[ARRAY+" QA_PRIVATE_VALUE",row(1)+"\n",row(-1),row("00"),row("١"),"research.evidence[1]: QA_PRIVATE_VALUE"]
        self.assertEqual(pcal._safe_package_errors(ok+bad,None),ok+[GENERIC]*len(bad))
        self.assertEqual(self.record.read_bytes(),b"synthetic prior verdict")
        self.assertEqual(self.sheet.read_bytes(),b"synthetic completed sheet")
        self.assertEqual(set(self.root.iterdir()),{self.path,self.record,self.sheet})
