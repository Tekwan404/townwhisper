const expressions = {
  joy: ['Радость', 'M9 14q3 4 6 0M9 9h.01M15 9h.01'],
  sadness: ['Грусть', 'M9 16q3-4 6 0M9 10h.01m6 0h.01m3 2-1 2'],
  anger: ['Злость', 'm8 8 3 2m5-2-3 2m-4 6q3-4 6 0'],
  flirt: ['Флирт', 'M12 17 7 12c-3-4 3-6 5-2 2-4 8-2 5 2Z'],
  embarrassment: ['Смущение', 'M9 9h.01m6 0h.01m-4 6q1 1 2 0m-6-2 1 1m8-1 1 1'],
  fear: ['Страх', 'm8 9 2-1m4 0 2 1m-6 7v-2a2 2 0 0 1 4 0v2Z'],
  boredom: ['Скука', 'M8 10h3m2 0h3m-6 5h4'],
  surprise: ['Удивление', 'M9 9h.01m6 0h.01m-4 6a1 2 0 1 0 2 0 1 2 0 1 0-2 0'],
  neutral: ['Нейтрально', 'M9 9h.01M15 9h.01M10 15h4'],
};

function node(doc, tag, className, text) {
  const element = doc.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

function emotionIcon(doc, emotion) {
  const [title, drawing] = expressions[emotion];
  const namespace = 'http://www.w3.org/2000/svg';
  const icon = doc.createElementNS(namespace, 'svg');
  icon.setAttribute('viewBox', '0 0 24 24');
  icon.setAttribute('role', 'img');
  icon.setAttribute('aria-label', title);
  const face = doc.createElementNS(namespace, 'circle');
  face.setAttribute('cx', '12');
  face.setAttribute('cy', '12');
  face.setAttribute('r', '9');
  const strokes = doc.createElementNS(namespace, 'path');
  strokes.setAttribute('d', drawing);
  icon.append(face, strokes);
  return icon;
}

export function createSpeechPresenter(inline) {
  let window = null;
  let generation = 0;
  let closeTimer;
  let current = null;

  function render() {
    const root = window && !window.closed ? window.document.body : inline;
    root.replaceChildren();
    if (!current) return;
    const doc = root.ownerDocument;
    const key = Object.hasOwn(expressions, current.emotion) ? current.emotion : 'neutral';
    const bubble = node(doc, 'article', 'speech-bubble');
    bubble.dataset.emotion = key;
    bubble.setAttribute('role', 'status');
    const heading = node(doc, 'header', 'speech-heading');
    heading.append(emotionIcon(doc, key), node(doc, 'strong', '', current.speaker));
    const content = node(doc, 'p', 'speech-text', current.text);
    if (!current.text) {
      content.classList.add('speech-typing');
      content.setAttribute('aria-label', 'Печатает');
      for (let i = 0; i < 3; i++) content.append(node(doc, 'span'));
    }
    bubble.append(heading, content);
    root.append(bubble);
  }

  function clear() {
    generation += 1;
    clearTimeout(closeTimer);
    current = null;
    inline.replaceChildren();
    if (window && !window.closed) window.close();
    window = null;
  }

  function begin(speaker) {
    clear();
    const ticket = generation;
    current = {speaker, text: ''};
    render();
    const browser = globalThis.documentPictureInPicture;
    if (!browser) return ticket;
    browser.requestWindow({width: 425, height: 245}).then(surface => {
      if (ticket !== generation || !current) {
        surface.close();
        return;
      }
      window = surface;
      const style = surface.document.createElement('link');
      style.rel = 'stylesheet';
      style.href = new URL('/phone/assets/speech.css', location.href).href;
      surface.document.head.append(style);
      surface.document.title = 'Townwhisper';
      surface.document.body.className = 'speech-window';
      surface.addEventListener('pagehide', () => {
        if (window !== surface) return;
        window = null;
        if (ticket === generation) render();
      }, {once: true});
      inline.replaceChildren();
      render();
    }).catch(() => { /* Keep the same bubble in the companion when PiP is unavailable. */ });
    return ticket;
  }

  function show(ticket, text, emotion) {
    if (ticket !== generation || !current) return;
    current = {...current, text, emotion};
    render();
    const lifetime = Math.min(24000, Math.max(8500, 6200 + text.length * 52));
    closeTimer = setTimeout(clear, lifetime);
  }

  return {begin, show, clear};
}
