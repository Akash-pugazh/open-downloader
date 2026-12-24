"""Private Windows runtime entry point, placed beside server.py by package.py."""
import ctypes
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parent


def running_app(server):
    connection = HTTPConnection(server.HOST, server.PORT, timeout=3)
    try:
        connection.request('GET', '/')
        response = connection.getresponse()
        return response.status == 200 and b'<title>Open Downloader</title>' in response.read(16384)
    except (HTTPException, OSError):
        return False
    finally:
        connection.close()


def self_test(server):
    # The launcher extracts into a temporary directory for this mode. Avoid the
    # user's normal state, saved media, browser, and all external URLs.
    os.environ.update(USERPROFILE=str(ROOT), HOME=str(ROOT), LOCALAPPDATA=str(ROOT), APPDATA=str(ROOT))
    server.STATE = ROOT / 'state'
    server.DOWNLOADS = ROOT / 'videos'
    server.MUSIC = ROOT / 'music'
    server.DOWNLOADS.mkdir()
    for cmd in ([*server.downloader_command(), '--ignore-config', '--version'],
                [ROOT / 'tools/ffmpeg.exe', '-version'], [ROOT / 'tools/ffprobe.exe', '-version'],
                [ROOT / 'tools/deno.exe', '--version'],
                [server.BUNDLED_PYTHON, '-I', '-B', '-c',
                 'import spotdl, spotapi, ytmusicapi, mutagen, spotdl_runner; from spotdl import console_entry_point']):
        subprocess.run(cmd, check=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    encoders = subprocess.check_output([ROOT / 'tools/ffmpeg.exe', '-hide_banner', '-encoders'],
                                       timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    names = {fields[1] for line in encoders.splitlines() if len(fields := line.split()) >= 2}
    if not {b'aac', b'flac', b'libmp3lame', b'libopus'} <= names:
        raise RuntimeError('Missing an audio encoder in the Windows media bundle')
    for _ in range(2):
        check_launch(server)


def check_launch(server):
    ready = threading.Event()
    server.PORT = 0  # Let Windows choose an unused loopback port.

    def started(httpd):
        server.PORT = httpd.server_port
        server.AUTHORITY = f'{server.HOST}:{server.PORT}'
        server.ORIGIN = 'http://' + server.AUTHORITY
        ready.set()

    thread = threading.Thread(target=server.main, args=(started,), daemon=True)
    thread.start()
    if not ready.wait(timeout=5) or not running_app(server):
        raise RuntimeError('Bundled web app did not start')
    for asset in (*server.ASSETS, '/api/jobs', '/api/library', '/api/quit'):
        connection = HTTPConnection(server.HOST, server.PORT, timeout=3)
        try:
            if asset == '/api/quit':
                connection.request('POST', asset, '{}', {'Origin': server.ORIGIN, 'X-Download-Token': server.TOKEN})
            else:
                connection.request('GET', asset)
            response = connection.getresponse()
            if response.status != 200 or not response.read():
                raise RuntimeError(f'Failed to serve {asset}')
        finally:
            connection.close()
    thread.join(timeout=5)
    if thread.is_alive():
        raise RuntimeError('Bundled web app did not stop')


def launch():
    os.environ['PATH'] = str(ROOT / 'tools') + os.pathsep + os.environ.get('PATH', '')
    os.environ['NoDefaultCurrentDirectoryInExePath'] = '1'
    os.environ['DENO_NO_UPDATE_CHECK'] = '1'
    import server
    server.BUNDLED_PYTHON = ROOT / 'runtime/python.exe'
    if '--self-test' in sys.argv:
        self_test(server)
        return

    def open_browser(_httpd=None):
        os.startfile(server.ORIGIN + '/')

    if running_app(server):
        open_browser()
        return
    try:
        server.main(on_ready=open_browser)
    except OSError as exc:
        if exc.winerror == 10048 and running_app(server):
            open_browser()  # Another copy won the launch race.
        else:
            raise


if __name__ == '__main__':
    try:
        launch()
    except Exception as error:
        if '--self-test' not in sys.argv:
            ctypes.windll.user32.MessageBoxW(None, f'Could not open the local app.\n\n{error}', 'Open Downloader', 16)
        raise
