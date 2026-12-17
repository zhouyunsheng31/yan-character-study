#!/usr/bin/env python3
"""Build all runtime assets for the Yan single-file WebGL2 character study.

Outputs (under ../assets):
  body/hoodie.webp, maid.webp, pajama.webp, school.webp   (1024x1536 RGBA, aligned)
  face/eyes.png     RGB: R=iris movable mask, G=eye cover mask, B=closed cover mask
  face/white.png    eye region without iris (sclera fill)
  face/closed.png   closed-eye painting
  face/smile.png    open-smile mouth painting
  face/lips.png     R = mouth/smile replacement mask
  flow.png          hair sway weight map
Also writes debug composites to ../docs/_debug_*.png
"""
from __future__ import annotations
import os, json, math
import numpy as np
import cv2
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WS = os.path.dirname(ROOT)  # workspace
BASE_PATH = os.path.join(WS, "live2d-yan/input/yan_fullbody.png")
OUTFITS = [
    ("hoodie", "橙色连帽衫", os.path.join(WS, "live2d-yan/input/yan_fullbody.png")),
    ("maid", "女仆装", os.path.join(WS, "sumus-live2d-clone/pipeline/clean/yan-maid.png")),
    ("pajama", "星月睡衣", os.path.join(WS, "sumus-live2d-clone/pipeline/clean/yan-pajama.png")),
    ("school", "水手服", os.path.join(WS, "sumus-live2d-clone/pipeline/clean/yan-school.png")),
]

W, H = 1024, 1536
# Face crop in 1024x1536 stage coordinates
FACE = (346, 338, 318, 186)  # x, y, w, h
FX, FY, FW, FH = FACE
NECK = (515, 560)
FLOW_RANGE = (70 / H, 610 / H)

ASSETS = os.path.join(ROOT, "assets")
BODY_DIR = os.path.join(ASSETS, "body")
FACE_DIR = os.path.join(ASSETS, "face")
DOCS = os.path.join(ROOT, "docs")
for d in (BODY_DIR, FACE_DIR, DOCS):
    os.makedirs(d, exist_ok=True)


def load_rgba(path):
    return np.array(Image.open(path).convert("RGBA"))


def classify(img):
    R, G, B, A = [img[:, :, i].astype(np.int16) for i in range(4)]
    op = A > 200
    white = (R > 210) & (G > 195) & (B > 175) & (R - G < 26) & (G - B < 30) & op
    iris = (R > 95) & (R - G > 45) & (G - B > 38) & (B < 170) & op
    warm_dark = (R < 115) & (G < 60) & (B < 45) & (R >= G - 2) & op
    hair = op & (R < 150) & (R <= G + 8) & (B <= G + 28) & (G < 170) & (B < 185)
    skin = (R > 185) & (G > 135) & (B > 105) & (R - B > 25) & (R > G) & op
    return dict(R=R, G=G, B=B, A=A, op=op, white=white, iris=iris, warm_dark=warm_dark, hair=hair, skin=skin)


def fill_holes(mask_u8):
    """Fill interior holes of a binary mask (assumes border is 0)."""
    h, w = mask_u8.shape
    ff = np.pad(mask_u8, 1, mode="constant").astype(np.uint8)
    m = np.zeros((h + 4, w + 4), np.uint8)
    cv2.floodFill(ff, m, (0, 0), 1)
    holes = (1 - ff[1:-1, 1:-1]) & (mask_u8 == 0)
    return (mask_u8 | holes.astype(np.uint8))


def largest_components(mask_u8, min_area=120, keep=1):
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask_u8, 8)
    comps = sorted(range(1, n), key=lambda i: -stats[i, cv2.CC_STAT_AREA])
    out = np.zeros_like(mask_u8)
    for i in comps[:keep]:
        if stats[i, cv2.CC_STAT_AREA] >= min_area:
            out[lab == i] = 1
    return out


def blur_f(mask, sigma):
    if sigma <= 0:
        return mask.astype(np.float32)
    return cv2.GaussianBlur(mask.astype(np.float32), (0, 0), sigma)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def normalized_blur(color, weight, sigma):
    """Blur color using only weighted pixels (normalized convolution)."""
    w = weight.astype(np.float32)
    wb = cv2.GaussianBlur(w, (0, 0), sigma) + 1e-6
    out = np.zeros_like(color, dtype=np.float32)
    for c in range(3):
        out[:, :, c] = cv2.GaussianBlur(color[:, :, c].astype(np.float32) * w, (0, 0), sigma) / wb
    return out


def ellipse_mask(shape, cx, cy, rx, ry, rot_deg=0.0):
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    th = math.radians(rot_deg)
    u = dx * math.cos(th) + dy * math.sin(th)
    v = -dx * math.sin(th) + dy * math.cos(th)
    d = np.sqrt((u / rx) ** 2 + (v / ry) ** 2)
    return np.clip((1.0 - d) * min(rx, ry) * 0.8 + 0.5, 0, 1)


# ----------------------------------------------------------------------------
# 1. Body texture encoding
# ----------------------------------------------------------------------------
def encode_bodies():
    sizes = {}
    for key, label, path in OUTFITS:
        im = Image.open(path).convert("RGBA")
        assert im.size == (W, H), (path, im.size)
        # clean almost-invisible alpha dust (keeps edges antialiased)
        a = np.array(im)
        out = os.path.join(BODY_DIR, key + ".webp")
        # try a couple of quality levels, aim <= 260 KB
        q = 88
        while q >= 55:
            im.save(out, "WEBP", quality=q, method=6, exact=False)
            if os.path.getsize(out) <= 260 * 1024 or q == 55:
                break
            q -= 6
        sizes[key] = (os.path.getsize(out), q)
        print(f"body {key}: {os.path.getsize(out)/1024:.0f} KB (q={q})")
    return sizes


# ----------------------------------------------------------------------------
# 2. Face feature maps
# ----------------------------------------------------------------------------
def build_face_maps():
    img = load_rgba(BASE_PATH)
    cl = classify(img)
    white, iris, warm = cl["white"], cl["iris"], cl["warm_dark"]
    hair = cl["hair"]

    # --- eye opening masks (G) ---
    eye_boxes = {"L": (360, 500, 350, 458), "R": (535, 672, 350, 458)}
    eye_open = np.zeros((H, W), np.uint8)
    iris_m = np.zeros((H, W), np.uint8)
    clip_mask = np.zeros((H, W), np.float32)
    for name, (x0, x1, y0, y1) in eye_boxes.items():
        sub = ((white | iris)[y0:y1, x0:x1]).astype(np.uint8)
        sub = cv2.morphologyEx(sub, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        sub = largest_components(sub, 200)
        sub = fill_holes(sub)
        eye_open[y0:y1, x0:x1] |= sub
        # iris: colour mask, closed + holes
        si = iris[y0:y1, x0:x1].astype(np.uint8)
        si = cv2.morphologyEx(si, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        si = cv2.dilate(si, np.ones((3, 3), np.uint8), iterations=1)
        iris_m[y0:y1, x0:x1] |= si
        # soft elliptical clip so stray specks never get in
        cx = 433.0 if name == "L" else 600.0
        clip_mask = np.maximum(clip_mask, ellipse_mask((H, W), cx, 405.0, 58.0, 46.5))
    eye_open = fill_holes(eye_open)
    eye_open = largest_components(eye_open, 500, keep=2)
    iris_m = fill_holes(iris_m)
    iris_m = (iris_m & eye_open) | 0
    iris_m = np.maximum(iris_m, (iris_m & eye_open))
    # grow 1px so iris edge pixels keep original ink at rest
    iris_d = cv2.dilate(iris_m, np.ones((3, 3), np.uint8), iterations=1)
    iris_d = (iris_d & (eye_open > 0)).astype(np.uint8)

    # soft masks
    g_soft = blur_f(eye_open, 0.9)
    r_soft = blur_f(iris_d, 0.6)
    eye_soft = np.clip(g_soft, 0, 1)
    r_soft = np.clip(r_soft, 0, 1)

    # --- face crop ---
    def crop(a):
        return a[FY:FY + FH, FX:FX + FW]

    # --- white texture: inpaint iris with sclera gradient ---
    white_tex = crop(img[:, :, :3]).astype(np.float32).copy()
    ir = crop(iris_d).astype(bool)
    # distance-ish vertical gradient inside iris region
    ys = np.arange(FH)[:, None] + FY
    top_col = np.array([238, 228, 218], np.float32)   # slightly shaded under lash
    mid_col = np.array([252, 243, 233], np.float32)
    low_col = np.array([254, 248, 239], np.float32)
    t = np.clip((ys - 392.0) / 42.0, 0, 1)
    grad = top_col * (1 - t) + low_col * t
    grad = np.where((ys < 392.0), top_col, grad)
    grad = np.broadcast_to(grad[:, None, :], white_tex.shape)
    m = blur_f(ir, 1.2)[:, :, None]
    white_tex = white_tex * (1 - m) + grad * m
    white_tex = np.clip(white_tex, 0, 255).astype(np.uint8)

    # --- closed-eye mask (B) & texture ---
    zone = np.zeros((H, W), np.float32)
    def rrect(cx, cy, rx, ry, r=14):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        dx = np.abs(xx - cx) - (rx - r)
        dy = np.abs(yy - cy) - (ry - r)
        d = np.sqrt(np.maximum(dx, 0) ** 2 + np.maximum(dy, 0) ** 2) + np.minimum(np.maximum(dx, dy), 0) - r
        return np.clip(0.5 - d, 0, 1)
    # L zone x 362..492 y 357..448 ; R zone x 543..665 y 354..446
    zone = np.maximum(zone, rrect(426, 402, 71, 48, 16))
    zone = np.maximum(zone, rrect(603, 399.5, 66, 48, 16))
    # protect hair: only clearly cool/teal hair pixels (lashes are warm dark brown)
    hair_prot = (cl["op"] & ((cl["G"] - cl["R"] >= 3) | (cl["B"] - cl["R"] >= 5)) & (cl["R"] < 175) & (cl["G"] < 190)).astype(np.uint8)
    hair_prot = cv2.dilate(hair_prot, np.ones((3, 3), np.uint8), iterations=2)
    hair_soft = np.clip(blur_f(hair_prot, 0.8), 0, 1)
    zone_keep = zone * (1 - hair_soft)

    # skin field: normalized blur of skin pixels (wide gaussian)
    color_f = img[:, :, :3].astype(np.float32)
    skin_w = (cl["skin"] & ~white & ~iris).astype(np.float32)
    # exclude the eye zones from skin sources so the field is clean
    skin_w *= (1 - np.clip(zone * 1.0, 0, 1))
    skin_field = normalized_blur(color_f, skin_w, 16.0)
    # add a subtle blush tint near lower eye edge so closed lids aren't flat
    closed_tex = crop(color_f).copy()
    zk = crop(zone_keep)[:, :, None]
    sf = crop(skin_field)
    closed_tex = closed_tex * (1 - zk) + sf * zk

    # draw closed lash lines on a 4x supersampled crop
    SS = 4

    def bezier(p0, p1, p2, p3, n=80):
        out = []
        for i in range(n + 1):
            t = i / n
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
            out.append((x, y))
        return out

    def stroke(draw, pts, w0, w1, col):
        n = len(pts)
        for i, (x, y) in enumerate(pts):
            t = i / max(1, n - 1)
            wd = w0 + (w1 - w0) * (t ** 0.7)
            px = (x - FX) * SS
            py = (y - FY) * SS
            rr = wd * SS * 0.5
            draw.ellipse([px - rr, py - rr, px + rr, py + rr], fill=col)

    layer = Image.new("RGBA", (FW * SS, FH * SS), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    lash_col = (46, 19, 11, 255)
    lash_col2 = (66, 29, 15, 255)
    # Left eye (viewer left)
    arc_l = bezier((476, 416), (456, 440), (404, 441), (378, 411))
    stroke(dr, arc_l, 3.0, 6.2, lash_col)
    stroke(dr, bezier((398, 427), (391, 432), (386, 435), (381, 438), 20), 1.6, 3.0, lash_col)
    stroke(dr, bezier((408, 433), (401, 438), (397, 441), (393, 444), 20), 1.6, 2.8, lash_col)
    # Right eye (viewer right)
    arc_r = bezier((558, 415), (578, 439), (628, 440), (651, 413))
    stroke(dr, arc_r, 3.0, 6.2, lash_col)
    stroke(dr, bezier((634, 427), (641, 432), (646, 435), (650, 438), 20), 1.6, 3.0, lash_col)
    stroke(dr, bezier((624, 433), (631, 438), (635, 441), (639, 444), 20), 1.6, 2.8, lash_col)
    layer_small = layer.resize((FW, FH), Image.LANCZOS)
    lay = np.array(layer_small).astype(np.float32)
    la = (lay[:, :, 3:4] / 255.0) * crop(zone_keep)[:, :, None]
    closed_tex = closed_tex * (1 - la) + lay[:, :, :3] * la
    closed_tex = np.clip(closed_tex, 0, 255).astype(np.uint8)

    # --- smile mouth painting ---
    mouth_zone = ellipse_mask((H, W), 517, 478, 46, 26)
    mz = crop(mouth_zone)[:, :, None] > 0.02
    smile_tex = crop(color_f).copy()
    # clean skin in the whole mouth zone from skin field
    mzw = crop(blur_f(mouth_zone, 1.0))[:, :, None]
    smile_tex = smile_tex * (1 - mzw) + crop(skin_field) * mzw

    layer = Image.new("RGBA", (FW * SS, FH * SS), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)

    def P(x, y):
        return ((x - FX) * SS, (y - FY) * SS)

    def fill_poly(pts, col):
        dr.polygon([P(x, y) for x, y in pts], fill=col)

    # mouth cavity polygon: top edge (corners dip slightly), bottom edge round
    top = bezier((481, 465), (500, 478), (534, 478), (553, 465), 60)
    bot = bezier((553, 465), (548, 505), (486, 505), (481, 465), 60)
    poly = top + bot
    fill_poly(poly, (100, 38, 30, 255))
    # inner darker top
    top2 = bezier((486, 469), (503, 480), (531, 480), (548, 469), 40)
    bot2 = bezier((548, 469), (543, 488), (491, 488), (486, 469), 40)
    fill_poly(top2 + bot2, (74, 24, 20, 255))
    # tongue
    layer2 = Image.new("RGBA", (FW * SS, FH * SS), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(layer2)
    tx, ty, trx, try_ = P(517, 493), None, 15 * SS, 9 * SS
    d2.ellipse([tx[0] - trx, tx[1] - try_, tx[0] + trx, tx[1] + try_], fill=(240, 128, 130, 255))
    # mask tongue by mouth cavity
    cav = Image.new("L", (FW * SS, FH * SS), 0)
    dc = ImageDraw.Draw(cav)
    dc.polygon([P(x, y) for x, y in poly], fill=255)
    layer2.putalpha(Image.composite(layer2.getchannel("A"), Image.new("L", cav.size, 0), cav))
    layer.alpha_composite(layer2)
    dr = ImageDraw.Draw(layer)
    # outline
    for pts, w in ((top, 3.0), (bot, 3.2)):
        for i, (x, y) in enumerate(pts):
            px, py = P(x, y)
            rr = w * SS * 0.5
            dr.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(48, 18, 12, 255))
    layer_small = layer.resize((FW, FH), Image.LANCZOS)
    lay = np.array(layer_small).astype(np.float32)
    la = lay[:, :, 3:4] / 255.0
    smile_tex = smile_tex * (1 - la) + lay[:, :, :3] * la
    smile_tex = np.clip(smile_tex, 0, 255).astype(np.uint8)

    # --- eyes RGB texture ---
    eyes = np.zeros((FH, FW, 3), np.uint8)
    eyes[:, :, 0] = np.clip(crop(r_soft) * 255, 0, 255).astype(np.uint8)
    eyes[:, :, 1] = np.clip(crop(eye_soft) * 255, 0, 255).astype(np.uint8)
    eyes[:, :, 2] = np.clip(crop(blur_f(zone_keep, 1.0)) * 255, 0, 255).astype(np.uint8)
    lips = np.zeros((FH, FW, 3), np.uint8)
    lips[:, :, 0] = np.clip(crop(blur_f(mouth_zone, 4.5)) * 255, 0, 255).astype(np.uint8)
    lips[:, :, 1] = lips[:, :, 0]
    lips[:, :, 2] = lips[:, :, 0]

    Image.fromarray(eyes, "RGB").save(os.path.join(FACE_DIR, "eyes.png"), optimize=True)
    Image.fromarray(white_tex, "RGB").save(os.path.join(FACE_DIR, "white.png"), optimize=True)
    Image.fromarray(closed_tex, "RGB").save(os.path.join(FACE_DIR, "closed.png"), optimize=True)
    Image.fromarray(smile_tex, "RGB").save(os.path.join(FACE_DIR, "smile.png"), optimize=True)
    Image.fromarray(lips, "RGB").save(os.path.join(FACE_DIR, "lips.png"), optimize=True)
    for f in ("eyes", "white", "closed", "smile", "lips"):
        print("face", f, os.path.getsize(os.path.join(FACE_DIR, f + ".png")), "bytes")

    # --- debug composites (simulate the shader on the face crop) ---
    body = crop(img[:, :, :3]).astype(np.float32)
    R = crop(r_soft)[:, :, None]
    Gm = crop(eye_soft)[:, :, None]
    Bm = crop(blur_f(zone_keep, 1.0))[:, :, None]
    Lm = crop(blur_f(mouth_zone, 4.5))[:, :, None]

    def comp(gaze=(0.0, 0.0), blink=0.0, smile=0.0):
        out = body.copy()
        if gaze != (0, 0):
            # warp R and body ink by gaze shift (approx: use affine on crop)
            gx, gy = gaze
            # f -> f - gaze*amp  (sample source shifted)
            M = np.array([[1, 0, gx * 0.028 * FW], [0, 1, gy * 0.020 * FH]], np.float32)
            Rs = cv2.warpAffine(crop(r_soft), M, (FW, FH), flags=cv2.INTER_LINEAR, borderValue=0)[:, :, None]
            inks = cv2.warpAffine(body, M, (FW, FH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)[:, :, :]
            eye = white_tex.astype(np.float32) * (1 - Rs) + inks * Rs
            out = out * (1 - Gm) + eye * Gm
        if blink > 0:
            out = out * (1 - Bm * blink) + closed_tex.astype(np.float32) * Bm * blink
        if smile > 0:
            out = out * (1 - Lm * smile) + smile_tex.astype(np.float32) * Lm * smile
        return np.clip(out, 0, 255).astype(np.uint8)

    tiles = [
        ("rest", comp()),
        ("gaze", comp(gaze=(0.8, -0.5))),
        ("closed", comp(blink=1.0)),
        ("smile", comp(smile=1.0)),
        ("smile+closed", comp(blink=1.0, smile=1.0)),
        ("gaze", comp(gaze=(-0.9, 0.6))),
    ]
    sheet = Image.new("RGB", (FW * 2, FH * 3))
    for i, (nm, arr) in enumerate(tiles):
        sheet.paste(Image.fromarray(arr), ((i % 2) * FW, (i // 2) * FH))
    sheet.resize((FW * 4, FH * 6), Image.LANCZOS).save(os.path.join(DOCS, "_debug_face.png"))
    # mask visualization
    vis = np.concatenate([
        eyes,
        np.stack([lips[:, :, 0]] * 3, axis=2),
    ], axis=0)
    Image.fromarray(vis).resize((FW * 2, FH * 4), Image.NEAREST).save(os.path.join(DOCS, "_debug_masks.png"))

    return dict(face=list(FACE), neck=list(NECK), flowRange=[round(FLOW_RANGE[0], 6), round(FLOW_RANGE[1], 6)])


# ----------------------------------------------------------------------------
# 3. Hair flow map
# ----------------------------------------------------------------------------
def build_flow():
    img = load_rgba(BASE_PATH)
    cl = classify(img)
    R, G, B, A = cl["R"], cl["G"], cl["B"], cl["A"]
    op = cl["op"]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    hair = cl["hair"].copy()
    hair[640:, :] = False
    # keep away from face features
    hair &= ~cl["white"] & ~cl["iris"] & ~cl["skin"]
    # orange bows near buns
    bow = op & (R > 190) & (G > 95) & (G < 200) & (B < 115) & (R - G > 55) & (yy < 360) & ((xx < 360) | (xx > 640))
    # hairpin (pot) near right bang
    pin_box = (xx > 570) & (xx < 700) & (yy > 185) & (yy < 295)
    pin = op & pin_box & ~cl["skin"] & ~cl["white"]
    acc = bow | pin
    # remove tiny specks
    hm = (hair.astype(np.uint8) | acc.astype(np.uint8))
    hm = largest_components(hm, 40, keep=40)
    hm_f = blur_f(hm, 1.6)

    # weights
    side_w = smoothstep(110.0, 555.0, yy) * 0.95 + 0.05
    bang_w = smoothstep(110.0, 385.0, yy) * 0.45
    sx = smoothstep(375.0, 440.0, xx) * (1.0 - smoothstep(600.0, 665.0, xx))
    w = side_w * (1 - sx) + bang_w * sx
    # pin & bow area: slightly more rigid for the hairpin, bows follow buns
    w = w * hm_f
    w = cv2.GaussianBlur(w.astype(np.float32), (0, 0), 5.0)
    w = np.clip(w * 1.05, 0, 1)

    fw, fh = 384, 576
    small = cv2.resize(w, (fw, fh), interpolation=cv2.INTER_AREA)
    g = np.clip(small * 255, 0, 255).astype(np.uint8)
    Image.fromarray(g, "L").save(os.path.join(ASSETS, "flow.png"), optimize=True)
    print("flow", os.path.getsize(os.path.join(ASSETS, "flow.png")), "bytes")

    # debug overlay
    base = img[:, :, :3].astype(np.float32)
    heat = np.zeros_like(base)
    heat[:, :, 0] = w * 255
    heat[:, :, 1] = w * 180
    heat[:, :, 2] = w * 60
    vis = base * 0.45 + heat * 0.75 * (img[:, :, 3:4] > 100)
    vis = np.clip(vis, 0, 255).astype(np.uint8)
    Image.fromarray(vis).resize((W // 2, H // 2), Image.LANCZOS).save(os.path.join(DOCS, "_debug_flow.png"))


if __name__ == "__main__":
    print("== bodies ==")
    encode_bodies()
    print("== face maps ==")
    meta = build_face_maps()
    print("== flow ==")
    build_flow()
    meta.update(dict(size=[W, H], views=1))
    with open(os.path.join(ASSETS, "meta.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("meta:", json.dumps(meta, ensure_ascii=False))
