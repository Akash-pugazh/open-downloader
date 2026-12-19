"""Launcher for the pinned spotDL version: skip optional per-track hydration on playlists."""
import json
import logging
import time
from dataclasses import replace
from functools import partial
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit


def has_playlist_metadata(song):
    if not (song.list_url and song.name and song.artists and song.artist and song.song_id and song.url and song.duration):
        return False
    parts = urlsplit(song.list_url)
    return parts.hostname == 'open.spotify.com' and '/playlist/' in parts.path


def main():
    from mutagen.id3 import ID3, TPOS, TRCK
    from spotapi.http.request import TLSClient
    from spotdl import console_entry_point
    from spotdl.types.song import Song
    from requests import Session
    from spotdl.download import downloader
    from spotdl.providers.audio.ytmusic import YouTubeMusic
    from ytmusicapi import YTMusic

    log = logging.getLogger(__name__)
    download_module = import_module('spotdl.console.download')
    parse_songs = download_module.get_simple_songs
    request = TLSClient.build_request
    hydrate = downloader.reinit_song
    embed = downloader.embed_metadata

    def hydrate_when_needed(song):
        if not has_playlist_metadata(song):
            return hydrate(song)
        # The playlist already includes searchable identity, duration and artwork.
        # Rehydrating just to fill optional fields blocks both download workers.
        return replace(song, publisher=song.publisher or '', date=song.date or '', isrc=song.isrc or '')

    def embed_with_optional_counts(path, song, **kwargs):
        embed(path, song, **kwargs)
        if path.suffix != '.mp3' or not has_playlist_metadata(song):
            return
        if song.disc_count is not None and song.tracks_count is not None:
            return
        tags = ID3(str(path))
        for count, number, name, frame in ((song.disc_count, song.disc_number, 'TPOS', TPOS),
                                           (song.tracks_count, song.track_number, 'TRCK', TRCK)):
            if count is None or number is None:
                tags.delall(name)
                if number is not None:
                    tags.add(frame(encoding=3, text=str(number)))
        tags.save(v2_version=3)

    def cache_playlist(query, **kwargs):
        if len(query) != 1 or not query[0].startswith('https://open.spotify.com/playlist/'):
            return parse_songs(query, **kwargs)
        cache = Path('.playlist-metadata.json')
        try:
            if time.time() - cache.stat().st_mtime < 21600 and cache.stat().st_size < 12_000_000:
                record = json.loads(cache.read_text(encoding='utf-8'))
                if record['url'] == query[0] and record['tracks']:
                    songs = [Song.from_dict(track) for track in record['tracks']]
                    log.info('Found %s songs in %s (Playlist)', len(songs), songs[0].list_name or 'Spotify')
                    log.info('Using cached Spotify track list; no metadata refetch needed.')
                    return songs
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        songs = parse_songs(query, **kwargs)
        if songs:
            try:
                draft = cache.with_suffix('.tmp')
                draft.write_text(json.dumps({'url': query[0], 'tracks': [song.json for song in songs]}), encoding='utf-8')
                draft.replace(cache)
            except OSError:
                log.warning('Could not cache the playlist track list.')
        return songs

    def bounded_request(client, method, url, **kwargs):
        kwargs.setdefault('timeout', 18)
        return request(client, method, url, **kwargs)

    def quick_ytmusic():
        session = Session()
        session.request = partial(session.request, timeout=(6, 12))
        return YTMusic(language='en', requests_session=session)

    def search_sources(engine, song):
        for provider in engine.audio_providers:
            try:
                result = provider.search(song, engine.settings['only_verified_results'])
                if result:
                    return result
            except Exception as error:
                log.info('%s search unavailable (%s); trying another source when configured.',
                         provider.name, type(error).__name__)
        raise LookupError(f'No results found for song: {song.display_name}')

    TLSClient.build_request = bounded_request
    download_module.get_simple_songs = cache_playlist
    YouTubeMusic._create_client = staticmethod(quick_ytmusic)
    YouTubeMusic.SEARCH_ATTEMPTS = 1
    downloader.Downloader.search = search_sources
    downloader.reinit_song = hydrate_when_needed
    downloader.embed_metadata = embed_with_optional_counts
    console_entry_point()


if __name__ == '__main__':
    main()
