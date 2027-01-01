"""網頁用的手寫字型：只取全站用到的字，做成小字型檔放在 /assets/fonts/（build.py 會自動呼叫）。

- 平常不用自己跑：加新詩後照常執行 build.py，有新的字才會上網補抓，沒有新字就不連網。
- 沒有網路也不會壞：會印出提醒，缺的字先用手機內建的字型顯示，下次有網路重跑 build.py 就會補上。
"""
import hashlib, json, os, re, urllib.parse, urllib.request
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'fonts')
REC = os.path.join(OUT, 'chars.json')
MARK = '__FONTV__'   # build.py 先寫這個記號，最後換成字型版本號
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'
VOID = {'img', 'br', 'hr', 'input', 'meta', 'link', 'source', 'path', 'rect', 'circle', 'line', 'use', 'ins'}
ASCII = {chr(c) for c in range(0x21, 0x7f)}
# 檔名: (Google Fonts 名稱, CSS 名稱, 粗細, 用到的文字)
FACES = {
    'iansui':       ('Iansui', 'Iansui', 400, 'zh'),
    'klee-one-400': ('Klee+One:wght@400', 'Klee One', 400, 'ja'),
    'klee-one-600': ('Klee+One:wght@600', 'Klee One', 600, 'ja-title'),
    'shippori-500': ('Shippori+Mincho:wght@500', 'Shippori Mincho', 500, 'en'),
}
MAIN = {'ja': ('klee-one-600', 'klee-one-400'), 'zh': ('iansui',), 'en': ('shippori-500',)}   # 每種語言的頁面先載這些（日文標題是粗體，另一個檔）


class _Text(HTMLParser):
    def __init__(self, sets):
        super().__init__(); self.sets, self.stack = sets, []

    def handle_starttag(self, tag, attrs):
        if tag in VOID: return
        _, lang, title = self.stack[-1] if self.stack else ('', '', False)
        self.stack.append((tag, dict(attrs).get('data-l') or lang, title or tag in ('h1', 'h2', 'h3')))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag: del self.stack[i:]; break

    def handle_data(self, data):
        if not self.stack or any(t in ('script', 'style', 'head') for t, *_ in self.stack): return
        add(self.sets, data, self.stack[-1][1], self.stack[-1][2])


def add(sets, data, lang='', title=False):
    cs = {c for c in data if c.isprintable() and not c.isspace()}
    for k in ([lang] if lang else ['ja', 'zh', 'en']):
        sets[k] |= cs
        if k == 'ja' and title: sets['ja-title'] |= cs


def css(lang):
    """放進 <head>：先載這種語言的手寫字，其他的用到才載"""
    faces = ''.join(f'@font-face{{font-family:"{name}";font-weight:{w};font-display:swap;'
                    f'src:url("/assets/fonts/{f}.woff2?v={MARK}") format("woff2")}}\n' for f, (_, name, w, _k) in FACES.items())
    pre = ''.join(f'<link rel="preload" href="/assets/fonts/{f}.woff2?v={MARK}" as="font" type="font/woff2" crossorigin>\n' for f in MAIN[lang])
    return (f'{pre}<style>\n{faces}</style>')


def _get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30).read()


def _download(need):
    files = {}
    for f, (family, *_r, key) in FACES.items():
        sheet = _get(f'https://fonts.googleapis.com/css2?family={family}&text={urllib.parse.quote("".join(need[key]))}').decode()
        urls = re.findall(r'url\((https://fonts\.gstatic\.com/[^)]+)\)', sheet)
        if len(urls) != 1: raise ValueError(f'{f}：預期 1 個字型檔，拿到 {len(urls)} 個')
        files[f] = _get(urls[0])
        if files[f][:4] != b'wOF2': raise ValueError(f'{f}：不是 woff2')
    os.makedirs(OUT, exist_ok=True)
    for f, data in files.items():   # 四個都抓成功才一起寫入
        open(os.path.join(OUT, f + '.woff2'), 'wb').write(data)
        print(f'  字型 {f} {len(data) / 1024:.0f} KB')
    json.dump({k: ''.join(v) for k, v in need.items()}, open(REC, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def finish(pages, scripts=()):
    """pages：這次產生的所有頁面路徑。補抓缺的字，再把版本號寫進每一頁"""
    sets = {k: set(ASCII) for k in ('ja', 'ja-title', 'zh', 'en')}
    for p in pages:
        _Text(sets).feed(open(p, encoding='utf-8').read())
    for s in scripts:   # app.js 會顯示的訊息
        add(sets, ''.join(c for c in re.sub(r'/\*[\s\S]*?\*/|(?m:^\s*//.*$)', '', open(s, encoding='utf-8').read()) if ord(c) > 0x2e7f))
    have = json.load(open(REC, encoding='utf-8')) if os.path.exists(REC) else {}
    lack = {k: ''.join(sorted(v - set(have.get(k, '')))) for k, v in sets.items()}
    if any(lack.values()):
        print('字型有新的字：' + ''.join(sorted(set(''.join(lack.values()))))[:60])
        try:
            _download({k: sorted(v | set(have.get(k, ''))) for k, v in sets.items()})
        except Exception as e:
            print(f'⚠️ 字型沒有更新（{e}）。頁面照常可用，缺的字會用內建字型；有網路時重跑 build.py 就會補上')
    h = hashlib.md5()
    for f in FACES:
        p = os.path.join(OUT, f + '.woff2')
        if os.path.exists(p): h.update(open(p, 'rb').read())
    ver = h.hexdigest()[:8]
    for p in pages:
        s = open(p, encoding='utf-8').read(); open(p, 'w', encoding='utf-8').write(s.replace(MARK, ver))
    print(f'字型版本 {ver}')
