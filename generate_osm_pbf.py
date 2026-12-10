"""
generate_osm_pbf.py  —  همان خروجی generate_osm.py (osm.js)، ولی بدون سرورهای Overpass

به‌جای صدها درخواست به Overpass، کل نقشه‌ی ایران را یک بار از Geofabrik دانلود می‌کند
(فایل iran-latest.osm.pbf، حدود ۲۰۰ تا ۳۰۰ مگابایت) و شهرها/روستاها و جاده‌ها را روی همین کامپیوتر جدا می‌کند.
نکته: فایل Geofabrik فقط خاک ایران را دارد؛ آبادی‌ها و جاده‌های آن‌سوی مرز در osm.js نمی‌آیند.

اجرا:
  python -m pip install osmium requests shapely
  python generate_osm_pbf.py
  اگر دانلود از داخل اسکریپت نشد، فایل را با مرورگر از آدرس URL پایین بگیر و کنار همین اسکریپت بگذار.
"""
import json, os, sys, time
import requests
import osmium
from shapely.geometry import LineString

BBOX = (43.5, 24.5, 63.8, 40.0)      # lon_min, lat_min, lon_max, lat_max — همان محدوده‌ی generate_light.py
SIMPLIFY_DEG = 0.0015                # ساده‌سازی جاده‌ها (~150 متر) تا فایل برای موبایل سبک بماند
PBF = "iran-latest.osm.pbf"
URL = "https://download.geofabrik.de/asia/iran-latest.osm.pbf"
PLACE_CODE = {"city": 3, "town": 2, "village": 1}
ROAD_CODE = {"motorway": 3, "trunk": 2, "primary": 1}


def download():
    if os.path.exists(PBF) and os.path.getsize(PBF) > 10_000_000:
        print(f"{PBF} از قبل هست ({os.path.getsize(PBF)/1e6:.0f} MB)، دانلود نمی‌شود.")
        return
    print("دانلود", URL)
    tmp = PBF + ".part"
    with requests.get(URL, stream=True, timeout=(30, 120), headers={"User-Agent": "astro-dark-sky-site/1.0"}) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        done, last = 0, 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if done - last > 20_000_000:
                    last = done
                    print(f"  {done/1e6:.0f} / {total/1e6:.0f} MB" if total else f"  {done/1e6:.0f} MB")
    os.replace(tmp, PBF)
    print("دانلود تمام شد.")


def pop(tags):
    try:
        return int(str(tags.get("population", "0")).replace(",", "").split()[0])
    except ValueError:
        return 0


def inside(lat, lon):
    return BBOX[1] <= lat <= BBOX[3] and BBOX[0] <= lon <= BBOX[2]


def main():
    download()
    print("جدا کردن آبادی‌ها و جاده‌ها (چند دقیقه طول می‌کشد) ...")
    places, roads = [], []
    fp = (osmium.FileProcessor(PBF)
          .with_locations()
          .with_filter(osmium.filter.KeyFilter("place", "highway")))
    for obj in fp:
        if obj.is_node():
            t = obj.tags.get("place")
            if t not in PLACE_CODE or not obj.location.valid():
                continue
            lat, lon = obj.location.lat, obj.location.lon
            if not inside(lat, lon):
                continue
            tags = {k: v for k, v in obj.tags}
            name = tags.get("name:fa") or tags.get("name") or ""
            places.append([round(lat, 4), round(lon, 4), PLACE_CODE[t], pop(tags), name])
        elif obj.is_way():
            h = obj.tags.get("highway")
            if h not in ROAD_CODE:
                continue
            coords = [(n.lon, n.lat) for n in obj.nodes if n.location.valid()]
            if len(coords) < 2 or not any(inside(la, lo) for lo, la in coords):
                continue
            pts = list(LineString(coords).simplify(SIMPLIFY_DEG, preserve_topology=False).coords)
            if len(pts) < 2:
                continue
            flat = [ROAD_CODE[h], 1 if obj.tags.get("lit") == "yes" else 0]
            plat, plon = 0, 0
            for lon, lat in pts:                 # کدگذاری تفاضلی ×10000 برای فایل کوچک‌تر
                ilat, ilon = round(lat * 1e4), round(lon * 1e4)
                flat += [ilat - plat, ilon - plon]
                plat, plon = ilat, ilon
            roads.append(flat)

    data = {"bbox": BBOX, "places": places, "roads": roads,
            "made": time.strftime("%Y-%m-%d"), "src": "© OpenStreetMap contributors (ODbL)"}
    s = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    open("osm.json", "w", encoding="utf-8").write(s)
    open("osm.js", "w", encoding="utf-8").write("window.OSMD=" + s + ";\n")
    c = [p[2] for p in places]
    print(f"\nشهر: {c.count(3)}  شهرک: {c.count(2)}  روستا: {c.count(1)}  جاده: {len(roads)}  حجم: {len(s.encode())/1e6:.1f} MB")


if __name__ == "__main__":
    main()
