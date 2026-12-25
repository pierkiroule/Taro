import json, re, time, io, os
from pathlib import Path
import requests
from PIL import Image, ImageOps
from html import unescape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "images"
OUT.mkdir(exist_ok=True)
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
session = requests.Session()
session.headers["User-Agent"] = "TaroVivant/1.0 (https://github.com/pierkiroule/Taro)"
api = "https://commons.wikimedia.org/w/api.php"
def clean(s):
    return unescape(re.sub(r"<[^>]*>", "", s or "")).strip()
def get(url, **kwargs):
    for attempt in range(4):
        try:
            r = session.get(url, timeout=40, **kwargs)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 3: raise
            time.sleep(2 ** attempt)
html = (ROOT / "index.html").read_text()
# Extract the existing five-string seed arrays (JSON-compatible literals).
pattern = r'\[(?:"(?:[^"\\]|\\.)*"\s*,\s*){4}"(?:[^"\\]|\\.)*"\]'
seeds = [json.loads(m.group()) for m in re.finditer(pattern, html)]
assert len(seeds) == 50, f"Expected 50 seeds, got {len(seeds)}"
manifest = DATA / "cards.json"
old = {c["id"]: c for c in json.loads(manifest.read_text())} if manifest.exists() else {}
cards = []
used = set()
for n, seed in enumerate(seeds, 1):
    key = f"{n:02}"
    path = OUT / (key + ".webp")
    prev = old.get(key)
    if prev and prev.get("query") == seed[0] and path.exists() and prev.get("source") not in used:
        cards.append(prev)
        used.add(prev["source"])
        continue
    try:
        pages = get(api, params=dict(action="query", generator="search", gsrsearch=seed[0]+" filetype:bitmap", gsrnamespace=6, gsrlimit=25, prop="imageinfo", iiprop="url|extmetadata|mime", iiurlwidth=900, format="json")).json().get("query", {}).get("pages", {})
        candidates = []
        for page in pages.values():
            i = page.get("imageinfo", [{}])[0]
            m = i.get("extmetadata", {})
            field = lambda k: clean(m.get(k, {}).get("value", ""))
            lic, author = field("LicenseShortName"), field("Artist")
            if not re.fullmatch(r"CC0|Public domain|CC BY(?:-SA)? [1-4]\.\d", lic, re.I): continue
            if not author or not i.get("thumburl") or not i.get("descriptionurl") or i["descriptionurl"] in used: continue
            candidates.append((0 if lic in ("CC0", "Public domain") else 1, page.get("index", 999), i, lic, author, field("ImageDescription"), field("LicenseUrl")))
        for _, _, i, lic, author, desc, license_url in sorted(candidates, key=lambda x:x[:2]):
            try:
                im = ImageOps.exif_transpose(Image.open(io.BytesIO(get(i["thumburl"]).content))).convert("RGB")
                im.thumbnail((900, 900))
                im.save(path, "WEBP", quality=78, method=6)
                cards.append(dict(id=key, query=seed[0], title=seed[1], fact=seed[2], question=seed[3], tags=seed[4].split(","), image="images/"+path.name, source=i["descriptionurl"], author=author, license=lic, licenseUrl=license_url, description=desc, reviewed=False))
                used.add(i["descriptionurl"])
                break
            except Exception as e:
                print(key, "candidate failed", e)
        else:
            print(key, "no suitable candidate")
    except Exception as e:
        print(key, "import failed", e)
    time.sleep(1)
manifest.write_text(json.dumps(cards, ensure_ascii=False, indent=2)+"\n")
print(f"Imported {len(cards)}/50 cards. Manual scientific and license review required.")
if len(cards) != 50:
    raise SystemExit(1)
