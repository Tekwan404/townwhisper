/**
 * TownWhisper 1.3.1 — Unified Phone, TownFeed, Relationship Tree, Sim Studio, Memory, Co-op & UI Settings
 * Zero mock/demo interfaces: 100% real API-backed state, deep-link hash routing (#chats, #feed, #tree, #sim, #memory, #coop, #settings),
 * and full live UI customization (dialogue width, bubble duration timer, font scale, opacity, HUD position, theme).
 */

import { renderCoopScreen } from './coop.js';

const token = document.querySelector('meta[name="townwhisper-token"]')?.content || '';
const $phoneShell = document.getElementById('phone-shell');
const $view = document.getElementById('view');
const $dock = document.getElementById('dock');
const $clock = document.getElementById('clock');
const $gameMeta = document.getElementById('game-meta');
const $signal = document.getElementById('signal');
const $llmPill = document.getElementById('llm-pill');
const $island = document.getElementById('dynamic-island');
const $workspace = document.getElementById('workspace');
const $inspectorTitle = document.getElementById('inspector-title');
const $inspectorBody = document.getElementById('inspector-body');
const $toast = document.getElementById('toast');
const $icons = document.getElementById('icons');

const WORLD_LABELS = {
  sit_together: 'Идут садиться вместе',
  visit_with_group: 'Придут в гости группой',
  grab_drink_together: 'Идут за напитками',
  watch_tv_together: 'Идут смотреть ТВ',
  dance_together: 'Идут танцевать',
  eat_together: 'Идут перекусить',
  walk_to_object: 'Идут к объекту',
  leave_lot: 'Уходит с участка',
};

const VALID_SCREENS = new Set(['home', 'chats', 'chat', 'feed', 'tree', 'sim', 'memory', 'coop', 'settings']);

const state = {
  screen: 'home',
  simSubTab: 'behavior',       // behavior | story | diary
  memorySubTab: 'timeline',    // timeline | gossip
  settingsSubTab: 'ui',        // ui | theme | world | llm
  treeFilter: 'all',           // all | friendship | romance | rivalry | gossip
  chatFilter: 'all',           // all | drafts
  memoryFilter: 'all',
  memoryViewMode: 'list',      // list | map
  selectedMemoryId: '',
  memoryQuery: '',
  memoryConfirmId: '',
  simDirty: false,
  pendingLeaveTarget: null,
  inviteModalOpen: false,
  inviteLocked: false,
  contactQuery: '',
  speechStyle: 'normal',
  serverStatus: 'checking',    // connected | checking | offline
  lastCheckedAt: '',
  session: null,
  selectedSimId: null,
  modelEnabled: false,
  studioReady: false,
  presets: { provider_presets: {}, behavior_presets: {}, themes: [] },
  runtime: null,
  uiSettings: {
    theme: localStorage.getItem('tw_theme') || 'dusk',
    dialogue_size: localStorage.getItem('tw_size') || 'standard',
    bubble_duration_mode: localStorage.getItem('tw_dur_mode') || 'auto',
    bubble_duration_sec: Number(localStorage.getItem('tw_dur_sec') || 12),
    font_scale: Number(localStorage.getItem('tw_font_scale') || 100),
    bubble_opacity: Number(localStorage.getItem('tw_opacity') || 96),
    hud_position: localStorage.getItem('tw_hud_pos') || 'mid_left',
    effects_mode: localStorage.getItem('tw_effects_mode') || 'full',
    show_thoughts: localStorage.getItem('tw_thoughts') !== '0',
  },
  simStudio: null,
  milestones: null,
  memories: [],
  gossip: [],
  feedPosts: [],
  lotAtmosphere: '',
  threads: new Map(),
  drafts: new Map(),
  pending: false,
  playerId: localStorage.getItem('tw_pid') || (() => {
    const id = 'pl-' + Math.random().toString(36).slice(2, 8);
    localStorage.setItem('tw_pid', id);
    return id;
  })(),
  coopRoom: null,
  coopMemberId: localStorage.getItem('tw_coop_member_id') || '',
  coopMemberToken: localStorage.getItem('tw_coop_member_token') || '',
  coopMode: 'ic',
  coopTimer: null,
};

function applyUiSettings() {
  const u = state.uiSettings;
  document.documentElement.dataset.theme = u.theme || 'dusk';
  document.documentElement.dataset.effects = u.effects_mode === 'off' ? 'off' : 'on';
  document.documentElement.dataset.size = u.dialogue_size || 'standard';
  document.documentElement.style.fontSize = `${Math.max(85, Math.min(130, u.font_scale || 100))}%`;
  const widths = { compact: '380px', standard: '432px', wide: '510px', large: '580px' };
  if ($phoneShell) $phoneShell.style.width = `min(100%, ${widths[u.dialogue_size] || '432px'})`;
  localStorage.setItem('tw_theme', u.theme);
  localStorage.setItem('tw_size', u.dialogue_size);
  localStorage.setItem('tw_dur_mode', u.bubble_duration_mode);
  localStorage.setItem('tw_dur_sec', String(u.bubble_duration_sec));
  localStorage.setItem('tw_font_scale', String(u.font_scale));
  localStorage.setItem('tw_opacity', String(u.bubble_opacity));
  localStorage.setItem('tw_hud_pos', u.hud_position);
  localStorage.setItem('tw_effects_mode', u.effects_mode);
  localStorage.setItem('tw_thoughts', u.show_thoughts ? '1' : '0');
}

applyUiSettings();
document.getElementById('toggle-wide')?.addEventListener('click', () => $workspace.classList.toggle('phone-only'));

function toast(message) {
  $toast.textContent = message;
  $toast.classList.add('show');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => $toast.classList.remove('show'), 2600);
}

function el(tag, className = '', text = '') {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined && text !== null && text !== '') n.textContent = text;
  return n;
}

function svgIcon(name) {
  const tpl = $icons?.content.querySelector(`[data-icon="${name}"]`);
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '1.6');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  if (tpl) svg.appendChild(tpl.cloneNode(true));
  return svg;
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    cache: 'no-store',
    method: options.method || (options.body ? 'POST' : 'GET'),
    headers: {
      'X-Townwhisper-Token': token,
      ...(options.headers || {}),
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Ошибка ${res.status}`);
  return data;
}

function activeContact() {
  if (!state.session?.contacts?.length) return null;
  return state.session.contacts.find((c) => c.sim_id === state.selectedSimId) || state.session.contacts[0];
}

function selectContact(simId) {
  if (state.screen === 'sim' && state.simDirty && simId !== state.selectedSimId) {
    state.pendingLeaveTarget = { kind: 'contact', simId };
    render();
    return;
  }
  state.selectedSimId = simId;
  state.simStudio = null;
  state.simDirty = false;
  state.milestones = null;
  state.memories = [];
  loadMilestones();
  if (state.screen === 'sim') loadSimStudio();
  if (state.screen === 'memory') loadMemories();
  render();
}

function navigate(next) {
  if (!VALID_SCREENS.has(next)) next = 'home';
  if (state.screen === 'sim' && state.simDirty && next !== 'sim') {
    state.pendingLeaveTarget = { kind: 'screen', screen: next };
    render();
    return;
  }
  state.screen = next;
  if (location.hash !== '#' + next) history.replaceState(null, '', '#' + next);
  if (next === 'feed') loadFeed();
  if (next === 'sim') loadSimStudio();
  if (next === 'memory' || next === 'tree') loadMemories();
  if (next === 'settings') loadRuntimeAndUi();
  if (next === 'chat') loadMilestones();
  if (next === 'coop') refreshCoop();
  render();
}

window.addEventListener('hashchange', () => {
  const h = location.hash.replace('#', '');
  if (VALID_SCREENS.has(h) && h !== state.screen) navigate(h);
});

/* Unified 7-item Dock: every major feature 1 tap away on ALL screen sizes */
function renderDock() {
  $dock.style.gridTemplateColumns = 'repeat(7, 1fr)';
  const items = [
    ['home', 'Дом', 'home'],
    ['chats', 'Чаты', 'chat'],
    ['feed', 'Лента', 'feed'],
    ['tree', 'Связи', 'tree'],
    ['sim', 'Сим', 'sim'],
    ['coop', 'Кооп', 'coop'],
    ['settings', 'Опции', 'settings'],
  ];
  $dock.replaceChildren(
    ...items.map(([id, label, iconName]) => {
      const btn = el('button');
      const active = state.screen === id || (id === 'chats' && state.screen === 'chat') || (id === 'sim' && state.screen === 'memory');
      if (active) btn.classList.add('active');
      btn.append(svgIcon(iconName), el('span', '', label));
      btn.onclick = () => navigate(id);
      return btn;
    })
  );
}

/* ==================== SCREEN 1: HOME ==================== */
function renderHome() {
  const frag = document.createDocumentFragment();
  const s = state.session;
  const hero = el('div', 'hero-card');
  const brand = el('div', 'brand-row');
  const img = el('img', 'brand-logo');
  img.src = '/phone/assets/townwhisper.svg';
  img.alt = 'TownWhisper';
  const bText = el('div');
  bText.append(
    el('p', 'eyebrow', 'TownWhisper 1.3.1'),
    el('h1', '', s ? s.actor_name : 'Ожидание игры')
  );
  brand.append(img, bText);
  hero.append(brand);

  if (!s) {
    hero.append(
      el('p', 'muted', 'Запустите The Sims 4, загрузите сохранение и нажмите «TownWhisper · Меню» (или Ctrl+Shift+T) → «Открыть телефон». Настройки интерфейса, таймеров и LLM доступны уже сейчас.')
    );
  } else {
    const first = activeContact();
    hero.append(el('p', 'muted', first?.location ? `${first.location}${first.weather ? ' · ' + first.weather : ''}` : 'Связь с The Sims 4 активна'));
    const pills = el('div', 'row-wrap');
    pills.append(el('span', 'tag ok', `Контактов: ${s.contacts.length}`));
    pills.append(el('span', `tag ${state.modelEnabled ? 'accent' : ''}`, state.modelEnabled ? 'LLM активна' : 'DEV-режим'));
    hero.append(pills);
  }
  frag.append(hero);

  const tiles = el('div', 'tiles');
  for (const [title, desc, fn] of [
    ['Чаты и действия', 'Диалоги, облачка эмоций, вехи и команды мира', () => navigate('chats')],
    ['Лента TownFeed', 'Соцсеть города, посты симов и комментарии', () => navigate('feed')],
    ['Дерево связей', 'Интерактивный граф отношений и слухов', () => navigate('tree')],
    ['Персонаж и память', 'История, привычки, цели, характер и воспоминания', () => navigate('sim')],
    ['Совместная игра', 'Общая комната по коду TW-XXXX и IC/OOC чат', () => navigate('coop')],
    ['Настройки и UI', 'Таймеры облачков, размеры окон, шрифт и LLM', () => navigate('settings')],
  ]) {
    const t = el('button', 'tile');
    t.append(el('strong', '', title), el('span', '', desc));
    t.onclick = fn;
    tiles.append(t);
  }
  frag.append(tiles);
  return frag;
}

/* ==================== SCREEN 2: CHATS & CHAT ==================== */
function renderChats() {
  const frag = document.createDocumentFragment();
  const s = state.session;
  if (!s?.contacts?.length) {
    const empty = el('div', 'card');
    empty.append(el('strong', '', 'Нет активных контактов'), el('p', 'muted', 'Откройте телефон TownWhisper в The Sims 4, чтобы подтянулись знакомые активного сима.'));
    frag.append(empty);
    return frag;
  }

  const search = el('input');
  search.type = 'search';
  search.placeholder = 'Поиск сима по имени...';
  search.value = state.contactQuery;
  search.oninput = () => { state.contactQuery = search.value; render(); };
  frag.append(search);

  const q = state.contactQuery.trim().toLowerCase();
  const filterRow = el('div', 'row-wrap');
  for (const [fid, flbl] of [['all', 'Все контакты'], ['drafts', 'С черновиками']]) {
    const fb = el('button', `quick-chip${state.chatFilter === fid ? ' world' : ''}`, flbl);
    fb.onclick = () => { state.chatFilter = fid; render(); };
    filterRow.append(fb);
  }
  frag.append(filterRow);

  const contacts = s.contacts.filter((x) => {
    if (q && !x.name.toLowerCase().includes(q)) return false;
    if (state.chatFilter === 'drafts') return Boolean((state.drafts.get(x.sim_id) || '').trim());
    return true;
  });
  for (const c of contacts) {
    const item = el('button', 'contact-item' + (c.sim_id === state.selectedSimId ? ' selected' : ''));
    const av = el('div', 'avatar', c.name.slice(0, 1).toUpperCase());
    av.dataset.mood = (c.mood || 'fine').toLowerCase();
    const info = el('div');
    info.append(el('strong', '', c.name));
    info.append(el('p', 'muted', `${c.mood || 'fine'} · Дружба ${Math.round(c.friendship)}${c.romance > 0 ? ' · Романтика ' + Math.round(c.romance) : ''}`));
    const bars = el('div', 'rel-bars');
    const frBar = el('div', 'rel-bar fr');
    frBar.append(Object.assign(el('i'), { style: `width:${Math.max(0, Math.min(100, (c.friendship + 100) / 2))}%` }));
    const roBar = el('div', 'rel-bar ro');
    roBar.append(Object.assign(el('i'), { style: `width:${Math.max(0, Math.min(100, c.romance))}%` }));
    bars.append(frBar, roBar);
    info.append(bars);

    const hasDraft = Boolean((state.drafts.get(c.sim_id) || '').trim());
    item.append(av, info, el('span', `tag ${hasDraft ? '' : 'accent'}`, hasDraft ? 'Черновик' : 'Чат'));
    item.onclick = () => { selectContact(c.sim_id); openChat(c.sim_id); };
    frag.append(item);
  }
  return frag;
}

async function loadMilestones() {
  const c = activeContact();
  if (!c || !state.session?.branch_id || !state.studioReady) return;
  try {
    state.milestones = await api(
      `/v1/studio/milestones/${c.sim_id}?branch_id=${state.session.branch_id}&actor_sim_id=${state.session.actor_sim_id}&friendship=${c.friendship}&romance=${c.romance}`
    );
    if (state.screen === 'chat' || state.screen === 'tree') render();
  } catch (_) {}
}

async function openChat(simId) {
  state.selectedSimId = simId;
  state.screen = 'chat';
  render();
  loadMilestones();
  if (!state.session) return;
  try {
    const hist = await api(`/v1/phone/history?session_id=${state.session.session_id}&sim_id=${simId}`);
    const msgs = [];
    if (Array.isArray(hist.messages)) {
      for (const m of hist.messages) {
        if (!m.body && !m.card) continue;
        msgs.push({
          me: Boolean(m.outgoing),
          body: m.body || '',
          card: m.card || '',
          emotion: 'neutral',
          intensity: 1,
          friendship_delta: m.relationship_effect?.friendship_delta || 0,
          romance_delta: m.relationship_effect?.romance_delta || 0,
        });
      }
    } else {
      for (const t of hist.turns || []) {
        if (t.player_message) msgs.push({ me: true, body: t.player_message });
        if (t.recipient_reply) msgs.push({ me: false, body: t.recipient_reply, emotion: 'neutral', intensity: 1 });
      }
    }
    state.threads.set(simId, msgs);
    render();
  } catch (err) { toast(err.message); }
}

async function sendChatText(contact, text, retryOpId = null) {
  if (!text || state.pending || !state.session) return;
  const opId = retryOpId || crypto.randomUUID();
  state.pending = true;
  const list = state.threads.get(contact.sim_id) || [];
  let outMsg = retryOpId ? list.find((m) => m.me && m.opId === opId) : null;
  if (!outMsg) {
    outMsg = { me: true, body: text, style: state.speechStyle, opId, deliveryState: 'Отправляется' };
    list.push(outMsg);
  } else {
    outMsg.deliveryState = 'Отправляется';
  }
  state.threads.set(contact.sim_id, list);
  render();

  try {
    const reply = await api('/v1/phone/message', {
      body: {
        session_id: state.session.session_id,
        operation_id: opId,
        sim_id: contact.sim_id,
        prompt: text,
      },
    });
    state.drafts.set(contact.sim_id, '');
    outMsg.deliveryState = 'Доставлено';
    list.push({
      me: false,
      body: reply.reply,
      thought: reply.thought || '',
      emotion: reply.emotion || 'neutral',
      intensity: reply.emotion_intensity || 1,
      style: state.speechStyle,
      mood_reason_hint: reply.mood_reason_hint,
      friendship_delta: reply.friendship_delta,
      romance_delta: reply.romance_delta,
      action: reply.action,
      world_command: reply.world_command,
    });
    loadMilestones();
  } catch (err) {
    outMsg.deliveryState = 'Ошибка';
    outMsg.failedOpId = opId;
    toast(err.message);
  } finally {
    state.pending = false;
    render();
  }
}

function renderChat() {
  const contact = activeContact();
  if (!contact) return renderChats();
  const shell = el('div', 'chat-shell');

  const head = el('div', 'chat-head');
  const back = el('button', 'icon-btn'); back.append(svgIcon('arrow')); back.onclick = () => navigate('chats');
  const titleBox = el('div'); titleBox.style.flex = '1';
  titleBox.append(el('strong', '', contact.name), el('p', 'muted', `${contact.mood || 'fine'}${contact.current_activity ? ' · ' + contact.current_activity : ''}`));
  const profileBtn = el('button', 'btn btn-ghost btn-sm', 'Профиль'); profileBtn.onclick = () => navigate('sim');
  head.append(back, titleBox, profileBtn);

  const relPanel = el('div', 'rel-panel');
  const tierRow = el('div', 'row');
  const m = state.milestones;
  tierRow.append(
    el('span', 'tag ok', m?.friendship_tier || 'Знакомые'),
    ...(m?.romance_tier ? [el('span', 'tag accent', m.romance_tier)] : []),
    ...(m?.next_friendship ? [el('span', 'muted', `До «${m.next_friendship.title}»: ${m.next_friendship.target}`)] : [])
  );
  const mkMeter = (label, val, cls, pct) => {
    const r = el('div', 'meter-row');
    const tr = el('div', 'meter-track');
    const fill = el('div', `meter-fill ${cls}`); fill.style.width = `${Math.max(0, Math.min(100, pct))}%`;
    tr.append(fill);
    r.append(el('span', 'muted', label), tr, el('span', '', String(Math.round(val))));
    return r;
  };
  relPanel.append(
    tierRow,
    mkMeter('Дружба', contact.friendship, 'fr', (contact.friendship + 100) / 2),
    ...(contact.romance > 0 ? [mkMeter('Романтика', contact.romance, 'ro', contact.romance)] : [])
  );
  if (m?.newly_unlocked?.length) {
    const banner = el('div', 'milestone-banner');
    banner.append(el('strong', '', `Новый этап отношений: ${m.newly_unlocked[0].title_ru}`), el('span', '', 'Открылись новые быстрые действия ниже.'));
    relPanel.append(banner);
  }

  const thread = el('div', 'thread');
  const msgs = state.threads.get(contact.sim_id) || [];
  if (!msgs.length) thread.append(el('p', 'muted', 'Напишите первое сообщение или выберите действие ниже.'));
  for (const msg of msgs) {
    const wrap = el('div', `msg-wrap ${msg.me ? 'me' : 'other'}`);
    if (!msg.me && state.uiSettings.show_thoughts && msg.thought) wrap.append(el('div', 'thought-cloud', msg.thought));
    const bubble = el('div', 'bubble', msg.body);
    bubble.style.opacity = String((state.uiSettings.bubble_opacity || 96) / 100);
    if (!msg.me) {
      bubble.dataset.emotion = msg.emotion || 'neutral';
      bubble.dataset.intensity = String(msg.intensity || 1);
      if (contact.romance_context?.steamy_scene_active) bubble.dataset.steamy = 'true';
    }
    if (msg.style && msg.style !== 'normal') bubble.dataset.style = msg.style;
    wrap.append(bubble);

    if (!msg.me || msg.card || msg.deliveryState) {
      const meta = el('div', 'msg-meta');
      if (msg.me && msg.deliveryState) {
        const pill = el('span', 'status-pill' + (msg.deliveryState === 'Ошибка' ? ' err' : ''), msg.deliveryState);
        meta.append(pill);
        if (msg.deliveryState === 'Ошибка' && msg.failedOpId) {
          const retryBtn = el('button', 'btn btn-ghost btn-sm', 'Повторить');
          retryBtn.onclick = () => sendChatText(contact, msg.body, msg.failedOpId);
          meta.append(retryBtn);
        }
      }
      if (!msg.me && msg.world_command?.intent) {
        const wLabel = WORLD_LABELS[msg.world_command.intent] || msg.world_command.intent;
        const extra = msg.world_command.companions?.length ? ` (${msg.world_command.companions.join(', ')})` : '';
        meta.append(el('span', 'world-badge', `▶ ${wLabel}${extra}`));
      }
      if (msg.card) meta.append(el('span', 'world-badge', msg.card));
      if (!msg.me && msg.emotion && msg.emotion !== 'neutral') meta.append(el('span', 'tag', msg.mood_reason_hint || msg.emotion));
      if (!msg.me && msg.friendship_delta) meta.append(el('span', `tag ${msg.friendship_delta > 0 ? 'ok' : 'danger'}`, `Дружба ${msg.friendship_delta > 0 ? '+' : ''}${msg.friendship_delta}`));
      if (!msg.me && msg.romance_delta) meta.append(el('span', 'tag accent', `Романтика ${msg.romance_delta > 0 ? '+' : ''}${msg.romance_delta}`));
      if (meta.childElementCount) wrap.append(meta);
    }
    thread.append(wrap);
  }
  if (state.pending) thread.append(el('p', 'muted', `${contact.name} отвечает...`));

  const quickBar = el('div', 'quick-actions');
  const actions = m?.unlocked_actions || [
    { label: 'Сесть на диван', prompt: 'Давай присядем на диван и поговорим.', category: 'world' },
  ];
  for (const act of actions) {
    const chip = el('button', `quick-chip ${act.category || ''}`, act.label);
    chip.onclick = () => sendChatText(contact, act.prompt);
    quickBar.append(chip);
  }

  const form = el('form', 'composer');
  const styleBtn = el('button', 'icon-btn'); styleBtn.type = 'button';
  styleBtn.textContent = { normal: '💬', whisper: '🤫', shout: '📢' }[state.speechStyle];
  styleBtn.onclick = () => {
    const order = ['normal', 'whisper', 'shout'];
    state.speechStyle = order[(order.indexOf(state.speechStyle) + 1) % order.length];
    render();
  };
  const input = el('input'); input.type = 'text'; input.maxLength = 280;
  input.placeholder = `Сказать ${contact.name}...`;
  input.value = state.drafts.get(contact.sim_id) || '';
  input.oninput = () => state.drafts.set(contact.sim_id, input.value);
  const send = el('button', 'btn'); send.type = 'submit'; send.disabled = state.pending; send.append(svgIcon('send'));
  form.onsubmit = (e) => { e.preventDefault(); sendChatText(contact, input.value.trim()); };
  form.append(styleBtn, input, send);
  shell.append(head, relPanel, thread, quickBar, form);
  requestAnimationFrame(() => { thread.scrollTop = thread.scrollHeight; });
  return shell;
}

/* ==================== SCREEN 3: TOWNFEED ==================== */
async function loadFeed() {
  if (!state.session?.branch_id || !state.studioReady) return;
  try { state.feedPosts = (await api(`/v1/studio/feed?branch_id=${state.session.branch_id}`)).posts || []; render(); } catch (err) { toast(err.message); }
}

function renderFeed() {
  const frag = document.createDocumentFragment();
  const s = state.session;
  if (!s?.branch_id) {
    const box = el('div', 'card');
    box.append(el('strong', '', 'Соцсеть TownFeed'), el('p', 'muted', 'Откройте сохранение в The Sims 4, чтобы видеть посты горожан и публиковать новости.'));
    frag.append(box);
    return frag;
  }

  const pubCard = el('div', 'card');
  const headRow = el('div', 'row');
  headRow.append(el('strong', '', 'TownFeed · Лента города'));
  const genBtn = el('button', 'btn btn-ghost btn-sm', 'Событие от NPC');
  genBtn.onclick = async () => {
    const c = activeContact();
    if (!c) return;
    genBtn.disabled = true;
    try {
      await api('/v1/studio/feed/generate', {
        body: {
          branch_id: s.branch_id, author_sim_id: c.sim_id, author_name: c.name, author_mood: c.mood || 'fine',
          traits: c.traits || [], location: c.location || '', event_hint: c.mood_reason || '',
          commenters: s.contacts.filter((x) => x.sim_id !== c.sim_id).slice(0, 2).map((x) => ({ sim_id: x.sim_id, name: x.name, mood: x.mood || 'fine' })),
        },
      });
      toast(`${c.name} опубликовал(а) пост`);
      loadFeed();
    } catch (err) { toast(err.message); } finally { genBtn.disabled = false; }
  };
  headRow.append(genBtn);

  const ta = el('textarea'); ta.placeholder = `Что нового у ${s.actor_name}?`;
  const postBtn = el('button', 'btn btn-sm', 'Опубликовать');
  postBtn.onclick = async () => {
    const body = ta.value.trim();
    if (body.length < 2) return;
    postBtn.disabled = true;
    try {
      await api('/v1/studio/feed/post', {
        body: {
          branch_id: s.branch_id, author_sim_id: s.actor_sim_id, author_name: s.actor_name, author_mood: 'happy',
          body, location: activeContact()?.location || '',
          commenters: s.contacts.slice(0, 2).map((x) => ({ sim_id: x.sim_id, name: x.name, mood: x.mood || 'fine' })),
        },
      });
      ta.value = '';
      loadFeed();
    } catch (err) { toast(err.message); } finally { postBtn.disabled = false; }
  };
  pubCard.append(headRow, ta, postBtn);
  frag.append(pubCard);

  if (!state.feedPosts.length) {
    const empty = el('div', 'card');
    empty.append(el('p', 'muted', 'Лента пока пуста. Опубликуйте первый пост или нажмите «Событие от NPC».'));
    frag.append(empty);
  }

  for (const post of state.feedPosts) {
    const card = el('article', 'feed-post' + (post.is_drama ? ' drama' : ''));
    const head = el('div', 'feed-head');
    const pAv = el('div', 'avatar', post.author_name.slice(0, 1).toUpperCase());
    pAv.dataset.mood = (post.author_mood || 'fine').toLowerCase();
    head.append(pAv);
    const info = el('div'); info.style.flex = '1';
    info.append(el('strong', '', post.author_name), el('p', 'muted', `${post.author_mood}${post.location ? ' · ' + post.location : ''}`));
    head.append(info);
    if (post.is_drama) head.append(el('span', 'tag danger', 'Драма'));
    card.append(head, el('div', 'feed-body', post.body));

    const actions = el('div', 'feed-actions');
    const likeBtn = el('button', 'btn btn-ghost btn-sm', `${post.liked_by_player ? '♥' : '♡'} ${post.likes_count}`);
    likeBtn.onclick = async () => {
      const res = await api(`/v1/studio/feed/${post.post_id}/like?branch_id=${s.branch_id}`, { method: 'POST' });
      post.likes_count = res.likes_count; post.liked_by_player = res.liked_by_player;
      render();
    };
    actions.append(likeBtn);
    if (!post.is_player && s.contacts.some((c) => c.sim_id === post.author_sim_id)) {
      const dmBtn = el('button', 'btn btn-ghost btn-sm', 'В ЛС');
      dmBtn.onclick = () => openChat(post.author_sim_id);
      actions.append(dmBtn);
    }
    card.append(actions);

    if (post.comments?.length) {
      const cBox = el('div', 'feed-comments');
      for (const cm of post.comments) {
        const line = el('div', 'feed-comment');
        line.append(el('strong', '', cm.author_name), document.createTextNode(cm.body));
        cBox.append(line);
      }
      card.append(cBox);
    }
    frag.append(card);
  }
  return frag;
}

/* ==================== SCREEN 4: DEDICATED RELATIONSHIP TREE ==================== */
function renderTownMapSVG(session, filter = 'all') {
  const svgNS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('viewBox', '0 0 380 250');
  svg.style.width = '100%';
  svg.style.height = '250px';
  svg.style.borderRadius = '16px';
  svg.style.background = 'radial-gradient(circle at 50% 50%, rgba(54,115,100,0.22), var(--field) 72%)';
  svg.style.border = '1px solid var(--line)';

  const cx = 190, cy = 125, r = 88;
  const contacts = (session.contacts || []).slice(0, 10);
  const pos = new Map([[session.actor_sim_id, { x: cx, y: cy }]]);

  contacts.forEach((c, idx) => {
    const angle = (Math.PI * 2 * idx) / Math.max(1, contacts.length) - Math.PI / 2;
    pos.set(c.sim_id, { x: cx + Math.cos(angle) * r, y: cy + Math.sin(angle) * r });
  });

  for (const c of contacts) {
    const kind = c.romance >= 15 ? 'romance' : c.friendship <= -20 ? 'rivalry' : 'friendship';
    if (filter !== 'all' && filter !== kind) continue;
    const p = pos.get(c.sim_id);
    const line = document.createElementNS(svgNS, 'line');
    line.setAttribute('x1', cx); line.setAttribute('y1', cy);
    line.setAttribute('x2', p.x); line.setAttribute('y2', p.y);
    line.setAttribute('stroke', kind === 'romance' ? '#eb7da7' : kind === 'rivalry' ? '#ff9c91' : '#8fe0ae');
    line.setAttribute('stroke-width', c.sim_id === state.selectedSimId ? '2.8' : '1.5');
    if (kind === 'rivalry') line.setAttribute('stroke-dasharray', '4 3');
    svg.appendChild(line);
  }

  if (filter === 'all' || filter === 'gossip') {
    for (const g of state.gossip || []) {
      const p1 = pos.get(g.source_sim_id);
      const p2 = pos.get(g.target_sim_id);
      if (p1 && p2) {
        const gl = document.createElementNS(svgNS, 'line');
        gl.setAttribute('x1', p1.x); gl.setAttribute('y1', p1.y);
        gl.setAttribute('x2', p2.x); gl.setAttribute('y2', p2.y);
        gl.setAttribute('stroke', '#f3ce92');
        gl.setAttribute('stroke-width', '1.5');
        gl.setAttribute('stroke-dasharray', '2 3');
        svg.appendChild(gl);
      }
    }
  }

  const drawNode = (x, y, label, isPlayer, selected, onClick) => {
    const g = document.createElementNS(svgNS, 'g');
    g.style.cursor = 'pointer';
    const circle = document.createElementNS(svgNS, 'circle');
    circle.setAttribute('cx', x); circle.setAttribute('cy', y);
    circle.setAttribute('r', isPlayer ? '19' : selected ? '16' : '13');
    circle.setAttribute('fill', isPlayer ? '#366f62' : selected ? '#f3ce92' : '#213833');
    circle.setAttribute('stroke', '#fbf4e9');
    circle.setAttribute('stroke-width', selected || isPlayer ? '2' : '1');
    const txt = document.createElementNS(svgNS, 'text');
    txt.setAttribute('x', x); txt.setAttribute('y', y + (isPlayer ? 32 : 27));
    txt.setAttribute('text-anchor', 'middle');
    txt.setAttribute('fill', 'currentColor');
    txt.setAttribute('font-size', '10.5');
    txt.textContent = label.split(' ')[0];
    g.append(circle, txt);
    if (onClick) g.onclick = onClick;
    svg.appendChild(g);
  };

  drawNode(cx, cy, session.actor_name, true, false, null);
  for (const c of contacts) {
    const p = pos.get(c.sim_id);
    drawNode(p.x, p.y, c.name, false, c.sim_id === state.selectedSimId, () => selectContact(c.sim_id));
  }
  return svg;
}

function renderTreeScreen() {
  const frag = document.createDocumentFragment();
  if (!state.session) {
    const box = el('div', 'card');
    box.append(el('strong', '', 'Дерево социальных связей'), el('p', 'muted', 'Загрузите сохранение в The Sims 4 и откройте телефон TownWhisper, чтобы увидеть живой граф отношений и слухов.'));
    frag.append(box);
    return frag;
  }

  const filterBar = el('div', 'row-wrap');
  for (const [id, lbl] of [['all', 'Все'], ['friendship', 'Дружба'], ['romance', 'Романтика'], ['rivalry', 'Вражда'], ['gossip', 'Слухи']]) {
    const b = el('button', `quick-chip${state.treeFilter === id ? ' world' : ''}`, lbl);
    b.onclick = () => { state.treeFilter = id; render(); };
    filterBar.append(b);
  }

  const mapCard = el('div', 'card');
  mapCard.append(
    el('h3', '', 'Дерево связей и слухов города'),
    filterBar,
    renderTownMapSVG(state.session, state.treeFilter),
    el('p', 'muted', 'Зелёный — дружба · Розовый — романтика · Коралловый пунктир — вражда · Латунь — слухи. Нажмите на сима.')
  );
  frag.append(mapCard);

  const c = activeContact();
  if (c) {
    const detail = el('div', 'card');
    detail.append(
      el('strong', '', c.name),
      el('p', 'muted', `Настроение: ${c.mood || 'fine'} · Дружба: ${Math.round(c.friendship)} · Романтика: ${Math.round(c.romance)}`),
      ...(c.traits?.length ? [el('p', 'muted', `Черты: ${c.traits.join(', ')}`)] : [])
    );
    const acts = el('div', 'row-wrap');
    const bChat = el('button', 'btn btn-sm', 'Открыть чат'); bChat.onclick = () => openChat(c.sim_id);
    const bSim = el('button', 'btn btn-ghost btn-sm', 'Редактировать сима'); bSim.onclick = () => navigate('sim');
    const bMem = el('button', 'btn btn-ghost btn-sm', 'Память сима'); bMem.onclick = () => navigate('memory');
    acts.append(bChat, bSim, bMem);
    detail.append(acts);
    frag.append(detail);

    const compass = el('div', 'card compass-card');
    compass.append(el('h3', '', 'Компас отношений'));
    const memCount = state.memories.length;
    if (memCount < 2) {
      compass.append(el('p', 'muted', 'Недостаточно подтверждённых исторических записей в Memory V2 для расчёта тренда.'));
    } else {
      const positive = state.memories.filter((m) => m.emotion === 'joy' || m.emotion === 'flirt').length;
      const tense = state.memories.filter((m) => m.emotion === 'anger' || m.emotion === 'sadness').length;
      const trend = positive > tense ? 'Сближение' : tense > positive ? 'Напряжение' : 'Стабильный баланс';
      compass.append(
        el('p', '', `Сейчас: Дружба ${Math.round(c.friendship)} · Романтика ${Math.round(c.romance)}`),
        el('p', 'muted', `Тренд по ${memCount} записям: ${trend} (+${positive} / −${tense})`)
      );
    }
    frag.append(compass);
  }
  return frag;
}

/* ==================== SCREEN 5: SIM CUSTOMIZER (WITH HABITS & GOALS) + MEMORY ==================== */
async function loadSimStudio() {
  const c = activeContact();
  const session = state.session;
  if (!c || !session?.branch_id || !state.studioReady) return;
  const scope = () => state.session?.session_id === session.session_id && activeContact()?.sim_id === c.sim_id;
  try {
    const data = await api(`/v1/studio/sim/${c.sim_id}?branch_id=${session.branch_id}`);
    const lot = c.location
      ? await api(`/v1/studio/lot?branch_id=${session.branch_id}&lot_name=${encodeURIComponent(c.location)}`)
      : null;
    if (!scope()) return;
    state.simStudio = data;
    state.simDirty = false;
    state.pendingLeaveTarget = null;
    state.lotAtmosphere = lot?.atmosphere || '';
    render();
  } catch (err) { if (scope()) toast(err.message); }
}

function renderSimStudio() {
  const frag = document.createDocumentFragment();
  const c = activeContact();
  if (!c || !state.session?.branch_id) {
    const box = el('div', 'card');
    box.append(el('strong', '', 'Редактор персонажа и памяти'), el('p', 'muted', 'Откройте телефон в The Sims 4, чтобы настраивать предысторию, привычки, цели, поведение и память симов.'));
    frag.append(box);
    return frag;
  }

  const topSwitch = el('div', 'row');
  const sel = el('select');
  for (const item of state.session.contacts) {
    const opt = el('option', '', item.name); opt.value = item.sim_id; opt.selected = item.sim_id === c.sim_id;
    sel.append(opt);
  }
  sel.onchange = () => selectContact(sel.value);
  const memBtn = el('button', 'btn btn-ghost btn-sm', 'Память →');
  memBtn.onclick = () => navigate('memory');
  topSwitch.append(sel, memBtn);
  frag.append(topSwitch);

  const data = state.simStudio;
  if (!data) {
    const retry = el('button', 'btn btn-ghost', 'Загрузить профиль');
    retry.onclick = loadSimStudio;
    frag.append(retry);
    return frag;
  }
  const session = state.session;
  const { profile, story } = data;

  const seg = el('div', 'seg');
  for (const [id, label] of [['behavior', 'Поведение'], ['story', 'Личность и цели'], ['diary', 'Дневник ИИ']]) {
    const b = el('button', state.simSubTab === id ? 'active' : '', label);
    b.onclick = () => { state.simSubTab = id; render(); };
    seg.append(b);
  }
  frag.append(seg);

  const saveAll = async () => {
    if (state.session?.session_id !== session.session_id || activeContact()?.sim_id !== c.sim_id) return;
    const atmosphere = state.lotAtmosphere;
    try {
      await api(`/v1/studio/sim/${c.sim_id}`, {
        body: {
          branch_id: session.branch_id,
          ...story,
          clothing: profile.clothing || '',
          behavior_rules: profile.behavior_rules,
          habits: profile.habits,
          goals: profile.goals,
          secrets: profile.secrets,
          dynamic_summary: profile.dynamic_summary,
          impression_of_actor: profile.impression_of_actor,
          preset: profile.preset,
          sliders: profile.sliders,
          autonomy_override: profile.autonomy_override,
        },
      });
      if (c.location) {
        await api('/v1/studio/lot', {
          body: { branch_id: session.branch_id, lot_name: c.location, atmosphere },
        });
      }
      state.simDirty = false;
      const target = state.pendingLeaveTarget;
      state.pendingLeaveTarget = null;
      toast(`Профиль ${c.name} сохранён`);
      if (target?.kind === 'contact') selectContact(target.simId);
      else if (target?.kind === 'screen') navigate(target.screen);
    } catch (err) { toast(err.message); }
  };

  if (state.pendingLeaveTarget) {
    const ubar = el('div', 'unsaved-bar');
    ubar.append(el('strong', '', 'Есть несохранённые изменения'));
    const urow = el('div', 'row-wrap');
    const bSave = el('button', 'btn btn-sm', 'Сохранить'); bSave.onclick = saveAll;
    const bDisc = el('button', 'btn btn-ghost btn-sm', 'Не сохранять');
    bDisc.onclick = () => {
      const target = state.pendingLeaveTarget;
      state.simDirty = false;
      state.pendingLeaveTarget = null;
      if (target?.kind === 'contact') selectContact(target.simId);
      else if (target?.kind === 'screen') navigate(target.screen);
    };
    const bStay = el('button', 'btn btn-ghost btn-sm', 'Остаться');
    bStay.onclick = () => { state.pendingLeaveTarget = null; render(); };
    urow.append(bSave, bDisc, bStay);
    ubar.append(urow);
    frag.append(ubar);
  }

  if (state.simSubTab === 'behavior') {
    const card = el('div', 'card');
    const pGrid = el('div', 'preset-grid');
    for (const [pid, pcfg] of Object.entries(state.presets.behavior_presets || {})) {
      const btn = el('button', 'preset-btn' + (profile.preset === pid ? ' active' : ''));
      btn.append(el('strong', '', pcfg.label_ru), el('span', '', pcfg.description_ru));
      btn.onclick = () => { profile.preset = pid; profile.sliders = { ...pcfg.sliders }; state.simStudio = data; state.simDirty = true; render(); };
      pGrid.append(btn);
    }
    card.append(el('h3', '', 'Пресет характера'), pGrid);
    for (const [key, label] of [['warmth', 'Теплота'], ['drama', 'Драматизм'], ['verbosity', 'Многословность'], ['flirt_openness', 'Флирт'], ['autonomy_drive', 'Автономность']]) {
      const row = el('div', 'slider-row');
      const valSpan = el('span', 'tag', String(profile.sliders[key] ?? 50));
      const head = el('div', 'row'); head.append(el('span', 'muted', label), valSpan);
      const range = el('input'); range.type = 'range'; range.min = '0'; range.max = '100'; range.value = String(profile.sliders[key] ?? 50);
      range.oninput = () => { profile.sliders[key] = Number(range.value); valSpan.textContent = range.value; state.simDirty = true; };
      row.append(head, range);
      card.append(row);
    }
    const saveBtn = el('button', 'btn', 'Сохранить поведение'); saveBtn.onclick = saveAll;
    card.append(saveBtn);
    frag.append(card);
  } else if (state.simSubTab === 'story') {
    const card = el('div', 'card');
    for (const [label, obj, key, placeholder] of [
      ['Предыстория сима', story, 'background', 'Откуда родом, ключевые события прошлого...'],
      ['Речевой портрет и интонация', story, 'speech_traits', 'Короткие фразы, ирония, любимые словечки...'],
      ['Одежда и внешний облик', profile, 'clothing', 'В чём ходит, стиль одежды, заметные детали...'],
      ['Привычки и манеры', profile, 'habits', 'Пьёт кофе по ночам, нервно перебивает, избегает толпы...'],
      ['Жизненные цели и мотивация', profile, 'goals', 'Чего сим добивается сейчас, чего боится...'],
      ['Правила поведения', profile, 'behavior_rules', 'Как реагировать на флирт, критику, чужие тайны...'],
      ['Личные секреты (только в мыслях)', profile, 'secrets', 'Тайны, которые сим скрывает от остальных...'],
      ['Заметки о городе', story, 'world_notes', 'Общий лор сохранения...'],
    ]) {
      const w = el('label', 'field', label);
      const ta = el('textarea'); ta.placeholder = placeholder; ta.value = obj[key] || '';
      ta.oninput = () => { obj[key] = ta.value; state.simDirty = true; };
      w.append(ta); card.append(w);
    }
    if (c.location) {
      const lw = el('label', 'field', `Атмосфера участка «${c.location}»`);
      const ta = el('textarea'); ta.value = state.lotAtmosphere; ta.oninput = () => { state.lotAtmosphere = ta.value; };
      lw.append(ta); card.append(lw);
    }
    const saveBtn = el('button', 'btn', 'Сохранить личность'); saveBtn.onclick = saveAll;
    card.append(saveBtn);
    frag.append(card);
  } else {
    const card = el('div', 'card');
    card.append(el('h3', '', 'Дневник ИИ и текущее впечатление'));
    const imp = el('textarea'); imp.value = profile.impression_of_actor || ''; imp.oninput = () => { profile.impression_of_actor = imp.value; };
    const sum = el('textarea'); sum.value = profile.dynamic_summary || ''; sum.oninput = () => { profile.dynamic_summary = sum.value; };
    const w1 = el('label', 'field', 'Отношение к активному симу'); w1.append(imp);
    const w2 = el('label', 'field', 'Динамическое резюме'); w2.append(sum);
    const row = el('div', 'row');
    const refBtn = el('button', 'btn btn-ghost', 'Синтезировать рефлексию');
    refBtn.onclick = async () => {
      refBtn.disabled = true;
      try {
        const res = await api(`/v1/studio/reflect/${c.sim_id}`, {
          body: { branch_id: state.session.branch_id, sim_name: c.name, language: 'ru' },
        });
        profile.dynamic_summary = res.dynamic_summary;
        if (res.impression_of_actor) profile.impression_of_actor = res.impression_of_actor;
        toast('Дневник обновлён');
        render();
      } catch (err) { toast(err.message); } finally { refBtn.disabled = false; }
    };
    const saveBtn = el('button', 'btn', 'Сохранить'); saveBtn.onclick = saveAll;
    row.append(refBtn, saveBtn);
    card.append(w1, w2, row);
    frag.append(card);
  }
  return frag;
}

/* ==================== SCREEN 6: MEMORY MANAGER ==================== */
async function loadMemories() {
  const c = activeContact();
  if (!c || !state.session?.branch_id || !state.studioReady) return;
  try {
    const [m, g] = await Promise.all([
      api(`/v1/studio/memories/${c.sim_id}?branch_id=${state.session.branch_id}&kind=${state.memoryFilter}&query=${encodeURIComponent(state.memoryQuery)}`),
      api(`/v1/studio/gossip?branch_id=${state.session.branch_id}`),
    ]);
    state.memories = m.memories || []; state.gossip = g.gossip || [];
    render();
  } catch (err) { toast(err.message); }
}

function renderMemory() {
  const frag = document.createDocumentFragment();
  const c = activeContact();
  if (!c || !state.session?.branch_id) {
    const box = el('div', 'card'); box.append(el('strong', '', 'Память и слухи'), el('p', 'muted', 'Откройте сохранение в The Sims 4.'));
    frag.append(box); return frag;
  }

  const head = el('div', 'row');
  const backSim = el('button', 'btn btn-ghost btn-sm', '← Профиль сима'); backSim.onclick = () => navigate('sim');
  head.append(backSim, el('span', 'tag accent', c.name));
  frag.append(head);

  const seg = el('div', 'seg');
  for (const [id, label] of [['timeline', `Память (${state.memories.length})`], ['gossip', `Слухи (${state.gossip.length})`]]) {
    const b = el('button', state.memorySubTab === id ? 'active' : '', label);
    b.onclick = () => { state.memorySubTab = id; render(); };
    seg.append(b);
  }
  frag.append(seg);

  const viewBar = el('div', 'row-wrap');
  for (const [vid, vlbl] of [['list', 'Список'], ['map', 'Карта воспоминаний']]) {
    const vb = el('button', `quick-chip${state.memoryViewMode === vid ? ' world' : ''}`, vlbl);
    vb.onclick = () => { state.memoryViewMode = vid; render(); };
    viewBar.append(vb);
  }
  if (state.memorySubTab === 'timeline') frag.append(viewBar);

  if (state.memorySubTab === 'timeline' && state.memoryViewMode === 'map' && state.memories.length) {
    const svgNS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('viewBox', '0 0 360 210');
    svg.setAttribute('class', 'memory-map-svg');
    const emotionColors = { joy: '#8fe0ae', flirt: '#eb7da7', anger: '#ff9c91', sadness: '#7ea8d1', neutral: '#f3ce92' };
    const shown = state.memories.slice(0, 12);
    shown.forEach((m, idx) => {
      const angle = (Math.PI * 2 * idx) / shown.length - Math.PI / 2;
      const rx = 180 + Math.cos(angle) * (64 + (idx % 2) * 26);
      const ry = 105 + Math.sin(angle) * (54 + (idx % 2) * 18);
      const orb = document.createElementNS(svgNS, 'circle');
      orb.setAttribute('cx', rx);
      orb.setAttribute('cy', ry);
      orb.setAttribute('r', String(10 + Math.min(8, m.importance * 1.6)));
      orb.setAttribute('fill', emotionColors[m.emotion] || '#f3ce92');
      orb.setAttribute('stroke', m.pinned ? '#ffd452' : m.memory_id === state.selectedMemoryId ? '#ffffff' : 'rgba(255,255,255,0.35)');
      orb.setAttribute('stroke-width', m.pinned || m.memory_id === state.selectedMemoryId ? '2.5' : '1');
      orb.style.cursor = 'pointer';
      orb.onclick = () => { state.selectedMemoryId = m.memory_id; render(); };
      svg.appendChild(orb);
    });
    const mapCard = el('div', 'card');
    mapCard.append(svg, el('p', 'muted', 'Нажмите на сферу воспоминания, чтобы выделить её карточку ниже.'));
    frag.append(mapCard);
  }

  if (state.memorySubTab === 'gossip') {
    if (!state.gossip.length) {
      const box = el('div', 'card'); box.append(el('p', 'muted', 'Активных слухов пока нет.'));
      frag.append(box); return frag;
    }
    for (const g of state.gossip) {
      const card = el('div', 'card');
      card.append(el('span', `tag ${g.delivered ? 'ok' : 'accent'}`, g.delivered ? 'Разнеслось' : 'В пути'), el('div', '', g.fact));
      frag.append(card);
    }
    return frag;
  }

  const addCard = el('div', 'card');
  const addIn = el('input'); addIn.type = 'text'; addIn.placeholder = `Добавить воспоминание для ${c.name}...`;
  const addBtn = el('button', 'btn btn-sm', 'Запомнить и закрепить');
  addBtn.onclick = async () => {
    const summary = addIn.value.trim();
    if (summary.length < 2) return;
    addBtn.disabled = true;
    try {
      await api(`/v1/studio/memories/${c.sim_id}`, {
        body: { branch_id: state.session.branch_id, actor_sim_id: state.session.actor_sim_id, summary, importance: 5, pinned: true },
      });
      addIn.value = '';
      toast('Факт сохранён');
      await loadMemories();
    } catch (err) { toast(err.message); } finally { addBtn.disabled = false; }
  };
  addCard.append(addIn, addBtn);
  frag.append(addCard);

  for (const m of state.memories) {
    const card = el('div', 'card');
    const row = el('div', 'row');
    row.append(el('span', 'tag accent', '★'.repeat(m.importance)), el('span', 'tag', m.kind));
    const btns = el('div', 'row');
    const editBtn = el('button', 'btn btn-ghost btn-sm', 'Редактировать');
    editBtn.onclick = async () => {
      const summary = window.prompt('Запись памяти', m.summary);
      if (summary === null || !summary.trim() || summary.trim() === m.summary) return;
      try {
        await api(`/v1/studio/memories/${m.memory_id}`, {
          method: 'PUT', body: { branch_id: state.session.branch_id, summary: summary.trim(), importance: m.importance }
        });
        await loadMemories();
      } catch (err) { toast(err.message); }
    };
    const pinBtn = el('button', 'icon-btn' + (m.pinned ? ' active' : '')); pinBtn.title = m.pinned ? 'Открепить' : 'Закрепить'; pinBtn.setAttribute('aria-pressed', m.pinned ? 'true' : 'false'); pinBtn.append(svgIcon('pin'));
    pinBtn.onclick = async () => {
      try {
        await api(`/v1/studio/memories/${m.memory_id}/pin`, { method: 'PATCH', body: { branch_id: state.session.branch_id, pinned: !m.pinned } });
        await loadMemories();
      } catch (err) { toast(err.message); }
    };
    const delBtn = el('button', 'icon-btn'); delBtn.title = 'Удалить'; delBtn.append(svgIcon('trash'));
    delBtn.onclick = () => {
      state.memoryConfirmId = state.memoryConfirmId === m.memory_id ? '' : m.memory_id;
      render();
    };
    btns.append(editBtn, pinBtn, delBtn);
    row.append(btns);
    card.append(row, el('div', '', m.summary));
    if (m.thought) card.append(el('div', 'thought-cloud', m.thought));
    if (state.memoryConfirmId === m.memory_id) {
      const box = el('div', 'confirm-box');
      box.append(el('span', 'muted', 'Удалить воспоминание из будущего контекста?'));
      const crow = el('div', 'row');
      const okDel = el('button', 'btn btn-sm', 'Удалить');
      okDel.onclick = async () => {
        try {
          await api(`/v1/studio/memories/${m.memory_id}?branch_id=${state.session.branch_id}`, { method: 'DELETE' });
          state.memoryConfirmId = '';
          toast('Удалено из памяти V2');
          await loadMemories();
        } catch (err) { toast(err.message); }
      };
      const cancelDel = el('button', 'btn btn-ghost btn-sm', 'Отмена');
      cancelDel.onclick = () => { state.memoryConfirmId = ''; render(); };
      crow.append(okDel, cancelDel);
      box.append(crow);
      card.append(box);
    }
    frag.append(card);
  }
  return frag;
}

/* ==================== SCREEN 7: CO-OP ==================== */
function stopCoopSync() {
  if (state.coopTimer) {
    clearInterval(state.coopTimer);
    state.coopTimer = null;
  }
}

function clearCoopSession() {
  stopCoopSync();
  state.coopRoom = null;
  state.coopMemberId = '';
  state.coopMemberToken = '';
  localStorage.removeItem('tw_coop_room_id');
  localStorage.removeItem('tw_coop_member_id');
  localStorage.removeItem('tw_coop_member_token');
}

function startCoopSync() {
  stopCoopSync();
  const roomId = state.coopRoom?.room_id || localStorage.getItem('tw_coop_room_id');
  if (!roomId || !state.coopMemberToken || !state.studioReady) return;
  const tick = async () => {
    const activeId = state.coopRoom?.room_id || localStorage.getItem('tw_coop_room_id');
    if (!activeId || !state.coopMemberToken) {
      stopCoopSync();
      return;
    }
    const headers = { 'X-Coop-Member-Token': state.coopMemberToken };
    const c = activeContact();
    const s = state.session;
    try {
      if (state.coopMemberId) {
        await api('/v1/coop/heartbeat', {
          headers,
          body: {
            room_id: activeId,
            player_id: state.coopMemberId,
            display_name: s?.actor_name || 'Игрок',
            active_sim_id: s?.actor_sim_id || '',
            active_sim_name: s?.actor_name || '',
            current_lot: c?.location || '',
            mood: c?.mood || 'fine',
          },
        });
      }
      state.coopRoom = await api(`/v1/coop/state?room_id=${activeId}`, { headers });
      if (state.screen === 'coop') render();
    } catch (err) {
      if (String(err.message).includes('401') || String(err.message).includes('403') || String(err.message).includes('404') || String(err.message).includes('не найдена')) {
        clearCoopSession();
        if (state.screen === 'coop') render();
      }
    }
  };
  state.coopTimer = setInterval(tick, 4000);
}

async function refreshCoop() {
  const savedRoom = state.coopRoom?.room_id || localStorage.getItem('tw_coop_room_id');
  if (!savedRoom || !state.coopMemberToken || !state.studioReady) {
    if (!state.coopMemberToken && savedRoom) clearCoopSession();
    return;
  }
  try {
    state.coopRoom = await api(`/v1/coop/state?room_id=${savedRoom}`, {
      headers: { 'X-Coop-Member-Token': state.coopMemberToken },
    });
    startCoopSync();
    render();
  } catch (_) {
    clearCoopSession();
    render();
  }
}

/* ==================== SCREEN 8: SETTINGS (UI TIMERS/SIZES + LLM + WORLD) ==================== */
async function loadRuntimeAndUi() {
  if (!state.studioReady) return;
  try {
    const [rt, ui] = await Promise.all([
      api('/v1/studio/runtime'),
      api('/v1/studio/ui-settings'),
    ]);
    state.runtime = rt;
    state.uiLoaded = true;
    state.uiSettings = { ...state.uiSettings, ...ui };
    applyUiSettings();
    render();
  } catch (err) { toast(err.message); }
}

function renderSettings() {
  const frag = document.createDocumentFragment();
  if (state.studioReady && !state.runtime && !state.uiLoaded) {
    loadRuntimeAndUi();
  }
  const seg = el('div', 'seg');
  for (const [id, lbl] of [
    ['ui', 'Таймеры'],
    ['theme', 'Тема телефона'],
    ['world', 'Мир'],
    ['llm', 'Сервер LLM'],
  ]) {
    const b = el('button', state.settingsSubTab === id ? 'active' : '', lbl);
    b.onclick = () => { state.settingsSubTab = id; render(); };
    seg.append(b);
  }
  frag.append(seg);

  const u = state.uiSettings;
  const rt = state.runtime || {
    preset: 'tooken', model: '', fast_model: '', temperature: 0.78, anti_slop: true,
    call_limit: 500, gossip_enabled: true, reflections_enabled: true, wickedwhims_enabled: false,
  };

  const mkToggle = (label, checked, fn) => {
    const r = el('label', 'toggle-row'); r.append(el('span', '', label));
    const cb = el('input'); cb.type = 'checkbox'; cb.checked = Boolean(checked);
    cb.onchange = () => { fn(cb.checked); render(); };
    r.append(cb); return r;
  };

  if (state.settingsSubTab === 'ui' || state.settingsSubTab === 'theme') {
    const card = el('div', 'card');
    if (state.settingsSubTab === 'theme') {
      card.append(el('h3', '', 'Внешний вид телефона (5 тем)'));
      const tGrid = el('div', 'preset-grid');
      for (const [id, label, desc] of [
        ['dusk', 'Сумерки', 'Хвоя и латунь'],
        ['sunrise', 'Рассвет', 'Светлая бумага'],
        ['rain', 'Дождь', 'Графит и сланец'],
        ['paper', 'Бумага', 'Тёплый лист и чернила'],
        ['contrast', 'Контраст', 'Высокая читаемость'],
      ]) {
        const b = el('button', 'preset-btn' + (u.theme === id ? ' active' : ''));
        b.append(el('strong', '', label), el('span', '', desc));
        b.onclick = () => { u.theme = id; applyUiSettings(); render(); };
        tGrid.append(b);
      }
      card.append(tGrid);
    } else {
      card.append(el('h3', '', 'Размеры окон и таймеры облачков'));
    }

    const mkSelect = (label, val, opts, onChange) => {
      const w = el('label', 'field', label);
      const s = el('select');
      for (const [v, t] of opts) { const o = el('option', '', t); o.value = v; o.selected = val === v; s.append(o); }
      s.onchange = () => { onChange(s.value); applyUiSettings(); render(); };
      w.append(s); return w;
    };

    if (state.settingsSubTab === 'theme') {
      card.append(
        mkSelect('Размер окон диалогов и телефона', u.dialogue_size, [
          ['compact', 'Компактный (380px / облачко 260px)'],
          ['standard', 'Стандартный (432px / облачко 315px)'],
          ['wide', 'Широкий (510px / облачко 385px)'],
          ['large', 'Крупный (580px / облачко 445px)'],
        ], (v) => { u.dialogue_size = v; }),
        mkSelect('Эффекты эмоций в облачках', u.effects_mode, [
          ['full', 'Полные эффекты и анимации'],
          ['subtle', 'Деликатные (без тряски)'],
          ['off', 'Отключить эффекты'],
        ], (v) => { u.effects_mode = v; })
      );
    } else {
      card.append(
        mkSelect('Таймер исчезновения облачков в игре', u.bubble_duration_mode, [
          ['auto', 'Автоматически по длине текста (6–26 сек)'],
          ['fixed', 'Фиксированное время (задаётся ниже)'],
          ['manual', 'Не скрывать — закрывать кликом вручную'],
        ], (v) => { u.bubble_duration_mode = v; })
      );

      if (u.bubble_duration_mode === 'fixed') {
        const r = el('div', 'slider-row');
        const vTag = el('span', 'tag', `${u.bubble_duration_sec} сек`);
        const h = el('div', 'row'); h.append(el('span', 'muted', 'Длительность показа облачка'), vTag);
        const rng = el('input'); rng.type = 'range'; rng.min = '3'; rng.max = '30'; rng.value = String(u.bubble_duration_sec);
        rng.oninput = () => { u.bubble_duration_sec = Number(rng.value); vTag.textContent = `${rng.value} сек`; };
        r.append(h, rng); card.append(r);
      }

      const fRow = el('div', 'slider-row');
      const fTag = el('span', 'tag', `${u.font_scale}%`);
      const fH = el('div', 'row'); fH.append(el('span', 'muted', 'Масштаб шрифта'), fTag);
      const fRng = el('input'); fRng.type = 'range'; fRng.min = '85'; fRng.max = '130'; fRng.step = '5'; fRng.value = String(u.font_scale);
      fRng.oninput = () => { u.font_scale = Number(fRng.value); fTag.textContent = `${fRng.value}%`; applyUiSettings(); };
      fRow.append(fH, fRng);

      const oRow = el('div', 'slider-row');
      const oTag = el('span', 'tag', `${u.bubble_opacity}%`);
      const oH = el('div', 'row'); oH.append(el('span', 'muted', 'Непрозрачность облачков'), oTag);
      const oRng = el('input'); oRng.type = 'range'; oRng.min = '70'; oRng.max = '100'; oRng.step = '2'; oRng.value = String(u.bubble_opacity);
      oRng.oninput = () => { u.bubble_opacity = Number(oRng.value); oTag.textContent = `${oRng.value}%`; };
      oRow.append(oH, oRng);

      card.append(
        fRow,
        oRow,
        mkSelect('Позиция кнопки TownWhisper в игре', u.hud_position, [
          ['mid_left', 'Слева по центру'],
          ['top_left', 'Слева сверху'],
          ['bottom_left', 'Слева снизу'],
          ['top_right', 'Справа сверху'],
          ['hidden', 'Скрыть кнопку (только Ctrl+Shift+T)'],
        ], (v) => { u.hud_position = v; }),
        mkToggle('Показывать облако внутренних мыслей сима', u.show_thoughts, (v) => { u.show_thoughts = v; applyUiSettings(); })
      );
    }

    const saveUiBtn = el('button', 'btn', 'Сохранить настройки интерфейса');
    saveUiBtn.disabled = Boolean(state.studioReady && !state.uiLoaded);
    saveUiBtn.onclick = async () => {
      if (state.studioReady && !state.uiLoaded) return toast('Дождитесь загрузки настроек с сервера.');
      applyUiSettings();
      if (state.studioReady) {
        try { await api('/v1/studio/ui-settings', { body: u }); } catch (err) { toast(err.message); return; }
      }
      toast('Настройки интерфейса сохранены');
    };
    card.append(saveUiBtn);
    frag.append(card);
  } else if (state.settingsSubTab === 'llm') {
    const card = el('div', 'card');
    const stText = state.serverStatus === 'offline' ? 'Нет связи' : state.session ? 'Подключён к игре' : 'Сервер онлайн (ожидание игры)';
    card.append(
      el('h3', '', 'Сервер LLM и диагностика'),
      el('p', 'muted', `Состояние: ${stText}${state.lastCheckedAt ? ' · Проверено: ' + state.lastCheckedAt : ''}`)
    );
    const rtLoading = Boolean(state.studioReady && !state.runtime);
    if (rtLoading) card.append(el('p', 'muted', 'Загрузка текущих настроек с сервера...'));
    const mIn = el('input'); mIn.type = 'text'; mIn.value = rt.model || ''; mIn.oninput = () => { rt.model = mIn.value; };
    const mW = el('label', 'field', 'Основная модель (диалоги)'); mW.append(mIn);
    const fIn = el('input'); fIn.type = 'text'; fIn.value = rt.fast_model || ''; fIn.oninput = () => { rt.fast_model = fIn.value; };
    const fW = el('label', 'field', 'Фоновая модель (дневник, TownFeed)'); fW.append(fIn);
    card.append(mW, fW, mkToggle('Анти-слоп фильтр (без ИИ-клише)', rt.anti_slop, (v) => { rt.anti_slop = v; }));
    const row = el('div', 'row');
    const pingBtn = el('button', 'btn btn-ghost', 'Проверить связь');
    pingBtn.onclick = async () => {
      try {
        const res = await api('/v1/studio/ping', { method: 'POST' });
        toast(res.ok ? `LLM отвечает (${res.latency_ms} мс)` : `Ошибка: ${res.error}`);
      } catch (err) { toast(err.message); }
    };
    const saveBtn = el('button', 'btn', 'Применить');
    saveBtn.disabled = Boolean(state.studioReady && !state.runtime);
    saveBtn.onclick = async () => {
      if (state.studioReady && !state.runtime) return toast('Дождитесь загрузки настроек с сервера.');
      try {
        await api('/v1/studio/runtime', { body: { model: rt.model || undefined, fast_model: rt.fast_model, anti_slop: rt.anti_slop } });
        toast('Параметры LLM обновлены');
      } catch (err) { toast(err.message); }
    };
    row.append(pingBtn, saveBtn);
    card.append(row);
    frag.append(card);
  } else {
    const card = el('div', 'card');
    card.append(
      el('h3', '', 'Мир, автономность и интеграции'),
      mkToggle('Распространение слухов между симами', rt.gossip_enabled, (v) => { rt.gossip_enabled = v; }),
      mkToggle('Авто-рефлексии и дневник ИИ', rt.reflections_enabled, (v) => { rt.reflections_enabled = v; }),
      mkToggle('Интеграция WickedWhims (строго 18+, химия и приватность)', rt.wickedwhims_enabled, (v) => { rt.wickedwhims_enabled = v; })
    );
    const saveBtn = el('button', 'btn', 'Сохранить параметры мира');
    saveBtn.disabled = Boolean(state.studioReady && !state.runtime);
    saveBtn.onclick = async () => {
      if (state.studioReady && !state.runtime) return toast('Дождитесь загрузки настроек с сервера.');
      try {
        await api('/v1/studio/runtime', {
          body: { gossip_enabled: rt.gossip_enabled, reflections_enabled: rt.reflections_enabled, wickedwhims_enabled: rt.wickedwhims_enabled },
        });
        toast('Параметры мира сохранены');
      } catch (err) { toast(err.message); }
    };
    card.append(saveBtn);
    frag.append(card);
  }
  return frag;
}

/* ==================== DESKTOP LIVE INSPECTOR ==================== */
function renderInspector() {
  const c = activeContact();
  if (!c || !state.session) {
    $inspectorTitle.textContent = 'Ожидание игры';
    $inspectorBody.replaceChildren(
      el('p', 'muted', 'После подключения к The Sims 4 здесь отображается живое состояние выбранного сима, быстрая карта связей и переходы во все разделы.')
    );
    return;
  }
  $inspectorTitle.textContent = c.name;
  const frag = document.createDocumentFragment();
  const ctxCard = el('div', 'card');
  ctxCard.append(el('h3', '', 'Состояние прямо сейчас'));
  const tags = el('div', 'row-wrap');
  tags.append(el('span', 'tag accent', `Настроение: ${c.mood || 'fine'}`));
  if (c.location) tags.append(el('span', 'tag', c.location));
  if (c.weather) tags.append(el('span', 'tag', c.weather));
  if (c.current_activity) tags.append(el('span', 'tag ok', `Занят: ${c.current_activity}`));
  ctxCard.append(tags);
  if (c.traits?.length) ctxCard.append(el('p', 'muted', `Черты: ${c.traits.join(', ')}`));
  if (c.nearby?.length) ctxCard.append(el('p', 'muted', `Свидетели рядом: ${c.nearby.join(', ')}`));
  frag.append(ctxCard);

  if (state.screen !== 'tree') {
    const miniTree = el('div', 'card');
    miniTree.append(el('h3', '', 'Дерево связей'), renderTownMapSVG(state.session, 'all'));
    frag.append(miniTree);
  }
  $inspectorBody.replaceChildren(frag);
}

function render() {
  renderDock();
  let content;
  if (state.screen === 'home') content = renderHome();
  else if (state.screen === 'chats') content = renderChats();
  else if (state.screen === 'chat') content = renderChat();
  else if (state.screen === 'feed') content = renderFeed();
  else if (state.screen === 'tree') content = renderTreeScreen();
  else if (state.screen === 'sim') content = renderSimStudio();
  else if (state.screen === 'memory') content = renderMemory();
  else if (state.screen === 'coop') content = renderCoopScreen({ state, el, api, toast, render, startCoopSync, clearCoopSession });
  else content = renderSettings();
  $view.replaceChildren(content);
  renderInviteModal();
  renderInspector();
  updateDynamicIsland();
}

function renderInviteModal() {
  const existing = document.getElementById('tw-invite-modal');
  if (existing) existing.remove();
  if (!state.inviteModalOpen) return;
  const inv = (state.coopRoom?.invites || []).find(
    (i) => i.status === 'pending' && i.to_player_id === (state.coopMemberId || state.playerId)
  );
  if (!inv) {
    state.inviteModalOpen = false;
    return;
  }
  const backdrop = el('div', 'invite-sheet-backdrop');
  backdrop.id = 'tw-invite-modal';
  const modal = el('div', 'invite-sheet-modal');
  modal.append(
    el('p', 'eyebrow', 'Приглашение'),
    el('h3', '', inv.from_sim_name),
    el('p', 'muted', inv.note || inv.lot_name || inv.kind)
  );
  const actions = el('div', 'row');
  const sendResp = async (accept) => {
    if (state.inviteLocked) return;
    state.inviteLocked = true;
    try {
      await api(`/v1/coop/invite/${inv.invite_id}/respond`, {
        headers: state.coopMemberToken ? { 'X-Coop-Member-Token': state.coopMemberToken } : {},
        body: { room_id: state.coopRoom.room_id, accept },
      });
      state.inviteModalOpen = false;
      toast(accept ? 'Приглашение принято' : 'Приглашение отклонено');
      refreshCoop();
    } catch (err) { toast(err.message); } finally { state.inviteLocked = false; render(); }
  };
  const bAcc = el('button', 'btn btn-sm', 'Принять'); bAcc.onclick = () => sendResp(true);
  const bDec = el('button', 'btn btn-ghost btn-sm', 'Отклонить'); bDec.onclick = () => sendResp(false);
  const bLater = el('button', 'btn btn-ghost btn-sm', 'Позже'); bLater.onclick = () => { state.inviteModalOpen = false; render(); };
  actions.append(bAcc, bDec, bLater);
  modal.append(actions);
  backdrop.append(modal);
  $phoneShell?.append(backdrop);
}

function updateDynamicIsland() {
  if (!$island) return;
  const pendingInv = (state.coopRoom?.invites || []).find(
    (i) => i.status === 'pending' && i.to_player_id === (state.coopMemberId || state.playerId)
  );
  if (pendingInv) {
    $island.dataset.kind = 'invite';
    $island.textContent = `Приглашение от ${pendingInv.from_sim_name}`;
    $island.onclick = () => { state.inviteModalOpen = true; render(); };
    return;
  }
  if (state.serverStatus === 'offline') {
    $island.dataset.kind = 'error';
    $island.textContent = 'Нет связи с сервером · нажми для проверки';
    $island.onclick = () => pollState();
    return;
  }
  if (state.coopRoom) {
    $island.dataset.kind = 'ok';
    const onCount = (state.coopRoom.players || []).filter((p) => p.online).length;
    $island.textContent = `Кооп ${state.coopRoom.invite_code} · онлайн: ${onCount}`;
    $island.onclick = () => navigate('coop');
    return;
  }
  let draftCount = 0;
  for (const v of state.drafts.values()) if (String(v || '').trim()) draftCount++;
  if (draftCount > 0) {
    $island.dataset.kind = 'ok';
    $island.textContent = `Неотправленных черновиков: ${draftCount}`;
    $island.onclick = () => navigate('chats');
    return;
  }
  $island.dataset.kind = state.session ? 'ok' : '';
  $island.textContent = state.session ? `Активный сим: ${state.session.actor_name}` : 'Сервер онлайн · Ожидание The Sims 4';
  $island.onclick = () => navigate(state.session ? 'chats' : 'settings');
}

async function pollState() {
  try {
    const data = await api('/v1/phone/state');
    state.serverStatus = 'connected';
    state.lastCheckedAt = new Date().toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const prevStudioReady = state.studioReady;
    state.modelEnabled = Boolean(data.model_enabled);
    state.studioReady = Boolean(data.studio_ready);
    $llmPill.textContent = state.modelEnabled ? 'LLM OK' : 'DEV';
    $llmPill.className = `pill-mini ${state.modelEnabled ? 'ok' : 'warn'}`;

    const prevId = state.session?.session_id;
    state.session = data.session;
    $signal.classList.toggle('online', Boolean(state.session));
    const first = activeContact();
    $gameMeta.textContent = first?.game_time || '';

    if (state.studioReady && !prevStudioReady && state.screen === 'settings') {
      loadRuntimeAndUi();
    } else if (state.studioReady && !prevStudioReady && state.screen === 'coop') {
      refreshCoop();
    }

    if (state.session && state.session.session_id !== prevId) {
      state.selectedSimId = state.session.selected || state.session.contacts?.[0]?.sim_id || null;
      state.simStudio = null;
      state.lotAtmosphere = '';
      if (state.studioReady) {
        state.presets = await api('/v1/studio/presets').catch(() => state.presets);
        loadRuntimeAndUi();
      }
      loadMilestones();
      navigate(state.screen);
    } else if (!state.session && prevId) {
      render();
    } else {
      renderInspector();
    }
    updateDynamicIsland();
  } catch (_) {
    state.serverStatus = 'offline';
    $signal.classList.remove('online');
    updateDynamicIsland();
  }
}

function updateClock() {
  $clock.textContent = new Date().toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
}

// Respect URL hash deep-link on initial load (e.g. /phone#tree or /phone#coop)
const initialHash = location.hash.replace('#', '');
if (VALID_SCREENS.has(initialHash)) state.screen = initialHash;

updateClock();
render();
pollState();
setInterval(pollState, 1500);
setInterval(updateClock, 15000);
