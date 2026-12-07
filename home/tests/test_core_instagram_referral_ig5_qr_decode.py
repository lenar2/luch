"""Independent development-only SVG path rasterization and QR decode; no runtime dependency."""
import ctypes
import ctypes.util
import json
from pathlib import Path
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
ZBAR=ctypes.util.find_library("zbar")


def decode_svg(svg):
    # Interpret only the emitted, self-contained rect/path SVG vocabulary.
    # No general renderer, external resource, network or file access.
    root=ET.fromstring(svg)
    ns="{http://www.w3.org/2000/svg}"
    if root.tag!=ns+"svg" or root.get("viewBox")!="0 0 45 45" or len(root)!=2:
        raise AssertionError("unexpected QR SVG")
    background,path=root
    if (background.tag!=ns+"rect" or background.get("fill")!="#fff" or
        background.get("width")!="45" or background.get("height")!="45" or
        path.tag!=ns+"path" or path.get("fill")!="#000"):
        raise AssertionError("unexpected QR SVG drawing commands")
    pixels=bytearray(b"\xff"*(450*450))
    offset=0
    drawing=path.get("d","")
    for m in re.finditer(r"M(\d+) (\d+)h(\d+)v1h-(\d+)z",drawing):
        x,y,length,back=map(int,m.groups())
        if m.start()!=offset or length!=back or not (4<=x<x+length<=41 and 4<=y<41):
            raise AssertionError("unexpected QR path geometry")
        for row in range(y*10,(y+1)*10):
            start=row*450+x*10
            pixels[start:start+length*10]=b"\x00"*(length*10)
        offset=m.end()
    if not offset or offset!=len(drawing):
        raise AssertionError("unhandled QR SVG path")
    lib=ctypes.CDLL(ZBAR)
    ptr=ctypes.c_void_p
    methods={
        "zbar_image_scanner_create":([],ptr),
        "zbar_image_scanner_destroy":([ptr],None),
        "zbar_image_scanner_set_config":([ptr,ctypes.c_int,ctypes.c_int,ctypes.c_int],ctypes.c_int),
        "zbar_image_create":([],ptr),
        "zbar_image_destroy":([ptr],None),
        "zbar_image_set_format":([ptr,ctypes.c_ulong],None),
        "zbar_image_set_size":([ptr,ctypes.c_uint,ctypes.c_uint],None),
        "zbar_image_set_data":([ptr,ptr,ctypes.c_ulong,ptr],None),
        "zbar_scan_image":([ptr,ptr],ctypes.c_int),
        "zbar_image_first_symbol":([ptr],ptr),
        "zbar_symbol_get_data":([ptr],ptr),
        "zbar_symbol_get_data_length":([ptr],ctypes.c_uint),
        "zbar_symbol_next":([ptr],ptr),
    }
    for name,(args,result) in methods.items():
        fn=getattr(lib,name)
        fn.argtypes=args
        fn.restype=result
    scanner=lib.zbar_image_scanner_create()
    image=lib.zbar_image_create()
    data=ctypes.create_string_buffer(bytes(pixels),len(pixels))
    try:
        lib.zbar_image_scanner_set_config(scanner,0,0,0)
        lib.zbar_image_scanner_set_config(scanner,64,0,1) # QR only
        lib.zbar_image_set_format(image,int.from_bytes(b"Y800","little"))
        lib.zbar_image_set_size(image,450,450)
        lib.zbar_image_set_data(image,ctypes.cast(data,ptr),len(pixels),None)
        if lib.zbar_scan_image(scanner,image)<1:
            raise AssertionError("independent decoder did not find QR")
        symbol=lib.zbar_image_first_symbol(image)
        values=[]
        while symbol:
            values.append(ctypes.string_at(lib.zbar_symbol_get_data(symbol),
                                            lib.zbar_symbol_get_data_length(symbol)).decode("ascii"))
            symbol=lib.zbar_symbol_next(symbol)
        return values
    finally:
        lib.zbar_image_destroy(image)
        lib.zbar_image_scanner_destroy(scanner)


@unittest.skipUnless(ZBAR,"development-only libzbar required")
class DecodeFixtures(unittest.TestCase):
    def test_exact_printable_tool_assets_and_capacity_boundary(self):
        js="""
        import {executeInstagramIG5 as run,encodeReferralQrV5L as qr} from './home/app/core_instagram_referral_ig5.mjs';
        const account_ref="fixture",provider_account_id="fixture_ig",
          scope={account_ref,campaign_ref:"campaign_alpha",placement_ref:"print_a",medium:"own_packaging"},
          evidence={observed_at:"2026-12-07T09:00:00Z",valid_until:"2026-12-07T11:00:00Z",authorization:"authorized"};
        const cases=["fixture.brand","a".repeat(30)].map(username=>{
          const x=run("instagram_direct_referral_asset_draft",{...scope,as_of:"2026-12-07T10:00:00Z",include_qr:true,
            profile_witness:{account_ref,provider_account_id,...evidence,source_ref:"profile",operation:"instagram_profile",receipt_ref:"r",username},
            setup_witness:{account_ref,provider_account_id,...evidence,source_ref:"setup",icebreakers:"configured",app_publication:"published",messaging_referral:"subscribed"},
            placement_witness:{...scope,...evidence,source_ref:"placement"}});
          if(!x.ok||!x.result.qr_artifact)throw Error(JSON.stringify(x));
          return {payload:x.result.link,svg:x.result.qr_artifact.text};
        });
        const prefix="https://ig.me/m/fixture?ref=",boundary=prefix+"a".repeat(106-prefix.length);
        if(boundary.length!==106)throw Error("unexpected boundary length");
        cases.push({payload:boundary,svg:qr(boundary).svg});
        console.log(JSON.stringify(cases));
        """
        cases=json.loads(subprocess.check_output(
            ["node","--input-type=module","-e",js],cwd=ROOT,text=True))
        self.assertEqual(len(cases),3)
        for case in cases:
            self.assertEqual(decode_svg(case["svg"]),[case["payload"]])


if __name__=="__main__":
    unittest.main()
