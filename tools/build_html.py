#!/usr/bin/env python3
"""Assemble the single-file HTML deliverable: inline all assets as base64 data URIs."""
import base64, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(ROOT, "assets")
TEMPLATE = os.path.join(ROOT, "src", "template.html")
OUT = os.path.join(ROOT, "character-study.html")

META = json.load(open(os.path.join(ASSETS, "meta.json")))
OUTFITS = [
    ("hoodie", "橙色连帽衫"),
    ("maid", "女仆装"),
    ("pajama", "星月睡衣"),
    ("school", "水手服"),
]


def data_uri(path, mime):
    with open(path, "rb") as f:
        b = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b}"


rig = {
    "title": "妍 · 单文件 WebGL2 互动角色",
    "tagline": "单文件 WebGL2 互动角色 · 无 Live2D / moc3 · 由妍的生成管线产出",
    "outfits": [label for _, label in OUTFITS],
    "face": META["face"],
    "neck": META["neck"],
    "size": META["size"],
    "views": 1,
    "flowRange": META["flowRange"],
    "textures": {
        "front": [data_uri(os.path.join(ASSETS, "body", k + ".webp"), "image/webp") for k, _ in OUTFITS]
    },
    "eyes": data_uri(os.path.join(ASSETS, "face", "eyes.png"), "image/png"),
    "lips": data_uri(os.path.join(ASSETS, "face", "lips.png"), "image/png"),
    "flow": data_uri(os.path.join(ASSETS, "flow.png"), "image/png"),
    "white": data_uri(os.path.join(ASSETS, "face", "white.png"), "image/png"),
    "closed": data_uri(os.path.join(ASSETS, "face", "closed.png"), "image/png"),
    "smile": data_uri(os.path.join(ASSETS, "face", "smile.png"), "image/png"),
}

html = open(TEMPLATE, encoding="utf-8").read()
assert "__RIG_JSON__" in html
rig_json = json.dumps(rig, ensure_ascii=False, separators=(",", ":"))
if "</script" in rig_json:
    rig_json = rig_json.replace("</script", "<\\/script")
html = html.replace("__RIG_JSON__", rig_json)
with open(OUT, "w", encoding="utf-8") as f:
    f.write(html)
size = os.path.getsize(OUT)
print(f"wrote {OUT}: {size/1024/1024:.2f} MB ({size} bytes)")
b64 = len(rig_json)
print(f"  rig json: {b64/1024:.0f} KB; html shell: {(size-b64)/1024:.1f} KB")
