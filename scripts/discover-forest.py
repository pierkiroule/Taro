import json, time, re, html
from pathlib import Path
import requests
from PIL import Image, ImageOps
from io import BytesIO

root=Path(__file__).resolve().parents[1]
out=root/'data/forest-reservoir.json'
out.parent.mkdir(exist_ok=True)
folder=root/'images/forest-reservoir'
folder.mkdir(parents=True,exist_ok=True)
session=requests.Session()
session.headers['User-Agent']='TaroNatureDeck/1.0 (https://github.com/pierkiroule/Taro)'
def get(url,params=None):
    for attempt in range(6):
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
deck=load(root/'data/forest.json')
pool=load(out)
sources={c.get('source') for c in deck+pool}
hashes=[]
for c in deck+pool:
    try:
        with Image.open(root/c['image']) as im: hashes.append(fingerprint(im))
    except (OSError,KeyError): pass
ids={c.get('taxonId') for c in pool}
api='https://commons.wikimedia.org/w/api.php'
groups=["dew spider web","fern growing stone wall","leaf skeleton forest floor","rain ripples puddle","moss tree bark","tree roots rock","rotting log moss","forest sunbeams mist","lichen tree bark","fallen leaves forest path","fungi dead wood","fern fiddlehead","tree bark scar","ivy tree trunk","acorn germination","pine cone open closed","forest stream stones","water droplets leaf","frost leaves","tree canopy shadows","woodpecker holes tree","insect leaf mine","oak leaf gall","snail trail leaf","ant trail forest","seed dispersal dandelion","samara maple seeds","tree stump rings","young tree fallen log","forest pond reflection","leaf veins backlight","spider web branches","moss sporophytes","lichen rock","fallen branch decomposition","spring woodland flowers","autumn leaf colour","snow on branches","tree roots exposed","water droplets moss","bracket fungus log","bird feather forest floor","animal footprints mud","leaf litter earthworm","forest edge sunlight"]
def save():
    out.write_text(json.dumps(pool,ensure_ascii=False,indent=2))
for group in groups:
    if len(pool)+len(deck)>=100: break
    continuation={}
    accepted=0
    for batch in range(4):
        try:
            payload=get(api,dict(action='query',generator='search',gsrsearch=group+' filetype:bitmap' if batch==0 else group.split()[0]+' '+group.split()[-1]+' filetype:bitmap',gsrnamespace=6,gsrlimit=50,prop='imageinfo',iiprop='url|extmetadata|mime',iiurlwidth=900,format='json',**continuation)).json()
            pages=payload.get('query',{}).get('pages',{})
            print(group,'batch',batch,'files',len(pages),flush=True)
            for page in pages.values():
                if len(pool)+len(deck)>=100 or accepted>=5: break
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
                    image='images/forest-reservoir/'+ident+'.webp'
                    im.thumbnail((900,900))
                    im.save(root/image,'WEBP',quality=78)
                    pool.append(dict(id=ident,query=page['title'].removeprefix('File:'),title='',fact='',question='',tags=[],image=image,source=source,author=author,license=license,licenseUrl=val('LicenseUrl'),description=val('ImageDescription'),category=group,phenomenonCandidate=group,taxonId=None,reviewed=False))
                    sources.add(source); hashes.append(h); accepted+=1
                    save()
                    time.sleep(0.7)
                except (KeyError,ValueError,OSError,requests.RequestException) as e: print('candidate skipped',str(e),flush=True)
            continuation=payload.get('continue',{})
            if accepted>=5: break
            if not continuation and batch>=1: break
            if batch==0: continuation={}
            time.sleep(1)
        except (ValueError,requests.RequestException) as e:
            print('group failed',group,str(e),flush=True); break
save()
print('Reservoir:',len(pool),'candidates; visual suitability and editorial review pending',flush=True)
