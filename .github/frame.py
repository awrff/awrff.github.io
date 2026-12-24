"""Collect public-domain film frames. All dialogue in the catalogue is editorially selected."""
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote
from io import BytesIO
import hashlib, json, re, requests
import av
from PIL import Image

root = Path('a-frame-a-day')
reserve = Path('.github/reserve')
reserve.mkdir(exist_ok=True)
feed = root / 'feed.json'
history = json.loads(feed.read_text())
day = datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
session = requests.Session()
session.headers['User-Agent'] = 'AFrameADay/1.0 (https://github.com/awrff/awrff.github.io)'
catalog = [
 ('The Shawshank Redemption',1994,'Get busy living, or get busy dying.'),
 ('Interstellar',2014,'We used to look up at the sky and wonder at our place in the stars.'),
 ('霸王别姬',1993,'说好了一辈子，差一年，一个月，一天，一个时辰，都不算一辈子！'),
 ('Night of the Living Dead',1968,'They’re coming to get you, Barbara.'),
 ('The General',1926,'There were two loves in his life.'),
 ('The Cabinet of Dr. Caligari',1920,'There are spirits... They are all around us...'),
 ('Metropolis',1927,'The mediator between the head and the hands must be the heart!'),
 ('Nosferatu',1922,'Is this your wife? What a lovely throat!'),
 ('The Wizard of Oz',1939,'There’s no place like home.'),
 ('Casablanca',1942,'Here’s looking at you, kid.'),
 ('The Matrix',1999,'There is no spoon.'),
 ('The Godfather',1972,"I’m gonna make him an offer he can’t refuse."),
 ('The Third Man',1949,'Leave death to the professionals.'),
 ('It’s a Wonderful Life',1946,'Every time a bell rings, an angel gets his wings.'),
 ('Psycho',1960,'We all go a little mad sometimes.'),
 ('The Gold Rush',1925,'The Lone Prospector'),
 ('Modern Times',1936,'Buck up – never say die.'),
 ('City Lights',1931,'You can see now?'),
 ('The Great Dictator',1940,'You are not machines! You are not cattle! You are men!'),
]
def save(file, obj):
    file.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')

synopses = json.loads(Path(__file__).with_name('synopses.json').read_text(encoding='utf-8'))

def add_synopsis(entry):
    key = f"{entry['year']} {entry['title']}"
    info = synopses.get(key, entry.get('synopsis', {}))
    if not all(info.get(lang, {}).get(field, '').strip()
               for lang in ('zh', 'en') for field in ('title', 'summary')):
        print(f'::warning::Missing bilingual synopsis for {key}')
        return False
    entry['synopsis'] = info
    return True

for row in history:
    add_synopsis(row)
save(feed, history)
def download(url):
    if not url.startswith('https://upload.wikimedia.org/'): raise ValueError('Unexpected host')
    with session.get(url,timeout=18,stream=True,allow_redirects=False) as r:
        r.raise_for_status()
        image = Image.open(BytesIO(r.raw.read(24000000)))
        if not (2048 <= image.width <= 4096 and 850 <= image.height <= 3200): raise ValueError(image.size)
        return image.convert('RGB')
def candidates(title,year):
    if year == 1968:
        name='Zombies_NightoftheLivingDead.jpg'
        md=hashlib.md5(name.encode()).hexdigest()
        yield 'https://upload.wikimedia.org/wikipedia/commons/'+md[0]+'/'+md[:2]+'/'+name, name
    params=dict(action='query',format='json',generator='search',gsrnamespace=6,
        gsrsearch=f'"{title}" "{year}" "screenshot" filetype:bitmap',gsrlimit=8,
        prop='imageinfo',iiprop='url|size|extmetadata')
    r=session.get('https://commons.wikimedia.org/w/api.php',params=params,timeout=12)
    r.raise_for_status()
    for page in r.json().get('query',{}).get('pages',{}).values():
        info=page['imageinfo'][0]
        if info['width']<2048 or info['height']<850: continue
        meta=info['extmetadata']
        if meta.get('LicenseShortName',{}).get('value')!='Public domain': continue
        desc=re.sub('<[^>]*>',' ',meta.get('ImageDescription',{}).get('value','')).lower()
        if title.lower() not in desc or str(year) not in desc: continue
        if not re.search('screenshot|film frame|screen capture|截[图圖]',desc): continue
        if re.search('trailer|poster|promotion|colorized|upscaled|title card|subtitled|logo',desc): continue
        yield info['url'],page['title'][5:]
def collect(title,year,line):
    details = dict(title=title, year=year)
    if not add_synopsis(details):
        return
    slug=hashlib.sha256((title+str(year)).encode()).hexdigest()[:14]
    if title=='The Cabinet of Dr. Caligari' and year==1920:
        name='Das_Cabinet_des_Dr._Caligari.webm'
        md=hashlib.md5(name.encode()).hexdigest()
        url='https://upload.wikimedia.org/wikipedia/commons/'+md[0]+'/'+md[:2]+'/'+name
        source='https://commons.wikimedia.org/wiki/File:'+name
        with session.get(url,headers={'Range':'bytes=0-199999999'},stream=True,timeout=60) as response:
            response.raise_for_status()
            raw=BytesIO(response.raw.read(200000000))
        with av.open(raw,format='webm') as movie:
            video=movie.streams.video[0]
            video.thread_type='AUTO'
            movie.seek(0)
            for frame in movie.decode(video=0):
                if frame.time is None or frame.time<150: continue
                picture=frame.to_image()
                if picture.size!=(2880,2160): raise ValueError(picture.size)
                picture.save(reserve/(slug+'.webp'),quality=94)
                save(reserve/(slug+'.json'),dict(**details,quote=line,image=slug+'.webp',
                    credit='Robert Wiene · Wikimedia Commons · Public domain · English intertitle translation',
                    source=source+'#t=150',dialogue=source))
                print('Collected',title,picture.size)
                return
    wiki={2014:'Interstellar_(film)',1993:'霸王別姬_(電影)'}.get(year,title.replace(' ','_'))
    dialogue=('https://zh.wikiquote.org/zh-cn/' if year==1993 else 'https://en.wikiquote.org/wiki/')+quote(wiki)
    if year==1968: dialogue='https://www.rev.com/transcripts/night-of-the-living-dead-1968'
    for url,name in candidates(title,year):
        try:
            image=download(url)
            if year!=1968:
                res=session.get(dialogue,timeout=12)
                res.raise_for_status()
                norm=lambda t: re.sub(r'[^\w]','',re.sub('<[^>]*>','',t)).lower()
                if norm(line) not in norm(res.text): continue
            image.save(reserve/(slug+'.webp'),quality=93)
            save(reserve/(slug+'.json'),dict(**details,quote=line,image=slug+'.webp',
                credit='Wikimedia Commons · Public domain (US) · WebP',
                source='https://commons.wikimedia.org/wiki/File:'+quote(name.replace(' ','_')),dialogue=dialogue))
            print('Collected',title,image.size)
            return
        except Exception as e: print('Skipped',name,str(e)[:140])

def pending():
    return sorted(reserve.glob('*.json'))
used={row['title'] for row in history}|{json.loads(p.read_text())['title'] for p in pending()}
old=set(pending())
for title,year,line in catalog:
    if len(pending())>=5: break
    if title in used: continue
    try: collect(title,year,line)
    except Exception as error: print(title,str(error)[:120])
if history[0]['day']<day:
    for p in sorted(pending(),key=lambda x:x in old):
        entry=json.loads(p.read_text())
        if not add_synopsis(entry): continue
        if any(row['title']==entry['title'] for row in history): continue
        (reserve/entry['image']).rename(root/entry['image'])
        p.unlink()
        history.insert(0,dict(entry,day=day))
        save(feed,history)
        print('Published',entry['title'])
        break
    else: print('::warning::No eligible film available. Previous feature retained.')
if not pending(): print('::warning::Reserve is empty.')

