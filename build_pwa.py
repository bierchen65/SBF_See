#!/usr/bin/env python3
"""
Baut die Offline-Version (PWA) der Quiz-App in den Ordner docs/.

Die Flask-App bleibt unverändert die Quelle: Dieses Skript nimmt
  - die Templates aus templates/ (und pwa/results.html),
  - die Fragen aus basisfragen.json / "Spezifische Fragen See.json",
  - pruefungsboegen.json und static/style.css
und erzeugt daraus statische Seiten, die ohne Server laufen. Die API-Aufrufe
der Seiten (fetch('/api/...')) beantwortet pwa/api.js direkt im Browser.

Nach jeder Änderung an Fragen, Keywords oder Templates neu ausführen:
    python build_pwa.py
und danach docs/ committen und pushen (GitHub Pages veröffentlicht docs/).
"""

import hashlib
import json
import re
import shutil
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

try:  # Zertifikate des Betriebssystems nutzen (hilft bei Virenscannern/Proxys mit eigenem Zertifikat)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

import app  # lädt Fragen, Unterkategorien und Prüfungsbögen genau wie die Flask-App

ROOT = Path(__file__).parent
PWA_SRC = ROOT / 'pwa'
OUT = ROOT / 'docs'
IMAGES = OUT / 'images'

# Template -> Dateiname in der PWA
PAGES = {
    'index.html': ROOT / 'templates' / 'index.html',
    'quiz.html': ROOT / 'templates' / 'quiz.html',
    'questions.html': ROOT / 'templates' / 'questions.html',
    'stats.html': ROOT / 'templates' / 'stats.html',
    'pruefung.html': ROOT / 'templates' / 'exam.html',
    'results.html': PWA_SRC / 'results.html',
}

# Flask-Routen -> statische Seiten
ROUTES = {
    'stats': 'stats.html',
    'questions': 'questions.html',
    'pruefung': 'pruefung.html',
    'quiz': 'quiz.html',
    'results': 'results.html',
}

HEAD_EXTRA = '''
    <link rel="manifest" href="manifest.webmanifest">
    <meta name="theme-color" content="#667eea">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
    <meta name="apple-mobile-web-app-title" content="SBF See">
    <link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
    <script src="api.js"></script>'''


# ----------------------------------------------------------------- Bilder
def local_image_name(url, used):
    """Eindeutiger lokaler Dateiname für eine Bild-URL"""
    name = Path(urlparse(url).path).name
    if used.get(name, url) != url:  # gleicher Name, andere URL
        name = hashlib.sha1(url.encode()).hexdigest()[:8] + '-' + name
    used[name] = url
    return name


def download(url, target):
    if target.exists() and target.stat().st_size > 0:
        return False
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (SBF-Quiz PWA build)'})
    with urllib.request.urlopen(request, timeout=30) as response:
        target.write_bytes(response.read())
    return True


# ------------------------------------------------------------------ Daten
def build_data():
    IMAGES.mkdir(parents=True, exist_ok=True)
    used, downloaded, failed = {}, 0, []

    categories = {}
    for category, questions in app.QUESTIONS.items():
        out = []
        for q in questions:
            q = json.loads(json.dumps(q))  # Kopie
            q['question'] = app.clean_question_text(q['question'])
            for img in q.get('images', []):
                if isinstance(img, dict) and img.get('url', '').startswith('http'):
                    name = local_image_name(img['url'], used)
                    try:
                        downloaded += download(img['url'], IMAGES / name)
                        img['url'] = f'images/{name}'
                    except Exception as e:  # Bild bleibt online verlinkt
                        failed.append((img['url'], str(e)))
            out.append(q)
        categories[category] = out

    data = {
        'categories': categories,
        'category_names': app.CATEGORY_NAMES,
        'subcategories': app.SUBCATEGORIES,
    }
    (OUT / 'data').mkdir(exist_ok=True)
    (OUT / 'data' / 'questions.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    shutil.copy(app.EXAM_FILE, OUT / 'data' / 'pruefungsboegen.json')

    print(f'✓ Daten: {sum(len(v) for v in categories.values())} Fragen, '
          f'{len(used)} Bilder ({downloaded} neu heruntergeladen)')
    for url, err in failed:
        print(f'⚠ Bild nicht geladen (bleibt online): {url} – {err}')


# ----------------------------------------------------------------- Seiten
def convert_page(html):
    html = html.replace("{{ url_for('static', filename='style.css') }}", 'style.css')

    # Absolute Flask-Links -> relative Dateien (GitHub Pages liegt in einem Unterordner)
    for route, page in ROUTES.items():
        html = re.sub(r'''(["'`])/''' + route + r'''(?=[?"'`#])''', r'\g<1>' + page, html)
    html = re.sub(r'''(["'`])/(?=["'`])''', r'\g<1>index.html', html)

    # PWA-Kopf direkt nach dem viewport-Tag
    html = re.sub(r'(<meta name="viewport"[^>]*>)', r'\1' + HEAD_EXTRA, html, count=1)

    leftovers = re.findall(r'\{\{\s|\{%', html)
    if leftovers:
        raise ValueError(f'Jinja-Reste gefunden: {leftovers}')
    return html


def build_pages():
    for name, source in PAGES.items():
        html = convert_page(source.read_text(encoding='utf-8'))
        (OUT / name).write_text(html, encoding='utf-8')
    print(f'✓ Seiten: {", ".join(PAGES)}')


# ------------------------------------------------------- statische Dateien
def build_static():
    shutil.copy(ROOT / 'static' / 'style.css', OUT / 'style.css')
    shutil.copy(PWA_SRC / 'api.js', OUT / 'api.js')
    shutil.copy(PWA_SRC / 'manifest.webmanifest', OUT / 'manifest.webmanifest')
    shutil.copytree(PWA_SRC / 'icons', OUT / 'icons', dirs_exist_ok=True)
    (OUT / '.nojekyll').write_text('')  # GitHub Pages: Dateien unverändert ausliefern


def build_service_worker():
    files = sorted(
        p.relative_to(OUT).as_posix() for p in OUT.rglob('*')
        if p.is_file() and p.name not in ('sw.js', '.nojekyll')
    )
    version = hashlib.sha1()
    for f in files:
        version.update(f.encode())
        version.update((OUT / f).read_bytes())
    sw = (PWA_SRC / 'sw.js').read_text(encoding='utf-8')
    sw = sw.replace('__CACHE_VERSION__', version.hexdigest()[:12])
    sw = sw.replace('__FILES__', json.dumps(['./'] + files, ensure_ascii=False, indent=2))
    (OUT / 'sw.js').write_text(sw, encoding='utf-8')
    print(f'✓ Service Worker: {len(files)} Dateien für offline, Version {version.hexdigest()[:12]}')


def remove_stale_files():
    """Alte Seiten/Daten entfernen, Bilder behalten (spart erneutes Herunterladen)"""
    if OUT.exists():
        for p in OUT.iterdir():
            if p.name == 'images':
                continue
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    OUT.mkdir(exist_ok=True)


if __name__ == '__main__':
    remove_stale_files()
    build_data()
    build_pages()
    build_static()
    build_service_worker()
    print(f'\nFertig: PWA liegt in {OUT}')
