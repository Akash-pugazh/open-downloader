"""Optional Chromium smoke test against the running app. No files are downloaded."""
import os

from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:8765'
FAILED = {'id': '0000000000000001', 'url': 'https://example.com/fail', 'mode': 'video',
          'status': 'Failed', 'output': 'Sample failure', 'progress': None, 'title': 'Example video'}
PAUSED = {'id': '0000000000000002', 'url': 'https://open.spotify.com/playlist/0123456789012345678901',
          'mode': 'spotify', 'status': 'Paused', 'output': '', 'progress': None, 'title': 'Saved playlist'}


def luminance(hex_color):
    digits = hex_color.removeprefix('#')
    if len(digits) == 3:
        digits = ''.join(c * 2 for c in digits)
    channels = [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def check_contrast(page):
    for fore, back in [('ink', 'paper'), ('muted', 'panel'), ('muted', 'paper'),
                       ('accent', 'paper'), ('accent', 'selected'), ('on-accent', 'accent'),
                       ('on-accent', 'hover'), ('error', 'paper'), ('waiting', 'paper'), ('ok', 'paper')]:
        colors = page.evaluate('(tokens) => tokens.map(t => getComputedStyle(document.documentElement).getPropertyValue(`--${t}`).trim())', [fore, back])
        low, high = sorted(map(luminance, colors))
        assert (high + 0.05) / (low + 0.05) >= 4.5, (fore, back)


def check():
    errors = []
    calls = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXE'))
        context = browser.new_context(viewport={'width': 1440, 'height': 900}, permissions=['clipboard-read', 'clipboard-write'])
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))

        def intercept(route):
            url = route.request.url
            if url.endswith('/library'):
                return route.fulfill(json=[{'name': 'Example clip.mp4', 'bytes': 1000000, 'modified': 1700000000}])
            if route.request.method == 'POST':
                calls.append((url, route.request.post_data_json))
                return route.fulfill(status=202, json={'count': 1})
            return route.fulfill(json=[FAILED, PAUSED])

        page.route('**/api/**', intercept)
        page.goto(BASE)
        expect(page.get_by_role('heading', name='Download media')).to_be_visible()
        expect(page).to_have_title('Open Downloader')
        expect(page.get_by_text('Server online')).to_be_visible()
        for scheme in ('dark', 'light'):
            page.emulate_media(color_scheme=scheme)
            check_contrast(page)
        expect(page.locator('#transfer-route')).to_be_hidden()
        expect(page.locator('#submit')).to_be_in_viewport()
        page.get_by_label('Media links').fill('https://example.com/test.mp4')
        expect(page.locator('#transfer-route')).to_be_visible()
        page.locator('#advanced-options summary').click()
        page.get_by_label('Exact format IDs').fill('137+140')
        expect(page.get_by_label('Max resolution')).to_be_disabled()
        expect(page.locator('#transfer-format')).to_have_text('Video · 137+140')
        page.get_by_label('Exact format IDs').fill('')
        expect(page.get_by_label('Max resolution')).to_be_enabled()
        page.get_by_label('Save thumbnail').check()
        page.locator('#advanced-options summary').click()
        expect(page.locator('#option-count')).to_have_text('(1)')
        page.get_by_text('List formats', exact=True).click()
        expect(page.locator('#option-count')).to_be_empty()
        expect(page.locator('#destination-button')).to_be_hidden()
        page.get_by_label('Media links').fill('')
        page.get_by_text('Audio', exact=True).click()
        expect(page.get_by_label('Audio format')).to_be_visible()
        expect(page.get_by_label('Max resolution')).to_be_hidden()
        page.get_by_label('Audio format').select_option('flac')
        page.evaluate("navigator.clipboard.writeText('https://example.com/track.mp4')")
        page.get_by_role('button', name='Paste').click()
        expect(page.get_by_label('Media links')).to_have_value('https://example.com/track.mp4')
        expect(page.locator('#transfer-source')).to_have_text('example.com')
        expect(page.locator('#transfer-format')).to_have_text('FLAC')
        page.get_by_label('Media links').press('Control+Enter')
        expect(page.get_by_text('1 link added to the queue.')).to_be_visible()
        assert calls[-1][1]['mode'] == 'flac'
        page.get_by_label('Media links').fill('https://open.spotify.com/playlist/0123456789012345678901')
        expect(page.get_by_text('Spotify links detected', exact=False)).to_be_visible()
        expect(page.get_by_label('Audio format')).to_be_hidden()
        expect(page.locator('#destination-path')).to_have_text('Music / Spotify Downloads')
        page.get_by_role('button', name='Queue Spotify audio').click()
        expect(page.get_by_text('1 link added to the queue.')).to_be_visible()
        assert calls[-1][1]['mode'] == 'spotify'
        page.get_by_label('Media links').fill(PAUSED['url'])
        page.get_by_role('button', name='Save for later').click()
        expect(page.get_by_text('1 link saved, paused in Queue.')).to_be_visible()
        assert calls[-1][1]['paused'] is True
        page.get_by_role('link', name='Queue', exact=True).click()
        expect(page.get_by_role('heading', name='Queue', exact=True)).to_be_focused()
        page.get_by_role('article').filter(has_text='Example video').get_by_text('Tool output').click()
        expect(page.get_by_text('Sample failure')).to_be_visible()
        page.get_by_role('button', name='Retry').click()
        expect(page.get_by_text('Retry queued.', exact=False)).to_be_visible()
        assert calls[-1][0].endswith('/retry')
        page.get_by_label('Filter jobs').select_option('Paused')
        expect(page.locator('#jobs').get_by_text('Saved playlist', exact=True)).to_be_visible()
        page.get_by_role('button', name='Resume').click()
        expect(page.get_by_text('Resume queued.', exact=True)).to_be_visible()
        assert calls[-1][0].endswith('/resume')
        page.get_by_label('Filter jobs').select_option('active')
        expect(page.get_by_text('No jobs match this filter.')).to_be_visible()
        page.get_by_role('link', name='Library', exact=True).click()
        expect(page.get_by_text('Example clip.mp4')).to_be_visible()
        page.get_by_label('Search media files').fill('nothing')
        expect(page.get_by_text('No filenames match your search.')).to_be_visible()
        page.get_by_label('Search media files').fill('clip')
        page.get_by_role('button', name='Show Example clip.mp4 in folder').click()
        expect(page.get_by_text('Opened in File Explorer.')).to_be_visible()
        assert calls[-1][1] == {'name':'Example clip.mp4'}
        for width in (320, 390, 545, 720, 768):
            page.set_viewport_size({'width': width, 'height': 844})
            for name, heading in [('Download', 'Download media'), ('Queue', 'Queue'), ('Library', 'Library')]:
                page.get_by_role('link', name=name, exact=True).click()
                expect(page.get_by_role('heading', name=heading, exact=True)).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth === innerWidth'), (width, name)
        page.get_by_role('link', name='Download', exact=True).click()
        page.set_viewport_size({'width': 320, 'height': 844})
        links = page.get_by_label('Media links')
        links.fill('https://example.com/media')
        page.get_by_text('Video', exact=True).click()
        page.locator('#advanced-options summary').click()
        page.get_by_label('Exact format IDs').fill('a' * 40 + '+' + 'b' * 40)
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        page.route('**/api/jobs', lambda route: route.fulfill(status=429, json={'error': 'Queue full.'})
                   if route.request.method == 'POST' else route.fallback())
        links.press('Control+Enter')
        expect(page.locator('#message')).to_have_text('Queue full.')
        expect(links).to_have_value('https://example.com/media')
        expect(page.locator('#submit')).to_be_enabled()
        assert not errors, errors
        browser.close()
    print('Desktop and mobile browser smoke tests passed.')


if __name__ == '__main__':
    check()
