'use strict';
const byId = id => document.getElementById(id);
const token = document.querySelector('meta[name=download-token]').content;
const links = byId('links');
const form = byId('form');
const submit = byId('submit');
const queueLater = byId('queue-later');
const message = byId('message');
const nav = [...document.querySelectorAll('nav a')];
const jobRows = new Map();
const views = ['download', 'queue', 'library'];
const audioExts = new Set(['mp3', 'm4a', 'opus', 'flac', 'aac', 'wav', 'ogg', 'm3u8']);
const modeLabels = {video:'MP4 preferred', 'best-video':'Best video', formats:'Format inspection', spotify:'Spotify · MP3'};
const sourceLabels = {'youtube-pair':'YouTube Music → YouTube', 'youtube-music':'YouTube Music', youtube:'YouTube', soundcloud:'SoundCloud', bandcamp:'Bandcamp'};
const spotifyHost = url => hostname(url) === 'open.spotify.com';
const spotifyLink = /^https?:\/\/open\.spotify\.com\/(?:intl-[a-z-]+\/)?(?:playlist|album|track)\/[a-z0-9]{22}\/?(?:[?#].*)?$/i;
const date = new Intl.DateTimeFormat(undefined, {dateStyle:'medium'});
let jobs = null;
let files = null;
let view = 'download';
let noticeTimer;

function node(tag, text = '', className = '') {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (className) el.className = className;
  return el;
}
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', `#i-${name}`);
  svg.append(use);
  return svg;
}
function say(text, isError = false) {
  const notice = byId('notice');
  notice.hidden = false;
  notice.classList.toggle('error', isError);
  notice.textContent = text;
  clearTimeout(noticeTimer);
  if (!isError) noticeTimer = setTimeout(() => { notice.hidden = true; }, 3200);
}
function renderMessage(text, isError = false) {
  message.classList.toggle('error', isError);
  message.textContent = text;
}
async function api(path, payload) {
  const options = payload === undefined ? {} : {
    method:'POST', headers:{'Content-Type':'application/json', 'X-Download-Token':token},
    body:JSON.stringify(payload)
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'The local server could not complete the request.');
  return data;
}
function parseLinks() { return links.value.split(/\r?\n/).map(l => l.trim()).filter(Boolean); }
function kind() { return form.querySelector('input[name=kind]:checked').value; }
function syncMode() {
  const value = kind();
  const urls = parseLinks();
  const spotify = urls.length > 0 && urls.every(spotifyHost);
  const formats = value === 'formats' && !spotify;
  byId('spotify-info').hidden = !spotify;
  byId('mode-group').hidden = spotify;
  byId('advanced-options').hidden = spotify;
  byId('playlist').disabled = spotify;
  byId('video-settings').hidden = spotify || value !== 'video';
  byId('audio-settings').hidden = spotify || value !== 'audio';
  byId('format-field').hidden = value !== 'video';
  byId('formats-note').hidden = !formats;
  byId('extras').hidden = formats;
  const hosts = [...new Set(urls.map(hostname).filter(host => host !== 'Link'))];
  byId('link-tip').hidden = hosts.length > 0;
  byId('transfer-route').hidden = !hosts.length;
  byId('transfer-source').textContent = spotify ? 'Spotify' : hosts.length > 1 ? `${hosts.length} sites` : hosts[0] || '';
  const profile = byId('video-profile').selectedOptions[0].textContent;
  const quality = byId('quality').value;
  const format = value === 'video' ? byId('format-ids').value.trim() : '';
  const extras = formats ? 0 : byId('extras').querySelectorAll(':checked').length;
  const applied = extras + Number(!!format) + Number(byId('playlist').valueAsNumber > 0);
  byId('option-count').textContent = applied ? `(${applied})` : '';
  byId('quality').disabled = !!format;
  byId('transfer-format').textContent = spotify ? 'MP3 tracks + M3U8 playlist' : formats ? 'Inspect stream formats'
    : value === 'audio' ? byId('audio-profile').selectedOptions[0].textContent
    : format ? `Video · ${format}` : `Video · ${profile}${quality === 'best' ? '' : ` · up to ${quality}p`}`;
  byId('destination-path').textContent = spotify ? 'Music / Spotify Downloads' : formats ? 'No file saved' : 'Videos / Online Downloads';
  byId('destination-button').hidden = formats;
  byId('destination-button').dataset.revealFolder = spotify ? 'spotify' : '';
  submit.querySelector('span').textContent = spotify ? 'Queue Spotify audio' : formats ? 'Check formats' : 'Queue download';
  submit.querySelector('use').setAttribute('href', formats ? '#i-search' : '#i-download');
}
function syncLinks() {
  const count = parseLinks().length;
  byId('link-count').textContent = `${count} / 8`;
  byId('link-count').classList.toggle('error', count > 8);
  links.removeAttribute('aria-invalid');
  renderMessage('');
  syncMode();
}
function hostname(url) {
  try { return new URL(url).hostname.replace(/^www\./, ''); }
  catch { return 'Link'; }
}
const isActive = job => ['Queued','Downloading','Pausing','Cancelling'].includes(job.status);
const actionsFor = {pause:['Queued','Downloading'], resume:['Paused'], cancel:['Queued','Downloading','Paused'], retry:['Failed','Partial','Cancelled']};
const modeName = job => modeLabels[job.mode] || (job.mode || 'video').toUpperCase();
function empty(container, text) {
  if (container.childElementCount === 1 && container.firstElementChild.className === 'empty' && container.textContent === text) return;
  container.replaceChildren(node('p', text, 'empty'));
}
function makeRow(compact, id) {
  const row = node('article', '', compact ? 'activity-row' : 'job-row');
  const top = node('div', '', 'row-top');
  const title = node('p', '', 'row-title');
  const status = node('span', '', 'badge');
  const metadata = node('p', '', 'row-meta');
  top.append(title, status);
  const transfer = node('div', '', 'transfer');
  const progress = node('progress');
  progress.max = 100;
  progress.setAttribute('aria-label', 'Current transfer progress');
  const percent = node('span');
  transfer.append(progress, percent);
  row.append(top, metadata, transfer);
  if (compact) return {row, title, status, metadata, transfer, progress, percent};
  const details = node('details');
  const summary = node('summary', 'Tool output');
  const log = node('pre');
  details.append(summary, log);
  const actions = node('div', '', 'job-actions');
  const buttons = {};
  for (const action of Object.keys(actionsFor)) {
    const button = node('button', action[0].toUpperCase() + action.slice(1), 'text-link');
    button.type = 'button';
    button.addEventListener('click', () => controlJob(button, id, action));
    buttons[action] = button;
    actions.append(button);
  }
  row.append(details, actions);
  return {row, title, status, metadata, transfer, progress, percent, details, summary, log, buttons};
}
function updateRow(field, job, compact) {
  if (field.last === job) return;
  field.last = job;
  const title = job.title || (compact ? hostname(job.url) : job.url);
  if (field.title.textContent !== title) field.title.textContent = title;
  field.title.title = job.url;
  field.status.textContent = job.status === 'Downloading' ? job.phase || job.status : job.status;
  field.status.dataset.state = job.status;
  const detail = job.mode !== 'spotify' ? hostname(job.url)
    : job.status === 'Downloading' ? [sourceLabels[job.provider], job.tracks_total ? `${job.tracks_total} tracks` : ''].filter(Boolean).join(' · ')
    : typeof job.tracks_saved === 'number' ? `${job.tracks_saved}${job.tracks_total ? ` / ${job.tracks_total}` : ''} track(s) available`
    : sourceLabels[job.provider] || hostname(job.url);
  field.metadata.textContent = [modeName(job), detail === title ? '' : detail].filter(Boolean).join(' · ');
  field.transfer.hidden = job.status !== 'Downloading' || typeof job.progress !== 'number';
  if (!field.transfer.hidden) {
    field.progress.value = job.progress;
    field.percent.textContent = `${Math.floor(job.progress)}%`;
  }
  if (!field.log) return;
  field.details.hidden = !job.output;
  field.summary.textContent = job.mode === 'formats' ? 'Format results' : 'Tool output';
  if (field.log.textContent !== job.output) field.log.textContent = job.output;
  for (const [action, button] of Object.entries(field.buttons)) button.hidden = !actionsFor[action].includes(job.status);
}
async function controlJob(button, id, action) {
  const siblings = [...button.parentElement.querySelectorAll('button')];
  siblings.forEach(item => { item.disabled = true; });
  try {
    await api(`/api/jobs/${id}/${action}`, {});
    const messages = {pause:'Pause requested. Completed files are kept.', resume:'Resume queued.', cancel:'Cancel requested. Existing files are kept.', retry:'Retry queued.'};
    say(messages[action]);
    queueRefresh();
  } catch (error) { say(error.message, true); }
  finally { siblings.forEach(item => { item.disabled = false; }); }
}
function renderJobs() {
  const list = byId('jobs');
  const activity = byId('activity');
  if (!jobs) return;
  list.setAttribute('aria-busy', 'false');
  activity.setAttribute('aria-busy', 'false');
  const active = jobs.filter(isActive).length;
  const count = byId('nav-count');
  count.hidden = active === 0;
  count.textContent = active;
  const filter = byId('job-filter').value;
  const shown = jobs.filter(job => filter === 'all' || (filter === 'active' ? isActive(job) : job.status === filter));
  const live = new Set(jobs.map(job => job.id));
  for (const [id, field] of jobRows) if (!live.has(id)) { field.row.remove(); jobRows.delete(id); }
  if (!shown.length) empty(list, jobs.length ? 'No jobs match this filter.' : 'No jobs yet. Add a link from Download to get started.');
  else {
    list.querySelector('.empty')?.remove();
    const visible = new Set(shown.map(job => job.id));
    for (const [id, field] of jobRows) if (!visible.has(id)) field.row.remove();
    let current = list.firstElementChild;
    for (const job of shown) {
      if (!jobRows.has(job.id)) jobRows.set(job.id, makeRow(false, job.id));
      const field = jobRows.get(job.id);
      updateRow(field, job, false);
      if (current !== field.row) list.insertBefore(field.row, current);
      current = field.row.nextElementSibling;
    }
  }
  activity.closest('section').hidden = !jobs.length;
  if (jobs.length) {
    activity.replaceChildren();
    for (const job of jobs.slice(0, 4)) {
      const field = makeRow(true);
      updateRow(field, job, true);
      activity.append(field.row);
    }
  }
}
function fileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(0)} KB`;
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
}
async function reveal(button, name, collection) {
  button.disabled = true;
  const source = button.dataset.revealFolder || undefined;
  try {
    const result = await api('/api/reveal', {name, collection, source});
    say(result.foreground === false ? 'Opened in File Explorer. Windows kept keyboard focus in the browser.' : 'Opened in File Explorer.');
  }
  catch (error) { say(error.message, true); }
  finally { button.disabled = false; }
}
function renderFiles() {
  if (!files) return;
  const list = byId('library-files');
  list.setAttribute('aria-busy', 'false');
  const search = byId('file-search').value.trim().toLocaleLowerCase();
  const shown = files.filter(file => file.name.toLocaleLowerCase().includes(search));
  if (!shown.length) { empty(list, files.length ? 'No filenames match your search.' : 'No saved media files yet.'); return; }
  const items = shown.map(file => {
    const row = node('article', '', 'file-row');
    const ext = file.name.split('.').pop().toLowerCase();
    const marker = node('span', '', 'file-kind');
    marker.append(icon(audioExts.has(ext) ? 'audio' : 'video'));
    const info = node('div');
    const source = file.collection ? 'Spotify · ' : '';
    info.append(node('p', file.name, 'row-title'), node('p', `${source}${ext.toUpperCase()} · ${fileSize(file.bytes)} · ${date.format(file.modified * 1000)}`, 'row-meta'));
    const button = node('button', 'Show in folder', 'text-link');
    button.type = 'button';
    button.setAttribute('aria-label', `Show ${file.name} in folder`);
    button.addEventListener('click', () => reveal(button, file.name, file.collection));
    row.append(marker, info, button);
    return row;
  });
  list.replaceChildren(...items);
}
async function refreshFiles() {
  try { files = await api('/api/library'); renderFiles(); }
  catch (error) {
    byId('library-files').setAttribute('aria-busy', 'false');
    if (!files) empty(byId('library-files'), 'Could not load files. Reopen Library to try again.');
  }
}
function navigate(moveFocus) {
  const target = location.hash.slice(1);
  if (target === 'main') return;
  view = views.includes(target) ? target : 'download';
  for (const name of views) byId(`view-${name}`).hidden = name !== view;
  for (const link of nav) {
    if (link.hash === `#${view}`) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  if (moveFocus) document.querySelector(`#view-${view} h1`).focus({preventScroll:true});
  if (view === 'library') refreshFiles();
}
let refreshTimer;
let polling = false;
let closed = false;
byId('quit').addEventListener('click', async () => {
  byId('quit').disabled = true;
  try {
    await api('/api/quit', {});
    closed = true;
    clearTimeout(refreshTimer);
    byId('quit').hidden = true;
    byId('connection').textContent = 'Server stopped';
    byId('connection').classList.add('offline');
    document.querySelector('main').replaceChildren(node('h1', 'Open Downloader stopped'),
      node('p', 'You can close this tab. Run Open-Downloader.exe to start again.'));
    document.querySelector('.topbar').hidden = true;
  } catch (error) {
    byId('quit').disabled = false;
    say(error.message, true);
  }
});
async function queueRefresh() {
  clearTimeout(refreshTimer);
  if (polling || closed) return;
  polling = true;
  const connection = byId('connection');
  try {
    const snapshot = await api('/api/jobs');
    if (closed) return;
    if (JSON.stringify(snapshot) !== JSON.stringify(jobs)) {
      const finishedChanged = snapshot.some(job => ['Finished','Partial'].includes(job.status) &&
        !jobs?.some(previous => previous.id === job.id && previous.status === job.status));
      jobs = snapshot;
      renderJobs();
      if (view === 'library' && finishedChanged) refreshFiles();
    }
    if (connection.textContent !== 'Server online') connection.textContent = 'Server online';
    connection.classList.remove('offline');
  } catch {
    if (closed) return;
    if (connection.textContent !== 'Server offline') connection.textContent = 'Server offline';
    connection.classList.add('offline');
    if (!jobs) {
      byId('activity').closest('section').hidden = false;
      for (const id of ['jobs','activity']) {
        byId(id).setAttribute('aria-busy','false');
        empty(byId(id),'Could not reach the local server. Run Install.ps1 to restart it.');
      }
    }
  } finally {
    polling = false;
    if (!closed) refreshTimer = setTimeout(queueRefresh, document.hidden ? 6000 : 1600);
  }
}
form.addEventListener('change', syncMode);
links.addEventListener('input', syncLinks);
byId('format-ids').addEventListener('input', syncMode);
byId('playlist').addEventListener('input', syncMode);
const paste = byId('paste-links');
if (navigator.clipboard?.readText) {
  paste.hidden = false;
  paste.addEventListener('click', async () => {
    let text;
    try { text = await navigator.clipboard.readText(); }
    catch { links.focus(); renderMessage('Clipboard access was blocked. Paste directly into the link field.', true); return; }
    const lines = text.split(/\r?\n/).map(item => item.trim()).filter(Boolean);
    if (!lines.length || lines.some(line => hostname(line) === 'Link' || !/^https?:\/\//i.test(line))) {
      links.focus(); renderMessage('Copy one or more full media links, one per line.', true); return;
    }
    const combined = [...new Set([...parseLinks(), ...lines])].join('\n');
    if (combined.split('\n').length > 8 || combined.length > links.maxLength) {
      links.focus(); renderMessage('Paste up to eight links at a time, within the link field limit.', true); return;
    }
    links.value = combined;
    syncLinks();
    links.focus();
    renderMessage('Links pasted.');
  });
}
links.addEventListener('keydown', event => {
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') { event.preventDefault(); form.requestSubmit(submit); }
});
byId('job-filter').addEventListener('change', renderJobs);
byId('file-search').addEventListener('input', renderFiles);
window.addEventListener('hashchange', () => navigate(true));
for (const button of document.querySelectorAll('[data-reveal-folder]')) button.addEventListener('click', () => reveal(button, null));
form.addEventListener('submit', async event => {
  event.preventDefault();
  if (submit.disabled) return;
  const urls = parseLinks();
  if (!urls.length || urls.length > 8 || urls.some(url => !/^https?:\/\//i.test(url))) {
    links.setAttribute('aria-invalid','true'); links.focus();
    renderMessage('Enter one to eight full HTTP(S) links, one per line.', true);
    return;
  }
  const hasSpotify = urls.some(spotifyHost);
  if (hasSpotify && (!urls.every(spotifyHost) || !urls.every(url => spotifyLink.test(url)))) {
    links.setAttribute('aria-invalid','true'); links.focus();
    renderMessage(urls.every(spotifyHost) ? 'Use public Spotify playlist, album, or track links.' : 'Queue Spotify links separately from video sites.', true);
    return;
  }
  const paused = event.submitter === queueLater;
  const draft = links.value;
  submit.disabled = queueLater.disabled = true;
  renderMessage(paused ? 'Saving for later…' : 'Adding to queue…');
  try {
    const selected = kind();
    const data = await api('/api/jobs', {urls, mode:hasSpotify ? 'spotify' : selected === 'video' ? byId('video-profile').value : selected === 'audio' ? byId('audio-profile').value : 'formats',
      quality:byId('quality').value, playlist:Number(byId('playlist').value), format_ids:byId('format-ids').value.trim(),
      captions:byId('captions').checked, thumbnail:byId('thumbnail').checked, metadata:byId('metadata').checked, paused});
    if (links.value === draft) {
      links.value = '';
      syncLinks();
    }
    renderMessage(`${data.count} ${data.count === 1 ? 'link' : 'links'} ${paused ? 'saved, paused in Queue' : 'added to the queue'}.`);
    queueRefresh();
  } catch (error) { renderMessage(error.message, true); }
  finally { submit.disabled = queueLater.disabled = false; }
});
navigate(false);
syncLinks();
queueRefresh();
