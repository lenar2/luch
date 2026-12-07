import io
import posixpath
import unittest
from unittest.mock import patch
from app import presentation_pptx as pptx
from hashlib import sha256
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from app.presentation_pptx import create_pptx, edit_slide, A, P, PR, MAX_BYTES

def slide(text):
    return {"shapes":[{"kind":"text","x":50,"y":50,"w":900,"h":200,"text":text,"size":32},
                      {"kind":"rect","x":50,"y":300,"w":400,"h":200,"fill":"DCE6F2","text":"Editable"}]}

class Tests(unittest.TestCase):
    def setUp(self):
        self.spec={"slides":[slide("Привет 😃 & < >"),slide("Second\nline"),slide("_x000D_")]}
        self.art=create_pptx(self.spec)

    def test_package(self):
        self.assertEqual(self.art.sha256,sha256(self.art.data).hexdigest())
        self.assertLessEqual(len(self.art.data),MAX_BYTES)
        with ZipFile(io.BytesIO(self.art.data)) as z:
            self.assertIsNone(z.testzip())
            names=set(z.namelist())
            for path in names:
                root=ET.fromstring(z.read(path))
                if path.endswith(".rels"):
                    base=posixpath.dirname(posixpath.dirname(path))
                    for r in root:
                        self.assertIn(posixpath.normpath(posixpath.join(base,r.attrib["Target"])),names)

    def test_editable_unicode(self):
        with ZipFile(io.BytesIO(self.art.data)) as z:
            root=ET.fromstring(z.read("ppt/slides/slide1.xml"))
            self.assertEqual(len(root.findall(".//{"+P+"}sp")),2)
            self.assertEqual([x.text for x in root.findall(".//{"+A+"}t")],["Привет 😃 & < >","Editable"])
            self.assertEqual([x.text for x in ET.fromstring(z.read("ppt/slides/slide2.xml")).findall(".//{"+A+"}t")],["Second","line","Editable"])

    def test_edit_only_selected(self):
        updated,artifact=edit_slide(self.spec,1,slide("Revised"))
        self.assertEqual(self.spec["slides"][1]["shapes"][0]["text"],"Second\nline")
        self.assertEqual(updated["slides"][1]["shapes"][0]["text"],"Revised")
        with ZipFile(io.BytesIO(self.art.data)) as a, ZipFile(io.BytesIO(artifact.data)) as b:
            self.assertEqual(a.namelist(),b.namelist())
            self.assertEqual([n for n in a.namelist() if a.read(n)!=b.read(n)],["ppt/slides/slide2.xml"])
        self.assertNotEqual(self.art.sha256,artifact.sha256)

    def test_invalid(self):
        for bad in [{"slides":[]},{"slides":[slide("bad\rtext")]},{"slides":[slide("bad\x00")]},{"slides":[{"shapes":[{"kind":"image"}]}]},{"slides":[{"shapes":[{"kind":"text","x":900,"y":0,"w":200,"h":5}]}]}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                create_pptx(bad)
        with self.assertRaises(ValueError):
            edit_slide(self.spec,-1,slide("bad"))

    def test_aggregate_xml_rejects_before_remaining_shapes(self):
        shape={"kind":"text","x":10,"y":10,"w":800,"h":400,"text":"\n"*40}
        spec={"slides":[{"shapes":[shape]*4} for _ in range(3)]}
        # Reduced test budget; production limits unchanged.
        with patch.object(pptx,"MAX_BYTES",2500), patch.object(pptx,"_shape",wraps=pptx._shape) as emitted:
            with self.assertRaises(ValueError):
                create_pptx(spec)
            self.assertEqual(emitted.call_count,3)

    def test_aggregate_xml_budget_spans_slides(self):
        shape={"kind":"text","x":10,"y":10,"w":800,"h":400,"text":"\n"*40}
        spec={"slides":[{"shapes":[shape]} for _ in range(5)]}
        with patch.object(pptx,"MAX_BYTES",2500), patch.object(pptx,"_shape",wraps=pptx._shape) as emitted:
            with self.assertRaises(ValueError):
                create_pptx(spec)
            # Even the third slide wrapper no longer fits.
            self.assertEqual(emitted.call_count,2)

    def test_repeat_and_literal(self):
        self.assertEqual(self.art.data,create_pptx(self.spec).data)
        with ZipFile(io.BytesIO(self.art.data)) as z:
            self.assertIn(b"_x005F_x000D_",z.read("ppt/slides/slide3.xml"))

if __name__=="__main__":
    unittest.main()
