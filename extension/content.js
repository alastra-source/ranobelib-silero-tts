(function () {
  'use strict';

  const VERSION = '2.1.0';
  const STORAGE_KEY = 'rltts_silero_v1';
  const SERVER_URL = 'http://localhost:8001';
  const MAX_CHUNK_CHARS = 240;

  const DEFAULT_SETTINGS = {
    rate: 1.0,
    autoStart: true,
    autoNext: true,
    delayAfterChapter: 1500,
    panelMinimized: false,
  };

  let settings = { ...DEFAULT_SETTINGS };
  let content = null;
  let nextLink = null;
  let chapterNum = null;
  let chunks = [];
  let currentChunk = 0;
  let state = 'idle';
  let errors = [];
  let ui = null;
  let currentAudio = null;
  let speechAbort = false;

  const log = (...args) => console.log('[RL-Silero]', ...args);

  function pushError(msg) {
    const entry = { t: new Date().toISOString(), msg: String(msg) };
    errors.push(entry);
    if (errors.length > 30) errors.shift();
    log('ERROR:', msg);
    if (ui) ui.renderErrors();
  }

  function describeElement(el) {
    if (!el) return '(null)';
    const id = el.id ? '#' + el.id : '';
    const cls = el.className && typeof el.className === 'string'
      ? '.' + el.className.split(/\s+/).filter(Boolean).slice(0, 3).join('.')
      : '';
    return el.tagName.toLowerCase() + id + cls;
  }

  function getCurrentChapterNum() {
    const m = location.pathname.match(/\/read\/v\d+\/c(\d+)/i)
           || location.pathname.match(/\/c(\d+)/i);
    return m ? parseInt(m[1], 10) : null;
  }

  function findContent() {
    const known = [
      '.reader-container', '.chapter-content', '.text-content',
      '.reader__content', '.chapter__content',
      '[class*="chapter"] [class*="content"]', '[class*="reader"]',
      'article', '.container__content', '[class*="text"]',
    ];
    for (const sel of known) {
      try {
        const el = document.querySelector(sel);
        if (!el) continue;
        const text = el.innerText || '';
        if (text.length >= 300) {
          return {
            el, selector: sel + ' -> ' + describeElement(el),
            length: text.length, paragraphs: el.querySelectorAll('p').length,
          };
        }
      } catch (e) { /* ignore */ }
    }
    const candidates = document.querySelectorAll('div, article, section, main');
    let best = null, bestScore = 0;
    for (const el of candidates) {
      if (el.closest('nav, header, footer, aside, .comments, #comments, script, style, form')) continue;
      const p = el.querySelectorAll('p').length;
      if (p < 3) continue;
      const text = el.innerText || '';
      if (text.length < 300) continue;
      const links = el.querySelectorAll('a');
      const linkText = Array.from(links).reduce((s, a) => s + (a.innerText?.length || 0), 0);
      const linkRatio = text.length ? linkText / text.length : 1;
      const score = text.length * (1 - linkRatio) * Math.log(p + 1);
      if (score > bestScore) { bestScore = score; best = el; }
    }
    if (best) {
      return {
        el: best, selector: '(эвристика) ' + describeElement(best),
        length: best.innerText.length, paragraphs: best.querySelectorAll('p').length,
      };
    }
    return null;
  }

  function findNextChapter() {
    if (chapterNum === null) return null;
    const target = chapterNum + 1;
    const links = document.querySelectorAll('a[href*="/read/"]');
    for (const a of links) {
      const m = a.href.match(/\/c(\d+)/i);
      if (!m) continue;
      if (parseInt(m[1], 10) === target) {
        return { href: a.href, num: target, text: (a.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 60) };
      }
    }
    return null;
  }

  function splitTextIntoChunks(text) {
    const clean = text.replace(/\r/g, '').replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
    const parts = clean.match(/[^.!?…]+[.!?…]+(\s|$)/g) || [clean];
    const out = [];
    let buf = '';
    for (const p of parts) {
      if ((buf + p).length > MAX_CHUNK_CHARS && buf.length > 0) {
        out.push(buf.trim());
        buf = p;
      } else buf += p;
    }
    if (buf.trim()) out.push(buf.trim());
    return out.filter(Boolean);
  }

  async function synthesizeChunk(text) {
    const response = await fetch(`${SERVER_URL}/synthesize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: text,
        language: 'ru',
        speaker: 'baya',
        speed: settings.rate,
      }),
    });
    if (!response.ok) {
      const errText = await response.text();
      throw new Error(`Сервер вернул ${response.status}: ${errText}`);
    }
    return await response.blob();
  }

  async function playChunk(text) {
    return new Promise(async (resolve, reject) => {
      if (speechAbort) { resolve(); return; }
      try {
        const blob = await synthesizeChunk(text);
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio.playbackRate = settings.rate;
        currentAudio = audio;
        audio.onended = () => { URL.revokeObjectURL(url); currentAudio = null; resolve(); };
        audio.onerror = () => { URL.revokeObjectURL(url); currentAudio = null; reject(new Error('Ошибка воспроизведения')); };
        await audio.play();
      } catch (err) { reject(err); }
    });
  }

  async function runPlayback() {
    if (state === 'playing') return;
    if (!chunks.length) { pushError('Нет текста для озвучки'); return; }
    state = 'playing';
    speechAbort = false;
    if (ui) ui.renderState();

    while (state === 'playing' && currentChunk < chunks.length && !speechAbort) {
      if (ui) ui.renderProgress();
      try {
        await playChunk(chunks[currentChunk]);
      } catch (err) {
        pushError('Ошибка синтеза/воспроизведения: ' + err.message);
        state = 'idle';
        break;
      }
      if (state !== 'playing' || speechAbort) break;
      currentChunk++;
    }
    if (state === 'playing' && !speechAbort && currentChunk >= chunks.length) {
      state = 'finished';
      if (ui) ui.renderState();
      onPlaybackFinished();
    } else if (ui) { ui.renderState(); ui.renderProgress(); }
  }

  function onPlaybackFinished() {
    if (!settings.autoNext || !nextLink) return;
    setTimeout(() => { if (state === 'finished') location.href = nextLink.href; }, settings.delayAfterChapter);
  }

  function stopPlayback(reset = true) {
    speechAbort = true;
    if (currentAudio) { currentAudio.pause(); currentAudio = null; }
    state = 'idle';
    if (reset) currentChunk = 0;
    if (ui) { ui.renderState(); ui.renderProgress(); }
  }

  function pausePlayback() {
    if (state !== 'playing' || !currentAudio) return;
    currentAudio.pause();
    state = 'paused';
    if (ui) ui.renderState();
  }

  function resumePlayback() {
    if (state !== 'paused' || !currentAudio) return;
    currentAudio.play();
    state = 'playing';
    if (ui) ui.renderState();
  }

  function nextChunk() {
    if (currentChunk < chunks.length - 1) { stopPlayback(false); currentChunk++; runPlayback(); }
  }
  function prevChunk() {
    if (currentChunk > 0) { stopPlayback(false); currentChunk--; runPlayback(); }
  }

  function loadChapter() {
    chapterNum = getCurrentChapterNum();
    content = findContent();
    nextLink = findNextChapter();
    if (!content) {
      pushError('Не удалось найти текст главы.');
      chunks = [];
      if (ui) ui.renderAll();
      return;
    }
    chunks = splitTextIntoChunks(content.el.innerText);
    currentChunk = 0;
    if (ui) ui.renderAll();
    if (settings.autoStart) {
      setTimeout(() => { if (state === 'idle' && chunks.length > 0) runPlayback(); }, 800);
    }
  }

  function waitForContent(timeoutMs = 10000) {
    if (findContent()) { loadChapter(); return; }
    const obs = new MutationObserver(() => {
      if (findContent()) { obs.disconnect(); loadChapter(); }
    });
    obs.observe(document.body, { childList: true, subtree: true });
    setTimeout(() => { obs.disconnect(); if (!content) loadChapter(); }, timeoutMs);
  }

  function buildDiagnostics() {
    return {
      version: VERSION, url: location.href, chapter: chapterNum, serverUrl: SERVER_URL,
      content: content ? { selector: content.selector, length: content.length } : null,
      nextLink, chunks: chunks.length, currentChunk, state, errors: errors.slice(-10),
    };
  }

  function diagnosticsAsText() {
    const d = buildDiagnostics();
    return [
      '=== RanobeLib Silero TTS Diagnostics ===',
      `Версия: ${d.version}`,
      `URL: ${d.url}`,
      `Глава: ${d.chapter}`,
      `Сервер: ${d.serverUrl}`,
      `Контент: ${d.content ? 'найден (' + d.content.length + ' симв.)' : 'НЕ НАЙДЕН'}`,
      `След. глава: ${d.nextLink ? d.nextLink.href : 'НЕ НАЙДЕНА'}`,
      `Кусков: ${d.chunks}, текущий: ${d.currentChunk}`,
      `Состояние: ${d.state}`,
      `Ошибки (${d.errors.length}):`,
      ...d.errors.map(e => `  ${e.t} ${e.msg}`),
      '=== / Diagnostics ===',
    ].join('\n');
  }

  async function copyDiagnostics() {
    const text = diagnosticsAsText();
    try { await navigator.clipboard.writeText(text); if (ui) ui.toast('Диагностика скопирована'); }
    catch (e) { pushError('Не удалось скопировать диагностику'); }
  }

  function loadSettings() {
    return new Promise((resolve) => {
      chrome.storage.local.get(STORAGE_KEY, (res) => {
        if (res && res[STORAGE_KEY]) settings = { ...DEFAULT_SETTINGS, ...res[STORAGE_KEY] };
        resolve();
      });
    });
  }
  function saveSettings() { chrome.storage.local.set({ [STORAGE_KEY]: settings }); }

  function createUI() {
    const root = document.createElement('div');
    root.id = 'rltts-root';
    root.innerHTML = `
      <div class="rltts-panel">
        <div class="rltts-header">
          <span class="rltts-title">🎧 Silero TTS</span>
          <span class="rltts-status" data-status>—</span>
          <button class="rltts-icon-btn" data-minimize>▾</button>
        </div>
        <div class="rltts-body">
          <div class="rltts-progress">
            <div class="rltts-progress-bar"><div class="rltts-progress-fill" data-progress></div></div>
            <span class="rltts-progress-text" data-progress-text>0 / 0</span>
          </div>
          <div class="rltts-controls">
            <button class="rltts-btn" data-action="prev">⏮</button>
            <button class="rltts-btn rltts-btn-main" data-action="playpause">▶</button>
            <button class="rltts-btn" data-action="stop">⏹</button>
            <button class="rltts-btn" data-action="next">⏭</button>
          </div>
          <details class="rltts-section">
            <summary>⚙ Настройки</summary>
            <div class="rltts-settings" data-settings></div>
          </details>
          <details class="rltts-section">
            <summary>🔧 Инструменты</summary>
            <div class="rltts-tools">
              <button class="rltts-btn-line" data-action="start-server">▶ Запустить сервер</button>
              <button class="rltts-btn-line" data-action="test-server">🔊 Тест сервера</button>
              <button class="rltts-btn-line" data-action="reload-content">🔄 Перезагрузить контент</button>
              <button class="rltts-btn-line" data-action="copy-diag">📋 Копировать диагностику</button>
            </div>
          </details>
          <details class="rltts-section">
            <summary>🩺 Диагностика</summary>
            <div class="rltts-diag" data-diag></div>
            <div class="rltts-errors" data-errors></div>
          </details>
        </div>
      </div>
      <div class="rltts-toast" data-toast></div>
    `;
    document.documentElement.appendChild(root);

    ui = {
      root,
      els: {
        status: root.querySelector('[data-status]'),
        progress: root.querySelector('[data-progress]'),
        progressText: root.querySelector('[data-progress-text]'),
        playpause: root.querySelector('[data-action="playpause"]'),
        settings: root.querySelector('[data-settings]'),
        diag: root.querySelector('[data-diag]'),
        errors: root.querySelector('[data-errors]'),
        toast: root.querySelector('[data-toast]'),
        minimize: root.querySelector('[data-minimize]'),
      },
      renderAll() { this.renderState(); this.renderProgress(); this.renderSettings(); this.renderDiag(); this.renderErrors(); this.applyMinimize(); },
      renderState() {
        const map = { idle: 'Готово', playing: '▶ Играет', paused: '⏸ Пауза', finished: '✓ Завершено' };
        this.els.status.textContent = map[state] || state;
        this.els.playpause.textContent = state === 'playing' ? '⏸' : '▶';
      },
      renderProgress() {
        const total = chunks.length || 0;
        const cur = Math.min(currentChunk, total);
        this.els.progress.style.width = (total ? (cur / total * 100) : 0) + '%';
        this.els.progressText.textContent = `${cur} / ${total}`;
      },
      renderSettings() {
        const s = this.els.settings;
        s.innerHTML = `
          <label class="rltts-row"><span>Скорость <b>${settings.rate.toFixed(2)}</b></span>
            <input type="range" min="0.5" max="2" step="0.05" value="${settings.rate}" data-rate></label>
          <label class="rltts-row rltts-check"><input type="checkbox" ${settings.autoStart ? 'checked' : ''} data-autostart><span>Автостарт</span></label>
          <label class="rltts-row rltts-check"><input type="checkbox" ${settings.autoNext ? 'checked' : ''} data-autonext><span>Автопереход</span></label>
          <label class="rltts-row"><span>Задержка перехода, мс</span>
            <input type="number" value="${settings.delayAfterChapter}" data-delay></label>
        `;
        s.querySelector('[data-rate]').oninput = (e) => { settings.rate = parseFloat(e.target.value); saveSettings(); s.querySelector('b').textContent = settings.rate.toFixed(2); };
        s.querySelector('[data-autostart]').onchange = (e) => { settings.autoStart = e.target.checked; saveSettings(); };
        s.querySelector('[data-autonext]').onchange = (e) => { settings.autoNext = e.target.checked; saveSettings(); };
        s.querySelector('[data-delay]').onchange = (e) => { settings.delayAfterChapter = parseInt(e.target.value) || 0; saveSettings(); };
      },
      renderDiag() {
        const d = buildDiagnostics();
        this.els.diag.innerHTML = `
          <div><b>Сервер:</b> ${d.serverUrl}</div>
          <div><b>Контент:</b> ${d.content ? '<span class="rltts-ok">найден</span>' : '<span class="rltts-err">НЕ НАЙДЕН</span>'}</div>
          <div><b>След. глава:</b> ${d.nextLink ? '<span class="rltts-ok">найдена</span>' : '<span class="rltts-err">НЕ НАЙДЕНА</span>'}</div>
          <div><b>Кусков:</b> ${d.chunks} | <b>Сейчас:</b> ${d.currentChunk}</div>
        `;
      },
      renderErrors() {
        if (!errors.length) { this.els.errors.innerHTML = '<div class="rltts-small rltts-muted">Ошибок нет</div>'; return; }
        this.els.errors.innerHTML = errors.slice(-10).map(e =>
          `<div class="rltts-error-line">${e.t.slice(11, 19)} — ${e.msg}</div>`
        ).join('');
      },
      toast(msg) {
        const t = this.els.toast;
        t.textContent = msg;
        t.classList.add('show');
        clearTimeout(t._to);
        t._to = setTimeout(() => t.classList.remove('show'), 2500);
      },
      applyMinimize() {
        this.root.classList.toggle('rltts-minimized', !!settings.panelMinimized);
        this.els.minimize.textContent = settings.panelMinimized ? '▸' : '▾';
      },
    };

    root.addEventListener('click', async (e) => {
      const btn = e.target.closest('[data-action]');
      if (!btn) return;
      const action = btn.dataset.action;

      switch (action) {
        case 'playpause':
          if (state === 'playing') pausePlayback();
          else if (state === 'paused') resumePlayback();
          else { currentChunk = 0; runPlayback(); }
          break;
        case 'stop': stopPlayback(true); break;
        case 'next': nextChunk(); break;
        case 'prev': prevChunk(); break;

        case 'start-server':
          ui.toast('Запускаю сервер...');
          try {
            chrome.runtime.sendMessage({ type: 'SILERO_START' }, (resp) => {
              if (chrome.runtime.lastError) {
                ui.toast('Native host: ' + chrome.runtime.lastError.message);
                return;
              }
              if (!resp || !resp.ok) {
                ui.toast('Ошибка: ' + (resp && resp.error ? resp.error : 'нет ответа'));
                return;
              }
              const st = resp.status;
              if (st === 'already_running') ui.toast('Сервер уже запущен ✓');
              else if (st === 'started') ui.toast('Сервер запущен ✓');
              else ui.toast('Статус: ' + st);
            });
          } catch (err) { ui.toast('Ошибка: ' + err.message); }
          break;

        case 'test-server':
          try {
            const resp = await fetch(`${SERVER_URL}/synthesize`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ text: 'Привет! Сервер работает.', language: 'ru', speaker: 'baya', speed: 1 }),
            });
            if (resp.ok) ui.toast('Сервер отвечает ✓');
            else ui.toast('Сервер вернул ошибку ' + resp.status);
          } catch (e) {
            ui.toast('Сервер не доступен. Нажми «Запустить сервер»');
          }
          break;

        case 'reload-content': stopPlayback(true); waitForContent(); ui.toast('Перезагрузка...'); break;
        case 'copy-diag': await copyDiagnostics(); break;
      }
    });

    ui.els.minimize.addEventListener('click', () => {
      settings.panelMinimized = !settings.panelMinimized;
      saveSettings();
      ui.applyMinimize();
    });

    ui.renderAll();
  }

  async function boot() {
    log('Boot Silero TTS v' + VERSION);
    await loadSettings();
    createUI();
    waitForContent();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();