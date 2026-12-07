(() => {
  const indexPill = document.getElementById('indexPill');
  const indexPillText = document.getElementById('indexPillText');
  const progressBanner = document.getElementById('progressBanner');
  const progressStage = document.getElementById('progressStage');
  const progressFile = document.getElementById('progressFile');
  const progressFill = document.getElementById('progressFill');
  const stopIndexBtn = document.getElementById('stopIndexBtn');
  const includeCodeCheck = document.getElementById('includeCodeCheck');

  const searchSection = document.getElementById('searchSection');
  const searchInput = document.getElementById('searchInput');
  const searchBtn = document.getElementById('searchBtn');
  const resultMeta = document.getElementById('resultMeta');
  const emptyFoldersCard = document.getElementById('emptyFoldersCard');
  const emptyAddFolderBtn = document.getElementById('emptyAddFolderBtn');
  const resultsList = document.getElementById('resultsList');

  const settingsToggleBtn = document.getElementById('settingsToggleBtn');
  const settingsDrawer = document.getElementById('settingsDrawer');
  const settingsBackdrop = document.getElementById('settingsBackdrop');
  const closeSettingsBtn = document.getElementById('closeSettingsBtn');
  const foldersList = document.getElementById('foldersList');
  const addFolderBtn = document.getElementById('addFolderBtn');
  const indexStatsDetail = document.getElementById('indexStatsDetail');
  const scanNewBtn = document.getElementById('scanNewBtn');
  const rebuildBtn = document.getElementById('rebuildBtn');

  const tourTriggerBtn = document.getElementById('tourTriggerBtn');
  const tourBackdrop = document.getElementById('tourBackdrop');
  const tourSpotlight = document.getElementById('tourSpotlight');
  const tourStepBadge = document.getElementById('tourStepBadge');
  const tourTitle = document.getElementById('tourTitle');
  const tourDesc = document.getElementById('tourDesc');
  const tourDots = document.getElementById('tourDots');
  const tourSkipBtn = document.getElementById('tourSkipBtn');
  const tourBackBtn = document.getElementById('tourBackBtn');
  const tourNextBtn = document.getElementById('tourNextBtn');

  const toastEl = document.getElementById('toast');

  const state = {
    folders: [],
    indexedFiles: 0,
    indexing: false,
    category: 'all',
    toastTimer: null,
  };

  function showToast(msg, ms = 2500) {
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => { toastEl.hidden = true; }, ms);
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      headers: { 'Content-Type': 'application/json' },
      ...opts,
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Request failed');
    return data;
  }

  function escapeHtml(str) {
    return str.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  function highlightSnippet(text, query) {
    let safe = escapeHtml(text);
    const words = (query.match(/[A-Za-z0-9]{3,}/g) || []).slice(0, 6);
    for (const w of words) {
      const re = new RegExp(`(${w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
      safe = safe.replace(re, '<mark>$1</mark>');
    }
    return safe;
  }

  async function refreshStatus() {
    try {
      const data = await api('/api/status');
      state.folders = data.folders || [];
      if (includeCodeCheck) includeCodeCheck.checked = Boolean(data.include_code);
      const stats = data.stats || { files: 0, chunks: 0 };
      const prog = data.progress || { running: false };
      state.indexedFiles = stats.files || 0;
      state.indexing = Boolean(prog.running);

      const pct = prog.total > 0 ? Math.min(100, Math.round((prog.processed / prog.total) * 100)) : 0;

      indexPill.classList.toggle('indexing', Boolean(prog.running));
      indexPillText.textContent = prog.running
        ? prog.total > 0
          ? `Indexing · ${pct}%`
          : prog.stage || 'Scanning…'
        : `${stats.files} ${stats.files === 1 ? 'file' : 'files'} indexed`;

      indexStatsDetail.textContent = `${stats.files} files · ${stats.chunks} searchable chunks stored locally.`;

      if (prog.running) {
        progressBanner.hidden = false;
        progressStage.textContent = prog.total > 0
          ? `${prog.stage || 'Indexing…'} (${pct}%)`
          : prog.stage || 'Scanning folders…';
        progressFile.textContent = prog.current_file || '';
        progressFill.style.width = `${Math.max(5, pct)}%`;
      } else {
        progressBanner.hidden = true;
      }

      emptyFoldersCard.hidden = state.folders.length > 0;
      renderFoldersDrawer();
    } catch (err) {
      console.error(err);
    }
  }

  function renderFoldersDrawer() {
    foldersList.innerHTML = '';
    if (state.folders.length === 0) {
      foldersList.innerHTML = '<div class="helper-text">No folders added yet.</div>';
      return;
    }
    state.folders.forEach((folder) => {
      const row = document.createElement('div');
      row.className = 'folder-row';
      const span = document.createElement('span');
      span.textContent = folder;
      span.title = folder;

      const rm = document.createElement('button');
      rm.className = 'btn btn-text btn-xs';
      rm.textContent = '✕';
      rm.title = 'Remove folder';
      rm.addEventListener('click', async () => {
        const next = state.folders.filter((f) => f !== folder);
        await api('/api/folders', { method: 'POST', body: JSON.stringify({ folders: next }) });
        showToast('Folder removed');
        await refreshStatus();
      });

      row.appendChild(span);
      row.appendChild(rm);
      foldersList.appendChild(row);
    });
  }

  async function addFolderViaPicker() {
    try {
      const res = await api('/api/browse-folder', { method: 'POST' });
      if (!res.path) return;
      if (state.folders.includes(res.path)) {
        showToast('Folder is already indexed');
        return;
      }
      const next = [...state.folders, res.path];
      await api('/api/folders', { method: 'POST', body: JSON.stringify({ folders: next }) });
      showToast('Folder added — indexing started');
      await refreshStatus();
    } catch (e) {
      showToast(e.message);
    }
  }

  async function runSearch() {
    const q = searchInput.value.trim();
    if (!q) {
      resultsList.innerHTML = '';
      resultMeta.textContent = '';
      return;
    }

    searchBtn.disabled = true;
    searchBtn.textContent = 'Searching…';
    try {
      const data = await api(`/api/search?q=${encodeURIComponent(q)}&category=${encodeURIComponent(state.category)}`);
      const results = data.results || [];
      resultMeta.textContent = `${results.length} ${results.length === 1 ? 'result' : 'results'}`;
      renderResults(results, q);
    } catch (e) {
      showToast(e.message);
    } finally {
      searchBtn.disabled = false;
      searchBtn.textContent = 'Search';
    }
  }

  function renderResults(results, query) {
    resultsList.innerHTML = '';
    if (results.length === 0) {
      if (state.folders.length === 0) {
        resultsList.innerHTML = '<div class="no-results">No folders added yet — click <strong>+ Add Folder</strong> so Meklē has files to search.</div>';
      } else if (state.indexing) {
        resultsList.innerHTML = '<div class="no-results">Still indexing your folders right now — wait a moment and click <strong>Search</strong> again!</div>';
      } else {
        resultsList.innerHTML = '<div class="no-results">No matching passages found. Try different wording or add more folders in <strong>Settings</strong>.</div>';
      }
      return;
    }

    results.forEach((r) => {
      const card = document.createElement('div');
      card.className = 'result-card';

      const pageTag = r.page ? `<span class="page-pill">Page ${r.page}</span>` : '';
      card.innerHTML = `
        <div class="result-top">
          <div class="result-title-wrap">
            <span class="ext-badge">${escapeHtml(r.ext)}</span>
            <span class="result-name" title="${escapeHtml(r.name)}">${escapeHtml(r.name)}</span>
            ${pageTag}
          </div>
          <span class="score-pill">${r.score}% · ${escapeHtml(r.match_type)}</span>
        </div>
        <div class="result-snippet">${highlightSnippet(r.content, query)}</div>
        <div class="result-footer">
          <span class="result-path" title="${escapeHtml(r.path)}">${escapeHtml(r.path)}</span>
          <div class="result-actions">
            <button class="btn btn-secondary btn-xs open-btn">Open</button>
            <button class="btn btn-ghost btn-xs show-btn">Show</button>
          </div>
        </div>
      `;

      card.querySelector('.open-btn').addEventListener('click', () =>
        api('/api/open', { method: 'POST', body: JSON.stringify({ path: r.path }) }).catch((e) => showToast(e.message))
      );
      card.querySelector('.show-btn').addEventListener('click', () =>
        api('/api/reveal', { method: 'POST', body: JSON.stringify({ path: r.path }) }).catch((e) => showToast(e.message))
      );

      resultsList.appendChild(card);
    });
  }

  // Events
  searchBtn.addEventListener('click', runSearch);
  searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') runSearch();
  });

  document.querySelectorAll('.filter-pill').forEach((pill) => {
    pill.addEventListener('click', () => {
      state.category = pill.dataset.cat;
      document.querySelectorAll('.filter-pill').forEach((p) => p.classList.toggle('active', p === pill));
      if (searchInput.value.trim()) runSearch();
    });
  });

  addFolderBtn.addEventListener('click', addFolderViaPicker);
  emptyAddFolderBtn.addEventListener('click', addFolderViaPicker);

  scanNewBtn.addEventListener('click', async () => {
    await api('/api/index', { method: 'POST', body: JSON.stringify({ force: false }) });
    showToast('Scanning for new or updated files…');
    await refreshStatus();
  });

  if (stopIndexBtn) {
    stopIndexBtn.addEventListener('click', async () => {
      await api('/api/index/stop', { method: 'POST' });
      showToast('Stopping scan…');
    });
  }

  if (includeCodeCheck) {
    includeCodeCheck.addEventListener('change', async () => {
      await api('/api/settings/code', {
        method: 'POST',
        body: JSON.stringify({ include_code: includeCodeCheck.checked }),
      });
      showToast(includeCodeCheck.checked ? 'Code & CSV indexing enabled' : 'Focused on PDFs, Docs & Notes');
      await refreshStatus();
    });
  }

  rebuildBtn.addEventListener('click', async () => {
    await api('/api/index', { method: 'POST', body: JSON.stringify({ force: true }) });
    showToast('Rebuilding full index…');
    await refreshStatus();
  });

  // Settings Drawer
  function setSettingsOpen(open) {
    settingsDrawer.hidden = !open;
    settingsBackdrop.hidden = !open;
    settingsToggleBtn.classList.toggle('active', open);
  }
  settingsToggleBtn.addEventListener('click', () => setSettingsOpen(settingsDrawer.hidden));
  closeSettingsBtn.addEventListener('click', () => setSettingsOpen(false));
  settingsBackdrop.addEventListener('click', () => setSettingsOpen(false));

  // Classic Step-by-Step Tutorial
  const TOUR_KEY = 'mekle_tour_done_v1';
  const TOUR_STEPS = [
    {
      title: 'Add your folders',
      desc: 'Click + Add Folder (or Settings in the top-right) to pick your Documents, Notes, or Projects folder. Meklē reads PDFs, Word docs, Markdown, and code offline.',
      target: () => settingsToggleBtn,
    },
    {
      title: 'Search by meaning, not just exact words',
      desc: 'Type normal questions like "notes about database indexing" or "electricity invoice". Meklē blends local AI semantic search with exact keyword matching.',
      target: () => searchSection,
    },
    {
      title: '100% private & local',
      desc: 'First indexing downloads a small ~33 MB offline AI model once — after that, everything runs locally on your CPU with zero internet required.',
      target: () => indexPill,
    },
  ];
  let tourIdx = 0;

  function renderTour() {
    const step = TOUR_STEPS[tourIdx];
    tourStepBadge.textContent = `Step ${tourIdx + 1} of ${TOUR_STEPS.length}`;
    tourTitle.textContent = step.title;
    tourDesc.textContent = step.desc;
    tourDots.innerHTML = '';
    TOUR_STEPS.forEach((_, i) => {
      const d = document.createElement('span');
      d.className = 'tour-dot' + (i === tourIdx ? ' active' : '');
      tourDots.appendChild(d);
    });
    tourBackBtn.hidden = tourIdx === 0;
    tourNextBtn.textContent = tourIdx === TOUR_STEPS.length - 1 ? 'Got it' : 'Next';

    const el = step.target();
    if (el) {
      const r = el.getBoundingClientRect();
      tourSpotlight.style.top = `${Math.max(4, r.top - 6)}px`;
      tourSpotlight.style.left = `${Math.max(4, r.left - 6)}px`;
      tourSpotlight.style.width = `${r.width + 12}px`;
      tourSpotlight.style.height = `${r.height + 12}px`;
      tourSpotlight.hidden = false;
      tourBackdrop.classList.add('has-spotlight');
    }
  }

  function openTour() {
    setSettingsOpen(false);
    tourIdx = 0;
    tourBackdrop.hidden = false;
    renderTour();
  }
  function closeTour() {
    tourBackdrop.hidden = true;
    tourSpotlight.hidden = true;
    tourBackdrop.classList.remove('has-spotlight');
    try { localStorage.setItem(TOUR_KEY, '1'); } catch {}
  }

  tourTriggerBtn.addEventListener('click', openTour);
  tourSkipBtn.addEventListener('click', closeTour);
  tourBackBtn.addEventListener('click', () => { if (tourIdx > 0) { tourIdx -= 1; renderTour(); } });
  tourNextBtn.addEventListener('click', () => {
    if (tourIdx < TOUR_STEPS.length - 1) { tourIdx += 1; renderTour(); }
    else closeTour();
  });

  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (!tourBackdrop.hidden) closeTour();
      else if (!settingsDrawer.hidden) setSettingsOpen(false);
    }
  });

  refreshStatus();
  setInterval(refreshStatus, 2000);

  try {
    if (!localStorage.getItem(TOUR_KEY)) {
      setTimeout(openTour, 300);
    }
  } catch {}
})();
