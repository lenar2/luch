"""Apply the Spatial Map composer action to an isolated existing LUCH extension copy."""
import argparse
import json
import pathlib
import shutil

HERE = pathlib.Path(__file__).parent
BUTTON = '<button id="spatial-map-context" type="button" hidden title="Add current map" aria-label="Add current map"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></svg></button>'

def prepare(source, target):
    source, target = pathlib.Path(source).resolve(), pathlib.Path(target).resolve()
    if source == target or target.exists() or source in target.parents:
        raise ValueError("Choose a new candidate directory outside the installed extension")
    manifest = json.loads((source / "manifest.json").read_text())
    if manifest.get("name") != "LUCH Browser Companion" or manifest.get("version") != "0.8.19":
        raise ValueError("This patch was inspected against the 0.8.19 LUCH Browser Companion package")
    panel = (source / "panel.html").read_text()
    composer = (source / "panel-chat.js").read_text()
    if panel.count('<span class="spacer"></span>') != 1 or panel.count('<script src="panel-chat.js"></script>') != 1 or '$(\'composer\').onsubmit' not in composer:
        raise ValueError("Composer contract changed; inspect the actual package before adapting")
    shutil.copytree(source, target)
    try:
        (target/"panel.html").write_text(panel.replace('<span class="spacer"></span>', BUTTON+'<span class="spacer"></span>').replace('<script src="panel-chat.js"></script>', '<script src="panel-chat.js"></script>\n<script src="map-context.js"></script>'))
        shutil.copyfile(HERE/"map-context.js",target/"map-context.js")
        print("Candidate:",target)
        print("Existing extension untouched; original manifest, permissions, auth and composer retained")
    except Exception:
        shutil.rmtree(target)
        raise

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("target")
    a=p.parse_args()
    prepare(a.source,a.target)
