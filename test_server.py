import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from subprocess import CompletedProcess
from http.client import HTTPConnection
from unittest.mock import patch

import server
from spotify import PROVIDERS, spotify_item
from spotdl_runner import has_playlist_metadata

SPOTIFY_LINK = 'https://open.spotify.com/playlist/0123456789012345678901'


class SpotifyTest(unittest.TestCase):
    def test_link_scope(self):
        canonical = ('playlist', '0123456789012345678901')
        self.assertEqual(spotify_item(SPOTIFY_LINK + '?si=tracking'), canonical)
        self.assertEqual(spotify_item(SPOTIFY_LINK.replace('/playlist/', '/intl-en/playlist/')), canonical)
        self.assertIsNone(spotify_item('https://open.spotify.com.example.org/playlist/0123456789012345678901'))
        with self.assertRaises(ValueError):
            spotify_item('https://open.spotify.com/episode/0123456789012345678901')

    def test_fast_path_requires_track_identity_and_duration(self):
        song = SimpleNamespace(list_url=SPOTIFY_LINK, name='Song', artists=['Artist'], artist='Artist',
                               song_id='0123456789012345678901', url='https://open.spotify.com/track/0123456789012345678901', duration=120)
        self.assertTrue(has_playlist_metadata(song))
        song.duration = None
        self.assertFalse(has_playlist_metadata(song))

    def test_fallback_keeps_matches_and_stops_when_complete(self):
        with TemporaryDirectory() as root:
            state = Path(root).resolve()
            tool = state / 'spotdl-venv' / 'Scripts' / 'python.exe'
            tool.parent.mkdir(parents=True)
            tool.touch()
            music = state / 'Music'
            calls = []

            def run(command, on_line, folder, job, profile):
                self.assertTrue(Path(profile).is_dir())
                self.assertNotEqual(Path(profile), folder)
                provider = command[command.index('--audio') + 1]
                calls.append(provider)
                if provider == 'youtube-music':
                    self.assertEqual(command[command.index('--audio') + 1:command.index('--format')], ['youtube-music', 'youtube'])
                self.assertEqual(command[command.index('--overwrite') + 1], 'skip')
                on_line('Found 2 songs in Test playlist (Playlist)')
                on_line('2/2 complete')
                manifest = folder / command[command.index('--m3u') + 1]
                songs = 2 if provider == 'soundcloud' else 1
                manifest.write_text('#EXTM3U\n' + '#EXTINF:123,Song\nsong.mp3\n' * songs, encoding='utf-8')
                if songs < 2:
                    Path(command[command.index('--save-errors') + 1]).write_text('Track unavailable', encoding='utf-8')
                return 0

            job = {'status': 'Downloading'}
            with patch.multiple(server, STATE=state, MUSIC=music), patch('server.shutil.which', return_value='ffmpeg.exe'), patch('server.run_tool', side_effect=run):
                server.run_spotify('abcd', SPOTIFY_LINK, job)
            self.assertEqual(calls, list(PROVIDERS[:3]))
            self.assertEqual((job['status'], job['title'], job['tracks_saved']), ('Finished', 'Test playlist', 2))
            self.assertEqual(len(list(music.rglob('*.m3u8'))), 1)


class OptionsTest(unittest.TestCase):
    def test_url_validation(self):
        self.assertTrue(server.valid_url('https://example.com/watch?v=1'))
        for value in [None, '--exec', 'file:///tmp/x', 'http://[', 'https://a:b@example.com', 'http://a\nb']:
            self.assertFalse(server.valid_url(value), value)

    def test_defaults_and_quality(self):
        self.assertIn('--no-playlist', server.download_options({}))
        options = server.download_options({'mode': 'best-video', 'quality': '2160'})
        self.assertIn('[height<=?2160]', options[options.index('-f') + 1])
        options = server.download_options({'mode': 'video', 'format_ids': '137+140', 'captions': True})
        self.assertEqual(options[options.index('137+140') - 1], '-f')
        self.assertIn('--convert-subs', options)

    def test_playlist_and_audio(self):
        options = server.download_options({'mode': 'mp3', 'playlist': 5, 'metadata': True})
        self.assertEqual(options[:3], ['--yes-playlist', '--playlist-end', '5'])
        self.assertIn('-x', options)
        self.assertIn('[mp3]', options[options.index('-o') + 1])
        self.assertIn('--embed-metadata', options)

    def test_invalid_options(self):
        for data in [{'format_ids': '--exec'}, {'mode': 'exe'}, {'quality': '123'}, {'playlist': True}, {'playlist': 101}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                server.download_options(data)


class LibraryTest(unittest.TestCase):
    def test_lists_only_completed_media(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            for name in ['done.mp4', 'audio.mp3', 'audio.f140.m4a', 'video.mp4.part', 'movie.srt', 'run.exe']:
                (directory / name).write_bytes(b'file')
            self.assertEqual({item['name'] for item in server.media_files(directory)}, {'done.mp4', 'audio.mp3'})
            with patch.object(server, 'DOWNLOADS', directory):
                self.assertEqual(server.file_to_reveal('done.mp4'), directory / 'done.mp4')
                for name in ['../done.mp4', '..\\done.mp4', 'run.exe', 'missing.mkv', 'done.mp4:hidden.mp4']:
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        server.file_to_reveal(name)


class QueueTest(unittest.TestCase):
    def test_parallel_scheduler_skips_active_spotify_collection(self):
        other = SPOTIFY_LINK[:-1] + '2'
        with TemporaryDirectory() as root, patch.multiple(server, STATE=Path(root), JOBS={}):
            with server.LOCK:
                server.enqueue([SPOTIFY_LINK, SPOTIFY_LINK + '?si=duplicate', other], [], 'spotify', {})
                server.enqueue(['https://example.com/test.mp4'], [], 'video', {})
                first = server.next_job(True)
                self.assertEqual(first['url'], SPOTIFY_LINK)
                first['status'] = 'Downloading'
                second = server.next_job(True)
                self.assertEqual(second['url'], other)
                second['status'] = 'Downloading'
                self.assertIsNone(server.next_job(True))
                self.assertEqual(server.next_job(False)['mode'], 'video')
                first['status'] = 'Finished'
                self.assertIn('duplicate', server.next_job(True)['url'])

    def test_unfinished_spotify_file_is_preserved_separately(self):
        with TemporaryDirectory() as root:
            folder = Path(root).resolve()
            keep = folder / 'Complete [0123456789012345678901].mp3'
            incomplete = folder / 'Incomplete [0123456789012345678902].mp3'
            untouched = folder / 'My other file.mp3'
            for path in (keep, incomplete, untouched):
                path.write_bytes(b'data')

            def probe(command, **kwargs):
                result = {'format': {'tags': {'title': 'Complete', 'artist': 'Someone'}}} if command[-1] == str(keep) else {}
                return CompletedProcess(command, 0, stdout=json.dumps(result))

            with patch('server.shutil.which', return_value='ffprobe.exe'), patch('server.subprocess.run', side_effect=probe):
                server.validate_spotify_files(folder, {'status': 'Downloading'}, lambda _: None)
            self.assertTrue(keep.is_file() and untouched.is_file())
            self.assertFalse(incomplete.exists())
            self.assertEqual(next((folder / '.incomplete').iterdir()).read_bytes(), b'data')

    def test_pause_resume_cancel_and_restart(self):
        with TemporaryDirectory() as root, patch.multiple(server, STATE=Path(root), JOBS={}):
            with server.LOCK:
                self.assertTrue(server.enqueue([SPOTIFY_LINK], [], 'spotify', {}))
            key = next(iter(server.JOBS))
            self.assertEqual(server.control_job(key, 'pause')[0], 202)
            self.assertEqual(server.JOBS[key]['status'], 'Paused')
            self.assertEqual(server.control_job(key, 'resume')[0], 202)
            server.JOBS[key]['status'] = 'Downloading'
            with server.LOCK:
                server.save_queue()
                server.JOBS.clear()
                server.load_queue()
            self.assertEqual(server.JOBS[key]['status'], 'Paused')
            self.assertEqual(server.control_job(key, 'cancel')[0], 202)
            self.assertEqual(server.JOBS[key]['status'], 'Cancelled')

    def test_interrupt_stops_only_current_process(self):
        with TemporaryDirectory() as root, patch.multiple(server, STATE=Path(root), JOBS={}), patch('server.stop_process_tree') as stop:
            with server.LOCK:
                server.enqueue([SPOTIFY_LINK, SPOTIFY_LINK], [], 'spotify', {})
            active, pending = server.JOBS.values()
            active.update(status='Downloading', _proc=object())
            self.assertEqual(server.control_job(active['id'], 'pause')[0], 202)
            stop.assert_called_once_with(active['_proc'])
            self.assertEqual(active['status'], 'Pausing')
            self.assertEqual(pending['status'], 'Queued')
            with self.assertRaises(server.JobStopped):
                server.check_running(active)


class PortableTest(unittest.TestCase):
    def test_packaged_commands_use_private_runtime_without_system_installs(self):
        with TemporaryDirectory() as root:
            state = Path(root).resolve()
            python = state / 'runtime' / 'python.exe'
            python.parent.mkdir()
            python.touch()
            with patch.multiple(server, BUNDLED_PYTHON=python, ROOT=state), patch('server.shutil.which', return_value=None):
                cmd = server.downloader_command()
                self.assertEqual(cmd[:5], [str(python), '-I', '-B', '-m', 'yt_dlp'])
                self.assertEqual(cmd[-1], str(state / 'tools'))
                command, *_ = server.spotify_command(state, state / 'Music', SPOTIFY_LINK,
                                                      'test', 'ffmpeg.exe', 'youtube', python)
                self.assertEqual(command[0], str(python))

    def test_portable_quit_is_local_authenticated_and_requires_idle_queue(self):
        with patch.multiple(server, JOBS={}, BUNDLED_PYTHON=Path('python.exe')):
            with server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler) as httpd:
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                headers = {'Host': server.AUTHORITY, 'Origin': server.ORIGIN}
                try:
                    def quit_request():
                        conn = HTTPConnection(*httpd.server_address, timeout=3)
                        try:
                            conn.request('POST', '/api/quit', '{}', headers)
                            return conn.getresponse().status
                        finally:
                            conn.close()

                    self.assertEqual(quit_request(), 403)
                    headers['X-Download-Token'] = server.TOKEN
                    with patch.object(server, 'BUNDLED_PYTHON', None):
                        self.assertEqual(quit_request(), 404)
                    for status in ('Queued', 'Downloading', 'Pausing', 'Cancelling'):
                        server.JOBS['id'] = {'status': status}
                        self.assertEqual(quit_request(), 409)
                    server.JOBS['id'] = {'status': 'Paused'}
                    self.assertEqual(quit_request(), 200)
                    thread.join(timeout=3)
                    self.assertFalse(thread.is_alive())
                finally:
                    httpd.shutdown()
                    thread.join()


class ApiTest(unittest.TestCase):
    def test_local_access_and_queueing(self):
        with TemporaryDirectory() as root, patch.multiple(server, STATE=Path(root), JOBS={}):
            with server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler) as httpd:
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                conn = HTTPConnection(*httpd.server_address, timeout=3)
                try:
                    body = json.dumps({'urls': ['https://example.com/sample.mp4'], 'mode': 'formats'})
                    headers = {'Host': server.AUTHORITY, 'Origin': server.ORIGIN, 'Content-Type': 'application/json'}
                    conn.request('POST', '/api/jobs', body, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 403)
                    response.read()
                    headers['X-Download-Token'] = server.TOKEN
                    conn.request('POST', '/api/jobs', body, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 202)
                    self.assertEqual(json.load(response), {'count': 1})
                    self.assertIn('--list-formats', next(iter(server.JOBS.values()))['_options'])
                    conn.request('GET', '/api/jobs', headers={'Host': server.AUTHORITY})
                    jobs = json.load(conn.getresponse())
                    self.assertNotIn('_options', jobs[0])
                    retry_path = f"/api/jobs/{jobs[0]['id']}/retry"
                    conn.request('POST', retry_path, '{}', headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 409)
                    response.read()
                    server.JOBS[jobs[0]['id']]['status'] = 'Failed'
                    conn.request('POST', retry_path, '{}', headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 202)
                    response.read()
                    self.assertEqual(server.JOBS[jobs[0]['id']]['status'], 'Queued')
                    self.assertIn('--list-formats', server.JOBS[jobs[0]['id']]['_options'])
                    mixed = json.dumps({'urls': [SPOTIFY_LINK, 'https://example.com/file.mp4']})
                    conn.request('POST', '/api/jobs', mixed, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 400)
                    response.read()
                    conn.request('POST', '/api/jobs', json.dumps({'urls': [SPOTIFY_LINK], 'paused': True}), headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 202)
                    response.read()
                    restored = next(j for j in server.JOBS.values() if j['mode'] == 'spotify')
                    self.assertEqual((restored['status'], restored['url'], restored['_options']), ('Paused', SPOTIFY_LINK, []))
                    conn.request('GET', '/api/jobs', headers={'Host': 'example.com'})
                    response = conn.getresponse()
                    self.assertEqual(response.status, 403)
                    response.read()
                finally:
                    conn.close()
                    httpd.shutdown()
                    thread.join()


if __name__ == '__main__':
    unittest.main()
