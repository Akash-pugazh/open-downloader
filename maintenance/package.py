"""Build the standalone Windows x64 release. Only the builder needs Rust and uv."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'target'
CACHE = TARGET / 'package-inputs'
OUTPUT = TARGET / 'dist' / 'Open-Downloader.exe'
INPUTS = {
    'python.zip': (
        'https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip',
        '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964'),
    'mutagen-1.48.1.tar.gz': (
        'https://files.pythonhosted.org/packages/df/70/1675da133ea92227da41bf5b24e1c66be597ff736a1533ade41da986852f/mutagen-1.48.1.tar.gz',
        '8f95637ab9f6f305cec6bd1294e197debe207998e3e068596563c74f86b0a173'),
    'Unidecode-1.4.0.tar.gz': (
        'https://files.pythonhosted.org/packages/94/7d/a8a765761bbc0c836e397a2e48d498305a865b70a8600fd7a942e85dcf63/Unidecode-1.4.0.tar.gz',
        'ce35985008338b676573023acc382d62c264f307c8f7963733405add37ea2b23'),
    'pykakasi-2.3.0.tar.gz': (
        'https://files.pythonhosted.org/packages/ad/32/2a8e213fd744459a03864af7cf4c6142ee061fc915757c8152d147b16015/pykakasi-2.3.0.tar.gz',
        'fa052a8e63f59fb8d6569abbe719a8c9f9daf15ed27a67a56ab1705f0f67b0a1'),
    'certifi-2026.11.20.tar.gz': (
        'https://files.pythonhosted.org/packages/51/33/4cd27639502f010084bcef7a2036391dd637439901341ce1a530f36f6e51/certifi-2026.11.20.tar.gz',
        'af1cb240a8133f105aa52684a3a3258339d7f2fd0bd4e2812698ff5cf5588c4e'),
    'deno.zip': (
        'https://github.com/denoland/deno/releases/download/v2.9.10/deno-x86_64-pc-windows-msvc.zip',
        'a450f28de01bcad49005eb4a1963883e871c19a0a1f642292882e5d079f3482d'),
    'deno-license.txt': (
        'https://raw.githubusercontent.com/denoland/deno/v2.9.10/LICENSE.md',
        'f62497fffecc0852960c8d3e6934b9db86d16396e9b604072e923892cae3a588'),
}
APP_FILES = ('server.py', 'spotify.py', 'spotdl_runner.py', 'Reveal.ps1', 'yt-dlp.conf',
             'index.html', 'app.js', 'app.css', 'mark.svg', 'LICENSE')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fetch(name):
    url, expected = INPUTS[name]
    dest = CACHE / name
    if not dest.is_file() or sha256(dest) != expected:
        print('Fetching', name, flush=True)
        draft = dest.with_suffix('.part')
        with urllib.request.urlopen(url, timeout=300) as source, draft.open('wb') as out:
            shutil.copyfileobj(source, out)
        if sha256(draft) != expected:
            raise ValueError(f'Unexpected SHA-256 for {name}')
        draft.replace(dest)
    return dest


def rust_notices(triple):
    metadata = subprocess.check_output(['cargo', 'metadata', '--format-version=1', '--locked',
                                        '--filter-platform', triple], cwd=ROOT)
    for crate in json.loads(metadata)['packages']:
        if not crate['source']:
            continue
        yield f"\n{crate['name']} {crate['version']} ({crate['license']})\n"
        for file in sorted(Path(crate['manifest_path']).parent.iterdir()):
            if file.is_file() and file.name.lower().startswith(('license', 'notice', 'copying', 'copyright')):
                yield file.read_text(encoding='utf-8') + '\n'


def payload(path, triple):
    packages = path.parent / 'packages'
    subprocess.run(['uv', 'pip', 'install', '--no-config', '--no-python-downloads',
                    '--python-platform', 'windows', '--python-version', '3.14',
                    '--only-binary', ':all:', '--require-hashes', '--target', packages,
                    '-r', ROOT / 'maintenance/windows-requirements.lock'], check=True)
    with ZipFile(path, 'w', ZIP_DEFLATED, compresslevel=9) as out:
        out.writestr('Rust-notices.txt', ''.join(rust_notices(triple)))
        for name in APP_FILES:
            out.write(ROOT / name, name)
        out.write(ROOT / 'maintenance/portable.py', 'portable.py')
        out.write(ROOT / 'maintenance/windows-requirements.lock', 'windows-requirements.lock')
        out.write(ROOT / 'maintenance/WINDOWS-RELEASE.md', 'WINDOWS-RELEASE.md')
        with ZipFile(fetch('python.zip')) as python:
            for name in python.namelist():
                if not name.endswith('._pth'):
                    out.writestr('runtime/' + name, python.read(name))
        # Embeddable Python ignores ambient packages, user site and PYTHONPATH.
        out.writestr('runtime/python314._pth', 'python314.zip\n.\n..\nLib/site-packages\n')
        for file in sorted(packages.rglob('*')):
            rel = file.relative_to(packages)
            if file.is_file() and rel.parts[0] not in ('bin', 'Scripts') and '__pycache__' not in rel.parts:
                out.write(file, 'runtime/Lib/site-packages/' + rel.as_posix())
        with ZipFile(fetch('deno.zip')) as deno:
            out.writestr('tools/deno.exe', deno.read('deno.exe'))
        out.write(fetch('deno-license.txt'), 'tools/deno-license.txt')
        media = TARGET / 'windows-media'
        for name in ('ffmpeg.exe', 'ffprobe.exe', 'avcodec-63.dll', 'avformat-63.dll', 'avutil-61.dll',
                     'avfilter-12.dll', 'swresample-7.dll', 'swscale-10.dll', 'FFmpeg-LICENSE.txt',
                     'LAME-LICENSE.txt', 'Opus-LICENSE.txt', 'zlib-LICENSE.txt', 'build-media.sh',
                     'libwinpthread-1.dll', 'MinGW-LICENSE.txt'):
            out.write(media / name, 'tools/' + name)


def build():
    CACHE.mkdir(parents=True, exist_ok=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if not (TARGET / 'windows-media/ffmpeg.exe').is_file():
        raise SystemExit('Build the Windows tools with maintenance/build-media.sh first.')
    with tarfile.open(OUTPUT.parent / 'Python-Sources.tar', 'w') as sources:
        for name in INPUTS:
            if name.endswith('.tar.gz'):
                sources.add(fetch(name), arcname=name)
    triple = 'x86_64-pc-windows-msvc' if os.name == 'nt' else 'x86_64-pc-windows-gnu'
    with tempfile.TemporaryDirectory(dir=TARGET) as temp:
        archive = Path(temp) / 'payload.zip'
        payload(archive, triple)
        env = dict(os.environ, OD_PAYLOAD_SHA256=sha256(archive), OD_PAYLOAD_SIZE=str(archive.stat().st_size),
                   CARGO_TARGET_DIR=str(TARGET))
        subprocess.run(['cargo', 'build', '--locked', '--release', '--target', triple,
                        '-p', 'open-downloader-launcher'], cwd=ROOT, env=env, check=True)
        stub = TARGET / triple / 'release/open-downloader-launcher.exe'
        draft = Path(temp) / OUTPUT.name
        with draft.open('wb') as dest:
            for file in (stub, archive):
                with file.open('rb') as src:
                    shutil.copyfileobj(src, dest)
        if draft.stat().st_size >= 100 * 1024**2:
            raise ValueError('Release exceeds the GitHub repository file limit (100 MiB)')
        with ZipFile(draft) as bundle:
            if corrupt := bundle.testzip():
                raise ValueError(f'Corrupt bundle entry: {corrupt}')
        draft.replace(OUTPUT)
    OUTPUT.with_suffix('.exe.sha256').write_text(f'{sha256(OUTPUT)}  {OUTPUT.name}\n', encoding='ascii')
    print(OUTPUT)


if __name__ == '__main__':
    build()
