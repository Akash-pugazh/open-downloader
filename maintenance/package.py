"""Build the standalone Windows x64 release. Only the builder needs Rust and uv."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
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
    'ffmpeg.zip': (
        'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip',
        'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'),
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


def payload(path):
    packages = path.parent / 'packages'
    subprocess.run(['uv', 'pip', 'install', '--no-config', '--no-python-downloads',
                    '--python-platform', 'windows', '--python-version', '3.14',
                    '--only-binary', ':all:', '--require-hashes', '--target', packages,
                    '-r', ROOT / 'maintenance/windows-requirements.lock'], check=True)
    with ZipFile(path, 'w', ZIP_DEFLATED, compresslevel=5) as out:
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
        with ZipFile(fetch('ffmpeg.zip')) as ffmpeg:
            for name in ('bin/ffmpeg.exe', 'bin/ffprobe.exe', 'LICENSE', 'README.txt'):
                out.writestr('tools/' + Path(name).name, ffmpeg.read('ffmpeg-9.1-essentials_build/' + name))


def build():
    CACHE.mkdir(parents=True, exist_ok=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    triple = 'x86_64-pc-windows-msvc' if os.name == 'nt' else 'x86_64-pc-windows-gnu'
    with tempfile.TemporaryDirectory(dir=TARGET) as temp:
        archive = Path(temp) / 'payload.zip'
        payload(archive)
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
        with ZipFile(draft) as bundle:
            if corrupt := bundle.testzip():
                raise ValueError(f'Corrupt bundle entry: {corrupt}')
        draft.replace(OUTPUT)
    OUTPUT.with_suffix('.exe.sha256').write_text(f'{sha256(OUTPUT)}  {OUTPUT.name}\n', encoding='ascii')
    print(OUTPUT)


if __name__ == '__main__':
    build()
