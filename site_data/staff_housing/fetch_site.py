"""Teaching Staff Housing (OSM way 742815118, Smouha): outline + OSM buildings -> satellite tiles z19 + overlay.
Run from the project root: python site_data/staff_housing/fetch_site.py"""
import io, json, math, os, urllib.request
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SITE_ID = 742815118
Z = 19
d = json.load(open(os.path.join(HERE, "osm_staff_housing.json"), encoding="utf8"))
site = next(e for e in d["elements"] if e["id"] == SITE_ID)
outline = [(p["lat"], p["lon"]) for p in site["geometry"]]
blds = [{"id": e["id"], "tags": e.get("tags", {}), "latlon": [(p["lat"], p["lon"]) for p in e["geometry"]]}
        for e in d["elements"] if "building" in e.get("tags", {}) and e["id"] != 97409679]
json.dump({"outline": outline, "buildings": blds}, open(os.path.join(HERE, "site_latlon.json"), "w"), indent=1)

pad = 0.0006
la0, la1 = min(p[0] for p in outline) - pad, max(p[0] for p in outline) + pad
lo0, lo1 = min(p[1] for p in outline) - pad, max(p[1] for p in outline) + pad


def px(lat, lon):
    n = 2 ** Z * 256
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


x0, y0 = px(la1, lo0); x1, y1 = px(la0, lo1)
tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
for tx in range(tx0, tx1 + 1):
    for ty in range(ty0, ty1 + 1):
        u = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/%d/%d/%d" % (Z, ty, tx)
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "smouha-research/1.0"}), timeout=60)
        img.paste(Image.open(io.BytesIO(r.read())).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))
ox, oy = tx0 * 256, ty0 * 256
img.save(os.path.join(HERE, "staff_z19.png"))
ov = img.copy(); dr = ImageDraw.Draw(ov)
P = [(px(a, b)[0] - ox, px(a, b)[1] - oy) for a, b in outline]
dr.line(P + [P[0]], fill=(255, 0, 0), width=3)
for b in blds:
    Q = [(px(a, c)[0] - ox, px(a, c)[1] - oy) for a, c in b["latlon"]]
    dr.line(Q + [Q[0]], fill=(255, 255, 0), width=2)
ov.save(os.path.join(HERE, "staff_z19_outline.png"))
mpp = 156543.03 * math.cos(math.radians(sum(p[0] for p in outline) / len(outline))) / 2 ** Z
json.dump({"zoom": Z, "origin_px": [ox, oy], "size": img.size, "m_per_px": mpp},
          open(os.path.join(HERE, "staff_z19_georef.json"), "w"))
print(img.size, "m/px=%.4f" % mpp)
