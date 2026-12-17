#!/usr/bin/env python3
"""Lee el catálogo de tecnicesports.com y genera formacio/buscador/productos.json.
Sin dependencias externas. Uso:  python3 tools/actualitza_cataleg.py [--cache DIR]
--cache DIR  lee las fichas desde DIR/<slug>.html en lugar de descargarlas (pruebas)."""
import gzip, html, json, os, re, sys, time, urllib.request
from datetime import datetime, timezone

BASE = 'https://tecnicesports.com/'
CATS = {  # slug de categoría -> (grupo, subgrupo)
    'esqui/esqui-con-fijacion': ('esqui', 'pack'),
    'esqui/esquis-alpinos': ('esqui', 'sin-fijacion'),
    'esqui/esquis-de-travesia': ('esqui', 'travesia'),
    'esqui/botas': ('bota', 'alpina'),
    'esqui/fijaciones-alpinas': ('fijacion', 'alpina'),
    'esqui/fijaciones-de-montana': ('fijacion', 'montana'),
    'snowboard/botas-blandas': ('snow', 'bota'),
    'snowboard/fijaciones-de-bota-blanda': ('snow', 'fijacion'),
    'snowboard/tabla-freestyle': ('snow', 'tabla'),
}
ACCESORIO = re.compile(r'CRAMPON|RAMPANT|LEASH|TRAXION|CARABINER|^SOLE PLATE|^1X2 PLATE|ADJUST|^POWERRAIL BRAKE', re.I)
PRESENTACION = {'ATOMIC': 'atomic', 'HEAD': 'head', 'SALOMON': 'salomon', 'FISCHER': 'fischer', 'NORDICA': 'nordica',
    'ROSSIGNOL': 'rossignol', 'LANGE': 'lange', 'TECNICA': 'tecnica', 'DALBELLO': 'dalbello', 'NITRO': 'nitro',
    'RIDE': 'nitro', 'BLIZZARD': 'otras', 'DYNASTAR': 'otras', 'VÖLKL-SKI': 'otras', 'VÖLKL': 'otras', 'KÄSTLE': 'otras',
    'ELAN': 'otras', 'VAN DEER': 'otras', 'ROXA': 'otras', 'TYROLIA': 'otras', 'LOOK': 'otras', 'K2': 'otras',
    'MOVEMENT': 'travesia', 'ATK': 'travesia', 'DYNAFIT': 'travesia', 'DIAMIR': 'travesia', 'SKI TRAB': 'travesia'}
UA = 'TecnicEsports-Cataleg/1.0 (+formacio interna)'
PAUSA = 0.6

def baixa(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Encoding': 'gzip'})
    for intent in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                b = r.read()
                if r.headers.get('Content-Encoding') == 'gzip': b = gzip.decompress(b)
                time.sleep(PAUSA)
                return b.decode('utf-8', 'ignore')
        except Exception as e:
            print('  error', url, e, file=sys.stderr); time.sleep(3 * (intent + 1))
    return ''

def text(s):
    s = re.sub(r'<(script|style)[\s\S]*?</\1>', '', s); s = re.sub(r'<img[^>]*>', '', s)
    s = re.sub(r'<br\s*/?>|</p>|</li>|</h\d>', '\n', s); s = re.sub(r'<li[^>]*>', '- ', s); s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s)
    return re.sub(r'\n\s*\n+', '\n', re.sub(r'[ \t\xa0]+', ' ', s)).strip()

def llista_categoria(slug):
    """URLs de producto de una categoría (todas las páginas)."""
    urls, pag, total = [], 1, 1
    while pag <= total:
        h = baixa(BASE + slug + ('?page=%d' % pag if pag > 1 else ''))
        m = re.search(r'\((\d+) P[áa]ginas\)', h)
        if m: total = int(m.group(1))
        for u in re.findall(r'class="name"><a href="([^"]+)"', h):
            if u not in urls: urls.append(u)
        pag += 1
    return urls

def num(s):
    try: return float(str(s).replace(',', '.'))
    except Exception: return None

def norm_talla(t, grup):
    t = t.strip()
    if grup == 'bota':
        v = num(t)
        if v is None: return None
        if v >= 100: v = v / 10          # 285 -> 28.5
        return v if 15 <= v <= 35 else None
    if grup == 'esqui':
        v = num(t)
        return v if v and 60 <= v <= 210 else None
    return None

def busca(rx, s, grup=1, conv=num):
    m = re.search(rx, s, re.I)
    return conv(m.group(grup)) if m else None

def analitza(url, h, grup, sub):
    ld = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S) if '"Product"' in x]
    p = next((x for x in ld if x.get('offers')), ld[0] if ld else {})
    nom = html.unescape(re.sub(r'\s+-\s+[^-]+$', '', p.get('name', '')).strip()) if p else ''
    m = re.search(r'<h1[^>]*class="[^"]*page-title[^"]*"[^>]*>([^<]+)<', h)
    if m: nom = html.unescape(m.group(1)).strip()
    marca = (p.get('brand') or p.get('manufacturer') or '').strip().upper()
    if isinstance(p.get('brand'), dict): marca = p['brand'].get('name', '').upper()
    preu = num((p.get('offers') or {}).get('price'))
    m = re.search(r'class="product-price-old">([^<]+)<', h)
    preu_old = num(re.sub(r'[^\d,.]', '', m.group(1)).replace('.', '')) if m else None
    disp = (p.get('offers') or {}).get('availability', '')
    img = (p.get('image') or '').replace('\\/', '/')
    m = re.search(r'id="product_tabs-4">([\s\S]*?)(id="product_tabs-2"|class="product-blocks)', h)
    desc = text(m.group(1)) if m else html.unescape(p.get('description', ''))
    m = re.search(r'<div class="product-options">([\s\S]*?)<div class="button-group-page', h)
    talles = [html.unescape(x).strip() for x in re.findall(r'<option value="\d+">([^<]+)</option>', m.group(1))] if m else []
    d = (nom + ' \n' + desc)
    dl = d.lower()
    out = {'url': url, 'nom': nom, 'marca': marca, 'grup': grup, 'sub': sub, 'img': img, 'preu': preu, 'preu_old': preu_old,
           'disponible': 'InStock' in disp or not disp, 'talles': talles}
    # género
    if re.search(r'junior|júnior|infantil|niños|niñas|niño|niña|\bJR\b|\bJ\d\b|kids', d, re.I): out['genere'] = 'junior'
    elif re.search(r'\bmujer\b|\bwomen|\bW\b|esquiadoras', d) : out['genere'] = 'dona'
    elif re.search(r'\bhombre\b|\bmen\b', d, re.I): out['genere'] = 'home'
    else: out['genere'] = 'unisex'
    if grup == 'bota' or grup == 'esqui':
        out['talles_n'] = sorted({v for v in (norm_talla(t, grup) for t in talles) if v})
    niv = []
    if re.search(r'principiante|iniciaci|se inician|empez|primeros giros|aprender|progresi', dl): niv.append('inicio')
    if re.search(r'intermedi', dl): niv.append('intermedio')
    if re.search(r'avanzad|expert|exigente|competición', dl): niv.append('avanzado')
    out['nivel'] = niv
    if grup == 'esqui':
        tipus = []
        if sub == 'travesia' or re.search(r'travesía|touring|freetouring', dl): tipus.append('travesia')
        if re.search(r'freeride|freestyle|park|twin', dl): tipus.append('freeride')
        if re.search(r'all[- ]mountain|toda la montaña|polivalente', dl): tipus.append('allmountain')
        if re.search(r'REDSTER [GS]\d|FIS|WORLDCUP|EQUIPE|\bRC4\b|SPEED MASTER|FIREBIRD SRC|\bHERO\b|RACETIGER|^PRO S|H-POWER|E\.RACE', nom) or re.search(r'esquí de competición|esquí de carreras|pensado para (?:los )?(?:futuros )?corredores', dl): tipus.append('competicion')
        if re.search(r'pista|carving|piste', dl) or not tipus: tipus.append('pista')
        out['tipus'] = tipus
        m = re.search(r'(\d{3})[\s]*[-/][\s]*(\d{2,3}(?:[,.]\d)?)[\s]*[-/][\s]*(\d{3})', desc)
        out['patin'] = num(m.group(2)) if m else (busca(r'(?:patín|patin|cintura)(?: de)? (\d{2,3}(?:[,.]\d)?) ?mm', desc) or busca(r'(\d{2,3}(?:[,.]\d)?) ?mm bajo el pie', desc))
        if out['patin'] and not 55 <= out['patin'] <= 130: out['patin'] = None
        if not out['patin']:
            m = re.search(r'\b(\d{2,3})\b', nom)
            if m and 70 <= int(m.group(1)) <= 125 and not re.search(r'\d{2,3}\s*(?:GW|MN)|REDSTER|SPEED \d', nom[:m.end()+4]): out['patin'] = float(m.group(1))
        out['radio'] = busca(r'radio(?: de giro)?[^0-9]{0,25}(\d{1,2}(?:[,.]\d+)?) ?m\b', desc)
        out['con_fijacion'] = sub == 'pack'
    if grup == 'bota':
        out['flex'] = busca(r'flex(?: de| índice| index)?[^0-9]{0,12}(\d{2,3})', d) or busca(r'\b(\d{2,3})\b', nom)
        if out['flex'] and not 40 <= out['flex'] <= 150: out['flex'] = None
        out['horma'] = busca(r'horma[^.\n]{0,45}?(\d{2,3}(?:[,.]\d)?) ?mm', desc) or busca(r'(\d{2,3}) ?mm[^.\n]{0,10}\((?:HV|MV|LV)', desc)
        if out['horma'] and not 90 <= out['horma'] <= 110: out['horma'] = None
        if not out['horma']:
            out['horma'] = 102.0 if re.search(r'\bHV\b', nom) else (100.0 if re.search(r'\bMV\b', nom) else None)
        out['boa'] = bool(re.search(r'BOA', nom))
        out['gw'] = bool(re.search(r'\bGW\b|gripwalk', d, re.I))
        out['caminar'] = bool(re.search(r'walk|caminar|hike', dl))
        out['travesia'] = bool(re.search(r'travesía|inserts? tech|touring', dl))
    if grup == 'fijacion':
        out['din'] = busca(r'DIN[^0-9]{0,15}\d{1,2}(?:[,.]\d)?\s*(?:a|-|–)\s*(\d{1,2})', d)
        out['tipus_fix'] = 'hibrida' if re.search(r'SHIFT|HYBRID', nom) else ('montana' if sub == 'montana' else ('junior' if out['genere'] == 'junior' else 'alpina'))
    if grup == 'snow':
        out['snow'] = sub
    m = re.match(r'(?s)(.{60,260}?[.!?])\s', desc)
    out['resum'] = (m.group(1) if m else desc[:220]).strip()
    out['pres'] = PRESENTACION.get(marca)
    return out

def main():
    cache = sys.argv[sys.argv.index('--cache') + 1] if '--cache' in sys.argv else None
    dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'formacio', 'buscador', 'productos.json')
    prods, vistos = [], set()
    for slug, (grup, sub) in CATS.items():
        urls = json.load(open(os.path.join(cache, '_cats.json')))[slug] if cache else llista_categoria(slug)
        print(slug, len(urls), file=sys.stderr)
        for u in urls:
            if u in vistos: continue
            vistos.add(u)
            if cache:
                f = os.path.join(cache, u.rstrip('/').split('/')[-1] + '.html')
                h = open(f, encoding='utf-8', errors='ignore').read() if os.path.exists(f) else ''
            else:
                h = baixa(u)
            if not h: continue
            try: p = analitza(u, h, grup, sub)
            except Exception as e: print('  no se pudo leer', u, e, file=sys.stderr); continue
            if not p['nom'] or ACCESORIO.search(p['nom']) or p['preu'] is None: continue
            prods.append(p)
    if len(prods) < 100:
        sys.exit('Muy pocos productos (%d): no se sobrescribe el catálogo.' % len(prods))
    try:
        prev = json.load(open(dest, encoding='utf-8'))
        if prev.get('productos') == json.loads(json.dumps(prods, ensure_ascii=False)):
            print('Sin cambios en el catálogo', file=sys.stderr); return
    except Exception: pass
    out = {'actualizado': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'productos': prods}
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print('OK', len(prods), 'productos ->', dest, file=sys.stderr)

if __name__ == '__main__':
    main()
