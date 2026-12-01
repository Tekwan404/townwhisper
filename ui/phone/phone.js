import {createSpeechPresenter} from './speech.js';

const view = document.querySelector('#view');
const dock = document.querySelector('#dock');
const token = document.querySelector('meta[name=townwhisper-token]').content;
const clock = document.querySelector('#clock');
const signal = document.querySelector('#signal');
const speech = createSpeechPresenter(document.querySelector('#speech-layer'));
const threads = new Map();
const recordedThreads = new Map();
const historyLoading = new Set();
const drafts = new Map();
const operations = new Map();
let session = null;
let screen = 'home';
let selected = null;
let modelEnabled = false;
let pending = null;
let notice = '';

function node(tag, className = '', text = '') {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text) el.textContent = text;
  return el;
}

function icon(name) {
  const source = document.querySelector('#icons').content.firstElementChild;
  const svg = source.cloneNode(false);
  svg.append(source.querySelector(`[data-icon="${name}"]`).cloneNode(true));
  svg.setAttribute('aria-hidden', 'true');
  const wrap = node('span', 'icon');
  wrap.append(svg);
  return wrap;
}

function action(label, symbol, handler, className = '') {
  const button = node('button', className);
  button.type = 'button';
  button.setAttribute('aria-label', label);
  button.title = label;
  button.onclick = handler;
  button.append(icon(symbol));
  return button;
}

const apps = [
  ['contacts', 'Контакты', 'contacts'],
  ['conversations', 'Переписки', 'chat'],
  ['settings', 'Настройки', 'settings'],
];

function navigate(next) {
  screen = next;
  notice = '';
  render();
}

function renderDock() {
  const entries = [['home', 'Домой', 'home'], ...apps];
  dock.replaceChildren(...entries.map(([key, name, symbol]) =>
    action(name, symbol, () => navigate(key), key === screen || (screen === 'chat' && key === 'conversations') ? 'active' : '')
  ));
}

function heading(title, subtitle, back = 'home') {
  const section = node('header', 'heading');
  const copy = node('div');
  copy.append(node('h1', '', title));
  if (subtitle) copy.append(node('p', '', subtitle));
  section.append(action('Назад', 'arrow', () => navigate(back)), copy);
  return section;
}

function renderHome() {
  const hero = node('section', 'hero');
  hero.append(
    icon('leaf'),
    node('h1', '', 'Townwhisper'),
    node('p', '', session ? `Телефон сима ${session.actor_name}` : 'Открой Townwhisper в The Sims 4 для подключения.'),
  );
  const grid = node('div', 'apps');
  for (const [key, name, symbol] of apps) {
    const tile = action(name, symbol, () => navigate(key), 'app-tile');
    tile.append(node('span', '', name));
    grid.append(tile);
  }
  view.append(hero, node('h2', '', 'Приложения'), grid);
}

function relation(contact) {
  const score = num => `${num > 0 ? '+' : ''}${Math.round(num)}`;
  return `Дружба ${score(contact.friendship)} · Романтика ${score(contact.romance)}`;
}

function openChat(id) {
  selected = id;
  navigate('chat');
  loadHistory(id);
}

function renderContacts(conversations = false) {
  view.append(heading(conversations ? 'Переписки' : 'Контакты', session?.actor_name));
  if (!session) {
    view.append(node('p', 'empty', 'Открой контакты Townwhisper через телефон сима или начни разговор в круговом меню.'));
    return;
  }
  const contacts = session.contacts.filter(contact => !conversations ||
    threads.has(contact.sim_id) || recordedThreads.get(contact.sim_id)?.length);
  if (!contacts.length) {
    view.append(node('p', 'empty', conversations ? 'Начни переписку через контакты.' : 'У этого сима пока нет знакомых.'));
    return;
  }
  for (const contact of contacts) {
    const item = node('button', 'contact');
    item.type = 'button';
    item.onclick = () => openChat(contact.sim_id);
    const initial = contact.name.split(/\s+/).slice(0, 2).map(part => part[0]).join('').toUpperCase();
    const copy = node('div');
    copy.append(node('strong', '', contact.name), node('small', '', relation(contact)));
    item.append(node('span', 'avatar', initial), copy);
    view.append(item);
  }
}

function renderChat() {
  const contact = session?.contacts.find(candidate => candidate.sim_id === selected);
  if (!contact) {
    renderContacts();
    return;
  }
  const panel = node('section', 'chat');
  const thread = node('div', 'thread');
  thread.setAttribute('role', 'log');
  const messages = [...(recordedThreads.get(selected) || []), ...(threads.get(selected) || [])];
  if (!messages.length) thread.append(node('p', 'empty', 'Напиши первое сообщение.'));
  for (const item of messages) thread.append(node('p', `bubble${item.me ? ' me' : ''}`, item.text));
  const controls = node('div');
  const form = node('form', 'composer');
  const field = node('textarea');
  field.name = 'message';
  field.placeholder = 'Написать сообщение…';
  field.setAttribute('aria-label', 'Сообщение');
  field.maxLength = 240;
  field.rows = 2;
  field.value = drafts.get(selected) || '';
  const send = action('Отправить', 'send');
  send.type = 'submit';
  send.disabled = Boolean(pending) || historyLoading.has(contact.sim_id) || !field.value.trim();
  field.addEventListener('input', () => {
    drafts.set(contact.sim_id, field.value);
    send.disabled = Boolean(pending) || historyLoading.has(contact.sim_id) || !field.value.trim();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    sendMessage(contact.sim_id, field.value.trim());
  });
  field.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && !send.disabled) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  form.append(field, send);
  controls.append(form, node('p', 'notice', notice || (pending ? 'Ожидаем ответ…' : '')));
  panel.append(heading(contact.name, relation(contact), 'contacts'), thread, controls);
  view.append(panel);
  thread.scrollTop = thread.scrollHeight;
}

function render() {
  view.replaceChildren();
  renderDock();
  if (screen === 'home') renderHome();
  if (screen === 'contacts' || screen === 'conversations') renderContacts(screen === 'conversations');
  if (screen === 'chat') renderChat();
  if (screen === 'settings') {
    view.append(heading('Настройки', session?.actor_name));
    view.append(node('p', 'empty', modelEnabled ? 'Режим ответов: подключена модель.' : 'Режим ответов: локальные реплики.'));
  }
}

async function request(path, data) {
  const response = await fetch(path, {
    method: data ? 'POST' : 'GET',
    headers: {'X-Townwhisper-Token': token, ...(data ? {'Content-Type': 'application/json'} : {})},
    body: data ? JSON.stringify(data) : undefined,
    cache: 'no-store',
  });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

async function loadHistory(id) {
  const scope = session?.session_id;
  if (!scope || recordedThreads.has(id)) return;
  recordedThreads.set(id, []);
  historyLoading.add(id);
  if (screen === 'chat' && selected === id) render();
  const query = new URLSearchParams({session_id: scope, sim_id: id});
  try {
    const history = await request('/v1/phone/history?' + query);
    if (session?.session_id !== scope) return;
    recordedThreads.set(id, history.turns.slice().reverse().flatMap(turn => [
      {me: true, text: turn.player_message}, {me: false, text: turn.recipient_reply},
    ]));
  } catch {
    if (session?.session_id === scope) recordedThreads.delete(id);
  } finally {
    if (session?.session_id === scope) {
      historyLoading.delete(id);
      if (screen === 'chat' && selected === id) {
        const fieldWasFocused = document.activeElement?.tagName === 'TEXTAREA';
        render();
        if (fieldWasFocused) view.querySelector('textarea').focus();
      }
    }
  }
}

async function sendMessage(id, text) {
  if (!session || pending || historyLoading.has(id) || !text) return;
  const current = session.session_id;
  const contact = session.contacts.find(candidate => candidate.sim_id === id);
  if (!contact) return;
  const bubble = speech.begin(contact.name);
  const saved = operations.get(id);
  const operation = saved?.prompt === text
    ? saved : {session_id: current, sim_id: id, operation_id: crypto.randomUUID(), prompt: text};
  operations.set(id, operation);
  pending = operation;
  notice = '';
  render();
  try {
    const answer = await request('/v1/phone/message', operation);
    if (session?.session_id !== current) return;
    speech.show(bubble, answer.reply, answer.emotion);
    const messages = threads.get(id) || [];
    messages.push({me: true, text}, {me: false, text: answer.reply});
    threads.set(id, messages);
    operations.delete(id);
    if (drafts.get(id)?.trim() === text) drafts.delete(id);
  } catch (error) {
    if (session?.session_id === current) speech.clear();
    if (session?.session_id === current) notice = error.message === '409'
      ? 'Разговор прервался. Открой Townwhisper в игре заново.'
      : 'Ответ не пришёл. Текст сообщения сохранён в поле.';
  } finally {
    if (pending === operation) pending = null;
    render();
    if (session?.session_id === current && screen === 'chat' && selected === id) view.querySelector('textarea').focus();
  }
}

async function update() {
  try {
    const result = await request('/v1/phone/state');
    modelEnabled = result.model_enabled;
    if (result.session?.session_id !== session?.session_id) {
      speech.clear();
      session = result.session;
      threads.clear();
      recordedThreads.clear();
      historyLoading.clear();
      drafts.clear();
      operations.clear();
      pending = null;
      selected = session?.selected || null;
      navigate(selected ? 'chat' : 'home');
      if (selected) loadHistory(selected);
    }
    signal.classList.toggle('online', Boolean(session));
    signal.title = session ? 'Игра подключена' : 'Ожидание игры';
  } catch {
    signal.classList.remove('online');
    signal.title = 'Локальный сервис недоступен';
  } finally {
    setTimeout(update, 1250);
  }
}

function tick() {
  clock.textContent = new Date().toLocaleTimeString('ru-RU', {hour: '2-digit', minute: '2-digit'});
}
tick();
setInterval(tick, 15000);
render();
update();
