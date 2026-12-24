"""Loopback-only Windows front end for yt-dlp. Uses only the Python standard library."""
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from spotify import (PROVIDERS, SPOTIFY_COLLECTION, SPOTIFY_PROGRESS, spotify_command, spotify_folder,
                     spotify_item, spotify_result)

HOST = '127.0.0.1'
PORT = 8765
AUTHORITY = f'{HOST}:{PORT}'
ORIGIN = f'http://{AUTHORITY}'
TOKEN = secrets.token_urlsafe(32)
ROOT = Path(__file__).resolve().parent
BUNDLED_PYTHON = None  # Set only by the single-file Windows launcher.
DOWNLOADS = Path.home() / 'Videos' / 'Online Downloads'
MUSIC = Path.home() / 'Music' / 'Spotify Downloads'
STATE = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'LocalVideoDownloader'
QUEUE_LIMIT = 8
SPOTIFY_SLOTS = 2
SPOTIFY_IDLE_SECONDS = 120
HISTORY_LIMIT = 30
TERMINAL = ('Finished', 'Partial', 'Failed', 'Cancelled')
INTERRUPT = {'Pausing': 'Paused', 'Cancelling': 'Cancelled'}
SETTING_KEYS = ('mode', 'quality', 'playlist', 'format_ids', 'captions', 'thumbnail', 'metadata')
JOBS = {}
LOCK = threading.Condition()
ASSETS = {'/app.css': 'text/css; charset=utf-8', '/app.js': 'text/javascript; charset=utf-8',
          '/mark.svg': 'image/svg+xml'}
MEDIA = frozenset('.mp4 .mkv .webm .mov .avi .flv .ts .m4v .mp3 .m4a .opus .flac .wav .ogg .aac'.split())
PROGRESS = re.compile(r'^\[download\]\s+(\d+(?:\.\d+)?)%')
TARGET = re.compile(r'^\[(?:download|ExtractAudio|Merger)\] (?:Destination: |Merging formats into )(.+)$')


def media_files(directory, extensions=MEDIA, collection=None):
    files = []
    for path in directory.iterdir():
        if path.suffix.lower() not in extensions or path.is_symlink() or not path.is_file():
            continue
        if re.search(r'(?:\.part-Frag\d+|\.f\d+)(?=\.[^.]+$)', path.name):
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        item = {'name': path.name, 'bytes': stat.st_size, 'modified': stat.st_mtime}
        if collection is not None:
            item['collection'] = collection
        files.append(item)
    return sorted(files, key=lambda item: item['modified'], reverse=True)[:300]


def library_files():
    files = media_files(DOWNLOADS)
    if MUSIC.is_dir() and MUSIC.resolve() == MUSIC:
        for folder in MUSIC.iterdir():
            if folder.is_dir() and folder.resolve() == folder:
                files.extend(media_files(folder, MEDIA | {'.m3u8'}, folder.name))
    return sorted(files, key=lambda item: item['modified'], reverse=True)[:300]


def simple_name(name):
    return (isinstance(name, str) and bool(name) and name not in ('.', '..')
            and Path(name).name == name and not any(c in name for c in '/\\:\x00'))


def file_to_reveal(name, collection=None):
    if not simple_name(name) or (collection is not None and not simple_name(collection)):
        raise ValueError('Choose a file from your download library.')
    directory = DOWNLOADS if collection is None else MUSIC / collection
    path = directory / name
    extensions = MEDIA if collection is None else MEDIA | {'.m3u8'}
    if (path.suffix.lower() not in extensions or path.is_symlink() or not path.is_file()
            or (collection is not None and directory.resolve() != directory)):
        raise ValueError('That file is no longer in the library.')
    return path


def job_options(urls, data):
    spotify = [spotify_item(url) for url in urls]
    if any(spotify) and not all(spotify):
        raise ValueError('Queue Spotify links separately from video sites.')
    if any(spotify):
        return 'spotify', [], {}
    settings = {key: data[key] for key in SETTING_KEYS if key in data}
    return settings.get('mode', 'video'), download_options(settings), settings


def save_queue():
    # Commit only validated settings and display data, never subprocess handles or arguments.
    try:
        snapshot = [{k: v for k, v in job.items() if k != '_proc' and k != '_options'} for job in JOBS.values()]
        draft = STATE / 'jobs.tmp'
        draft.write_text(json.dumps(snapshot), encoding='utf-8')
        draft.replace(STATE / 'jobs.json')
    except OSError:
        logging.exception('Could not persist the download queue')


def load_queue():
    try:
        records = json.loads((STATE / 'jobs.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return
    except (ValueError, OSError):
        logging.exception('Could not read the saved download queue')
        return
    if not isinstance(records, list):
        return
    for record in records[-HISTORY_LIMIT:]:
        if not isinstance(record, dict):
            continue
        key, url = record.get('id'), record.get('url')
        if not (isinstance(key, str) and re.fullmatch(r'[a-f0-9]{16}', key) and valid_url(url)):
            continue
        settings = record.get('_settings', {})
        if not isinstance(settings, dict):
            continue
        try:
            mode, options, settings = job_options([url], settings)
        except ValueError:
            continue
        status = record.get('status')
        if status == 'Cancelling':
            status = 'Cancelled'
        if status not in TERMINAL:
            status = 'Paused'
        public = {k: record[k] for k in ('title', 'output', 'progress', 'provider', 'tracks_saved', 'tracks_total')
                  if k in record}
        JOBS[key] = {'title': '', 'output': '', 'progress': None, **public, 'id': key, 'url': url,
                     'mode': mode, 'status': status, '_options': options, '_settings': settings}


def ready_count():
    return sum(job['status'] == 'Queued' for job in JOBS.values())


def enqueue(urls, options, mode, settings, paused=False):
    # Only called with the condition held.
    excess = max(0, len(JOBS) + len(urls) - HISTORY_LIMIT)
    removable = [key for key, job in JOBS.items() if job['status'] in TERMINAL]
    if excess > len(removable) or (not paused and ready_count() + len(urls) > QUEUE_LIMIT):
        return False
    for key in removable[:excess]:
        del JOBS[key]
    for url in urls:
        ident = secrets.token_hex(8)
        JOBS[ident] = {'id': ident, 'url': url, 'mode': mode, 'status': 'Paused' if paused else 'Queued',
                       'output': '', 'progress': None, 'title': '', '_options': options, '_settings': settings}
    save_queue()
    LOCK.notify_all()
    return True


class JobStopped(Exception):
    pass


def check_running(job):
    if job['status'] in INTERRUPT:
        raise JobStopped


def stop_process_tree(proc):
    if proc is None or proc.poll() is not None:
        return
    if os.name == 'nt':
        killer = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'System32' / 'taskkill.exe'
        result = subprocess.run([str(killer), '/PID', str(proc.pid), '/T', '/F'],
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode and proc.poll() is None:
            raise OSError('Windows could not stop the downloader.')
    else:
        proc.terminate()


def control_job(key, action):
    with LOCK:
        job = JOBS.get(key)
        allowed = {'pause': ('Queued', 'Downloading'), 'resume': ('Paused',),
                   'cancel': ('Queued', 'Downloading', 'Paused'), 'retry': ('Failed', 'Partial', 'Cancelled')}
        if job is None or job['status'] not in allowed[action]:
            return 409, {'error': 'That action is not available for this job anymore.'}
        if action in ('resume', 'retry'):
            if ready_count() >= QUEUE_LIMIT:
                return 429, {'error': 'Queue full. Wait before resuming this job.'}
            job.update(status='Queued', progress=None)
            # Resumed work goes after work already queued.
            JOBS[key] = JOBS.pop(key)
            LOCK.notify_all()
        elif job['status'] == 'Downloading':
            job['status'] = 'Pausing' if action == 'pause' else 'Cancelling'
            try:
                stop_process_tree(job.get('_proc'))
            except (OSError, subprocess.TimeoutExpired):
                job['status'] = 'Downloading'
                return 503, {'error': 'Could not stop the downloader. Try again in a moment.'}
        else:
            job['status'] = 'Paused' if action == 'pause' else 'Cancelled'
        save_queue()
        return 202, {'count': 1}


def download_options(data):
    mode = data.get('mode', 'video')
    if mode not in ('video', 'best-video', 'mp3', 'm4a', 'opus', 'flac', 'formats'):
        raise ValueError('Choose a supported output type.')
    quality = data.get('quality', 'best')
    if quality not in ('best', '2160', '1440', '1080', '720', '480', '360'):
        raise ValueError('Choose a supported resolution.')
    limit = data.get('playlist', 0)
    if type(limit) is not int or not 0 <= limit <= 100:
        raise ValueError('Playlist size must be 0–100.')
    args = ['--yes-playlist', '--playlist-end', str(limit)] if limit else [
        '--no-playlist', '--match-filters', '!playlist_id']
    if mode == 'formats':
        return args + ['--list-formats']
    if mode not in ('video', 'best-video'):
        # Keep FFmpeg's intermediate input distinct from any existing video download.
        args += ['-f', 'ba/b', '-x', '--audio-format', mode, '--audio-quality', '0',
                 '-o', f'%(title).140B [%(id).48B] [{mode}].%(ext)s']
    else:
        cap = '' if quality == 'best' else f'[height<=?{quality}]'
        best = f'bv*{cap}+ba/b{cap}'
        compatible = f'bv*{cap}[vcodec^=avc1]+ba[acodec^=mp4a]/b{cap}[ext=mp4]/{best}'
        args += ['-f', compatible if mode == 'video' else best,
                 '--merge-output-format', 'mp4/mkv' if mode == 'video' else 'mkv']
        ids = data.get('format_ids', '')
        if not isinstance(ids, str) or (ids and not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,39}(\+[a-zA-Z0-9][a-zA-Z0-9_.-]{0,39})?', ids)):
            raise ValueError('Enter one format ID or video+audio IDs from List formats.')
        if ids:
            args += ['-f', ids]
    if data.get('captions') is True:
        args += ['--write-subs', '--write-auto-subs', '--sub-langs', 'en.*,en', '--convert-subs', 'srt']
    if data.get('thumbnail') is True:
        args += ['--write-thumbnail']
    if data.get('metadata') is True:
        args += ['--embed-metadata']
    return args


def run_tool(command, on_line, cwd, job, profile=None):
    env = {**os.environ, 'PYTHONUTF8': '1', 'NO_COLOR': '1', 'COLUMNS': '140'}
    if profile is not None:
        # spotDL's caches and audio temp directory are rooted in Path.home().
        env.update(USERPROFILE=profile, HOME=profile)
    with LOCK:
        check_running(job)
        proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                                env=env,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        job['_proc'] = proc
    done = threading.Event()
    stalled = threading.Event()
    last_output = time.monotonic()
    watcher = None
    if profile is not None:
        def watch():
            scratch = Path(profile) / '.spotdl' / 'temp'
            while not done.wait(4):
                if time.monotonic() - last_output < SPOTIFY_IDLE_SECONDS:
                    continue
                try:
                    cutoff = time.time() - SPOTIFY_IDLE_SECONDS
                    if scratch.is_dir() and any(path.stat().st_mtime > cutoff for path in scratch.iterdir()):
                        continue
                except OSError:
                    continue
                with LOCK:
                    if job['status'] in INTERRUPT or done.is_set() or proc.poll() is not None:
                        return
                    try:
                        stop_process_tree(proc)
                        stalled.set()
                        return
                    except (OSError, subprocess.TimeoutExpired):
                        logging.warning('Could not stop stalled spotDL process %s', proc.pid)
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
    try:
        with proc:
            for line in proc.stdout:
                if line.strip():
                    last_output = time.monotonic()
                    on_line(line.strip())
            code = proc.wait()
        with LOCK:
            check_running(job)
        if stalled.is_set():
            on_line('No activity for two minutes. This audio provider was stopped.')
            return 124
        return code
    finally:
        done.set()
        if watcher is not None:
            watcher.join()
        with LOCK:
            job.pop('_proc', None)


def validate_spotify_files(folder, job, on_line):
    """An interrupted encoder can leave a final-named file without spotDL's tags."""
    if not folder.is_dir():
        return
    candidates = [path for path in folder.glob('*.mp3') if re.search(r' \[[A-Za-z0-9]{22}\]\.mp3$', path.name)
                  and not path.is_symlink() and path.is_file()]
    if not candidates:
        return
    probe = shutil.which('ffprobe')
    if not probe:
        raise RuntimeError('FFprobe is needed to verify existing Spotify files. Run Install.ps1 again.')
    for path in candidates:
        with LOCK:
            check_running(job)
        result = subprocess.run([probe, '-v', 'error', '-show_entries', 'format_tags=title,artist', '-of', 'json', str(path)],
                                capture_output=True, timeout=8, text=True, encoding='utf-8', errors='replace',
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode == 0:
            tags = json.loads(result.stdout).get('format', {}).get('tags', {})
            if {'artist', 'title'}.issubset(key.lower() for key, value in tags.items() if value):
                continue
        quarantine = folder / '.incomplete'
        if quarantine.resolve() != quarantine:
            raise RuntimeError('Incomplete files folder must not redirect to another location.')
        quarantine.mkdir(exist_ok=True)
        path.rename(quarantine / f'{secrets.token_hex(4)}-{path.name}')
        on_line(f'Kept an unfinished copy separately for retry: {path.name}')


def run_spotify(key, url, job):
    with TemporaryDirectory(prefix='spotify-work-', dir=STATE, ignore_cleanup_errors=True) as profile:
        run_spotify_sources(key, url, job, profile)


def run_spotify_sources(key, url, job, profile):
    ffmpeg = shutil.which('ffmpeg')
    expected = 1 if spotify_item(url)[0] == 'track' else None
    saved = 0
    output = deque(maxlen=150)

    def on_line(line):
        nonlocal expected
        output.append(line[:500])
        collection = SPOTIFY_COLLECTION.match(line)
        progress = SPOTIFY_PROGRESS.match(line)
        with LOCK:
            if collection:
                expected = int(collection[1])
                job.update(title=collection[2], tracks_total=expected, phase='Preparing tracks')
            if 'Searching for song' in line:
                job['phase'] = 'Matching tracks'
            if ': Downloading' in line or (progress and int(progress[2])):
                job['phase'] = 'Processing tracks'
            if progress and int(progress[2]):
                expected = max(expected or 0, int(progress[2]))
                job['progress'] = min(100, 100 * int(progress[1]) / int(progress[2]))
            job['output'] = '\n'.join(output)

    folder = spotify_folder(MUSIC, url)
    validate_spotify_files(folder, job, on_line)
    for provider in PROVIDERS:
        source_label = 'youtube-music → youtube' if provider == 'youtube-music' else provider
        with LOCK:
            check_running(job)
            job.update(progress=None, provider='youtube-pair' if provider == 'youtube-music' else provider,
                       phase='Reading Spotify metadata')
        command, folder, manifest, report = spotify_command(STATE, MUSIC, url, key, ffmpeg, provider, BUNDLED_PYTHON)
        on_line(f'Audio sources: {source_label}')
        try:
            code = run_tool(command, on_line, folder, job, profile)
        except JobStopped:
            manifest.unlink(missing_ok=True)
            report.unlink(missing_ok=True)
            raise
        status, count = spotify_result(code, manifest, report, expected, saved)
        saved = max(saved, count)
        on_line(f'{provider}: {count} track(s) available so far.')
        if status == 'Finished':
            break
        if code == 124:
            validate_spotify_files(folder, job, on_line)
    summary = f'{saved} of {expected} track(s) available.' if expected is not None else f'{saved} track(s) available.'
    if saved:
        summary += f' Saved in: {folder}'
    on_line(summary)
    with LOCK:
        check_running(job)
        job.update(status='Finished' if status == 'Finished' else 'Partial' if saved else 'Failed',
                   tracks_saved=saved, tracks_total=expected)


def next_job(spotify_worker):
    active_items = {spotify_item(job['url']) for job in JOBS.values()
                    if job['mode'] == 'spotify' and job['status'] in ('Downloading', *INTERRUPT)}
    return next((job for job in JOBS.values() if job['status'] == 'Queued'
                 and (job['mode'] == 'spotify') == spotify_worker
                 and (not spotify_worker or spotify_item(job['url']) not in active_items)), None)


def downloader_command():
    if BUNDLED_PYTHON:
        return [str(BUNDLED_PYTHON), '-I', '-B', '-m', 'yt_dlp', '--ffmpeg-location', str(ROOT / 'tools')]
    exe = shutil.which('yt-dlp')
    if not exe:
        raise RuntimeError('yt-dlp is missing from PATH. Run Install.ps1 again.')
    return [exe]


def worker(spotify_worker=False):
    while True:
        with LOCK:
            while (job := next_job(spotify_worker)) is None:
                LOCK.wait()
            key, url, options = job['id'], job['url'], job['_options']
            job.update(status='Downloading', progress=None)
            save_queue()
        output = deque(maxlen=150 if '--list-formats' in options else 20)
        try:
            if job['mode'] == 'spotify':
                with LOCK:
                    job['phase'] = 'Checking saved tracks'
                run_spotify(key, url, job)
                continue
            cmd = [*downloader_command(), '--ignore-config', '--config-locations', str(ROOT / 'yt-dlp.conf'),
                   '--paths', str(DOWNLOADS), *options, '--', url]
            def on_line(line):
                pct = PROGRESS.match(line)
                target = TARGET.match(line)
                if not pct:
                    output.append(line[:500])
                with LOCK:
                    if pct:
                        job['progress'] = min(100, float(pct[1]))
                    if target:
                        job['title'] = Path(target[1].strip('"')).name
                    if not pct:
                        job['output'] = '\n'.join(output)

            code = run_tool(cmd, on_line, None, job)
            with LOCK:
                check_running(job)
                job['status'] = 'Finished' if code == 0 else 'Failed'
        except JobStopped:
            pass
        except Exception as exc:
            logging.exception('Downloader process failed')
            with LOCK:
                if job['status'] not in INTERRUPT:
                    job.update(status='Failed', output=str(exc))
        finally:
            with LOCK:
                if job['status'] in INTERRUPT:
                    job['status'] = INTERRUPT[job['status']]
                save_queue()
                LOCK.notify_all()


def reveal_in_explorer(path, select_file):
    powershell = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    command = [str(powershell), '-NoProfile', '-NonInteractive', '-STA', '-ExecutionPolicy', 'Bypass',
               '-File', str(ROOT / 'Reveal.ps1'), '-Target', str(path)]
    if select_file:
        command.append('-SelectFile')
    output = subprocess.run(command, capture_output=True, timeout=12,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        result = json.loads(output.stdout)
    except ValueError:
        raise OSError('Explorer helper did not return a status.') from None
    if output.returncode or not isinstance(result, dict) or result.get('opened') is not True:
        raise OSError('Explorer did not open the requested folder or selection.')
    return {'opened': True, 'foreground': result.get('foreground') is True}


def valid_url(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or any(ord(c) < 33 for c in value):
        return False
    try:
        parts = urlsplit(value)
        return (parts.scheme in ('http', 'https') and bool(parts.hostname)
                and parts.username is None and parts.password is None)
    except ValueError:
        return False


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, format, *args):
        pass

    def send_body(self, status, body, content_type='application/json; charset=utf-8'):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def reply(self, status, obj):
        self.send_body(status, json.dumps(obj).encode('utf-8'))

    def do_GET(self):
        if self.headers.get('Host') != AUTHORITY:
            return self.reply(403, {'error': 'Open the app using its 127.0.0.1 address.'})
        if self.path == '/':
            page = (ROOT / 'index.html').read_text(encoding='utf-8').replace('__TOKEN__', TOKEN)
            if BUNDLED_PYTHON:
                page = page.replace('id="quit" hidden', 'id="quit"')
            return self.send_body(200, page.encode('utf-8'), 'text/html; charset=utf-8')
        if self.path in ASSETS:
            return self.send_body(200, (ROOT / self.path[1:]).read_bytes(), ASSETS[self.path])
        if self.path == '/api/jobs':
            with LOCK:
                snapshot = [{k: v for k, v in job.items() if not k.startswith('_')}
                            for job in reversed(JOBS.values())]
            return self.reply(200, snapshot)
        if self.path == '/api/library':
            try:
                return self.reply(200, library_files())
            except OSError:
                return self.reply(500, {'error': 'Could not read the Downloads folder.'})
        self.reply(404, {'error': 'Not found'})

    def read_json(self):
        length = int(self.headers.get('Content-Length', '0'))
        if not 0 < length <= 65536 or self.headers.get_content_type() != 'application/json':
            raise ValueError('Invalid request.')
        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise ValueError('Invalid request.')
        return data

    def do_POST(self):
        if (self.headers.get('Host') != AUTHORITY or self.headers.get('Origin') != ORIGIN
                or self.headers.get('X-Download-Token') != TOKEN):
            return self.reply(403, {'error': 'Open or reload the local app and try again.'})
        if self.path == '/api/quit' and BUNDLED_PYTHON:
            with LOCK:
                if any(job['status'] in ('Queued', 'Downloading', *INTERRUPT) for job in JOBS.values()):
                    return self.reply(409, {'error': 'Pause active jobs before quitting.'})
                self.server.stopping = True
            try:
                self.reply(200, {'stopped': True})
            finally:
                self.server.shutdown()
            return
        if self.path == '/api/reveal':
            try:
                data = self.read_json()
                name = data.get('name')
                if name is None:
                    folder = MUSIC if data.get('source') == 'spotify' else DOWNLOADS
                    if folder == MUSIC and folder.resolve() != folder:
                        raise ValueError('That folder redirects to another location.')
                    folder.mkdir(parents=True, exist_ok=True)
                    result = reveal_in_explorer(folder, False)
                else:
                    result = reveal_in_explorer(file_to_reveal(name, data.get('collection')), True)
            except (ValueError, TimeoutError):
                return self.reply(400, {'error': 'That file or folder could not be selected.'})
            except (OSError, subprocess.TimeoutExpired):
                return self.reply(500, {'error': 'Could not show this item in File Explorer.'})
            return self.reply(200, result)
        action = re.fullmatch(r'/api/jobs/([a-f0-9]{16})/(pause|resume|cancel|retry)', self.path)
        if action:
            with LOCK:
                if getattr(self.server, 'stopping', False):
                    return self.reply(503, {'error': 'Open Downloader is closing.'})
                result = control_job(*action.groups())
            return self.reply(*result)
        if self.path != '/api/jobs':
            return self.reply(404, {'error': 'Not found'})
        try:
            data = self.read_json()
            urls = data.get('urls')
            if not isinstance(urls, list) or not 1 <= len(urls) <= QUEUE_LIMIT or not all(map(valid_url, urls)):
                raise ValueError('Enter 1–8 valid HTTP(S) links, one per line.')
            mode, options, settings = job_options(urls, data)
        except (ValueError, AttributeError, TimeoutError) as exc:
            return self.reply(400, {'error': str(exc) if type(exc) is ValueError and str(exc) else 'Invalid request.'})
        with LOCK:
            if getattr(self.server, 'stopping', False):
                return self.reply(503, {'error': 'Open Downloader is closing.'})
            queued = enqueue(urls, options, mode, settings, paused=data.get('paused') is True)
        if not queued:
            return self.reply(429, {'error': 'Not enough queue space. Wait or submit fewer links.'})
        self.reply(202, {'count': len(urls)})


def main(on_ready=None):
    STATE.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=STATE / 'server.log', level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s', encoding='utf-8')
    try:
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        with ThreadingHTTPServer((HOST, PORT), Handler, bind_and_activate=False) as server:
            # Windows SO_REUSEADDR can otherwise bind two launchers to the same port.
            if os.name == 'nt':
                server.allow_reuse_address = False
            server.server_bind()
            server.server_activate()
            with LOCK:
                load_queue()
                if JOBS:
                    save_queue()
            threading.Thread(target=worker, daemon=True).start()
            for _ in range(SPOTIFY_SLOTS):
                threading.Thread(target=worker, args=(True,), daemon=True).start()
            logging.info('Listening on %s', ORIGIN)
            if on_ready:
                on_ready(server)
            server.serve_forever()
    except Exception:
        logging.exception('Server stopped')
        raise


if __name__ == '__main__':
    main()
