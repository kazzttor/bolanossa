/*!
 * Bola Nossa - camada interativa (v1.1.0)
 *
 * Fornece, sem dependencias:
 *  - Tabelas de classificacao com visoes: Tabela, Turno, Returno, Ultimos 10 jogos (quando aplicavel)
 *  - Simulador de resultados para fases de pontos corridos / grupos
 *  - Chaveamento com agregado e simulador para fases eliminatórias
 *  - Placeholders para fases eliminatórias ainda nao realizadas
 *
 * Consome window.BN_DATA = { fases: [ { idx, tipo, rodadas, ida_e_volta,
 *   zonas:[{nome,pos_inicio,pos_fim,cor}], grupos:[{nome,times:[...],jogos:[...]}],
 *   mata_mata:{chave:[jogo,...]}, placeholders:[{nome,ida_e_volta}] } ] }
 */
(function () {
  'use strict';

  var DATA = window.BN_DATA || { fases: [] };
  var FASE_BY_IDX = {};
  (DATA.fases || []).forEach(function (f) { FASE_BY_IDX[f.idx] = f; });

  var overrides = {};   // idJogo -> { m: gm, v: gv }
  var views = {};       // faseIdx -> 'geral' | 'turno' | 'returno' | 'ultimos10'
  var simOn = {};       // faseIdx -> bool
  var gameFase = {};    // idJogo -> faseIdx (para ignorar simulacao desligada)

  function mapGames() {
    (DATA.fases || []).forEach(function (f) {
      (f.grupos || []).forEach(function (g) {
        (g.jogos || []).forEach(function (j) { gameFase[j.id] = String(f.idx); });
      });
      Object.keys(f.mata_mata || {}).forEach(function (chave) {
        (f.mata_mata[chave] || []).forEach(function (j) { gameFase[j.id] = String(f.idx); });
      });
    });
  }
  mapGames();

  // ------------------------------------------------------------------ //
  // Utilitarios
  // ------------------------------------------------------------------ //
  function esc(v) {
    if (v === null || v === undefined) return '';
    return String(v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function intOrNull(v) {
    if (v === null || v === undefined || v === '') return null;
    var n = Number(v);
    return isNaN(n) ? null : n;
  }

  function fmtNum(v) {
    return (v === null || v === undefined || v === '') ? '-' : String(v);
  }

  function injectStyle() {
    if (document.getElementById('bn-app-style')) return;
    var css = '' +
      ':root{--bn-bg:#fff;--bn-bg2:#f5f7fa;--bn-head:#eef2f7;--bn-text:#1c1e21;--bn-muted:#65676b;--bn-border:#e4e6eb;--bn-accent:#1877f2;--bn-win:#2e7d32;--bn-loss:#c62828;--bn-draw:#98a2ad;--bn-input:#fff;}' +
      'body.dark-mode,body.modo-noturno{--bn-bg:#161b22;--bn-bg2:#1b2230;--bn-head:#222b38;--bn-text:#e6edf3;--bn-muted:#9aa7b4;--bn-border:#30363d;--bn-accent:#58a6ff;--bn-win:#56d364;--bn-loss:#f85149;--bn-draw:#8b949e;--bn-input:#0d1117;}' +
      '.bn-controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 12px 0;}' +
      '.bn-btn{background:var(--bn-bg);color:var(--bn-text);border:1px solid var(--bn-border);border-radius:999px;padding:6px 14px;font-size:.85rem;font-weight:600;cursor:pointer;transition:.15s;}' +
      '.bn-btn:hover{border-color:var(--bn-accent);color:var(--bn-accent);}' +
      '.bn-btn.active{background:var(--bn-accent);border-color:var(--bn-accent);color:#fff;}' +
      '.bn-toggle{display:inline-flex;align-items:center;gap:6px;font-size:.85rem;font-weight:600;color:var(--bn-text);background:var(--bn-bg2);border:1px dashed var(--bn-border);border-radius:999px;padding:6px 12px;cursor:pointer;}' +
      '.bn-reset{margin-left:auto;background:transparent;color:var(--bn-muted);border:1px solid var(--bn-border);border-radius:999px;padding:6px 12px;font-size:.8rem;cursor:pointer;}' +
      '.bn-reset:hover{color:var(--bn-loss);border-color:var(--bn-loss);}' +
      '.bn-table{width:100%;border-collapse:collapse;font-size:.88rem;background:var(--bn-bg);color:var(--bn-text);}' +
      '.bn-table th{background:var(--bn-head);color:var(--bn-muted);text-transform:uppercase;font-size:.7rem;letter-spacing:.03em;padding:9px 6px;border-bottom:2px solid var(--bn-border);text-align:center;white-space:nowrap;}' +
      '.bn-table td{padding:8px 6px;border-bottom:1px solid var(--bn-border);text-align:center;white-space:nowrap;}' +
      '.bn-table td.bn-pos{font-weight:800;font-size:1rem;width:44px;}' +
      '.bn-table td.bn-team{text-align:left;font-weight:600;min-width:150px;white-space:normal;}' +
      '.bn-table td.bn-pts{font-weight:800;color:var(--bn-accent);background:rgba(24,119,242,.06);}' +
      '.bn-table td.bn-sg,.bn-table td.bn-v{font-weight:700;}' +
      '.bn-table tbody tr:hover{background:var(--bn-bg2);}' +
      '.bn-zone{box-shadow:inset 4px 0 0 var(--bn-zone,transparent);}' +
      '.bn-var{font-size:.68rem;margin-left:4px;}' +
      '.bn-up{color:var(--bn-win);}.bn-down{color:var(--bn-loss);}.bn-eq{color:var(--bn-draw);}' +
      '.bn-badge{font-size:.9em;margin-left:4px;}' +
      '.bn-form{display:inline-flex;gap:2px;justify-content:center;}' +
      '.bn-dot{width:17px;height:17px;line-height:17px;border-radius:50%;color:#fff;font-size:10px;font-weight:800;text-align:center;display:inline-block;}' +
      '.bn-dot.V{background:var(--bn-win);}.bn-dot.E{background:var(--bn-draw);}.bn-dot.D{background:var(--bn-loss);}' +
      '.bn-sim-input{display:none;width:42px;padding:3px 4px;text-align:center;border:1px solid var(--bn-accent);border-radius:5px;background:var(--bn-input);color:var(--bn-text);font-weight:700;font-size:.9rem;}' +
      '.bn-slot.bn-sim-on .bn-sim-input{display:inline-block;}' +
      '.bn-slot .bn-sim-sep{display:none;margin:0 4px;color:var(--bn-muted);}' +
      '.bn-slot.bn-sim-on .bn-sim-sep{display:inline;}' +
      '.bn-slot .bn-sim-hint{font-size:.7rem;color:var(--bn-muted);}' +
      '.bn-slot.bn-sim-on .bn-sim-hint{display:none;}' +
      '.bn-sim-note{font-size:.72rem;color:var(--bn-muted);margin:2px 0 8px;}' +
      '.bn-mm-grid{display:flex;flex-wrap:wrap;gap:18px;justify-content:center;}' +
      '.bn-mm-chave{background:var(--bn-bg);border:1px solid var(--bn-border);border-radius:10px;min-width:260px;max-width:360px;flex:1 1 260px;overflow:hidden;}' +
      '.bn-mm-header{background:var(--bn-bg2);padding:10px;font-weight:700;text-align:center;font-size:.85rem;border-bottom:1px solid var(--bn-border);color:var(--bn-text);}' +
      '.bn-mm-leg{display:flex;align-items:center;gap:8px;padding:8px 10px;border-bottom:1px dashed var(--bn-border);font-size:.85rem;}' +
      '.bn-mm-leg:last-of-type{border-bottom:none;}' +
      '.bn-mm-team{flex:1;color:var(--bn-text);}' +
      '.bn-mm-team.bn-visitante{text-align:right;}' +
      '.bn-mm-team.bn-win{color:var(--bn-win);font-weight:800;}' +
      '.bn-mm-team.bn-lose{color:var(--bn-muted);opacity:.7;}' +
      '.bn-mm-score{font-weight:800;color:var(--bn-text);white-space:nowrap;}' +
      '.bn-mm-meta{text-align:center;font-size:.7rem;color:var(--bn-muted);padding:2px 0 6px;}' +
      '.bn-mm-agg{background:var(--bn-bg2);border-top:1px solid var(--bn-border);padding:8px 10px;font-size:.78rem;text-align:center;color:var(--bn-muted);}' +
      '.bn-mm-agg strong{color:var(--bn-text);}' +
      '.bn-mm-placeholder .bn-mm-leg{color:var(--bn-muted);font-style:italic;justify-content:center;}' +
      '.bn-empty{padding:18px;text-align:center;color:var(--bn-muted);border:1px dashed var(--bn-border);border-radius:10px;font-size:.85rem;}' +
      '' +
      '@media (max-width:720px){.bn-table td:nth-child(12),.bn-table th:nth-child(12),.bn-table td:nth-child(13),.bn-table th:nth-child(13),.bn-table td:nth-child(14),.bn-table th:nth-child(14){display:none;}.bn-table td.bn-team{min-width:110px;}}';
    var s = document.createElement('style');
    s.id = 'bn-app-style';
    s.textContent = css;
    document.head.appendChild(s);
  }

  // ------------------------------------------------------------------ //
  // Classificacao
  // ------------------------------------------------------------------ //
  function baseStats(t) {
    return {
      id: t.id, apelido: t.apelido, proj: t.proj, seq: t.seq, hist: t.hist,
      campeao: !!t.campeao, selo: t.selo || '', selo_cor: t.selo_cor || '',
      selo_titulo: t.selo_titulo || '', basePos: t._basePos,
      pts: 0, j: 0, v: 0, e: 0, d: 0, gp: 0, gc: 0, sg: 0, aprov: 0,
      res: [], pos: 0, varPos: 0, zona: null
    };
  }

  function getScore(j) {
    var ov = overrides[j.id];
    var ligado = !!simOn[gameFase[j.id]];
    if (ligado && ov && ov.m !== null && ov.v !== null) {
      return { m: ov.m, v: ov.v };
    }
    if (j.realizado) {
      var m = intOrNull(j.gm), v = intOrNull(j.gv);
      if (m !== null && v !== null) return { m: m, v: v };
    }
    return null;
  }

  function hasScore(j) { return getScore(j) !== null; }

  function gameOrder(a, b) {
    var ra = intOrNull(a.rodada) || 0, rb = intOrNull(b.rodada) || 0;
    if (ra !== rb) return ra - rb;
    var da = a.data || '', db = b.data || '';
    if (da !== db) return da < db ? -1 : 1;
    return (intOrNull(a.id) || 0) - (intOrNull(b.id) || 0);
  }

  function zoneFor(fase, pos) {
    var zs = fase.zonas || [];
    for (var i = 0; i < zs.length; i++) {
      var z = zs[i];
      var ini = intOrNull(z.pos_inicio), fim = intOrNull(z.pos_fim);
      if (ini !== null && fim !== null && pos >= ini && pos <= fim) return z;
    }
    return null;
  }

  function computeTable(fase, grupo) {
    var key = String(fase.idx);
    var view = views[key] || 'geral';
    var times = {};
    var timesList = grupo.times || [];
    timesList.forEach(function (t, i) {
      t._basePos = t._basePos !== undefined ? t._basePos : (i + 1);
      times[t.id] = baseStats(t);
    });

    var games = (grupo.jogos || []).slice();
    games.forEach(function (j) {
      [j.idm, j.idv].forEach(function (id) {
        if (id !== null && id !== undefined && !times[id]) {
          times[id] = baseStats({ id: id, apelido: 'Equipe ' + id, _basePos: 0 });
        }
      });
    });

    var rodadas = intOrNull(fase.rodadas) || 0;
    var half = rodadas > 1 ? Math.ceil(rodadas / 2) : 0;
    var played = games.filter(hasScore);
    var pending = games.filter(function (j) { return !hasScore(j); });
    var maxRound = played.reduce(function (m, j) { return Math.max(m, intOrNull(j.rodada) || 0); }, 0);
    var returnoStarted = half > 0 && maxRound > half;
    var hasPending = pending.length > 0;
    var showUltimos10 = rodadas > 10 && maxRound > 10;
    var rodadasView = rodadas;

    if (view === 'turno') {
      games = games.filter(function (j) { return (intOrNull(j.rodada) || 0) <= half; });
      rodadasView = half;
    } else if (view === 'returno') {
      games = games.filter(function (j) { return (intOrNull(j.rodada) || 0) > half; });
      rodadasView = Math.max(0, rodadas - half);
    } else if (view === 'ultimos10') {
      rodadasView = 0;
      var byTeam = {};
      played.slice().sort(gameOrder).forEach(function (j) {
        if (j.idm !== null && j.idm !== undefined) (byTeam[j.idm] = byTeam[j.idm] || []).push(j);
        if (j.idv !== null && j.idv !== undefined) (byTeam[j.idv] = byTeam[j.idv] || []).push(j);
      });
      var keep = {};
      Object.keys(byTeam).forEach(function (id) {
        byTeam[id].slice(-10).forEach(function (j) { keep[j.id] = true; });
      });
      games = games.filter(function (j) { return keep[j.id]; });
    }

    games.forEach(function (j) {
      var s = getScore(j);
      if (!s) return;
      var a = times[j.idm], b = times[j.idv];
      if (!a || !b) return;
      a.j++; b.j++;
      a.gp += s.m; a.gc += s.v;
      b.gp += s.v; b.gc += s.m;
      if (s.m > s.v) { a.v++; b.d++; a.pts += 3; a.res.push('V'); b.res.push('D'); }
      else if (s.m < s.v) { b.v++; a.d++; b.pts += 3; b.res.push('V'); a.res.push('D'); }
      else { a.e++; b.e++; a.pts++; b.pts++; a.res.push('E'); b.res.push('E'); }
    });

    var rows = Object.keys(times).map(function (id) {
      var t = times[id];
      t.sg = t.gp - t.gc;
      t.aprov = t.j ? Math.round((t.pts / (t.j * 3)) * 100) : 0;
      var restantes = rodadasView > 0 ? Math.max(0, rodadasView - t.j) : 0;
      t.ptMax = t.pts + restantes * 3;
      if (!t.hist) t.hist = t.res.slice(-5).join('');
      // sequencia: vitorias (+) ou derrotas (-) consecutivas no fim
      var seq = 0;
      for (var i = t.res.length - 1; i >= 0; i--) {
        var r = t.res[i];
        if (r === 'V') { if (seq < 0) break; seq++; }
        else if (r === 'D') { if (seq > 0) break; seq--; }
        else break;
      }
      t.seqCalc = seq;
      return t;
    });

    rows.sort(function (a, b) {
      if (b.pts !== a.pts) return b.pts - a.pts;
      if (b.v !== a.v) return b.v - a.v;
      if (b.sg !== a.sg) return b.sg - a.sg;
      if (b.gp !== a.gp) return b.gp - a.gp;
      return String(a.apelido).localeCompare(String(b.apelido), 'pt-BR');
    });

    rows.forEach(function (t, i) {
      t.pos = i + 1;
      t.varPos = t.basePos ? (t.basePos - t.pos) : 0;
      t.zona = zoneFor(fase, t.pos);
    });

    return { rows: rows, returnoStarted: returnoStarted, half: half, maxRound: maxRound, view: view, hasPending: hasPending, showUltimos10: showUltimos10 };
  }

  function formHtml(hist) {
    var out = '';
    String(hist || '').toUpperCase().slice(-5).split('').forEach(function (c) {
      if (c === 'V' || c === 'E' || c === 'D') out += '<span class="bn-dot ' + c + '">' + c + '</span>';
    });
    return out ? '<span class="bn-form">' + out + '</span>' : '<span style="color:var(--bn-muted)">-</span>';
  }

  function tableHtml(fase, rows) {
    var h = '<table class="bn-table"><thead><tr>' +
      '<th>#</th><th style="text-align:left">Equipe</th><th>Pts</th><th>J</th><th>V</th><th>E</th><th>D</th>' +
      '<th>GP</th><th>GC</th><th>SG</th><th>%</th><th>Max</th><th>Proj</th><th>Seq</th><th>Forma</th>' +
      '</tr></thead><tbody>';
    rows.forEach(function (t) {
      var zonaStyle = t.zona && t.zona.cor ? ' style="--bn-zone:' + esc(t.zona.cor) + '"' : '';
      var varHtml = '';
      if (t.varPos > 0) varHtml = '<span class="bn-var bn-up">&#9650;' + t.varPos + '</span>';
      else if (t.varPos < 0) varHtml = '<span class="bn-var bn-down">&#9660;' + Math.abs(t.varPos) + '</span>';
      var seq = t.seqCalc !== undefined ? t.seqCalc : intOrNull(t.seq);
      var seqHtml = (seq > 0) ? ('+' + seq) : (seq < 0 ? String(seq) : '-');
      var seqColor = seq > 0 ? 'var(--bn-win)' : (seq < 0 ? 'var(--bn-loss)' : 'var(--bn-muted)');
      h += '<tr class="bn-zone-row">' +
        '<td class="bn-pos bn-zone"' + zonaStyle + '>' + t.pos + varHtml + '</td>' +
        '<td class="bn-team">' + esc(t.apelido) +
          (t.campeao ? '<span class="bn-badge" title="Campeao (100%)">&#127942;</span>' : '') +
          (t.selo ? '<span class="bn-badge" style="color:' + esc(t.selo_cor) + '" title="' + esc(t.selo_titulo) + '">' + esc(t.selo) + '</span>' : '') +
        '</td>' +
        '<td class="bn-pts">' + t.pts + '</td>' +
        '<td>' + t.j + '</td><td class="bn-v">' + t.v + '</td><td>' + t.e + '</td><td>' + t.d + '</td>' +
        '<td>' + t.gp + '</td><td>' + t.gc + '</td><td class="bn-sg">' + t.sg + '</td>' +
        '<td>' + t.aprov + '%</td><td style="color:var(--bn-muted)">' + t.ptMax + '</td>' +
        '<td style="color:var(--bn-muted)">' + esc(t.proj || '-') + '</td>' +
        '<td style="color:' + seqColor + ';font-weight:700">' + seqHtml + '</td>' +
        '<td>' + formHtml(t.hist) + '</td>' +
        '</tr>';
    });
    h += '</tbody></table>';
    return h;
  }

  function controlsHtml(fase, data) {
    var key = String(fase.idx);
    var v = views[key] || 'geral';
    function b(val, label) {
      return '<button type="button" class="bn-btn' + (v === val ? ' active' : '') +
        '" data-bn-view="' + val + '" data-bn-fase="' + fase.idx + '">' + label + '</button>';
    }
    var h = '<div class="bn-controls">';
    h += b('geral', 'Tabela');
    if (data.showUltimos10) {
      h += b('ultimos10', 'Ultimos 10 jogos');
    }
    if (data.returnoStarted) {
      h += b('turno', 'Turno');
      h += b('returno', 'Returno');
    }
    if (data.hasPending) {
      h += '<label class="bn-toggle"><input type="checkbox" data-bn-toggle="' + fase.idx + '"' +
        (simOn[key] ? ' checked' : '') + '> Simulador</label>';
      h += '<button type="button" class="bn-reset" data-bn-reset="' + fase.idx + '">Limpar simulacao</button>';
    }
    h += '</div>';
    if (simOn[key] && data.hasPending) {
      h += '<div class="bn-sim-note">Preencha os placares dos jogos ainda nao realizados. A classificacao e recalculada automaticamente.</div>';
    }
    if (v !== 'geral') {
      var label = { turno: 'Turno (1a metade)', returno: 'Returno (2a metade)', ultimos10: 'Ultimos 10 jogos de cada equipe' }[v] || '';
      h += '<div class="bn-sim-note" style="font-weight:700;color:var(--bn-accent)">' + label + '</div>';
    }
    return h;
  }

  function renderClassif(faseIdx) {
    var fase = FASE_BY_IDX[faseIdx];
    if (!fase) return;
    var mounts = document.querySelectorAll('[data-bn-classif][data-bn-fase="' + faseIdx + '"]');
    if (!mounts.length) return;
    var isPoints = (fase.tipo === 'pontos_corridos') ||
      (fase.tipo === 'grupos' && (intOrNull(fase.rodadas) || 0) >= 4);

    Array.prototype.forEach.call(mounts, function (mount) {
      var grupoName = mount.getAttribute('data-bn-grupo') || 'Unico';
      var grupo = null;
      (fase.grupos || []).forEach(function (g) { if (!grupo && String(g.nome) === String(grupoName)) grupo = g; });
      if (!grupo && (fase.grupos || []).length === 1) grupo = fase.grupos[0];
      if (!grupo) return;

      var key = String(faseIdx);
      if (!isPoints && (views[key] || 'geral') !== 'geral') views[key] = 'geral';
      var data = computeTable(fase, grupo);
      if ((data.view === 'turno' || data.view === 'returno') && !data.returnoStarted) {
        views[key] = 'geral';
        data = computeTable(fase, grupo);
      }
      if (data.view === 'ultimos10' && !data.showUltimos10) {
        views[key] = 'geral';
        data = computeTable(fase, grupo);
      }
      if (!data.hasPending && simOn[key]) {
        simOn[key] = false;
        data = computeTable(fase, grupo);
      }
      var html = '';
      if (isPoints) html += controlsHtml(fase, data);
      if (!data.rows.length) {
        html += '<div class="bn-empty">Nenhuma equipe nesta fase.</div>';
      } else {
        html += tableHtml(fase, data.rows);
      }
      mount.innerHTML = html;
    });
  }

  function fmtSide(score, side) {
    if (!score) return '-';
    return side === 'm' ? score.m : score.v;
  }

  // ------------------------------------------------------------------ //
  // Simulador: slots dos jogos (pontos corridos / grupos)
  // ------------------------------------------------------------------ //
  function injectSlots() {
    var slots = document.querySelectorAll('.bn-score-slot[data-bn-slot]');
    Array.prototype.forEach.call(slots, function (slot) {
      if (slot.getAttribute('data-bn-ready') === '1') return;
      var id = slot.getAttribute('data-bn-slot');
      var holder = slot.closest('[data-bn-jogo]') || slot;
      var faseIdx = holder.getAttribute('data-bn-fase');
      var ov = overrides[id] || {};
      var m = (ov.m !== undefined && ov.m !== null) ? ov.m : '';
      var v = (ov.v !== undefined && ov.v !== null) ? ov.v : '';
      slot.classList.add('bn-slot');
      if (simOn[faseIdx]) slot.classList.add('bn-sim-on');
      slot.innerHTML = '<span class="bn-sim-hint">a definir</span>' +
        '<input type="number" min="0" max="99" inputmode="numeric" class="bn-sim-input bn-in-m" data-game="' + esc(id) +
        '" data-fase="' + esc(faseIdx) + '" data-side="m" value="' + esc(m) + '" aria-label="Gols do mandante">' +
        '<span class="bn-sim-sep">x</span>' +
        '<input type="number" min="0" max="99" inputmode="numeric" class="bn-sim-input bn-in-v" data-game="' + esc(id) +
        '" data-fase="' + esc(faseIdx) + '" data-side="v" value="' + esc(v) + '" aria-label="Gols do visitante">';
      slot.setAttribute('data-bn-ready', '1');
    });
  }

  function applySimState(faseIdx) {
    var on = !!simOn[faseIdx];
    var slots = document.querySelectorAll('.bn-score-slot[data-bn-slot]');
    Array.prototype.forEach.call(slots, function (slot) {
      var holder = slot.closest('[data-bn-jogo]');
      if (!holder || String(holder.getAttribute('data-bn-fase')) !== String(faseIdx)) return;
      slot.classList.toggle('bn-sim-on', on);
    });
  }

  function setOverrideFromInputs(gameId) {
    var inputs = document.querySelectorAll('input[data-game="' + gameId + '"]');
    var m = null, v = null;
    Array.prototype.forEach.call(inputs, function (inp) {
      var raw = String(inp.value || '').trim();
      var val = raw === '' ? null : intOrNull(raw);
      if (inp.getAttribute('data-side') === 'm') m = val; else v = val;
    });
    if (m === null || v === null) delete overrides[gameId];
    else overrides[gameId] = { m: m, v: v };
    return { m: m, v: v };
  }

  // ------------------------------------------------------------------ //
  // Chaveamento (mata-mata)
  // ------------------------------------------------------------------ //
  function legsFor(fase, chave) {
    return (fase.mata_mata && fase.mata_mata[chave]) ? fase.mata_mata[chave] : [];
  }

  // "Chave 1617-1932" é um rótulo interno usado pelo enriquecimento para
  // agrupar os dois jogos do confronto. Não deve aparecer na interface.
  function tituloChave(chave) {
    var s = String(chave || '').trim();
    if (!s) return '';
    if (/^chave\s+\d+\s*-\s*\d+$/i.test(s)) return '';
    if (/^(jogos|único|unico)$/i.test(s)) return '';
    return s;
  }

  function nomeFaseNorm(fase) {
    return String((fase && fase.nome) || '')
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  }

  function ehFaseFinal(fase) {
    var n = nomeFaseNorm(fase);
    if (!n) return false;
    if (/oitav|quart|semi|terceir|decisao|disputa|playoff|classificat|preliminar|repescag/.test(n)) {
      return false;
    }
    return /\bfinal\b/.test(n) || /finalissima/.test(n);
  }

  function calcTie(fase, chave) {
    var legs = legsFor(fase, chave);
    var goals = {}, pens = {}, names = {}, order = [], allPlayed = true;
    legs.forEach(function (j) {
      [j.idm, j.idv].forEach(function (id) {
        if (id === null || id === undefined) return;
        if (!(id in names)) { names[id] = (id === j.idm ? j.mandante : j.visitante); order.push(id); }
      });
      var s = getScore(j);
      if (!s) { allPlayed = false; return; }
      if (j.idm !== null && j.idm !== undefined) goals[j.idm] = (goals[j.idm] || 0) + s.m;
      if (j.idv !== null && j.idv !== undefined) goals[j.idv] = (goals[j.idv] || 0) + s.v;
      if (j.pen1 !== null && j.pen1 !== undefined) pens[j.idm] = (pens[j.idm] || 0) + (intOrNull(j.pen1) || 0);
      if (j.pen2 !== null && j.pen2 !== undefined) pens[j.idv] = (pens[j.idv] || 0) + (intOrNull(j.pen2) || 0);
    });
    var a = order[0], b = order[1];
    var winner = null;
    if (allPlayed && a !== undefined && b !== undefined) {
      var ga = goals[a] || 0, gb = goals[b] || 0;
      if (ga > gb) winner = a;
      else if (gb > ga) winner = b;
      else {
        var pa = pens[a] || 0, pb = pens[b] || 0;
        if (pa > pb) winner = a; else if (pb > pa) winner = b;
      }
    }
    return {
      legs: legs, names: names, order: order, goals: goals, pens: pens,
      winner: winner, allPlayed: allPlayed,
      a: a, b: b, ga: goals[a], gb: goals[b],
      pa: pens[a], pb: pens[b]
    };
  }

  function legHtml(fase, j, idx) {
    var s = getScore(j);
    var mid = j.idm, vid = j.idv;
    var mName = j.mandante || (mid !== null ? 'Equipe ' + mid : 'A definir');
    var vName = j.visitante || (vid !== null ? 'Equipe ' + vid : 'A definir');
    var scoreHtml;
    if (s) {
      scoreHtml = '<span class="bn-mm-score">' + s.m + ' x ' + s.v + '</span>';
    } else {
      var ov = overrides[j.id] || {};
      var mm = (ov.m !== undefined && ov.m !== null) ? ov.m : '';
      var vv = (ov.v !== undefined && ov.v !== null) ? ov.v : '';
      if (simOn[String(fase.idx)]) {
        scoreHtml = '<span class="bn-mm-score bn-slot bn-sim-on">' +
          '<input type="number" min="0" max="99" inputmode="numeric" class="bn-sim-input" data-game="' + esc(j.id) +
          '" data-fase="' + fase.idx + '" data-side="m" value="' + esc(mm) + '" aria-label="Gols do mandante">' +
          '<span class="bn-sim-sep">x</span>' +
          '<input type="number" min="0" max="99" inputmode="numeric" class="bn-sim-input" data-game="' + esc(j.id) +
          '" data-fase="' + fase.idx + '" data-side="v" value="' + esc(vv) + '" aria-label="Gols do visitante">' +
          '</span>';
      } else {
        scoreHtml = '<span class="bn-mm-score">-</span>';
      }
    }
    return '<div class="bn-mm-team bn-mandante" data-team="' + esc(mid) + '">' + esc(mName) + '</div>' +
      scoreHtml +
      '<div class="bn-mm-team bn-visitante" data-team="' + esc(vid) + '">' + esc(vName) + '</div>';
  }

  function chaveHtml(fase, chave) {
    var legs = legsFor(fase, chave);
    var h = '<div class="bn-mm-chave" data-bn-chave="' + esc(chave) + '" data-bn-fase="' + fase.idx + '">';
    var titulo = tituloChave(chave);
    if (titulo) h += '<div class="bn-mm-header">' + esc(titulo) + '</div>';
    legs.forEach(function (j, i) {
      h += '<div class="bn-mm-leg">' + legHtml(fase, j, i) + '</div>';
      var dt = j.data ? formatDate(j.data) : '';
      h += '<div class="bn-mm-meta">' + esc(dt) + (j.volta ? ' &middot; volta' : '') + '</div>';
    });
    h += '<div class="bn-mm-agg">' + aggText(fase, chave) + '</div>';
    h += '</div>';
    return h;
  }

  function formatDate(d) {
    var m = String(d).match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? (m[3] + '/' + m[2]) : String(d || '');
  }

  function aggText(fase, chave) {
    var t = calcTie(fase, chave);
    if (t.order.length < 2) return 'Confronto a definir';
    var nA = t.names[t.a], nB = t.names[t.b];
    var txt = 'Agregado: <strong>' + (t.ga === undefined ? '-' : t.ga) + ' x ' + (t.gb === undefined ? '-' : t.gb) + '</strong>';
    if (t.pa || t.pb) txt += ' &middot; pen. ' + (t.pa || 0) + ' x ' + (t.pb || 0);
    if (t.winner !== null && t.winner !== undefined) {
      var rotulo = ehFaseFinal(fase) ? 'campeão' : 'classificado';
      txt += ' &middot; ' + rotulo + ': <strong>' + esc(t.names[t.winner]) + '</strong>';
    } else if (!t.allPlayed) {
      txt += ' &middot; aguardando resultados';
    } else {
      txt += ' &middot; empate (sem penaltis nos dados)';
    }
    return txt;
  }

  function refreshChave(faseIdx, chave) {
    var fase = FASE_BY_IDX[faseIdx];
    if (!fase) return;
    var card = document.querySelector('.bn-mm-chave[data-bn-fase="' + faseIdx + '"][data-bn-chave="' + cssEscape(chave) + '"]');
    if (!card) return;
    var agg = card.querySelector('.bn-mm-agg');
    if (agg) agg.innerHTML = aggText(fase, chave);
    var t = calcTie(fase, chave);
    Array.prototype.forEach.call(card.querySelectorAll('.bn-mm-team'), function (el) {
      var id = el.getAttribute('data-team');
      el.classList.remove('bn-win', 'bn-lose');
      if (t.winner !== null && t.winner !== undefined && String(id) === String(t.winner)) el.classList.add('bn-win');
      else if (t.allPlayed && t.winner !== null && t.winner !== undefined) el.classList.add('bn-lose');
    });
  }

  function cssEscape(s) {
    return String(s).replace(/["\\]/g, '\\$&');
  }

  function renderBrackets() {
    var mounts = document.querySelectorAll('[data-bn-bracket]');
    Array.prototype.forEach.call(mounts, function (mount) {
      var faseIdx = mount.getAttribute('data-bn-fase');
      var fase = FASE_BY_IDX[faseIdx];
      if (!fase) return;
      var chaves = Object.keys(fase.mata_mata || {});
      var placeholders = fase.placeholders || [];
      if (!chaves.length && !placeholders.length) {
        mount.innerHTML = '<div class="bn-empty">Confrontos ainda nao definidos pelo organizador.</div>';
        return;
      }
      var hasPending = false;
      chaves.forEach(function (chave) {
        legsFor(fase, chave).forEach(function (j) { if (!hasScore(j)) hasPending = true; });
      });
      var key = String(fase.idx);
      if (!hasPending && simOn[key]) simOn[key] = false;
      var h = '';
      if (hasPending) {
        h += '<div class="bn-controls">' +
          '<label class="bn-toggle"><input type="checkbox" data-bn-toggle="' + fase.idx + '"' +
          (simOn[key] ? ' checked' : '') + '> Simulador</label>' +
          '<button type="button" class="bn-reset" data-bn-reset="' + fase.idx + '">Limpar simulacao</button>' +
          '</div>';
      }
      if (hasPending && simOn[String(fase.idx)]) {
        h += '<div class="bn-sim-note">Preencha os placares dos jogos pendentes. O agregado e o vencedor sao recalculados.</div>';
      }
      h += '<div class="bn-mm-grid">';
      chaves.forEach(function (chave) { h += chaveHtml(fase, chave); });
      placeholders.forEach(function (ph) {
        h += '<div class="bn-mm-chave bn-mm-placeholder">' +
          '<div class="bn-mm-header">' + esc(ph.nome || 'Confronto') + '</div>' +
          '<div class="bn-mm-leg"><span>A definir</span><span class="bn-mm-score">x</span><span>A definir</span></div>' +
          '<div class="bn-mm-agg">Confronto ainda nao definido</div></div>';
      });
      h += '</div>';
      mount.innerHTML = h;
    });
  }

  // ------------------------------------------------------------------ //
  // Eventos
  // ------------------------------------------------------------------ //
  function onInput(e) {
    var inp = e.target;
    if (!inp || !inp.classList || !inp.classList.contains('bn-sim-input')) return;
    var gameId = inp.getAttribute('data-game');
    var faseIdx = inp.getAttribute('data-fase');
    setOverrideFromInputs(gameId);
    renderClassif(faseIdx);
    var fase = FASE_BY_IDX[faseIdx];
    if (fase && fase.tipo === 'mata_mata') {
      Object.keys(fase.mata_mata || {}).forEach(function (chave) {
        var legs = legsFor(fase, chave);
        for (var i = 0; i < legs.length; i++) {
          if (String(legs[i].id) === String(gameId)) { refreshChave(faseIdx, chave); break; }
        }
      });
    }
  }

  function onClick(e) {
    var el = e.target;
    if (!el || !el.closest) return;

    var viewBtn = el.closest('[data-bn-view]');
    if (viewBtn) {
      var fv = viewBtn.getAttribute('data-bn-fase');
      views[fv] = viewBtn.getAttribute('data-bn-view');
      renderClassif(fv);
      return;
    }

    var resetBtn = el.closest('[data-bn-reset]');
    if (resetBtn) {
      var fr = resetBtn.getAttribute('data-bn-reset');
      resetPhase(fr);
      return;
    }
  }

  function onChange(e) {
    var el = e.target;
    if (!el || !el.getAttribute) return;
    var toggle = el.getAttribute('data-bn-toggle');
    if (toggle !== null) {
      simOn[toggle] = !!el.checked;
      applySimState(toggle);
      var fase = FASE_BY_IDX[toggle];
      if (fase) {
        if (fase.tipo === 'mata_mata') renderBrackets();
        else renderClassif(toggle);
      }
    }
  }

  function resetPhase(faseIdx) {
    var fase = FASE_BY_IDX[faseIdx];
    if (!fase) return;
    var ids = {};
    (fase.grupos || []).forEach(function (g) {
      (g.jogos || []).forEach(function (j) { ids[j.id] = true; });
    });
    Object.keys(fase.mata_mata || {}).forEach(function (chave) {
      (fase.mata_mata[chave] || []).forEach(function (j) { ids[j.id] = true; });
    });
    Object.keys(ids).forEach(function (id) { delete overrides[id]; });

    Array.prototype.forEach.call(document.querySelectorAll('input[data-game]'), function (inp) {
      if (String(inp.getAttribute('data-fase')) !== String(faseIdx)) return;
      inp.value = '';
    });
    // remove any leftover inline simulation state
    Array.prototype.forEach.call(document.querySelectorAll('.bn-score-slot[data-bn-slot]'), function (slot) {
      var holder = slot.closest('[data-bn-jogo]');
      if (holder && String(holder.getAttribute('data-bn-fase')) === String(faseIdx)) {
        slot.querySelectorAll('input').forEach(function (i) { i.value = ''; });
      }
    });

    renderClassif(faseIdx);
    if (fase.tipo === 'mata_mata') renderBrackets();
  }

  function init() {
    injectStyle();
    renderClassifAll();
    renderBrackets();
    injectSlots();
    Object.keys(simOn).forEach(function (f) { applySimState(f); });
    document.addEventListener('input', onInput);
    document.addEventListener('click', onClick);
    document.addEventListener('change', onChange);
  }

  function renderClassifAll() {
    (DATA.fases || []).forEach(function (f) {
      if (f.grupos && f.grupos.length) renderClassif(f.idx);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
