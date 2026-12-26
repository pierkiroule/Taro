import json,re,time,html
from pathlib import Path
from io import BytesIO
import requests
from PIL import Image,ImageOps
root=Path(__file__).resolve().parents[1]
def load(name):
 p=root/'data'/name
 return json.loads(p.read_text()) if p.exists() else []
deck=load('forest.json')
catalog=load('phenomena.json')
pool=load('phenomena-candidates.json')
out=root/'data/phenomena-candidates.json'
folder=root/'images/phenomena'
folder.mkdir(parents=True,exist_ok=True)
s=requests.Session()
s.headers['User-Agent']='TaroNatureDeck/2.0 (https://github.com/pierkiroule/Taro)'
def get(url,params=None):
 for attempt in range(3):
  try:
   r=s.get(url,params=params,timeout=30);r.raise_for_status();return r
  except requests.RequestException:
   if attempt==2: raise
   time.sleep(2**attempt)
def clean(v): return html.unescape(re.sub('<[^>]+>','',v or '')).strip()
def dh(im):
 p=list(im.convert('L').resize((9,8)).getdata())
 return sum((p[y*9+x]>p[y*9+x+1])<<(y*8+x) for y in range(8) for x in range(8))
sources={c.get('source') for c in deck+pool}
hashes=[]
for c in deck+pool:
 try:
  with Image.open(root/c['image']) as im: hashes.append(dh(im))
 except (OSError,KeyError): pass
api='https://commons.wikimedia.org/w/api.php'
def query(**kw): return get(api,dict(action='query',format='json',**kw)).json()
def pages(cat):
 queue=[('Category:'+cat,0)];seen=set()
 while queue and len(seen)<8:
  name,depth=queue.pop(0)
  if name in seen: continue
  seen.add(name)
  p=query(generator='categorymembers',gcmtitle=name,gcmtype='file',gcmlimit=30,prop='imageinfo',iiprop='url|extmetadata|mime',iiurlwidth=900)
  yield from p.get('query',{}).get('pages',{}).values()
  if depth<2:
   sub=query(list='categorymembers',cmtitle=name,cmtype='subcat',cmlimit=8)
   queue.extend((x['title'],depth+1) for x in sub.get('query',{}).get('categorymembers',[]))
for item in catalog:
 count=sum(c['phenomenonId']==item['id'] for c in pool)
 if count>=2: continue
 try:
  for page in pages(item['category']):
   if count>=2: break
   try:
    info=page['imageinfo'][0];m=info.get('extmetadata',{})
    def val(k): return clean(m.get(k,{}).get('value',''))
    license=val('LicenseShortName');source=info.get('descriptionurl');author=val('Artist')
    if not re.fullmatch(r'CC0(?: 1\.0)?|Public domain(?: mark 1\.0)?|CC BY(?:-SA)? [1-4]\.\d',license,re.I): continue
    if not source or source in sources or not author or not info.get('thumburl'): continue
    if info.get('mime') not in ('image/jpeg','image/png','image/webp'): continue
    im=ImageOps.exif_transpose(Image.open(BytesIO(get(info['thumburl']).content))).convert('RGB')
    if min(im.size)<300: continue
    h=dh(im)
    if any((h^old).bit_count()<=5 for old in hashes): continue
    ident='commons-'+str(page['pageid']);image='images/phenomena/'+ident+'.webp'
    im.thumbnail((900,900));im.save(root/image,'WEBP',quality=78)
    pool.append(dict(id=ident,phenomenonId=item['id'],title=item['title'],family=item['family'],image=image,source=source,author=author,license=license,licenseUrl=val('LicenseUrl'),description=val('ImageDescription'),query=page['title'],reviewed=False))
    sources.add(source);hashes.append(h);count+=1
    out.write_text(json.dumps(pool,ensure_ascii=False,indent=2))
    time.sleep(.5)
   except (KeyError,ValueError,OSError,requests.RequestException) as e: print('skip',e,flush=True)
 except (ValueError,requests.RequestException) as e: print('error',e,flush=True)
 print(item['title'],count,'candidates',flush=True)
out.write_text(json.dumps(pool,ensure_ascii=False,indent=2))
print('Covered',len({c['phenomenonId'] for c in pool}),'of',len(catalog),flush=True)
