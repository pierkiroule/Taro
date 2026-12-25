import json, time, re, html
from pathlib import Path
import requests
from PIL import Image, ImageOps
from io import BytesIO

root=Path(__file__).resolve().parents[1]
out=root/'data/reservoir.json'
out.parent.mkdir(exist_ok=True)
folder=root/'images/reservoir'
folder.mkdir(parents=True,exist_ok=True)
session=requests.Session()
session.headers['User-Agent']='TaroNatureDeck/1.0 (https://github.com/pierkiroule/Taro)'
def get(url,params=None):
    for attempt in range(4):
        try:
            r=session.get(url,params=params,timeout=45)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt==3: raise
            time.sleep(3*2**attempt)
def clean(s): return html.unescape(re.sub('<[^>]+>','',s or '')).strip()
def fingerprint(im):
    p=list(im.convert('L').resize((9,8)).getdata())
    return sum((p[y*9+x]>p[y*9+x+1])<<(y*8+x) for y in range(8) for x in range(8))
def load(p): return json.loads(p.read_text()) if p.exists() else []
deck=load(root/'data/cards.json')
pool=load(out)
sources={c.get('source') for c in deck+pool}
hashes=[]
for c in deck+pool:
    try:
        with Image.open(root/c['image']) as im: hashes.append(fingerprint(im))
    except (OSError,KeyError): pass
ids={c.get('taxonId') for c in pool}
api='https://commons.wikimedia.org/w/api.php'
groups=['Featured pictures of animals','Featured pictures of plants','Featured pictures of fungi','Featured pictures of insects','Featured pictures of birds','Featured pictures of amphibians','Featured pictures of reptiles','Featured pictures of fish','Featured pictures of molluscs','Featured pictures of lichens']
def save():
    out.write_text(json.dumps(pool,ensure_ascii=False,indent=2))
for group in groups:
    if len(pool)>=300: break
    continuation={}
    accepted=0
    for batch in range(4):
        try:
            payload=get(api,dict(action='query',generator='categorymembers',gcmtitle='Category:'+group,gcmtype='file',gcmlimit=40,prop='imageinfo',iiprop='url|extmetadata|mime',iiurlwidth=900,format='json',**continuation)).json()
            pages=payload.get('query',{}).get('pages',{})
            print(group,'batch',batch,'files',len(pages),flush=True)
            for page in pages.values():
                if len(pool)>=300 or accepted>=30: break
                try:
                    info=page['imageinfo'][0]
                    m=info.get('extmetadata',{})
                    def val(k): return clean(m.get(k,{}).get('value',''))
                    license=val('LicenseShortName')
                    if not re.fullmatch(r'CC0(?: 1\.0)?|Public domain(?: mark 1\.0)?|CC BY(?:-SA)? [1-4]\.\d',license,re.I): continue
                    source=info.get('descriptionurl')
                    author=val('Artist')
                    if not source or source in sources or not author or not info.get('thumburl'): continue
                    if info.get('mime') not in ('image/jpeg','image/png','image/webp','image/tiff'): continue
                    im=ImageOps.exif_transpose(Image.open(BytesIO(get(info['thumburl']).content))).convert('RGB')
                    if min(im.size)<300: continue
                    h=fingerprint(im)
                    if any((h^old).bit_count()<=5 for old in hashes): continue
                    ident='commons-'+str(page['pageid'])
                    image='images/reservoir/'+ident+'.webp'
                    im.thumbnail((900,900))
                    im.save(root/image,'WEBP',quality=78)
                    pool.append(dict(id=ident,query=page['title'].removeprefix('File:'),title='',fact='',question='',tags=[],image=image,source=source,author=author,license=license,licenseUrl=val('LicenseUrl'),description=val('ImageDescription'),category=group,taxonId=None,reviewed=False))
                    sources.add(source); hashes.append(h); accepted+=1
                    save()
                    time.sleep(0.7)
                except (KeyError,ValueError,OSError,requests.RequestException) as e: print('candidate skipped',str(e),flush=True)
            continuation=payload.get('continue',{})
            if not continuation or accepted>=30: break
            time.sleep(1)
        except (ValueError,requests.RequestException) as e:
            print('group failed',group,str(e),flush=True); break
save()
print('Reservoir:',len(pool),'candidates; taxonomy and editorial review pending',flush=True)
