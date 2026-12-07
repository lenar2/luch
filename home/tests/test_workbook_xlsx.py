import base64
import hashlib
import unittest
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from app.workbook_xlsx import create_xlsx, edit_row, WorkbookError, NS

def c(t, v, fmt=None):
    return {"type":t,"value":v, **({"format":fmt} if fmt else {})}

def fixture():
    return {"sheets":[{"name":"Sales","rows":[
        [c("text","Item"),c("text","Amount"),c("text","Date")],
        [c("text","=HYPERLINK(\"https://example.com\")"),c("number",12.5,"RUB"),c("date","2026-12-07")],
        [c("text"," _x0041_ "),c("number",7.5,"RUB"),c("boolean",True)],
        [None,c("formula","=SUM(B2:B3)","RUB"),c("formula","=B2*2")]]},
        {"name":"Notes","rows":[[c("text","keep & <this>")]]}]}

def unpack(a):
    with ZipFile(BytesIO(a.data)) as z:
        assert z.testzip() is None
        return {name:z.read(name) for name in z.namelist()}

def cell(files, ref):
    root = ET.fromstring(files["xl/worksheets/sheet1.xml"])
    return root.find(".//{%s}c[@r='%s']"%(NS,ref))

class TestWorkbook(unittest.TestCase):
    def test_artifact(self):
        a = create_xlsx(fixture())
        self.assertEqual(a.name,"workbook.xlsx")
        self.assertEqual(hashlib.sha256(a.data).hexdigest(),a.sha256)
        f = unpack(a)
        self.assertEqual(len(f),7)
        for xml in f.values():
            ET.fromstring(xml)
        self.assertEqual(cell(f,"B4").findtext("{%s}f"%NS),"SUM(B2:B3)")
        self.assertEqual(cell(f,"C4").findtext("{%s}f"%NS),"B2*2")
        self.assertEqual(cell(f,"B2").attrib["s"],"5")
        self.assertEqual(cell(f,"B2").findtext("{%s}v"%NS),"12.5")
        self.assertEqual(cell(f,"C2").attrib["s"],"4")
        self.assertEqual(cell(f,"C3").attrib["t"],"b")
    def test_literal_not_formula(self):
        f=unpack(create_xlsx(fixture()))
        x=cell(f,"A2")
        self.assertEqual(x.attrib["t"],"inlineStr")
        self.assertIsNone(x.find("{%s}f"%NS))
        self.assertTrue(x.findtext(".//{%s}t"%NS).startswith("=HYPERLINK"))
        self.assertEqual(cell(f,"A3").findtext(".//{%s}t"%NS)," _x005F_x0041_ ")
    def test_edit_preserves_other_sheet(self):
        s=fixture()
        before=unpack(create_xlsx(s))
        e=edit_row(s,"Sales",2,[c("text","Changed"),c("number",99,"RUB"),c("date","2026-12-08")])
        after=unpack(create_xlsx(e))
        self.assertEqual(before["xl/worksheets/sheet2.xml"],after["xl/worksheets/sheet2.xml"])
        self.assertEqual(cell(after,"B2").findtext("{%s}v"%NS),"99")
        self.assertEqual(cell(after,"B4").findtext("{%s}f"%NS),"SUM(B2:B3)")
        self.assertEqual(s["sheets"][0]["rows"][1][1]["value"],12.5)
    def test_formulas_reject(self):
        for v in ["=HYPERLINK(\"x\")","=[Book]A1","=Sheet2!A1","=WEBSERVICE(A1)","=SUM(A1:A1001)","=ZZ1","=1+","=A1;B1"]:
            with self.subTest(v=v), self.assertRaises(WorkbookError):
                create_xlsx({"sheets":[{"name":"A","rows":[[c("formula",v)]]}]})
    def test_invalid_cells(self):
        for v in [c("number",True),c("number",float("nan")),c("number",10**999),c("date","2026-02-30"),c("date","1900-02-28"),c("text","\x00"),c("text","a","RUB"),{"type":"text","value":"a","other":1}]:
            with self.subTest(v=repr(v)[:70]), self.assertRaises(WorkbookError):
                create_xlsx({"sheets":[{"name":"A","rows":[[v]]}]})
    def test_invalid_sheets_and_limits(self):
        for sheets in [[],[{"name":"A/B","rows":[]}],[{"name":"A","rows":[]},{"name":"a","rows":[]}],[{"name":"A","rows":[[None]*65]}],[{"name":"A","rows":[[]]*1001}]]:
            with self.subTest(), self.assertRaises(WorkbookError):
                create_xlsx({"sheets":sheets})
    def test_edit_errors(self):
        for n,r in [("Unknown",1),("Sales",0),("Sales",True),("Sales",5)]:
            with self.subTest(),self.assertRaises(WorkbookError):
                edit_row(fixture(),n,r,[])
    def test_text_line_endings_roundtrip(self):
        vals = ["A\rB", "A\r\nB", "A\nB", "A\tB", " =1", "Привет & <😀>", "_x000D_"]
        spec = {"sheets":[{"name":"Data","rows":[[c("text",v)] for v in vals]},
                          {"name":"Keep","rows":[[c("number",42),c("formula","=A1*2")]]}]}
        f = unpack(create_xlsx(spec))
        root = ET.fromstring(f["xl/worksheets/sheet1.xml"])
        actual = [x.text for x in root.findall(".//{%s}t"%NS)]
        self.assertEqual(actual,vals[:-1]+["_x005F_x000D_"])
        self.assertIn(b"&#13;",f["xl/worksheets/sheet1.xml"])
        edited = unpack(create_xlsx(edit_row(spec,"Data",1,[c("text","C\rD")])))
        self.assertEqual(f["xl/worksheets/sheet2.xml"],edited["xl/worksheets/sheet2.xml"])
        self.assertEqual(cell(edited,"A1").findtext(".//{%s}t"%NS),"C\rD")
    def test_no_external_parts(self):
        f=unpack(create_xlsx(fixture()))
        self.assertFalse(any("externalLink" in name or "vba" in name for name in f))
        self.assertNotIn(b"TargetMode",f["xl/_rels/workbook.xml.rels"])
        self.assertIn(b'fullCalcOnLoad="1"',f["xl/workbook.xml"])

if __name__=="__main__":
    unittest.main()
