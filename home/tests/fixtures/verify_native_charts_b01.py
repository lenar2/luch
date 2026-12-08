"""Standalone B01 structural witness (not a product-route test).
Run in a fresh scratch directory with this script, presentation_pptx.py from
this branch, workbook_xlsx.py blob 93806e6c9b17661d961e9a2abb2d10fe5500be80,
and original.py from 88af0637600251aa55d42c73d3543932f442d539 at
home/business-workspace/office/presentation_pptx.py blob
f338133c9aac27581837594aaed4c47c433a9d70. Run python3 -B verify_native_charts_b01.py.
It writes initial.pptx and revised.pptx in the scratch directory.
"""

from io import BytesIO
from pathlib import Path
import copy, json, hashlib, zipfile, xml.etree.ElementTree as ET
import presentation_pptx as new, original as old
C="{http://schemas.openxmlformats.org/drawingml/2006/chart}"
P="{http://schemas.openxmlformats.org/presentationml/2006/main}"
S="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
def shape(t): return {"kind":"text","x":60,"y":50,"w":880,"h":120,"text":t,"size":30,"color":"143C43"}
def chart(kind,series,fmt="general"): return {"kind":"chart","x":80,"y":200,"w":840,"h":650,"chart_type":kind,"categories":["Jan","Feb","Mar"],"series":series,"number_format":fmt}
def s(n,v): return {"name":n,"values":v}
def spec(march):
    rev=[100,120,march];cost=[80,90,105]
    return {"slides":[{"shapes":[shape("Cedar SaaS · Quarterly business review")]},{"shapes":[shape(f"Revenue {sum(rev)}k USD | Operating profit {sum(rev)-sum(cost)}k USD")]},{"shapes":[shape("Monthly revenue and expenses · USD thousands"),chart("column",[s("Revenue",rev),s("Expenses",cost)])]},{"shapes":[shape("Operating margin trend"),chart("line",[s("Operating margin",[(a-b)/a for a,b in zip(rev,cost)])],"percent")]},{"shapes":[shape("Customers: 400 / 450 / 500"),chart("line",[s("Customers",[400,450,500])])]},{"shapes":[shape("Decision: review revenue concentration before increasing recurring spend.")]}]}
def parts(art):
    with zipfile.ZipFile(BytesIO(art.data)) as z:
        assert z.testzip() is None
        return {p:z.read(p) for p in z.namelist()}
oldspec={"slides":[{"shapes":[shape("Legacy: Cyrillic Привет & literal _x0041_")]}]}
assert old.create_pptx(oldspec).data==new.create_pptx(oldspec).data
orig=spec(150); updated=spec(160)
a=new.create_pptx(orig); retained=orig
for i in [1,2,3]:
    retained,b=new.edit_slide(retained,i,updated["slides"][i])
assert retained==updated
before,after=parts(a),parts(b)
assert before.keys()==after.keys()
assert all(before[p]==after[p] for p in before if not any(k in p for k in ("slide2.xml","chart3_3","chart4_3")))
for art, ps, value in [(a,before,150),(b,after,160)]:
    for p,data in ps.items():
        if p.endswith((".xml",".rels")): ET.fromstring(data)
    for n in (3,4,5):
        root=ET.fromstring(ps[f"ppt/slides/slide{n}.xml"])
        assert len(root.findall(".//"+P+"graphicFrame"))==1
        name=f"chart{n}_3"
        root=ET.fromstring(ps[f"ppt/charts/{name}.xml"])
        vals=[[float(v.text) for v in ser.findall("./"+C+"val/"+C+"numRef/"+C+"numCache/"+C+"pt/"+C+"v")] for ser in root.findall(".//"+C+"ser")]
        with zipfile.ZipFile(BytesIO(ps[f"ppt/embeddings/{name}.xlsx"])) as z:
            assert z.testzip() is None
            sheet=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
            data={c.attrib["r"]:c.findtext(S+"v") for c in sheet.findall(".//"+S+"c")}
        if n==3: assert vals==[[100,120,value],[80,90,105]] and float(data["B4"])==value
        if n==4: assert abs(vals[0][-1]-(value-105)/value)<1e-12 and float(data["B4"])==vals[0][-1]
        if n==5: assert vals==[[400,450,500]]
    assert len(art.data)<new.MAX_BYTES
bad=copy.deepcopy(orig);bad["slides"][2]["shapes"][1]["series"][0]["values"]=[1,2,float("nan")]
try: new.create_pptx(bad)
except ValueError: pass
else: raise AssertionError("nonfinite accepted")
bad=copy.deepcopy(orig);bad["slides"][2]["shapes"][1]["series"][0]["values"]=[1,2]
try: new.create_pptx(bad)
except ValueError: pass
else: raise AssertionError("length mismatch accepted")
Path("initial.pptx").write_bytes(a.data);Path("revised.pptx").write_bytes(b.data)
print(json.dumps({"legacy_byte_identical":True,"native_charts":3,"embedded_xlsx":3,"slides":6,"revised_revenue":160,"unchanged_slide_1_5_6_and_chart_5":True,"invalid_data_rejected":2,"initial_sha256":a.sha256,"revised_sha256":b.sha256,"bytes":len(b.data),"source_blob":hashlib.sha1(f"blob {len(Path('presentation_pptx.py').read_bytes())}\0".encode()+Path("presentation_pptx.py").read_bytes()).hexdigest()}))
