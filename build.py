"""builds the fat finger site assets from the kit (../brand, ../memes) and writes site/assets/manifest.js
(window.FINGER). renders whatever exists right now: a missing meme folder or manifest = empty gallery (hidden).
re-run any time new memes or poses land:

    python build.py

brand art (world wallpaper, finger, og image, favicons, app icons) is made here from ../brand. outputs are cached
by mtime, so re-runs only redo what changed.

set the links once the coin is live (rewrites the CONFIG block at the top of app.js, then rebuilds):

    python build.py --ca <mint address>          # also fills pump + dex links from the mint
    python build.py --x https://x.com/<handle> --telegram https://t.me/<group>

point a domain at it later (writes CNAME and switches every absolute url in the meta tags):

    python build.py --domain fatfinger.xyz       # --domain "" goes back to the github pages url
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SITE = Path(__file__).resolve().parent
KIT = SITE.parent
ASSETS = SITE / "assets"
BRAND = KIT / "brand"
IMG = (".png", ".jpg", ".jpeg", ".gif", ".webp")
SKIP = re.compile(r"(contact[-_]?sheet|^sheet|preview|strip|^_)", re.I)
FONT = SITE / "fonts" / "Fredoka.ttf"
PAGES = "https://realdoomsman.github.io/fat-finger/"


def origin():
    cname = SITE / "CNAME"
    if cname.is_file() and cname.read_text(encoding="utf-8").strip():
        return f"https://{cname.read_text(encoding='utf-8').strip()}/"
    return PAGES


def title_from(name):
    """'03_fat_fingered.png' -> 'fat fingered'"""
    stem = re.sub(r"^\d+[_-]*", "", Path(name).stem)
    return stem.replace("_", " ").replace("-", " ").strip() or Path(name).stem


def rel(p):
    return p.relative_to(SITE).as_posix()


def stale(dest, *srcs):
    """dest is missing or older than any of its sources (or this script)"""
    if not dest.exists():
        return True
    t = dest.stat().st_mtime
    return any(s.stat().st_mtime > t for s in srcs + (Path(__file__),))


def prune(folder, keep):
    if folder.is_dir():
        for d in folder.iterdir():
            if d.is_file() and d.name not in keep:
                d.unlink()


def copy(src, dest):
    if not dest.exists() or dest.stat().st_size != src.stat().st_size or dest.stat().st_mtime < src.stat().st_mtime:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)


def webp(src, dest, max_side, quality):
    """webp copy at most max_side on the long side (never upscaled). keeps alpha."""
    if not stale(dest, src):
        return
    with Image.open(src) as im:
        im.seek(0)
        im = im.convert("RGBA")
        im.thumbnail((max_side, max_side), Image.LANCZOS)
        if im.getchannel("A").getextrema()[0] == 255:
            im = im.convert("RGB")
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, "WEBP", quality=quality, method=6)


def font(size, weight=700):
    try:
        f = ImageFont.truetype(str(FONT), size)
        try:
            f.set_variation_by_axes([weight, 100])  # wght, wdth
        except (OSError, AttributeError):
            pass
        return f
    except OSError:  # font missing: pillow's own, still renders something
        return ImageFont.load_default(size)


# ------------------------------------------------------------------ meme gallery

def load_manifest(folder):
    mf = folder / "manifest.json"
    if not mf.exists():
        return []
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"  ! {mf} unreadable ({e}); scanning folder instead")
        return []
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [])
    return [d if isinstance(d, dict) else {"file": d} for d in data if isinstance(d, (dict, str))]


def pick(d, *keys):
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def outdated(f):
    """made before the current character: older than brand/pfp.png by more than one render batch (a re-render writes
    the poses, then the pfp, within seconds; memes come after it)."""
    pfp = BRAND / "pfp.png"
    return pfp.is_file() and f.stat().st_mtime < pfp.stat().st_mtime - 60


def gallery(section):
    """[{src, file, title, alt, caption, w, h, thumb, view}] in manifest order, then any other numbered image files
    in the folder. src = the original (download), view = light webp for the big picture, thumb = webp for the grid."""
    folder = KIT / section
    dest = ASSETS / section
    if not folder.is_dir():
        shutil.rmtree(dest, ignore_errors=True)
        return []
    entries, seen = [], set()
    for d in load_manifest(folder):
        p = pick(d, "file", "src", "png", "image", "path")
        if not p:
            continue
        f = folder / p if (folder / p).is_file() else folder / Path(p).name
        if f.is_file() and f.suffix.lower() in IMG and f.name not in seen:
            seen.add(f.name)
            entries.append((f, d))
    listed = bool(seen)  # next to a manifest only numbered extras count
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.suffix.lower() in IMG and f.name not in seen and not SKIP.search(f.stem) and (not listed or f.name[0].isdigit()):
            seen.add(f.name)
            entries.append((f, {}))
    out, keep, keep_t, keep_v = [], set(), set(), set()
    for f, d in entries:
        if outdated(f):
            print(f"  ! skipping {f.name}: made before the current brand/pfp.png (old character)")
            continue
        try:  # full decode: a meme still being written by another process gets skipped, not half-copied
            with Image.open(f) as im:
                w, h = im.size
                im.load()
        except Exception as e:
            print(f"  ! skipping {f.name} for now: {e}")
            continue
        copy(f, dest / f.name)
        keep.add(f.name)
        item = {"src": rel(dest / f.name), "file": f.name, "w": w, "h": h,
                "title": pick(d, "title", "name") or title_from(f.name),
                "alt": pick(d, "alt", "description"),
                "caption": pick(d, "caption", "text")}
        if f.suffix.lower() != ".gif":
            t = dest / "t" / (f.stem + ".webp")
            webp(f, t, 560, 80)
            keep_t.add(t.name)
            item["thumb"] = rel(t)
            if max(w, h) > 1300 or f.stat().st_size > 400_000:
                v = dest / "v" / (f.stem + ".webp")
                webp(f, v, 1400, 86)
                keep_v.add(v.name)
                item["view"] = rel(v)
        out.append(item)
    prune(dest, keep)
    prune(dest / "t", keep_t)
    prune(dest / "v", keep_v)
    return out


# ------------------------------------------------------------------ brand art

HILL = KIT.parent / "berd-coin" / "brand" / "bliss-empty.png"  # the seamless default hill (read only)


def world_src():
    """the seamless default hill (the same one tools/compose_pfp.py grades for the kit); brand/sky-empty.png is the
    fallback. either way the wall is committed with the site, so a box without both keeps the last one."""
    return next((p for p in (HILL, BRAND / "sky-empty.png") if p.is_file()), None)


def world(src):
    """square sky + hill, graded like the pfp: horizon at ~2/3, deep blue sky up top, punchy, oversharpened."""
    im = Image.open(src).convert("RGB")
    size = 2400
    if src == HILL:  # same framing + grade as tools/compose_pfp.py backdrop()
        s = 1.5
        big = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
        top = int(im.height * 0.488 * s - 0.66 * im.width)
        x0 = (big.width - im.width) // 2
        im = big.crop((x0, top, x0 + im.width, top + im.width))
        im = im.filter(ImageFilter.GaussianBlur(1.4))  # the source's hill edge is stair-stepped; soften before upscaling
    im = im.resize((size, size), Image.LANCZOS)
    im = ImageEnhance.Color(im).enhance(1.75 if src == HILL else 1.12)
    im = ImageEnhance.Contrast(im).enhance(1.18 if src == HILL else 1.08)
    if src == HILL:
        grad = np.clip(1 - np.arange(size) / (size * 0.64), 0, 1) ** 0.8 * 185 / 255
        deep = np.array([6, 32, 175], np.float32)
        a = np.asarray(im).astype(np.float32)
        a = a * (1 - grad[:, None, None]) + deep * grad[:, None, None]
        im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    return im.filter(ImageFilter.UnsharpMask(radius=2.0, percent=110, threshold=2))


def cutout():
    """brand/finger-cut.png: the character without the world. an existing cutout is always reused (other kit tools make
    it too); only when it's missing is it made here from brand/pfp.png with rembg, written to a temp file and swapped in
    whole. to redo it after new art lands, delete brand/finger-cut.png and re-run."""
    pfp, cut = BRAND / "pfp.png", BRAND / "finger-cut.png"
    if cut.is_file():
        if outdated(cut):
            print("  ! brand/finger-cut.png is older than brand/pfp.png; delete it to re-cut from the new pfp")
        return cut
    import os
    models = Path.home() / ".rembg" / "models"
    name = next((m for m in ("bria-rmbg", "isnet-general-use", "u2net") if (models / m / f"{m}.onnx").is_file()), "isnet-general-use")
    os.environ.setdefault("U2NET_HOME", str(models / name))
    from rembg import new_session, remove
    print(f"  cutting the finger out of pfp.png ({name})")
    out = remove(Image.open(pfp).convert("RGB"), session=new_session(name))
    out = out.crop(out.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox())
    tmp = cut.with_name(f".finger-cut.{os.getpid()}.png")
    out.save(tmp)
    tmp.replace(cut)
    return cut


def trim(cut):
    """crop to the character and kill the green grass fringe rembg leaves on the edges: he's tan (red >= green)
    everywhere, so green above red is always spill from the hill."""
    box = cut.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    cut = cut.crop(box) if box else cut
    a = np.asarray(cut).copy()
    r, g = a[..., 0].astype(np.int16), a[..., 1].astype(np.int16)
    a[..., 1] = np.minimum(g, r).astype(np.uint8)
    return Image.fromarray(a, "RGBA")


def head_crop(cut):
    """the face end of the finger (nail + eyes + mouth), square, found from the alpha: the body's width a little below
    the top sets the size, so it works for any pose that stands upright."""
    a = np.asarray(cut.getchannel("A")) > 128
    h, w = a.shape
    rows = np.where(a.any(1))[0]
    top = rows[0]
    probe = min(h - 1, top + int(0.2 * h))
    xs = np.where(a[probe])[0]
    body_w = xs[-1] - xs[0]
    cx = (xs[0] + xs[-1]) / 2
    side = int(min(w, h, body_w * 1.8))
    x0 = int(max(0, min(w - side, cx - side / 2)))
    y0 = int(max(0, top - side * 0.03))
    return cut.crop((x0, y0, x0 + side, y0 + side))


def shadow_text(img, xy, text, fnt, fill=(255, 255, 255), depth=0, blur=8, alpha=170):
    """white text, dark ink outline, blue extrude + soft drop shadow (same look as the site's wordmark)"""
    ink = (7, 20, 71)
    sw = max(2, round(fnt.size * 0.035))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((xy[0] + 4, xy[1] + depth + 10), text, font=fnt, fill=(0, 12, 70, alpha), stroke_width=sw)
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    d = ImageDraw.Draw(img)
    for i in range(depth, 0, -1):
        t = i / max(depth, 1)
        c = (round(58 - 48 * t), round(99 - 68 * t), round(224 - 112 * t))
        d.text((xy[0], xy[1] + i), text, font=fnt, fill=c, stroke_width=sw, stroke_fill=ink)
    d.text(xy, text, font=fnt, fill=fill, stroke_width=sw, stroke_fill=ink)


def og_image(wall, cut, dest):
    W, H = 1200, 630
    bg = wall.resize((W, W), Image.LANCZOS).crop((0, 360, W, 360 + H)).convert("RGBA")
    f = cut.copy()
    fh = 640
    f = f.resize((round(f.width * fh / f.height), fh), Image.LANCZOS)
    fx = W - f.width - 40
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((fx + 20, H - 40, fx + f.width - 20, H + 40), fill=(0, 40, 0, 120))
    bg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
    bg.alpha_composite(f, (fx, H - fh + 40))
    shadow_text(bg, (64, 60), "fat", font(190), depth=12)
    shadow_text(bg, (64, 230), "finger", font(190), depth=12)
    shadow_text(bg, (72, 478), "the finger decides.", font(54, 600), depth=4, blur=6)
    shadow_text(bg, (74, 552), "$FINGER", font(40, 700), depth=3, blur=5)
    tmp = dest.with_suffix(".tmp.png")
    bg.convert("RGB").quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).save(tmp, optimize=True)
    tmp.replace(dest)


def brand():
    out = {}
    dest = ASSETS / "brand"
    dest.mkdir(parents=True, exist_ok=True)
    cut_src = cutout()
    # the world (sky + hill, no character), see world_src(). with no source the last wall stays (it's committed with
    # the site), and only a first build with neither falls back to the pfp.
    sky_src = world_src()
    wall_big, wall_900 = dest / "wall-2400.jpg", dest / "wall-900.jpg"
    if sky_src and (stale(wall_big, sky_src) or stale(wall_900, sky_src)):
        wall = world(sky_src)
    elif not wall_big.is_file():
        wall = Image.open(BRAND / "pfp.png").convert("RGB")
    else:
        wall = None
    if wall is not None:
        wall.resize((2400, 2400), Image.LANCZOS).save(wall_big, quality=80, optimize=True, progressive=True)
        wall.resize((900, 900), Image.LANCZOS).save(wall_900, quality=80, optimize=True, progressive=True)
    made = {"brand/wall-2400.jpg": wall_big, "brand/wall-900.jpg": wall_900,
            "brand/finger.webp": dest / "finger.webp", "brand/head.png": dest / "head.png", "og.png": ASSETS / "og.png",
            "favicon.ico": ASSETS / "favicon.ico", "favicon-32.png": ASSETS / "favicon-32.png",
            "favicon-64.png": ASSETS / "favicon-64.png", "apple-touch-icon.png": ASSETS / "apple-touch-icon.png",
            "icon-192.png": ASSETS / "icon-192.png", "icon-512.png": ASSETS / "icon-512.png"}
    if any(stale(p, cut_src, wall_big) for k, p in made.items() if not k.startswith("brand/wall")):
        cut = trim(Image.open(cut_src).convert("RGBA"))
        wall = Image.open(wall_big).convert("RGB").resize((1600, 1600), Image.LANCZOS)
        f = cut.copy()
        f.thumbnail((1100, 1100), Image.LANCZOS)
        f.save(dest / "finger.webp", "WEBP", quality=88, method=6)
        og_image(wall, cut, ASSETS / "og.png")
        head = head_crop(cut)
        head.resize((96, 96), Image.LANCZOS).save(dest / "head.png", optimize=True)
        for size, name in ((32, "favicon-32.png"), (64, "favicon-64.png")):
            head.resize((size, size), Image.LANCZOS).save(ASSETS / name, optimize=True)
        head.resize((48, 48), Image.LANCZOS).save(ASSETS / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
        # app icons on the sky (ios fills transparency with black)
        sky = wall.crop((820, 100, 1460, 740)).resize((512, 512), Image.LANCZOS).convert("RGBA")
        big = head.resize((430, 430), Image.LANCZOS)
        sky.alpha_composite(big, (41, 60))
        for size, name in ((180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")):
            sky.resize((size, size), Image.LANCZOS).convert("RGB").save(ASSETS / name, optimize=True)
    for k, p in made.items():
        out[Path(k).stem] = rel(p)
    # extra poses (brand/poses/*): light webp copies the page uses as illustrations (old-character ones stay off)
    poses = {}
    pdir = dest / "poses"
    keep = set()
    if (BRAND / "poses").is_dir():
        for src in sorted((BRAND / "poses").iterdir()):
            if src.suffix.lower() in IMG and not SKIP.search(src.stem):
                if outdated(src):
                    print(f"  ! skipping pose {src.name}: made before the current brand/pfp.png (old character)")
                    continue
                try:
                    with Image.open(src) as im:
                        im.load()
                except Exception as e:
                    print(f"  ! skipping pose {src.name} for now: {e}")
                    continue
                t = pdir / (src.stem + ".webp")
                webp(src, t, 900, 84)
                keep.add(t.name)
                poses[src.stem] = rel(t)
    prune(pdir, keep)
    out["poses"] = poses
    return out


# ------------------------------------------------------------------ config + domain

CONFIG_RE = re.compile(r"(const CONFIG = \{)(.*?)(\};)", re.S)


def set_config(updates):
    app = SITE / "app.js"
    src = app.read_text(encoding="utf-8")
    m = CONFIG_RE.search(src)
    if not m:
        raise SystemExit("app.js: CONFIG block not found")
    body = m.group(2)
    for k, v in updates.items():
        body, n = re.subn(rf'(\b{k}:\s*)"[^"]*"', lambda mm: mm.group(1) + json.dumps(v), body, count=1)
        if not n:
            raise SystemExit(f"app.js: CONFIG.{k} not found")
        print(f"CONFIG.{k} = {v!r}")
    app.write_text(src[:m.start(2)] + body + src[m.end(2):], encoding="utf-8")


def set_domain(domain):
    domain = re.sub(r"^https?://", "", domain.strip()).strip("/").lower()
    cname = SITE / "CNAME"
    if domain:
        if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", domain):
            raise SystemExit(f"--domain {domain!r} doesn't look like a domain")
        cname.write_text(domain + "\n", encoding="utf-8")
    else:
        cname.unlink(missing_ok=True)
    print("origin:", origin())


def apply_origin():
    """every absolute url (canonical, og/twitter, 404 base, robots sitemap) follows CNAME or the pages url"""
    o = origin()
    page = SITE / "index.html"
    html = page.read_text(encoding="utf-8")
    html = re.sub(r'(<link rel="canonical" href=")[^"]*(")', rf"\g<1>{o}\g<2>", html)
    html = re.sub(r'(<meta property="og:url" content=")[^"]*(")', rf"\g<1>{o}\g<2>", html)
    html = re.sub(r'((?:property="og:image"|name="twitter:image") content=")[^"]*(")', rf"\g<1>{o}assets/og.png\g<2>", html)
    page.write_text(html, encoding="utf-8")
    nf = SITE / "404.html"
    if nf.is_file():
        nf.write_text(re.sub(r'(<base href=")[^"]*(")', rf"\g<1>{o}\g<2>", nf.read_text(encoding="utf-8")), encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {o}sitemap.xml\n", encoding="utf-8")
    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{o}</loc></url>\n</urlset>\n", encoding="utf-8")


def args():
    p = argparse.ArgumentParser(description="build the fat finger site; optionally set CONFIG links / domain")
    p.add_argument("--ca", help="token mint address (also sets pump + dex links unless given)")
    p.add_argument("--x", help="full https url of the x account")
    p.add_argument("--pump", help="full https url")
    p.add_argument("--dex", help="full https url")
    p.add_argument("--telegram", help="full https url")
    p.add_argument("--domain", help='custom domain, e.g. fatfinger.xyz (writes CNAME). "" removes it')
    a = p.parse_args()
    up = {}
    if a.ca is not None:
        ca = a.ca.strip()
        if ca and not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", ca):
            raise SystemExit(f"--ca {ca!r} doesn't look like a solana address")
        up["ca"] = ca
        up["pump"] = f"https://pump.fun/coin/{ca}" if ca else ""
        up["dex"] = f"https://dexscreener.com/solana/{ca}" if ca else ""
    for k in ("x", "pump", "dex", "telegram"):
        v = getattr(a, k)
        if v is not None:
            v = v.strip()
            if v and not v.startswith("https://"):
                raise SystemExit(f"--{k} must be a full https:// url")
            up[k] = v
    if up:
        set_config(up)
    if a.domain is not None:
        set_domain(a.domain)


def stamp():
    """?v=<content hash> on the css/js links so a push shows up right away, not after the pages cache expires; the
    finger's real pixel size on its <img> tags so the layout doesn't jump when the art changes"""
    with Image.open(ASSETS / "brand" / "finger.webp") as im:
        fw, fh = im.size
    for page in (SITE / "index.html", SITE / "404.html"):
        if not page.is_file():
            continue
        html = page.read_text(encoding="utf-8")
        html = re.sub(r'(<img src="assets/brand/finger\.webp"[^>]*?width=")\d+(" height=")\d+', rf"\g<1>{fw}\g<2>{fh}", html)
        if page.name == "index.html":
            for name in ("style.css", "app.js", "assets/manifest.js"):
                v = hashlib.md5((SITE / name).read_bytes()).hexdigest()[:8]
                html = re.sub(rf'(["\']){re.escape(name)}(\?v=[0-9a-f]*)?(["\'])', rf"\g<1>{name}?v={v}\g<3>", html)
        page.write_text(html, encoding="utf-8")


def main():
    args()
    ASSETS.mkdir(exist_ok=True)
    data = {"brand": brand(), "memes": gallery("memes")}
    js = "// generated by build.py. do not edit by hand; re-run python build.py\nwindow.FINGER = " + \
        json.dumps(data, indent=1, ensure_ascii=False) + ";\n"
    (ASSETS / "manifest.js").write_text(js, encoding="utf-8")
    print(f"built assets/manifest.js: {len(data['brand']['poses'])} poses, {len(data['memes'])} memes")
    apply_origin()
    stamp()


if __name__ == "__main__":
    main()
