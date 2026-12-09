"""
generate_osm.py  —  منابع نور محلی از OpenStreetMap برای سایت «آسمان تاریک»

چه می‌گیرد:
  - شهرها، شهرک‌ها و روستاها (place=city|town|village) با نام فارسی و جمعیت (اگر ثبت شده باشد)
  - آزادراه، بزرگراه و جاده‌های اصلی (highway=motorway|trunk|primary)
چرا:
  داده‌ی ناسا روشنایی آسمان را می‌دهد، ولی برای عکاسی «نور مستقیم» نزدیک (چراغ روستا، چراغ ماشین‌ها
  در اتوبان) هم مهم است و برای رسیدن به محل، جاده لازم است. سایت از این فایل برای این‌ها استفاده می‌کند:
  نمایش روی نقشه، جریمه‌ی «نور محلی» در امتیاز، و نشان دادن نزدیک‌ترین روستا و فاصله تا جاده.

اجرا:
  pip install requests shapely
  python generate_osm.py
  خروجی osm.js را کنار index.html بگذار.   (حدود ۵ تا ۱۵ دقیقه، بسته به شلوغی سرور Overpass)
"""
import json, time, sys
import requests
from shapely.geometry import LineString

BBOX = (43.5, 24.5, 63.8, 40.0)      # lon_min, lat_min, lon_max, lat_max — همان محدوده‌ی generate_light.py
TILES = 4                            # محدوده به 4x4 تکه تقسیم می‌شود تا سرور خطای زمان نگیرد
SIMPLIFY_DEG = 0.0015                # ساده‌سازی جاده‌ها (~150 متر) تا فایل برای موبایل سبک بماند
SERVERS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
PLACE_CODE = {"city": 3, "town": 2, "village": 1}
ROAD_CODE = {"motorway": 3, "trunk": 2, "primary": 1}
UA = {"User-Agent": "astro-dark-sky-site/1.0 (personal use)"}


def overpass(q):
    for attempt in range(6):
        url = SERVERS[attempt % len(SERVERS)]
        try:
            r = requests.post(url, data={"data": q}, headers=UA, timeout=400)
            if r.status_code == 200:
                return r.json()["elements"]
            print(f"   {url.split('/')[2]}: HTTP {r.status_code}، دوباره…")
        except Exception as e:
            print(f"   {url.split('/')[2]}: {e}، دوباره…")
        time.sleep(15 * (attempt + 1))
    sys.exit("سرورهای Overpass جواب ندادند. کمی بعد دوباره اجرا کن.")


def tiles():
    lon0, lat0, lon1, lat1 = BBOX
    dx, dy = (lon1 - lon0) / TILES, (lat1 - lat0) / TILES
    for i in range(TILES):
        for j in range(TILES):
            yield (lat0 + i * dy, lon0 + j * dx, lat0 + (i + 1) * dy, lon0 + (j + 1) * dx)   # s,w,n,e


def pop(tags):
    try:
        return int(str(tags.get("population", "0")).replace(",", "").split()[0])
    except ValueError:
        return 0


def main():
    places, roads = {}, {}
    for k, (s, w, n, e) in enumerate(tiles(), 1):
        b = f"{s:.3f},{w:.3f},{n:.3f},{e:.3f}"
        print(f"تکه‌ی {k} از {TILES * TILES}  ({b})")
        for el in overpass(f'[out:json][timeout:300];node["place"~"^(city|town|village)$"]({b});out tags qt;'):
            t = el.get("tags", {})
            name = t.get("name:fa") or t.get("name") or ""
            places[el["id"]] = [round(el["lat"], 4), round(el["lon"], 4), PLACE_CODE[t["place"]], pop(t), name]
        time.sleep(2)
        for el in overpass(f'[out:json][timeout:300];way["highway"~"^(motorway|trunk|primary)$"]({b});out tags geom qt;'):
            if el["id"] in roads or "geometry" not in el:
                continue
            coords = [(p["lon"], p["lat"]) for p in el["geometry"] if p]
            if len(coords) < 2:
                continue
            line = LineString(coords).simplify(SIMPLIFY_DEG, preserve_topology=False)
            pts = list(line.coords)
            if len(pts) < 2:
                continue
            flat = [ROAD_CODE[el["tags"]["highway"]], 1 if el["tags"].get("lit") == "yes" else 0]
            plat, plon = 0, 0
            for lon, lat in pts:                 # کدگذاری تفاضلی ×10000 برای فایل کوچک‌تر
                ilat, ilon = round(lat * 1e4), round(lon * 1e4)
                flat += [ilat - plat, ilon - plon]
                plat, plon = ilat, ilon
            roads[el["id"]] = flat
        time.sleep(2)

    data = {"bbox": BBOX, "places": list(places.values()), "roads": list(roads.values()),
            "made": time.strftime("%Y-%m-%d"), "src": "© OpenStreetMap contributors (ODbL)"}
    s = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    open("osm.json", "w", encoding="utf-8").write(s)
    open("osm.js", "w", encoding="utf-8").write("window.OSMD=" + s + ";\n")
    c = [p[2] for p in data["places"]]
    print(f"\nشهر: {c.count(3)}  شهرک: {c.count(2)}  روستا: {c.count(1)}  جاده: {len(roads)}  حجم: {len(s.encode())/1e6:.1f} MB")


if __name__ == "__main__":
    main()
