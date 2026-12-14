(() => {
  'use strict';

  const $ = (s, p = document) => p.querySelector(s);
  const wall = $('#wall');
  const modal = $('#modal');
  const filterPanel = $('#filterPanel');
  const toast = $('#toast');
  const search = $('#search');

  let DATA = { games: [], categories: [], total: 0, installed: 0 };
  let view = 'recent';
  let category = '';
  let source = '';
  let sort = 'recent';
  let q = '';
  let list = [];
  let featureGame = null;
  let current = null;
  let libStamp = '';
  let toastTimer = 0;
  let modalTimer = 0;
  let filterTimer = 0;
  let ambIndex = 0;
  const ambient = [$('#ambientA'), $('#ambientB')];
  ambient[1].style.opacity = '0';

  const icons = {
    play: '<svg viewBox="0 0 24 24" class="fill"><path d="M8 5.2v13.6L19 12z"/></svg>',
    install: '<svg viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5M4 20h16"/></svg>',
    save: '<svg viewBox="0 0 24 24"><path d="M4 7h16v13H4zM3 4h18v3H3z"/></svg>',
    folder: '<svg viewBox="0 0 24 24"><path d="M3 6h6l2 2h10v11H3z"/></svg>',
    arrow: '<svg viewBox="0 0 24 24"><path d="M6 12h12M13 7l5 5-5 5"/></svg>',
    check: '<svg viewBox="0 0 24 24"><path d="m4 12 5 5L20 6"/></svg>',
    image: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m5 18 5-5 3 3 4-4"/></svg>',
    pin: '<svg viewBox="0 0 24 24"><path d="M9 4h6l-1.2 5.8L18 14v2h-4.2v4h-1.6v-4H8v-2l4.2-4.2z"/></svg>',
    star: '<svg viewBox="0 0 24 24"><path d="m12 3 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9 6.8 19.1l1-5.8L3.5 9.2l5.9-.9z"/></svg>',
    exe: '<svg viewBox="0 0 24 24"><path d="M7 3h10v4H7zM7 10h10v4H7zM7 17h10v4H7z"/></svg>',
    refresh: '<svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v5h-5"/></svg>',
  };

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  const norm = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9\u4e00-\u9fff]/g, '');
  const coverURL = (g, hero = false) => g[hero ? 'hero' : 'cover'] ? `/media/${hero ? 'hero' : 'cover'}?id=${encodeURIComponent(g.id)}` : '';
  const hours = (sec) => sec > 0 ? Math.max(0.1, Math.round((sec / 3600) * 10) / 10) : 0;
  const playtimeText = (g) => {
    if (!g.playtime) return g.installed ? '尚未游玩' : '—';
    const h = hours(g.playtime);
    return h < 1 ? '不足 1 小时' : `${h} 小时`;
  };
  const dateText = (s) => {
    if (!s) return '—';
    const d = new Date(s);
    if (Number.isNaN(d.getTime())) return '—';
    const days = Math.floor((Date.now() - d.getTime()) / 86400000);
    if (days <= 0) return '今天';
    if (days < 7) return `${days} 天前`;
    if (days < 30) return `${Math.floor(days / 7)} 周前`;
    return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, '0')}.${String(d.getDate()).padStart(2, '0')}`;
  };
  function fallback(g, feature = false) {
    return `<div class="fallback ${feature ? 'feature-fallback' : ''}">
      <span class="initial">${esc([...g.name][0] || '·')}</span>
      <span class="fallback-mark">${esc((g.source || 'LOCAL').toUpperCase())}</span>
    </div>`;
  }

  function metaLine(g) {
    const bits = [g.installed ? '已安装' : (g.archive ? '压缩包' : '未安装')];
    if (g.playtime) bits.push(`${hours(g.playtime)} 小时`);
    if (g.releaseYear) bits.push(g.releaseYear);
    return bits.map((x, i) => `${i ? '<i class="dot"></i>' : ''}<span${i === 0 && g.installed ? ' class="gold"' : ''}>${esc(x)}</span>`).join('');
  }

  function cardHTML(g, i) {
    const cover = coverURL(g);
    const label = `${g.name}，${g.installed ? '已安装' : '未安装'}`;
    return `<article class="poster${cover ? '' : ' noart'}" data-id="${g.id}" tabindex="0" role="button" aria-label="${esc(label)}">
      ${fallback(g)}
      ${cover ? `<img src="${cover}" alt="" loading="lazy" decoding="async">` : ''}
      <div class="poster-veil">
        <h2 class="poster-title">${esc(g.name)}</h2>
        <div class="poster-meta">${metaLine(g)}</div>
        <span class="poster-play" aria-hidden="true">${g.installed ? icons.play : icons.arrow}</span>
      </div>
      ${g.pinned ? `<span class="poster-pin" aria-label="已置顶">${icons.pin}</span>` : ''}
      <button class="poster-fav${g.favorite ? ' is-on' : ''}" data-fav type="button" aria-label="${g.favorite ? '取消收藏' : '收藏'}">${icons.star}</button>
    </article>`;
  }

  function featureHTML(g, total) {
    const art = coverURL(g, true) || coverURL(g);
    return `<article class="poster feature${art ? '' : ' noart'}" data-id="${g.id}" tabindex="0" role="button" aria-label="${esc(g.name)}，${g.playtime ? '继续游玩' : '开始游玩'}">
      ${fallback(g, true)}
      ${art ? `<img src="${art}" alt="" decoding="async" fetchpriority="high">` : ''}
      <span class="feature-index"><b>01</b> / ${total}</span>
      <button class="poster-fav${g.favorite ? ' is-on' : ''}" data-fav type="button" aria-label="${g.favorite ? '取消收藏' : '收藏'}">${icons.star}</button>
      <div class="feature-body">
        <div class="feature-kicker"><i></i>${(g.playtime || g.localLaunches) ? '继续游玩' : '今晚开始'} / CONTINUE</div>
        <h2 class="feature-title">${esc(g.name)}</h2>
        <div class="feature-meta">
          <span class="gold">${g.installed ? '已安装' : '未安装'}</span><span class="rule"></span>
          <span>${esc(playtimeText(g))}</span><span class="rule"></span>
          <span>${esc(g.source || '本地')}</span>
        </div>
      </div>
      <button class="feature-play" data-play aria-label="启动 ${esc(g.name)}">${g.installed ? icons.play : icons.arrow}</button>
    </article>`;
  }

  function sortGames(arr) {
    const byName = (a, b) => a.name.localeCompare(b.name, 'zh-Hans-CN');
    const byRecent = (a, b) => (Date.parse(b.recent || b.added || 0) || 0) - (Date.parse(a.recent || a.added || 0) || 0);
    const rank = { Steam: 0, Epic: 1, GOG: 2, 本地: 3, 其他: 4 };
    const pinnedFirst = (a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned));
    if (sort === 'name') return [...arr].sort((a, b) => pinnedFirst(a, b) || byName(a, b));
    if (sort === 'time') return [...arr].sort((a, b) => pinnedFirst(a, b) || (Number(b.installed) - Number(a.installed)) || (b.playtime || 0) - (a.playtime || 0) || byName(a, b));
    return [...arr].sort((a, b) =>
      pinnedFirst(a, b) ||
      (Number(b.installed) - Number(a.installed)) ||
      ((rank[a.source] ?? 9) - (rank[b.source] ?? 9)) ||
      byRecent(a, b) || (b.playtime || 0) - (a.playtime || 0) || byName(a, b));
  }

  function filterGames() {
    let arr = DATA.games.filter((g) => !g.hidden);
    if (view === 'installed') arr = arr.filter((g) => g.installed);
    if (view === 'recent') arr = arr.filter((g) => g.installed && (g.playtime > 0 || (g.localLaunches || 0) > 0));
    if (view === 'favorite') arr = arr.filter((g) => g.favorite);
    if (category) arr = arr.filter((g) => (g.categories || []).includes(category));
    if (source) arr = arr.filter((g) => (g.source || '其他') === source);
    if (q) {
      const n = norm(q);
      arr = arr.filter((g) => norm(g.name).includes(n) || (g.categories || []).some((c) => norm(c).includes(n)));
    }
    return sortGames(arr);
  }

  function titleFor() {
    if (q) return `搜索 “${q}”`;
    if (category) return category;
    if (source) return source;
    return { all: '全部作品', installed: '已安装', recent: '最近玩过', favorite: '收藏' }[view] || '全部作品';
  }

  function render() {
    list = filterGames();
    const hasFeature = (view === 'all' || view === 'installed' || view === 'recent') && !q && !category && !source && list.length > 6;
    let nextFeature = null;
    if (hasFeature) {
      if (view === 'recent') {
        // 最近页按时间排序，第一张就是当前主焦点；优先有宽幅图的条目。
        nextFeature = list.find((g) => g.installed && g.hero && g.hero !== g.cover)
          || list.find((g) => g.installed && (g.hero || g.cover))
          || null;
      } else {
        const cands = list.filter((g) => g.installed && g.hero && g.hero !== g.cover);
        nextFeature = cands.length
          ? [...cands].sort((a, b) => (b.playtime || 0) - (a.playtime || 0))[0]
          : (list.find((g) => g.installed && (g.hero || g.cover)) || null);
      }
    }
    featureGame = nextFeature;
    const cards = featureGame ? list.filter((g) => g.id !== featureGame.id) : list;

    wall.classList.remove('is-focusing');
    wall.innerHTML = (featureGame ? featureHTML(featureGame, list.length) : '') + cards.map(cardHTML).join('');
    wall.setAttribute('aria-busy', 'false');
    $('#viewTitle').textContent = titleFor();
    document.querySelectorAll('.tab').forEach((b) => b.classList.toggle('is-active', b.dataset.view === view));
    $('#shelfKicker').textContent = `THE WALL / ${category ? 'CATEGORY' : view === 'all' ? '01' : view.toUpperCase()}`;
    $('#resultCount').textContent = `${list.length} 部`;
    $('#sortLabel').textContent = sort === 'name' ? '按名称' : sort === 'time' ? '按游玩时长' : '按最近活动';
    $('#empty').hidden = list.length !== 0;
    if (!list.length) wall.innerHTML = '';
    setAmbient(featureGame ? (coverURL(featureGame, true) || coverURL(featureGame)) : '');
  }

  function updateCounts() {
    const games = DATA.games.filter((g) => !g.hidden);
    $('#nAll').textContent = games.length;
    $('#nInstalled').textContent = games.filter((g) => g.installed).length;
    $('#nRecent').textContent = games.filter((g) => g.installed && (g.playtime > 0 || (g.localLaunches || 0) > 0)).length;
    $('#nFavorite').textContent = games.filter((g) => g.favorite).length;
    search.placeholder = `搜索 ${games.length} 部作品`;
  }

  function buildFilters() {
    const cats = {};
    const srcs = {};
    for (const g of DATA.games.filter((g) => !g.hidden)) {
      for (const c of g.categories || []) cats[c] = (cats[c] || 0) + 1;
      const s = g.source || '其他';
      srcs[s] = (srcs[s] || 0) + 1;
    }
    $('#catChips').innerHTML = `<button class="chip is-on" data-cat="">全部</button>` +
      Object.entries(cats).sort((a, b) => b[1] - a[1]).map(([c, n]) => `<button class="chip" data-cat="${esc(c)}">${esc(c)} <em>${n}</em></button>`).join('');
    $('#srcChips').innerHTML = `<button class="chip is-on" data-src="">全部</button>` +
      Object.entries(srcs).sort((a, b) => b[1] - a[1]).map(([s, n]) => `<button class="chip" data-src="${esc(s)}">${esc(s)} <em>${n}</em></button>`).join('');
  }

  function setAmbient(url) {
    if (!url) return;
    if (ambient[ambIndex].dataset.url === url) return;
    const next = ambient[1 - ambIndex];
    const old = ambient[ambIndex];
    next.style.backgroundImage = `url("${url}")`;
    next.dataset.url = url;
    next.style.opacity = '.1';
    old.style.opacity = '0';
    ambIndex = 1 - ambIndex;
  }

  function setFilterOpen(open) {
    clearTimeout(filterTimer);
    if (open) {
      filterPanel.hidden = false;
      requestAnimationFrame(() => filterPanel.classList.add('is-open'));
      $('#filterBtn').setAttribute('aria-expanded', 'true');
    } else {
      filterPanel.classList.remove('is-open');
      $('#filterBtn').setAttribute('aria-expanded', 'false');
      filterTimer = setTimeout(() => { filterPanel.hidden = true; }, 190);
    }
  }

  function toastMsg(msg, bad = false) {
    clearTimeout(toastTimer);
    toast.textContent = msg;
    toast.classList.toggle('is-bad', !!bad);
    toast.classList.add('is-on');
    toastTimer = setTimeout(() => toast.classList.remove('is-on'), 4200);
  }

  async function api(path, body) {
    const res = await fetch(path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok || data.ok === false) throw new Error(data.message || `请求失败（${res.status}）`);
    return data;
  }

  function applyLaunchResult(g, r) {
    if (!g || !r?.game) return;
    Object.assign(g, r.game);
    // 最近视图按启动时间排序，启动成功后立即重排，不必等轮询。
    if (view === 'recent') render();
  }

  const CUSTOM_IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];

  function readFileAsDataURL(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(reader.error || new Error('读取图片失败'));
      reader.readAsDataURL(file);
    });
  }

  async function setCustomCover(g, file, field = 'cover') {
    if (!g || !file) return;
    if (!CUSTOM_IMAGE_TYPES.includes(file.type)) {
      toastMsg('只支持 PNG / JPG / WebP / GIF', true);
      return;
    }
    if (file.size > 12 * 1024 * 1024) {
      toastMsg('图片超过 12MB', true);
      return;
    }
    try {
      const dataUrl = await readFileAsDataURL(file);
      const r = await api('/api/custom-cover', { id: g.id, dataUrl, field });
      g[field] = r[field] || g[field];
      toastMsg(r.message || '海报已替换');
      render();
      if (!modal.hidden) openDetail(g);
    } catch (e) {
      toastMsg(e.message, true);
    }
  }

  async function linkExe(g, exePath) {
    const r = await api('/api/link-exe', { exePath });
    g.installed = !!r.installed;
    g.installDir = r.installDir || '';
    g.exe = r.exe || '';
    toastMsg(r.message || '已绑定主程序');
    render();
    if (!modal.hidden) openDetail(g);
  }

  async function pickAndLinkExe(g) {
    const r = await api('/api/pick-exe', {});
    if (!r.ok || !r.exe) {
      toastMsg(r.message || '未选择主程序', true);
      return;
    }
    await linkExe(g, r.exe);
  }

  async function toggleFavorite(g) {
    const r = await api('/api/favorite', { id: g.id, favorite: !g.favorite });
    g.favorite = r.favorite;
    toastMsg(r.message);
    render();
    if (!modal.hidden) openDetail(g);
  }

  function fact(label, value) {
    return `<div class="sheet-fact"><label>${esc(label)}</label><b>${esc(value)}</b></div>`;
  }

  function snapDate(s) {
    const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(String(s || ''));
    return m ? `${m[1]}.${m[2]}.${m[3]} ${m[4]}:${m[5]}` : (s || '存档快照');
  }

  async function loadSnapshots(g) {
    const box = $('#detailSnapshots');
    const list = $('#snapList');
    box.hidden = true;
    list.innerHTML = '';
    if (!g.hasSave) return;
    try {
      const r = await api('/api/snapshots', { id: g.id });
      const items = r.items || [];
      if (!items.length) return;
      $('#snapCount').textContent = `${items.length} 个快照`;
      list.innerHTML = items.slice(0, 3).map((s) => `
        <div class="snap-row">
          <span class="snap-date">${esc(snapDate(s))}</span>
          <span class="snap-note">存档快照</span>
          <button class="snap-restore" data-act="restore" data-snap="${esc(s)}">还原</button>
        </div>`).join('');
      box.hidden = false;
    } catch {
      box.hidden = true;
    }
  }

  function openDetail(g) {
    current = g;
    const art = coverURL(g, true) || coverURL(g);
    const artEl = $('#sheetArt');
    artEl.classList.toggle('noart', !art);
    artEl.style.backgroundImage = art ? `url("${art}")` : '';
    $('#detailKicker').innerHTML = [g.source || '本地', g.releaseYear || '', g.installed ? '已安装' : (g.archive ? '压缩包' : '未安装')]
      .filter(Boolean).map(esc).join('<span class="sep"></span>');
    $('#detailTitle').textContent = g.name;
    $('#detailDesc').textContent = g.description || (g.archive ? '这是磁盘上的压缩包，尚未解压；解压后可补封面和简介。' : '这部作品还没有简介。启动它，或者去 Playnite 里补一段。');

    const facts = [
      fact('游玩时长', playtimeText(g)),
      fact('最近活动', g.playtime ? dateText(g.recent) : '尚未游玩'),
      fact('存档快照', g.saves ? `${g.saves} 个` : (g.hasSave ? '已登记' : '未登记')),
      fact('发行年份', g.releaseYear || '—'),
    ];
    if (g.developer) facts.push(fact('开发商', g.developer));
    if (g.publisher && g.publisher !== g.developer) facts.push(fact('发行商', g.publisher));
    const exeName = g.exe ? String(g.exe).split(/[\\/]/).pop() : '';
    if (exeName) facts.push(fact('主程序', exeName));
    if (g.archive) facts.push(fact('载体', '压缩包'));
    $('#detailFacts').innerHTML = facts.join('');

    const acts = [];
    if (g.installed) {
      acts.push(`<button class="btn btn-primary" data-act="launch">${icons.play}<span>启动游戏</span></button>`);
    } else if (g.appId) {
      acts.push(`<button class="btn btn-primary" data-act="install">${icons.install}<span>在 Steam 安装</span></button>`);
    } else if (g.archive) {
      acts.push(`<button class="btn btn-primary" disabled>${icons.install}<span>压缩包 · 先解压</span></button>`);
    } else {
      acts.push(`<button class="btn btn-primary" disabled>${icons.install}<span>未安装</span></button>`);
    }
    if (g.hasSave) {
      acts.push(`<button class="btn btn-ghost" data-act="backup">${icons.save}<span>备份存档</span></button>`);
    }
    if (g.installDir || g.archivePaths?.length) {
      acts.push(`<button class="btn btn-ghost" data-act="folder">${icons.folder}<span>打开目录</span></button>`);
    }
    acts.push(`<button class="btn btn-ghost ${g.favorite ? 'is-on' : ''}" data-act="favorite">${icons.star}<span>${g.favorite ? '已收藏' : '收藏'}</span></button>`);
    acts.push(`<button class="btn btn-ghost" data-act="custom-cover">${icons.image}<span>替换海报</span></button>`);
    acts.push(`<button class="btn btn-ghost" data-act="pick-exe">${icons.exe}<span>绑定 exe</span></button>`);
    if (g.installed || g.hasSave) {
      acts.push(`<button class="btn btn-ghost" data-act="saves">${icons.save}<span>识别存档位置</span></button>`);
    }
    acts.push(`<button class="btn btn-ghost" data-act="refresh-game">${icons.refresh}<span>刷新目录</span></button>`);
    acts.push(`<button class="btn btn-ghost ${g.pinned ? 'is-on' : ''}" data-act="pin">${icons.pin}<span>${g.pinned ? '取消置顶' : '置顶'}</span></button>`);
    if (g.installed && g.appId) {
      acts.push(`<button class="btn btn-text" data-act="uninstall">Steam 卸载</button>`);
    }
    $('#detailActions').innerHTML = acts.join('');
    $('#detailTags').innerHTML = (g.categories || []).map((c) => `<span class="sheet-tag">${esc(c)}</span>`).join('') +
      (g.hasSave ? `<span class="sheet-tag save">存档 · ${esc(g.saveLabels.join(' / ') || '已登记')}</span>` : '');

    const poster = $('#sheetPosterWrap');
    if (g.cover) {
      poster.hidden = false;
      $('#detailPoster').src = coverURL(g);
      $('#detailPoster').alt = g.name;
      $('#detailPosterCap').textContent = `${g.releaseYear || '—'} · ${g.source || '本地'}`;
    } else {
      poster.hidden = true;
    }

    clearTimeout(modalTimer);
    modal.hidden = false;
    modal.setAttribute('aria-hidden', 'false');
    document.body.classList.add('modal-open');
    requestAnimationFrame(() => modal.classList.add('is-open'));
    setTimeout(() => $('#modalClose').focus(), 40);
    setAmbient(art);
    renderSaves(g);
    loadSnapshots(g);
  }

  function renderSaves(g) {
    const box = $('#detailSaves');
    const list = $('#saveList');
    if (!box || !list) return;
    const paths = (g.savePaths || []).filter((s) => s && s.path);
    list.innerHTML = paths.map((s, i) => `
      <div class="save-item">
        <div class="save-meta">
          <span class="save-label">${esc(s.label || '存档')}</span>
          <span class="save-path" title="${esc(s.path)}">${esc(s.path)}</span>
        </div>
        <button class="btn btn-text save-open" data-save-index="${i}">打开</button>
      </div>`).join('');
    $('#saveScanState').textContent = paths.length ? `${paths.length} 个位置` : '';
    box.hidden = !(paths.length || g.installed);
    if (!paths.length && g.installed) {
      list.innerHTML = `<p class="save-empty">还没有识别到存档目录，点「识别存档位置」重新扫描一次。</p>`;
    }
    list.querySelectorAll('.save-open').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const item = paths[Number(btn.dataset.saveIndex)];
        try {
          const r = await api('/api/open-save', { id: g.id, path: item ? item.path : '' });
          toastMsg(r.message || '已打开存档目录');
        } catch (err) { toastMsg(err.message, true); }
      });
    });
  }

  async function detectSaves(g, btn) {
    const state = $('#saveScanState');
    if (btn) btn.classList.add('is-busy');
    if (state) state.textContent = '扫描中…';
    try {
      const r = await api('/api/saves', { id: g.id, force: true });
      g.savePaths = r.savePaths || [];
      g.hasSave = g.savePaths.length > 0;
      renderSaves(g);
      toastMsg(r.savePaths?.length ? `识别到 ${r.savePaths.length} 个存档位置` : '没有找到匹配的存档目录');
    } catch (e) {
      toastMsg(e.message, true);
    } finally {
      if (btn) btn.classList.remove('is-busy');
    }
  }

  function closeDetail() {
    if (!current) return;
    current = null;
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('modal-open');
    modalTimer = setTimeout(() => { modal.hidden = true; }, 300);
    if (featureGame) setAmbient(coverURL(featureGame, true) || coverURL(featureGame));
  }

  async function detailAction(act, el) {
    if (!current) return;
    const g = current;
    if (act === 'launch') {
      try {
        const r = await api('/api/launch', { id: g.id });
        applyLaunchResult(g, r);
        toastMsg(r.message || '正在启动…');
      } catch (e) { toastMsg(e.message, true); }
    }
    if (act === 'install') {
      try { const r = await api('/api/install', { id: g.id }); toastMsg(r.message || '已打开安装页'); }
      catch (e) { toastMsg(e.message, true); }
    }
    if (act === 'folder') {
      try { const r = await api('/api/open-folder', { id: g.id }); toastMsg(r.message); }
      catch (e) { toastMsg(e.message, true); }
    }
    if (act === 'custom-cover') {
      $('#coverFile').click();
      return;
    }
    if (act === 'saves') {
      await detectSaves(g, $('[data-act="saves"]', modal));
      render();
      return;
    }
    if (act === 'refresh-game') {
      const btn = $('[data-act="refresh-game"]', modal);
      if (btn) { btn.disabled = true; btn.querySelector('span').textContent = '扫描中…'; }
      try {
        const r = await api('/api/refresh-game', { id: g.id });
        g.installed = r.installed;
        g.installDir = r.installDir;
        g.exe = r.exe;
        toastMsg(r.message);
        render();
        openDetail(g);
      } catch (e) {
        toastMsg(e.message, true);
      } finally {
        if (btn) { btn.disabled = false; btn.querySelector('span').textContent = '刷新目录'; }
      }
      return;
    }
    if (act === 'pin') {
      const want = !g.pinned;
      try {
        const r = await api('/api/pin', { id: g.id, pinned: want });
        g.pinned = r.pinned;
        toastMsg(r.message);
        render();
        openDetail(g);
      } catch (e) { toastMsg(e.message, true); }
      return;
    }
    if (act === 'favorite') {
      const want = !g.favorite;
      try {
        const r = await api('/api/favorite', { id: g.id, favorite: want });
        g.favorite = r.favorite;
        toastMsg(r.message);
        render();
        openDetail(g);
      } catch (e) { toastMsg(e.message, true); }
      return;
    }
    if (act === 'pick-exe') {
      await pickAndLinkExe(g);
      return;
    }
    if (act === 'backup') {
      const btn = $('[data-act="backup"]', modal);
      if (btn) { btn.disabled = true; btn.querySelector('span').textContent = '备份中…'; }
      try {
        const r = await api('/api/backup', { id: g.id });
        g.saves = (g.saves || 0) + 1;
        g.hasSave = true;
        toastMsg(r.message || '存档已备份');
        openDetail(g);
      } catch (e) { toastMsg(e.message, true); if (btn) { btn.disabled = false; btn.querySelector('span').textContent = '备份存档'; } }
    }
    if (act === 'restore') {
      const snap = el?.dataset.snap || '';
      if (!snap) return;
      if (!confirm(`还原存档快照 ${snapDate(snap)}？\n当前存档会先自动备份，再被这个快照覆盖。`)) return;
      try {
        const r = await api('/api/restore', { id: g.id, snapshot: snap });
        toastMsg(r.message || '存档已还原');
        openDetail(g);
      } catch (e) { toastMsg(e.message, true); }
    }
    if (act === 'uninstall') {
      if (!g.appId) return;
      if (!confirm(`调用 Steam 卸载《${g.name}》？\n存档会先备份；Steam 客户端会再弹一次确认。`)) return;
      try {
        const r = await api('/api/uninstall', { id: g.id, confirm: 'UNINSTALL' });
        toastMsg(r.message || '已打开 Steam 卸载');
      } catch (e) { toastMsg(e.message, true); }
    }
  }

  async function load() {
    try {
      const res = await fetch('/api/library');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      DATA = await res.json();
      libStamp = `${DATA.generated || ''}|${DATA.total || 0}`;
      updateCounts();
      buildFilters();
      render();
      const openId = new URLSearchParams(location.search).get('open');
      if (openId) {
        const g = DATA.games.find((x) => x.id === openId);
        if (g) setTimeout(() => openDetail(g), 300);
      }
      if (new URLSearchParams(location.search).get('filters')) setFilterOpen(true);
    } catch (e) {
      wall.innerHTML = '';
      wall.setAttribute('aria-busy', 'false');
      $('#viewTitle').textContent = '打不开片库';
      $('#resultCount').textContent = 'OFFLINE';
      const empty = $('#empty');
      empty.hidden = false;
      $('h2', empty).textContent = '没有连上本地服务';
      $('p', empty).textContent = '确认服务已启动，再刷新一次。' + (e.message ? `（${e.message}）` : '');
    }
  }

  async function refreshLibrary() {
    if (document.hidden) return;
    try {
      const res = await fetch('/api/library', { cache: 'no-store' });
      if (!res.ok) return;
      const next = await res.json();
      const stamp = `${next.generated || ''}|${next.total || 0}`;
      if (stamp === libStamp) return;
      const openId = current?.id;
      DATA = next;
      libStamp = stamp;
      updateCounts();
      buildFilters();
      render();
      if (openId) {
        const g = DATA.games.find((x) => x.id === openId);
        if (g) openDetail(g);
        else closeDetail();
      }
      toastMsg('游戏库已自动更新');
    } catch (e) { /* 服务短暂重启时静默重试 */ }
  }

  let scanning = false;
  async function manualScan() {
    if (scanning) return;
    scanning = true;
    const btn = $('#scanBtn');
    btn.classList.add('is-busy');
    btn.disabled = true;
    toastMsg('正在扫描 D/E/F 的 Game 目录…');
    try {
      const r = await api('/api/scan', {});
      await refreshLibrary();
      const games = r.games ?? DATA.total ?? 0;
      const installed = r.installed ?? 0;
      toastMsg(`扫描完成：${games} 部 / ${installed} 已安装`);
    } catch (e) {
      toastMsg(e.message, true);
    } finally {
      scanning = false;
      btn.classList.remove('is-busy');
      btn.disabled = false;
    }
  }

  // ---------- events ----------
  wall.addEventListener('click', (e) => {
    const play = e.target.closest('[data-play]');
    if (play) {
      e.stopPropagation();
      const card = play.closest('.poster');
      const g = DATA.games.find((x) => x.id === card.dataset.id);
      if (g) api('/api/launch', { id: g.id })
        .then((r) => { applyLaunchResult(g, r); toastMsg(r.message); })
        .catch((err) => toastMsg(err.message, true));
      return;
    }
    const fav = e.target.closest('[data-fav]');
    if (fav) {
      e.stopPropagation();
      const card = fav.closest('.poster');
      const g = DATA.games.find((x) => x.id === card.dataset.id);
      if (g) toggleFavorite(g);
      return;
    }
    const card = e.target.closest('.poster');
    if (!card) return;
    const g = DATA.games.find((x) => x.id === card.dataset.id);
    if (g) openDetail(g);
  });

  wall.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const card = e.target.closest('.poster');
    if (!card) return;
    e.preventDefault();
    const g = DATA.games.find((x) => x.id === card.dataset.id);
    if (g) openDetail(g);
  });

  wall.addEventListener('pointerover', (e) => {
    const card = e.target.closest('.poster');
    if (!card) return;
    if (e.relatedTarget && card.contains(e.relatedTarget)) return;
    wall.querySelectorAll('.is-lit').forEach((x) => x.classList.remove('is-lit'));
    card.classList.add('is-lit');
    wall.classList.add('is-focusing');
    const g = DATA.games.find((x) => x.id === card.dataset.id);
    if (g) setAmbient(coverURL(g, true) || coverURL(g));
  });

  wall.addEventListener('pointerout', (e) => {
    const card = e.target.closest('.poster');
    if (!card) return;
    if (e.relatedTarget && card.contains(e.relatedTarget)) return;
    card.classList.remove('is-lit');
    if (!wall.querySelector('.is-lit')) wall.classList.remove('is-focusing');
  });

  wall.addEventListener('mouseleave', () => {
    wall.classList.remove('is-focusing');
    wall.querySelectorAll('.is-lit').forEach((x) => x.classList.remove('is-lit'));
    if (featureGame) setAmbient(coverURL(featureGame, true) || coverURL(featureGame));
  });

  wall.addEventListener('dragover', (e) => {
    const card = e.target.closest('.poster');
    if (!card) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
    card.classList.add('is-drop');
  });

  wall.addEventListener('dragleave', (e) => {
    const card = e.target.closest('.poster');
    if (!card) return;
    if (e.relatedTarget && card.contains(e.relatedTarget)) return;
    card.classList.remove('is-drop');
  });

  async function handleDroppedFile(g, file, field = 'cover') {
    if (!file) return;
    const name = file.name || '';
    if (/\.exe$/i.test(name)) {
      const rawPath = file.path || file.webkitRelativePath || '';
      if (rawPath) {
        await linkExe(g, rawPath);
      } else {
        await pickAndLinkExe(g);
      }
      return;
    }
    setCustomCover(g, file, field);
  }

  wall.addEventListener('drop', async (e) => {
    const card = e.target.closest('.poster');
    if (!card) return;
    e.preventDefault();
    card.classList.remove('is-drop');
    const g = DATA.games.find((x) => x.id === card.dataset.id);
    await handleDroppedFile(g, e.dataTransfer.files?.[0], 'cover');
  });

  const posterBox = $('#sheetPosterWrap');
  posterBox.addEventListener('dragover', (e) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
    posterBox.classList.add('is-drop');
  });
  posterBox.addEventListener('dragleave', (e) => {
    if (e.relatedTarget && posterBox.contains(e.relatedTarget)) return;
    posterBox.classList.remove('is-drop');
  });
  posterBox.addEventListener('drop', async (e) => {
    e.preventDefault();
    posterBox.classList.remove('is-drop');
    if (current) await handleDroppedFile(current, e.dataTransfer.files?.[0], 'cover');
  });

  $('#coverFile').addEventListener('change', (e) => {
    if (current) setCustomCover(current, e.target.files?.[0], 'cover');
    e.target.value = '';
  });

  wall.addEventListener('error', (e) => {
    if (e.target.tagName !== 'IMG') return;
    const card = e.target.closest('.poster');
    if (!card) return;
    card.classList.add('noart');
    e.target.remove();
  }, true);

  modal.addEventListener('click', (e) => {
    if (e.target.closest('#modalScrim') || e.target.closest('#modalClose')) return closeDetail();
    const act = e.target.closest('[data-act]');
    if (act) detailAction(act.dataset.act, act);
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (!modal.hidden) { closeDetail(); return; }
      if (!filterPanel.hidden) { setFilterOpen(false); return; }
      if (document.activeElement === search && search.value) { search.value = ''; q = ''; render(); }
    }
    if (e.key === '/' && document.activeElement !== search && !e.metaKey && !e.ctrlKey) {
      e.preventDefault();
      search.focus();
    }
    if ((e.key === 'r' || e.key === 'R') && document.activeElement !== search && !e.metaKey && !e.ctrlKey && !e.altKey) {
      e.preventDefault();
      manualScan();
    }
  });

  document.addEventListener('pointerdown', (e) => {
    if (filterPanel.hidden) return;
    if (!filterPanel.contains(e.target) && !e.target.closest('#filterBtn')) setFilterOpen(false);
  });

  document.querySelectorAll('.tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach((b) => b.classList.toggle('is-active', b === btn));
      view = btn.dataset.view;
      render();
    });
  });

  $('#scanBtn').addEventListener('click', () => manualScan());
  $('#filterBtn').addEventListener('click', () => setFilterOpen(filterPanel.hidden));
  $('#filterClose').addEventListener('click', () => setFilterOpen(false));

  filterPanel.addEventListener('click', (e) => {
    const chip = e.target.closest('.chip');
    if (!chip) return;
    if (chip.dataset.cat !== undefined) {
      category = chip.dataset.cat;
      filterPanel.querySelectorAll('[data-cat]').forEach((c) => c.classList.toggle('is-on', c === chip));
      render();
    } else if (chip.dataset.src !== undefined) {
      source = chip.dataset.src;
      filterPanel.querySelectorAll('[data-src]').forEach((c) => c.classList.toggle('is-on', c === chip));
      render();
    } else if (chip.dataset.sort !== undefined) {
      sort = chip.dataset.sort;
      filterPanel.querySelectorAll('[data-sort]').forEach((c) => c.classList.toggle('is-on', c === chip));
      render();
    }
  });

  $('#clearFilters').addEventListener('click', () => {
    category = ''; source = ''; q = ''; search.value = '';
    sort = 'recent';
    filterPanel.querySelectorAll('[data-cat],[data-src]').forEach((c) => c.classList.toggle('is-on', c.dataset.cat === '' || c.dataset.src === ''));
    filterPanel.querySelectorAll('[data-sort]').forEach((c) => c.classList.toggle('is-on', c.dataset.sort === 'recent'));
    render();
  });

  $('#emptyClear').addEventListener('click', () => $('#clearFilters').click());

  let searchTimer = 0;
  search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { q = search.value.trim(); render(); }, 80);
  });

  $('#fsBtn').addEventListener('click', async () => {
    try {
      if (!document.fullscreenElement) await document.documentElement.requestFullscreen();
      else await document.exitFullscreen();
    } catch (e) { toastMsg('当前窗口不允许全屏', true); }
  });

  function clock() {
    const now = new Date();
    const time = now.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });
    const date = `${String(now.getMonth() + 1).padStart(2, '0')}.${String(now.getDate()).padStart(2, '0')} ${now.toLocaleDateString('en-US', { weekday: 'short' }).toUpperCase()}`;
    $('#clock').innerHTML = `<b>${time}</b><small>${date}</small>`;
  }

  clock();
  setInterval(clock, 30000);
  load();
  setInterval(refreshLibrary, 30000);
})();
