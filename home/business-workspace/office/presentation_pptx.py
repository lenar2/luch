"""F224: bounded editable PPTX from caller-owned typed slides; no I/O or grants."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from xml.sax.saxutils import escape
import re
import copy
import math

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
WIDTH, HEIGHT = 12192000, 6858000
MAX_BYTES = 2 * 1024 * 1024
MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
NS = f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"'
GROUP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
MAP = 'bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"'
OVERRIDE = '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'


@dataclass(frozen=True)
class PresentationArtifact:
    data: bytes
    sha256: str
    mime: str = MIME


def _require(ok):
    if not ok:
        raise ValueError("invalid presentation specification")


def _int(value, lo, hi):
    _require(type(value) is int and lo <= value <= hi)
    return value


def _color(value):
    _require(isinstance(value, str) and re.fullmatch(r"[0-9A-Fa-f]{6}", value) is not None)
    return value.upper()


def _text(value):
    _require(isinstance(value, str) and len(value) <= 4000)
    _require(all(c == "\n" or c == "\t" or 32 <= ord(c) <= 0xD7FF or
                 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF for c in value))
    # OOXML escape-looking sequences must be literal, not decoded as controls.
    return escape(re.sub(r"_(?=x[0-9a-fA-F]{4}_)", "_x005F_", value))


def _shape(s, i):
    _require(isinstance(s, dict) and set(s) <= {"kind","x","y","w","h","text","size","color","fill"})
    kind = s.get("kind")
    _require(kind in ("text","rect"))
    # Positions and sizes are integers in thousandths of the slide.
    x, y = _int(s.get("x"),0,999), _int(s.get("y"),0,999)
    w, h = _int(s.get("w"),1,1000), _int(s.get("h"),1,1000)
    _require(x+w <= 1000 and y+h <= 1000)
    raw = s.get("text","")
    value = _text(raw)
    size = _int(s.get("size",24),8,72)*100
    color = _color(s.get("color","20252B"))
    fill = s.get("fill")
    _require(kind != "text" or fill is None)
    f = '<a:noFill/>' if fill is None else f'<a:solidFill><a:srgbClr val="{_color(fill)}"/></a:solidFill>'
    paragraphs = ''.join(f'<a:p><a:r><a:rPr lang="en-US" sz="{size}"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:latin typeface="Arial"/></a:rPr><a:t xml:space="preserve">{line}</a:t></a:r><a:endParaRPr lang="en-US" sz="{size}"/></a:p>' for line in value.split("\n"))
    box = ' txBox="1"' if kind == "text" else ''
    return f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Shape {i}"/><p:cNvSpPr{box}/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x*WIDTH//1000}" y="{y*HEIGHT//1000}"/><a:ext cx="{w*WIDTH//1000}" cy="{h*HEIGHT//1000}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{f}<a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"/><a:lstStyle/>{paragraphs}</p:txBody></p:sp>'


C = "http://schemas.openxmlformats.org/drawingml/2006/chart"

def _native_chart(s, i, slide_num, rel_id):
    """Native Office chart with its own stable embedded XLSX; no external links."""
    _require(set(s) <= {"kind","x","y","w","h","chart_type","categories","series","number_format"})
    kind = s.get("chart_type")
    _require(kind in ("column","line"))
    fmt = s.get("number_format","general")
    _require(fmt in ("general","percent"))
    x,y = _int(s.get("x"),0,999),_int(s.get("y"),0,999)
    width,height = _int(s.get("w"),1,1000),_int(s.get("h"),1,1000)
    _require(x+width<=1000 and y+height<=1000)
    cats,series = s.get("categories"),s.get("series")
    _require(isinstance(cats,list) and 1<=len(cats)<=24)
    _require(all(isinstance(v,str) and 1<=len(v)<=200 for v in cats))
    for v in cats: _text(v)
    _require(isinstance(series,list) and 1<=len(series)<=4)
    for ser in series:
        _require(isinstance(ser,dict) and {"name","values"}<=set(ser)<={"name","values","color"})
        name,values=ser["name"],ser["values"]
        _require(isinstance(name,str) and 1<=len(name)<=200)
        _text(name)
        _require(isinstance(values,list) and len(values)==len(cats))
        _require(all(type(v) in (int,float) and abs(v)<=1e15 and math.isfinite(v) for v in values))
        if "color" in ser: _color(ser["color"])
    if __package__:
        from .workbook_xlsx import create_xlsx
    else:
        from workbook_xlsx import create_xlsx
    def cell(v): return {"type":"text" if isinstance(v,str) else "number","value":v}
    rows=[[cell("Category")]+[cell(v["name"]) for v in series]]
    for j,cat in enumerate(cats):
        rows.append([cell(cat)]+[cell(ser["values"][j]) for ser in series])
    book=create_xlsx({"sheets":[{"name":"ChartData","rows":rows}]}).data
    stable=BytesIO()
    with ZipFile(BytesIO(book)) as old, ZipFile(stable,"w") as new:
        for entry in old.namelist():
            zi=ZipInfo(entry); zi.compress_type=ZIP_DEFLATED
            new.writestr(zi,old.read(entry))
    book=stable.getvalue()
    code="0.0%" if fmt=="percent" else "General"
    def cache(values,num=False):
        tag="numCache" if num else "strCache"
        style=f"<c:formatCode>{code}</c:formatCode>" if num else ""
        pts="".join(f'<c:pt idx="{j}"><c:v>{str(v) if num else _text(v)}</c:v></c:pt>' for j,v in enumerate(values))
        return f'<c:{tag}>{style}<c:ptCount val="{len(values)}"/>{pts}</c:{tag}>'
    def ref(formula,values,num=False):
        tag="numRef" if num else "strRef"
        return f'<c:{tag}><c:f>{formula}</c:f>{cache(values,num)}</c:{tag}>'
    colors=("3568AE","398579","B45D38","6E5B9B")
    series_xml=[]
    for j,ser in enumerate(series):
        col=chr(66+j)
        color=_color(ser.get("color",colors[j]))
        solid=f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
        sp=(f'<c:spPr><a:ln w="28575">{solid}</a:ln></c:spPr>' if kind=="line" else f'<c:spPr>{solid}<a:ln><a:noFill/></a:ln></c:spPr>')
        marker='<c:marker><c:symbol val="circle"/><c:size val="6"/></c:marker>' if kind=="line" else ""
        smooth='<c:smooth val="0"/>' if kind=="line" else ""
        n=len(cats)+1
        tx=ref("ChartData!$%s$1"%col,[ser["name"]])
        cat=ref("ChartData!$A$2:$A$%d"%n,cats)
        val=ref("ChartData!$%s$2:$%s$%d"%(col,col,n),ser["values"],True)
        series_xml.append(f'<c:ser><c:idx val="{j}"/><c:order val="{j}"/><c:tx>{tx}</c:tx>{sp}{marker}<c:cat>{cat}</c:cat><c:val>{val}</c:val>{smooth}</c:ser>')
    series_xml="".join(series_xml)
    axids='<c:axId val="100001"/><c:axId val="100002"/>'
    if kind=="column":
        plot=f'<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>{series_xml}<c:gapWidth val="85"/><c:overlap val="0"/>{axids}</c:barChart>'
    else:
        plot=f'<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>{series_xml}<c:marker val="1"/><c:smooth val="0"/>{axids}</c:lineChart>'
    axes=('<c:catAx><c:axId val="100001"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="b"/><c:tickLblPos val="nextTo"/><c:crossAx val="100002"/><c:crosses val="autoZero"/><c:auto val="1"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/></c:catAx>'
          f'<c:valAx><c:axId val="100002"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="l"/><c:majorGridlines/><c:numFmt formatCode="{code}" sourceLinked="0"/><c:tickLblPos val="nextTo"/><c:crossAx val="100001"/><c:crosses val="autoZero"/><c:crossBetween val="between"/></c:valAx>')
    legend='<c:legend><c:legendPos val="b"/><c:overlay val="0"/></c:legend>' if len(series)>1 else ""
    xml=f'<c:chartSpace xmlns:c="{C}" xmlns:a="{A}" xmlns:r="{R}"><c:lang val="en-US"/><c:chart><c:autoTitleDeleted val="1"/><c:plotArea><c:layout/>{plot}{axes}</c:plotArea>{legend}<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart><c:externalData r:id="rId1"><c:autoUpdate val="0"/></c:externalData></c:chartSpace>'
    frame=f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{i}" name="Chart {i}"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="{x*WIDTH//1000}" y="{y*HEIGHT//1000}"/><a:ext cx="{width*WIDTH//1000}" cy="{height*HEIGHT//1000}"/></p:xfrm><a:graphic><a:graphicData uri="{C}"><c:chart xmlns:c="{C}" r:id="rId{rel_id}"/></a:graphicData></a:graphic></p:graphicFrame>'
    name=f"chart{slide_num}_{i}"
    parts={f"ppt/charts/{name}.xml":xml,
           f"ppt/charts/_rels/{name}.xml.rels":_rels([("package",f"../embeddings/{name}.xlsx")]),
           f"ppt/embeddings/{name}.xlsx":book}
    return frame,parts,("chart",f"../charts/{name}.xml")

def _part_size(value):
    return len(value if isinstance(value,bytes) else value.encode("utf-8"))

def _slide(s, remaining, chart_parts=None, chart_rels=None, slide_num=0):
    _require(isinstance(s,dict) and set(s) <= {"background","shapes"})
    shapes = s.get("shapes")
    _require(isinstance(shapes,list) and 1 <= len(shapes) <= 40)
    bg = _color(s.get("background","FFFFFF"))
    prefix = f'<p:sld {NS}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{GROUP}'
    suffix = f'</p:spTree></p:cSld>{OVERRIDE}</p:sld>'
    remaining -= len(prefix.encode("utf-8")) + len(suffix.encode("utf-8"))
    _require(remaining >= 0)
    chunks = [prefix]
    for i, sh in enumerate(shapes, 2):
        if isinstance(sh,dict) and sh.get("kind")=="chart":
            _require(chart_parts is not None and chart_rels is not None)
            chunk, extra, relation = _native_chart(sh,i,slide_num,len(chart_rels)+1)
            remaining -= sum(_part_size(v) for v in extra.values())
            _require(remaining >= 0)
            chart_parts.update(extra)
            chart_rels.append(relation)
        else:
            chunk = _shape(sh, i)
        remaining -= len(chunk.encode("utf-8"))
        _require(remaining >= 0)
        chunks.append(chunk)
    chunks.append(suffix)
    return ''.join(chunks)


def _rels(items):
    return f'<Relationships xmlns="{PR}">' + ''.join(f'<Relationship Id="rId{i+1}" Type="{R}/{kind}" Target="{target}"/>' for i,(kind,target) in enumerate(items)) + '</Relationships>'


def _theme():
    colors = dict(dk1="20252B",lt1="FFFFFF",dk2="384354",lt2="F1F4F7",accent1="3568AE",accent2="398579",accent3="B45D38",accent4="6E5B9B",accent5="328AA1",accent6="BA9539",hlink="0563C1",folHlink="954F72")
    clr = ''.join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k,v in colors.items())
    fonts = ''.join(f'<a:{k}><a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/></a:{k}>' for k in ("majorFont","minorFont"))
    solid = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines = ''.join(f'<a:ln w="{w}" cap="flat" cmpd="sng" algn="ctr">{solid}<a:prstDash val="solid"/></a:ln>' for w in (6350,12700,19050))
    return f'<a:theme xmlns:a="{A}" name="LUCH"><a:themeElements><a:clrScheme name="LUCH">{clr}</a:clrScheme><a:fontScheme name="LUCH">{fonts}</a:fontScheme><a:fmtScheme name="LUCH"><a:fillStyleLst>{solid*3}</a:fillStyleLst><a:lnStyleLst>{lines}</a:lnStyleLst><a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>"*3}</a:effectStyleLst><a:bgFillStyleLst>{solid*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'


def create_pptx(spec):
    """Create real editable Office slides. Text layout is caller-specified, not auto-fit."""
    _require(isinstance(spec,dict) and set(spec)=={"slides"})
    slides=spec["slides"]
    _require(isinstance(slides,list) and 1<=len(slides)<=20)
    n=len(slides)
    parts={}
    remaining=8*MAX_BYTES
    overrides={"ppt/presentation.xml":"presentation.main","ppt/slideMasters/slideMaster1.xml":"slideMaster","ppt/slideLayouts/slideLayout1.xml":"slideLayout"}
    for i,slide in enumerate(slides,1):
        extra={}
        slide_rels=[("slideLayout","../slideLayouts/slideLayout1.xml")]
        xml=_slide(slide,remaining,extra,slide_rels,i)
        remaining -= len(xml.encode("utf-8")) + sum(_part_size(v) for v in extra.values())
        parts.update(extra)
        parts[f"ppt/slides/slide{i}.xml"]=xml
        rels=_rels(slide_rels)
        remaining -= len(rels.encode("utf-8"))
        _require(remaining >= 0)
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"]=rels
        overrides[f"ppt/slides/slide{i}.xml"]="slide"
    types = ''.join(f'<Override PartName="/{p}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.{t}+xml"/>' for p,t in overrides.items())
    if any(p.startswith("ppt/charts/") for p in parts):
        types+='<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/>'
        types+=''.join(f'<Override PartName="/{p}" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>' for p in parts if p.startswith("ppt/charts/chart") and p.endswith(".xml"))
    parts["[Content_Types].xml"]=f'<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>{types}<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/></Types>'
    parts["_rels/.rels"]=_rels([("officeDocument","ppt/presentation.xml")])
    ids=''.join(f'<p:sldId id="{255+i}" r:id="rId{i+1}"/>' for i in range(1,n+1))
    parts["ppt/presentation.xml"]=f'<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="{WIDTH}" cy="{HEIGHT}" type="screen16x9"/><p:notesSz cx="6858000" cy="9144000"/><p:defaultTextStyle/></p:presentation>'
    parts["ppt/_rels/presentation.xml.rels"]=_rels([("slideMaster","slideMasters/slideMaster1.xml")]+[("slide",f"slides/slide{i}.xml") for i in range(1,n+1)])
    common=f'<p:cSld><p:spTree>{GROUP}</p:spTree></p:cSld>'
    parts["ppt/slideMasters/slideMaster1.xml"]=f'<p:sldMaster {NS}>{common}<p:clrMap {MAP}/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>'
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"]=_rels([("slideLayout","../slideLayouts/slideLayout1.xml"),("theme","../theme/theme1.xml")])
    parts["ppt/slideLayouts/slideLayout1.xml"]=f'<p:sldLayout {NS} type="blank" preserve="1">{common}{OVERRIDE}</p:sldLayout>'
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"]=_rels([("slideMaster","../slideMasters/slideMaster1.xml")])
    parts["ppt/theme/theme1.xml"]=_theme()
    # Bound uncompressed XML too, not just compressed output.
    _require(sum(_part_size(v) for v in parts.values()) <= 8*MAX_BYTES)
    output=BytesIO()
    with ZipFile(output,"w") as z:
        for path,xml in parts.items():
            zi=ZipInfo(path)
            zi.compress_type=ZIP_DEFLATED
            z.writestr(zi,xml if isinstance(xml,bytes) else ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+xml).encode("utf-8"))
    data=output.getvalue()
    _require(len(data)<=MAX_BYTES)
    return PresentationArtifact(data,sha256(data).hexdigest())


def edit_slide(spec, index, slide):
    """Replace one slide of the retained typed source; no arbitrary PPTX import."""
    create_pptx(spec)
    _int(index,0,len(spec["slides"])-1)
    updated=copy.deepcopy(spec)
    updated["slides"][index]=copy.deepcopy(slide)
    return updated,create_pptx(updated)
