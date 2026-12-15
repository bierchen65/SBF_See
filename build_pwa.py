#!/usr/bin/env python3
"""
Baut die Offline-Version (PWA) der Quiz-App in den Ordner docs/.

Die Flask-App bleibt unverändert die Quelle: Dieses Skript nimmt
  - die Templates aus templates/ (und pwa/results.html),
  - die Fragen aus basisfragen.json / "Spezifische Fragen See.json",
  - pruefungsboegen.json und static/style.css
und erzeugt daraus statische Seiten, die ohne Server laufen. Die API-Aufrufe
der Seiten (fetch('/api/...')) beantwortet pwa/api.js direkt im Browser.

Fragen, Prüfungsbögen und Bilder werden mit einem Passwort verschlüsselt
(AES-256-GCM, Schlüssel per PBKDF2-SHA256). Ohne Passwort ist die App nicht nutzbar.
Das Passwort wird beim Bauen abgefragt oder aus der Umgebungsvariable
SBF_PWA_PASSWORD gelesen; gespeichert wird es nirgends.

Nach jeder Änderung an Fragen, Keywords oder Templates neu ausführen:
    uv run --no-project --with flask --with truststore --with cryptography python build_pwa.py
und danach docs/ committen und pushen (GitHub Pages veröffentlicht docs/).
"""

import base64
import getpass
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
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
IMAGES = ROOT / '.pwa_cache' / 'images'   # heruntergeladene Bilder (nicht im Repo)
SALT_FILE = PWA_SRC / 'salt.txt'           # bleibt gleich, damit Anmeldungen nach einem Neubau gültig bleiben
KDF_ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 8

# Template -> Dateiname in der PWA
PAGES = {
    'index.html': ROOT / 'templates' / 'index.html',
    'quiz.html': ROOT / 'templates' / 'quiz.html',
    'questions.html': ROOT / 'templates' / 'questions.html',
    'stats.html': ROOT / 'templates' / 'stats.html',
    'pruefung.html': ROOT / 'templates' / 'exam.html',
    'results.html': PWA_SRC / 'results.html',
    'login.html': PWA_SRC / 'login.html',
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


# --------------------------------------------------------- Verschlüsselung
def get_password():
    password = os.environ.get('SBF_PWA_PASSWORD')
    if password is None:
        if not sys.stdin.isatty():
            sys.exit('Kein Passwort: SBF_PWA_PASSWORD setzen oder das Skript in einem Terminal starten.')
        password = getpass.getpass('Passwort für die App: ')
        if getpass.getpass('Passwort wiederholen: ') != password:
            sys.exit('Die Passwörter stimmen nicht überein.')
    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f'Das Passwort muss mindestens {MIN_PASSWORD_LENGTH} Zeichen lang sein.')
    return password


def get_salt():
    if not SALT_FILE.exists():
        SALT_FILE.write_text(secrets.token_hex(16) + '\n')
    return bytes.fromhex(SALT_FILE.read_text().strip())


def encrypt(payload: bytes, password: str) -> dict:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt = get_salt()
    key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, KDF_ITERATIONS, dklen=32)
    iv = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(iv, payload, None)  # enthält am Ende das 16-Byte-Tag (wie WebCrypto)
    b64 = lambda b: base64.b64encode(b).decode('ascii')
    return {'v': 1, 'kdf': 'PBKDF2-SHA256', 'iterations': KDF_ITERATIONS,
            'salt': b64(salt), 'iv': b64(iv), 'data': b64(ciphertext)}


# ------------------------------------------------------------------ Daten
def data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or 'image/gif'
    return f'data:{mime};base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def build_data(password):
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
                        img['url'] = data_url(IMAGES / name)   # Bild steckt verschlüsselt in den Daten
                    except Exception as e:  # Bild bleibt online verlinkt
                        failed.append((img['url'], str(e)))
            out.append(q)
        categories[category] = out

    payload = {
        'questions': {
            'categories': categories,
            'category_names': app.CATEGORY_NAMES,
            'subcategories': app.SUBCATEGORIES,
        },
        'exam': json.loads(app.EXAM_FILE.read_text(encoding='utf-8')),
    }
    encrypted = encrypt(json.dumps(payload, ensure_ascii=False).encode('utf-8'), password)
    (OUT / 'data').mkdir(exist_ok=True)
    (OUT / 'data' / 'app.enc.json').write_text(json.dumps(encrypted), encoding='utf-8')

    print(f'✓ Daten verschlüsselt: {sum(len(v) for v in categories.values())} Fragen, '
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
    """docs/ leeren. Bilder aus früheren Builds in den Cache übernehmen (spart erneutes Herunterladen)"""
    old_images = OUT / 'images'
    if old_images.exists():
        IMAGES.mkdir(parents=True, exist_ok=True)
        for f in old_images.iterdir():
            if not (IMAGES / f.name).exists():
                shutil.move(str(f), IMAGES / f.name)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()


if __name__ == '__main__':
    password = get_password()
    remove_stale_files()
    build_data(password)
    build_pages()
    build_static()
    build_service_worker()
    print(f'\nFertig: PWA liegt in {OUT}')
