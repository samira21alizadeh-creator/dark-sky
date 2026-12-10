"""
generate_light.py  —  لایه‌ی آلودگی نوری برای سایت عکاسی نجومی (index.html)

داده: NASA Black Marble VNP46A4 (میانگین سالانه‌ی تابش شبانه، بدون برف)
مدل: درخشندگی آسمان در سمت‌الرأس = جمع نور همه‌ی پیکسل‌ها با کرنل d^-2.5 (Walker/Garstang)
خروجی:
  light.png   تصویر 16 بیتی (کانال R = بایت بالا، G = بایت پایین) از log10 نسبت درخشش مصنوعی به طبیعی
  light.json  متادیتا (مرزهای جغرافیایی، نحوه‌ی رمزگذاری)
  light.js    همان دو فایل بالا در یک فایل؛ index.html حتی از روی دیسک (file://) هم آن را می‌خواند

راه‌اندازی (یک بار):
  1) حساب رایگان در https://urs.earthdata.nasa.gov  ->  Profile  ->  Generate Token
  2) pip install blackmarblepy geopandas shapely scipy pillow numpy
  3) export BLACKMARBLE_TOKEN="توکن"        (ویندوز: set BLACKMARBLE_TOKEN=توکن)
اجرا:
  python generate_light.py
  سپس light.js (و اگر خواستی light.png و light.json) را کنار index.html بگذار.

کالیبراسیون (مهم برای عدد SQM دقیق):
  اگر با دستگاه SQM یا اپ اندازه‌گیری داری، در CALIB وارد کن: (عرض, طول, SQM اندازه‌گیری‌شده).
  اسکریپت ضریب C را طوری تنظیم می‌کند که مدل با اندازه‌گیری‌ها جور شود.
  بدون اندازه‌گیری، از یک لنگر تقریبی استفاده می‌شود (ANCHOR) و عددها فقط تقریبی‌اند.
"""
import os, sys, json, base64, io, glob
import numpy as np
from scipy.signal import fftconvolve
from PIL import Image

# ----------------------------- تنظیمات -----------------------------
YEARS = [2025, 2024, 2023, 2022]   # اولین سالی که موجود باشد استفاده می‌شود
BBOX = (43.5, 24.5, 63.8, 40.0)    # محدوده‌ی خروجی: lon_min, lat_min, lon_max, lat_max (ایران)
PAD_DEG = 2.0                      # حاشیه‌ی اضافه تا نور شهرهای آن‌سوی مرز (بغداد، باکو، دبی، هرات...) هم حساب شود
FACTOR = 3                         # میانگین 3x3 پیکسل (~1.4 کیلومتر) تا فایل برای موبایل سبک بماند
R_KM = 250                         # شعاع اثر نور شهرها
D0_KM = 1.0                        # حداقل فاصله (جلوگیری از بی‌نهایت شدن)
EXT_KM = 120                       # میرایی اتمسفر/انحنای زمین برای فاصله‌های دور (None = خاموش)
FLOOR = 0.4                        # نویز کف سنجنده (nW/cm²/sr) — کم می‌شود تا بیابان‌ها «درخشان» نشوند
NATURAL_SQM = 22.0                 # درخشندگی آسمان طبیعی در سمت‌الرأس (mag/arcsec²) — مبنای جدول بورتل
CACHE_DIR = "bm_cache"             # فایل‌های دانلودشده اینجا می‌مانند تا دوباره دانلود نشوند

CALIB = [
    # (lat, lon, sqm_measured),  مثال: (35.70, 51.40, 17.6),
]
# لنگر تقریبی وقتی CALIB خالی است: روشن‌ترین 0.05٪ پیکسل‌ها (هسته‌ی کلان‌شهرها) ≈ این SQM
ANCHOR_PERCENTILE, ANCHOR_SQM = 99.95, 17.8

CHECK = {"تهران": (35.70, 51.40), "مشهد": (36.30, 59.60), "اصفهان": (32.65, 51.67),
         "کویر مرنجاب": (34.30, 51.80), "شهداد (کلوت)": (30.40, 57.70), "دماوند": (35.95, 52.11)}
# -------------------------------------------------------------------


def fetch_radiance():
    """دانلود VNP46A4 و برگرداندن (آرایه، عرض‌ها، طول‌ها). با هر دو نسخه‌ی قدیم و جدید blackmarblepy کار می‌کند."""
    import geopandas as gpd
    from shapely.geometry import box
    token = os.environ.get("BLACKMARBLE_TOKEN")
    if not token:
        sys.exit("BLACKMARBLE_TOKEN تنظیم نشده. راهنمای بالای فایل را ببین.")
    lon0, lat0, lon1, lat1 = BBOX
    gdf = gpd.GeoDataFrame(geometry=[box(lon0 - PAD_DEG, lat0 - PAD_DEG, lon1 + PAD_DEG, lat1 + PAD_DEG)], crs="EPSG:4326")
    os.makedirs(CACHE_DIR, exist_ok=True)

    def run(year):
        date = f"{year}-01-01"
        try:                                   # API جدید (2025+)
            from blackmarble import BlackMarble
            bm = BlackMarble(token=token, output_directory=CACHE_DIR)
            import datetime
            return bm.raster(gdf, product_id="VNP46A4", date_range=datetime.date(year, 1, 1))
        except ImportError:
            pass
        from blackmarble.raster import bm_raster   # API قدیم
        kw = dict(product_id="VNP46A4", date_range=date, bearer=token)
        for extra in (dict(variable="NearNadir_Composite_Snow_Free", file_directory=CACHE_DIR, file_skip_if_exists=True),
                      dict(file_directory=CACHE_DIR), {}):
            try:
                return bm_raster(gdf, **kw, **extra)
            except TypeError:
                continue

    last = None
    for y in YEARS:
        try:
            print(f"دریافت داده‌ی سال {y} ...")
            ds = run(y)
            if ds is not None:
                print("سال استفاده‌شده:", y)
                break
        except Exception as e:                 # آن سال هنوز منتشر نشده یا خطای شبکه
            last = e
            print(f"  سال {y} در دسترس نبود: {e}")
    else:
        sys.exit(f"هیچ سالی دانلود نشد. آخرین خطا: {last}")

    names = list(ds.data_vars)
    var = next((n for n in names if "Snow_Free" in n and "Num" not in n and "Std" not in n and "Quality" not in n), names[0])
    print("متغیر:", var)
    da = ds[var].squeeze()
    if "time" in da.dims:
        da = da.isel(time=-1)
    ydim, xdim = da.dims[-2], da.dims[-1]
    return da.values.astype("float32"), da[ydim].values.astype("float64"), da[xdim].values.astype("float64"), y


def sky_ratio(a, ys, xs):
    """آرایه‌ی تابش -> نسبت درخشش مصنوعی به طبیعی (بدون ضریب C)، روی شبکه‌ی کوچک‌شده.
    خروجی: (R0, lat_edges(top,bottom), lon_edges(left,right), dx_km, dy_km)"""
    a = np.nan_to_num(a, nan=0.0)
    if ys[0] < ys[-1]:                          # شمال بالا
        a, ys = a[::-1], ys[::-1]
    if xs[0] > xs[-1]:
        a, xs = a[:, ::-1], xs[::-1]
    a[(a < 0) | (a > 6000)] = 0                 # مقادیر پرکننده (65535*0.1)
    a = np.maximum(a - FLOOR, 0)

    h, w = (a.shape[0] // FACTOR) * FACTOR, (a.shape[1] // FACTOR) * FACTOR
    rad = a[:h, :w].reshape(h // FACTOR, FACTOR, w // FACTOR, FACTOR).mean(axis=(1, 3))

    sy, sx = abs(ys[1] - ys[0]), abs(xs[1] - xs[0])          # گام پیکسل اصلی (درجه)
    top, left = ys[0] + sy / 2, xs[0] - sx / 2                # لبه‌ها، نه مرکز پیکسل
    bottom, right = top - h * sy, left + w * sx
    lat_mid = (top + bottom) / 2
    dy_km = 110.57 * sy * FACTOR
    dx_km = 111.32 * np.cos(np.radians(lat_mid)) * sx * FACTOR

    ny, nx = int(np.ceil(R_KM / dy_km)), int(np.ceil(R_KM / dx_km))
    yy, xx = np.mgrid[-ny:ny + 1, -nx:nx + 1]
    d = np.hypot(xx * dx_km, yy * dy_km)
    K = np.maximum(d, D0_KM) ** -2.5
    if EXT_KM:
        K *= np.exp(-d / EXT_KM)
    K[d > R_KM] = 0
    R0 = dy_km * dx_km * fftconvolve(rad, K.astype("float32"), mode="same")
    return np.maximum(R0, 0), (top, bottom), (left, right), dx_km, dy_km


def sample(arr, lat_e, lon_e, lat, lon):
    i = int((lat_e[0] - lat) / (lat_e[0] - lat_e[1]) * arr.shape[0])
    j = int((lon - lon_e[0]) / (lon_e[1] - lon_e[0]) * arr.shape[1])
    return float(arr[min(max(i, 0), arr.shape[0] - 1), min(max(j, 0), arr.shape[1] - 1)])


def sqm_from_ratio(r):
    return NATURAL_SQM - 2.5 * np.log10(1 + r)


def calibrate(R0, lat_e, lon_e):
    if CALIB:
        cs = []
        for lat, lon, sqm in CALIB:
            target = 10 ** ((NATURAL_SQM - sqm) / 2.5) - 1      # نسبت مورد انتظار
            model = sample(R0, lat_e, lon_e, lat, lon)
            if model > 0 and target > 0:
                cs.append(target / model)
        if cs:
            C = float(np.exp(np.median(np.log(cs))))
            print(f"C از {len(cs)} اندازه‌گیری: {C:.4g}")
            return C, "measured"
    ref = float(np.percentile(R0[R0 > 0], ANCHOR_PERCENTILE))
    target = 10 ** ((NATURAL_SQM - ANCHOR_SQM) / 2.5) - 1
    C = target / ref
    print(f"C تقریبی (بدون اندازه‌گیری): {C:.4g} — برای دقت بیشتر CALIB را پر کن")
    return C, "anchor"


def crop(R, lat_e, lon_e):
    """بریدن حاشیه‌ی PAD و برگرداندن محدوده‌ی BBOX."""
    lon0, lat0, lon1, lat1 = BBOX
    H, W = R.shape
    fy = lambda lat: (lat_e[0] - lat) / (lat_e[0] - lat_e[1]) * H
    fx = lambda lon: (lon - lon_e[0]) / (lon_e[1] - lon_e[0]) * W
    i0, i1 = max(int(np.floor(fy(lat1))), 0), min(int(np.ceil(fy(lat0))), H)
    j0, j1 = max(int(np.floor(fx(lon0))), 0), min(int(np.ceil(fx(lon1))), W)
    ky = (lat_e[0] - lat_e[1]) / H
    kx = (lon_e[1] - lon_e[0]) / W
    return R[i0:i1, j0:j1], (lat_e[0] - i0 * ky, lat_e[0] - i1 * ky), (lon_e[0] + j0 * kx, lon_e[0] + j1 * kx)


def encode(R):
    """log10(R) در بازه‌ی [-3, 3] به 16 بیت -> PNG رنگی (R=بالا، G=پایین، B=0)."""
    v = np.log10(np.maximum(R, 1e-3))
    q = np.clip(np.round((v + 3) / 6 * 65535), 0, 65535).astype("uint16") & 0xFFF0   # 12 بیت کافی است و فایل را کوچک می‌کند
    rgb = np.zeros(q.shape + (3,), "uint8")
    rgb[..., 0], rgb[..., 1] = q >> 8, q & 255
    return Image.fromarray(rgb, "RGB")


def write_outputs(R, lat_e, lon_e, meta_extra, outdir="."):
    img = encode(R)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    png = buf.getvalue()
    meta = dict(north=lat_e[0], south=lat_e[1], west=lon_e[0], east=lon_e[1],
                w=R.shape[1], h=R.shape[0], enc="log10R_-3_3_u16_RG", natural_sqm=NATURAL_SQM, **meta_extra)
    with open(os.path.join(outdir, "light.png"), "wb") as f:
        f.write(png)
    with open(os.path.join(outdir, "light.json"), "w") as f:
        json.dump(meta, f)
    with open(os.path.join(outdir, "light.js"), "w") as f:
        f.write("window.LIGHT=" + json.dumps(dict(meta=meta, png="data:image/png;base64," + base64.b64encode(png).decode())) + ";\n")
    print(f"light.png  {R.shape[1]}x{R.shape[0]}  {len(png)/1e6:.1f} MB")
    return meta


def main():
    a, ys, xs, year = fetch_radiance()
    R0, lat_e, lon_e, dx, dy = sky_ratio(a, ys, xs)
    C, how = calibrate(R0, lat_e, lon_e)
    R, lat_c, lon_c = crop(C * R0, lat_e, lon_e)
    meta = write_outputs(R, lat_c, lon_c, dict(year=year, C=C, calibration=how, cell_km=round((dx + dy) / 2, 2)))
    print(json.dumps(meta, ensure_ascii=False))
    print("\nبررسی (SQM تخمینی):")
    for name, (lat, lon) in CHECK.items():
        r = sample(R, lat_c, lon_c, lat, lon)
        print(f"  {name:14s} نسبت={r:8.3f}   SQM≈{sqm_from_ratio(r):.2f}")


if __name__ == "__main__":
    main()
