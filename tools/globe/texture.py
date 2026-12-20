# Draws the dotted world texture for the globe: Africa in EAIAG red, other land in grey.
# Land outlines: Natural Earth 1:110m land (public domain), saved here as land.geojson:
#   curl -o land.geojson https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson
import json, math, sys
from PIL import Image, ImageDraw
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from eaiag.shorts.render import AFRICA, MADAGASCAR, _inside

W, H = 4096, 2048
land = json.load(open("land.geojson", encoding="utf-8"))
polys = []
for f in land["features"]:
    g = f["geometry"]
    for p in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
        polys.append(p[0])
mask = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(mask)
for ring in polys:
    d.polygon([((lon + 180) / 360 * W, (90 - lat) / 180 * H) for lon, lat in ring], fill=255)
img = Image.new("RGB", (W, H), (243, 243, 243))
dr = ImageDraw.Draw(img)
step = 1.5
lat = -84
while lat <= 84:
    k = max(math.cos(math.radians(lat)), 0.05)
    lon = -180.0
    while lon < 180:
        x, y = (lon + 180) / 360 * W, (90 - lat) / 180 * H
        if mask.getpixel((int(x) % W, min(int(y), H - 1))):
            africa = _inside(AFRICA, lon, lat) or _inside(MADAGASCAR, lon, lat)
            col = (219, 0, 17) if africa else (178, 178, 174)
            r = 4.2
            dr.ellipse([x - r / k, y - r, x + r / k, y + r], fill=col)
        lon += step / k
    lat += step
img.save("texture.png")
print("ok")
