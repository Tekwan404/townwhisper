/**
 * TownWhisper 1.3.1 — Production Co-op Multiplayer UI Module (`ui/phone/coop.js`).
 * Zero mock/demo data: backed 100% by `/v1/coop/*` REST endpoints on PostgreSQL.
 */

export function renderCoopScreen({ state, el, api, toast, render }) {
  const frag = document.createDocumentFragment();
  const s = state.session;
  const room = state.coopRoom;

  const headCard = el('div', 'hero-card');
  if (!room) {
    headCard.append(
      el('p', 'eyebrow', 'Совместная игра · TownWhisper 1.3.1'),
      el('h1', '', 'Общий город'),
      el('p', 'muted', 'Создайте комнату и передайте 6-значный код (TW-XXXX) второму игроку, подключённому к тому же серверу. TownFeed, слухи, онлайн-статус и IC/OOC чат синхронизируются автоматически.')
    );

    const nameIn = el('input');
    nameIn.type = 'text';
    nameIn.placeholder = 'Название комнаты (например: Наш Виллоу Крик)';
    const createBtn = el('button', 'btn', 'Создать комнату');
    createBtn.onclick = async () => {
      try {
        createBtn.disabled = true;
        const res = await api('/v1/coop/rooms', {
          body: {
            room_name: nameIn.value.trim() || 'Общий город',
            player_id: state.playerId,
            display_name: s?.actor_name || 'Игрок 1',
            shared_branch_id: s?.branch_id || undefined,
            active_sim_id: s?.actor_sim_id || '',
            active_sim_name: s?.actor_name || '',
          },
        });
        state.coopRoom = await api(`/v1/coop/state?room_id=${res.room_id}`);
        localStorage.setItem('tw_coop_room_id', res.room_id);
        toast(`Комната создана · Код: ${res.invite_code}`);
        render();
      } catch (err) {
        toast(err.message);
      } finally {
        createBtn.disabled = false;
      }
    };

    const joinRow = el('div', 'row');
    const codeIn = el('input');
    codeIn.type = 'text';
    codeIn.placeholder = 'Код комнаты (TW-XXXX)';
    const joinBtn = el('button', 'btn btn-ghost', 'Войти');
    joinBtn.onclick = async () => {
      const code = codeIn.value.trim().toUpperCase();
      if (code.length < 4) return;
      try {
        joinBtn.disabled = true;
        const res = await api('/v1/coop/rooms/join', {
          body: {
            invite_code: code,
            player_id: state.playerId,
            display_name: s?.actor_name || 'Игрок 2',
            active_sim_id: s?.actor_sim_id || '',
            active_sim_name: s?.actor_name || '',
          },
        });
        state.coopRoom = await api(`/v1/coop/state?room_id=${res.room_id}`);
        localStorage.setItem('tw_coop_room_id', res.room_id);
        toast(`Подключено к комнате «${res.room_name}»`);
        render();
      } catch (err) {
        toast(err.message);
      } finally {
        joinBtn.disabled = false;
      }
    };
    joinRow.append(codeIn, joinBtn);
    headCard.append(nameIn, createBtn, joinRow);
    frag.append(headCard);
    return frag;
  }

  // Active Room Header
  const topRow = el('div', 'row');
  topRow.append(el('span', 'eyebrow', 'Комната активна'), el('span', 'coop-code', room.invite_code));
  const leaveBtn = el('button', 'btn btn-ghost btn-sm', 'Выйти');
  leaveBtn.onclick = () => {
    state.coopRoom = null;
    localStorage.removeItem('tw_coop_room_id');
    render();
  };
  headCard.append(topRow, el('h1', '', room.room_name), el('p', 'muted', 'TownFeed и слухи города синхронизируются по общей ветке сейва.'), leaveBtn);
  frag.append(headCard);

  // Players list
  const pCard = el('div', 'card');
  pCard.append(el('h3', '', `Игроки в городе (${room.players.length})`));
  for (const p of room.players) {
    const row = el('div', 'coop-player');
    row.append(el('span', `online-dot ${p.online ? 'on' : ''}`));
    const info = el('div'); info.style.flex = '1';
    info.append(
      el('strong', '', p.active_sim_name || p.display_name),
      el('p', 'muted', `${p.display_name} · ${p.current_lot || 'В городе'} · ${p.mood}`)
    );
    row.append(info);
    if (p.player_id !== state.playerId) {
      const invBtn = el('button', 'btn btn-ghost btn-sm', 'Позвать');
      invBtn.onclick = async () => {
        try {
          await api('/v1/coop/invite', {
            body: {
              room_id: room.room_id, from_player_id: state.playerId,
              from_sim_name: s?.actor_name || 'Игрок', to_player_id: p.player_id,
              kind: 'visit', note: 'Заходи в гости!',
            },
          });
          toast(`Приглашение отправлено ${p.display_name}`);
        } catch (err) { toast(err.message); }
      };
      row.append(invBtn);
    }
    pCard.append(row);
  }
  frag.append(pCard);

  // Pending Invites
  const pendingInvites = (room.invites || []).filter((i) => i.status === 'pending');
  if (pendingInvites.length) {
    const iCard = el('div', 'card');
    iCard.append(el('h3', '', 'Приглашения от игроков'));
    for (const inv of pendingInvites) {
      const r = el('div', 'row');
      r.append(el('span', '', `${inv.from_sim_name}: ${inv.note || inv.lot_name}`));
      const acc = el('button', 'btn btn-sm', 'Принять');
      acc.onclick = async () => {
        try {
          await api(`/v1/coop/invite/${inv.invite_id}/respond`, { body: { room_id: room.room_id, accept: true } });
          state.coopRoom = await api(`/v1/coop/state?room_id=${room.room_id}`);
          toast('Приглашение принято');
          render();
        } catch (err) { toast(err.message); }
      };
      r.append(acc);
      iCard.append(r);
    }
    frag.append(iCard);
  }

  // IC / OOC Room Chat
  const chatCard = el('div', 'card');
  const modeRow = el('div', 'row');
  modeRow.append(el('h3', '', 'Общий чат (IC / OOC)'));
  const modeBtn = el('button', 'btn btn-ghost btn-sm', state.coopMode === 'ooc' ? 'OOC (игрок)' : 'IC (от сима)');
  modeBtn.onclick = () => { state.coopMode = state.coopMode === 'ooc' ? 'ic' : 'ooc'; render(); };
  modeRow.append(modeBtn);
  chatCard.append(modeRow);

  for (const m of room.messages || []) {
    const line = el('div', 'feed-comment');
    const label = m.mode === 'ic' ? `${m.sim_name || m.sender_name}` : m.mode === 'ooc' ? `[OOC] ${m.sender_name}` : '•';
    line.append(el('strong', '', label + ':'), document.createTextNode(' ' + m.body));
    chatCard.append(line);
  }

  const sendRow = el('div', 'row');
  const msgIn = el('input');
  msgIn.type = 'text';
  msgIn.placeholder = state.coopMode === 'ooc' ? 'Написать игроку (OOC)...' : 'Сказать от лица сима (IC)...';
  const sendBtn = el('button', 'btn btn-sm', 'Отправить');
  sendBtn.onclick = async () => {
    const body = msgIn.value.trim();
    if (!body) return;
    try {
      await api('/v1/coop/message', {
        body: {
          room_id: room.room_id, sender_player_id: state.playerId,
          sender_name: s?.actor_name || 'Игрок', sim_name: s?.actor_name || '',
          mode: state.coopMode, body,
        },
      });
      state.coopRoom = await api(`/v1/coop/state?room_id=${room.room_id}`);
      msgIn.value = '';
      render();
    } catch (err) { toast(err.message); }
  };
  sendRow.append(msgIn, sendBtn);
  chatCard.append(sendRow);
  frag.append(chatCard);
  return frag;
}
