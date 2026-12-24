"""spotDL adapter for public Spotify playlist, album and track links."""
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

SPOTIFY_URL = re.compile(r'/(?:intl-[a-zA-Z-]+/)?(playlist|album|track)/([A-Za-z0-9]{22})/?')
SPOTIFY_PROGRESS = re.compile(r'^(\d+)\s*/\s*(\d+)\s+complete\b', re.IGNORECASE)
SPOTIFY_COLLECTION = re.compile(r'^Found (\d+) songs? in (.+) \((?:Playlist|Album)\)$')
PROVIDERS = ('youtube-music', 'youtube', 'soundcloud', 'bandcamp')
RUNNER = Path(__file__).resolve().with_name('spotdl_runner.py')


def spotify_item(url):
    parts = urlsplit(url)
    if parts.hostname != 'open.spotify.com':
        return None
    match = SPOTIFY_URL.fullmatch(parts.path)
    if not match:
        raise ValueError('Use a public Spotify track, album, or playlist link.')
    return match.groups()


def spotify_folder(music, url):
    kind, ident = spotify_item(url)
    folder = music / f'{kind.title()} {ident}'
    if music.resolve() != music or folder.resolve() != folder:
        raise RuntimeError('Spotify output folder must not redirect to another location.')
    return folder


def spotify_command(state, music, url, key, ffmpeg, provider):
    kind, ident = spotify_item(url)
    venv = state / 'spotdl-venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not venv.is_file():
        raise RuntimeError('Spotify support is not installed. See the Spotify setup in README.md.')
    if not ffmpeg:
        raise RuntimeError('FFmpeg is missing from PATH. Follow the setup steps in README.md.')
    folder = spotify_folder(music, url)
    folder.mkdir(parents=True, exist_ok=True)
    report = state / f'spotify-errors-{key}.txt'
    manifest = folder / f'playlist-{key}.m3u8'
    sources = ('youtube-music', 'youtube') if provider == 'youtube-music' else (provider,)
    command = [str(venv), '-u', str(RUNNER), 'download', f'https://open.spotify.com/{kind}/{ident}',
               '--audio', *sources, '--format', 'mp3', '--simple-tui',
               '--threads', '2', '--ffmpeg', ffmpeg, '--print-errors', '--save-errors', str(report),
               '--m3u', manifest.name, '--output', '{artist} - {title} [{track-id}].{output-ext}',
               '--max-filename-length', '155', '--overwrite', 'skip',
               '--yt-dlp-args=--js-runtimes deno --socket-timeout 12 --retries 1 --fragment-retries 1', '--lyrics']
    return command, folder, manifest, report


def spotify_result(code, manifest: Path, report: Path, expected=None, previous_saved=0):
    """spotDL can exit zero even when downloads fail; read the actual track list."""
    try:
        saved = sum(line.startswith('#EXTINF:') for line in manifest.read_text(encoding='utf-8').splitlines()) if manifest.is_file() else 0
        if saved and saved >= previous_saved:
            manifest.replace(manifest.with_name('playlist.m3u8'))
        has_errors = report.is_file() and report.stat().st_size > 0
        status = 'Failed' if not saved else 'Partial' if code or has_errors or (expected and saved < expected) else 'Finished'
        return status, saved
    finally:
        manifest.unlink(missing_ok=True)
        report.unlink(missing_ok=True)
