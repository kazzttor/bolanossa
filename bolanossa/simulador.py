#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Payload do simulador/visoes interativas (tabela, turno, returno,
ultimos 10 jogos e chaveamento).

Gera uma estrutura JSON-serializavel consumida por functions/web_app.js.
A mesma estrutura vai para:
  - o site estatico (window.BN_DATA, via publicador.py)
  - os arquivos dados/.../fase_*.json (chave 'simulador', via exportador_json.py)
    que o front-end PHP reaproveita.
"""

import colorsys
import unicodedata


def _slug(texto):
    if not texto:
        return ''
    nfkd = unicodedata.normalize('NFKD', str(texto))
    return ''.join(c for c in nfkd if not unicodedata.combining(c)).lower()


def _cor_zona(pos_fim, total_times):
    """Mesma paleta de publicador._calcular_cor_dinamica."""
    if not total_times:
        return '#999999'
    try:
        pos_fim = min(int(pos_fim), int(total_times))
        ratio = pos_fim / float(total_times)
    except (TypeError, ValueError):
        return '#999999'
    hue = 0.66 * (1.0 - ratio)
    r, g, b = colorsys.hsv_to_rgb(hue, 0.9, 0.85)
    return '#{0:02x}{1:02x}{2:02x}'.format(int(r * 255), int(g * 255), int(b * 255))


def _para_int(valor):
    try:
        if valor is None or valor == '':
            return None
        return int(valor)
    except (TypeError, ValueError):
        return None


def _jogo_json(row):
    """Converte uma linha de jogos em dict consumido pelo web_app.js."""
    return {
        'id': row['idjogo'],
        'rodada': _para_int(row['rodada']) or 0,
        'data': row['data'] or '',
        'hora': row['hora'] or '',
        'idm': row['idmandante'],
        'idv': row['idvisitante'],
        'mandante': row['mandante'] or '',
        'visitante': row['visitante'] or '',
        'gm': _para_int(row['gol_mandante']),
        'gv': _para_int(row['gol_visitante']),
        'pen1': _para_int(row['penalti1']),
        'pen2': _para_int(row['penalti2']),
        'realizado': bool(row['realizado']),
        'volta': bool(row['jogo_volta']),
    }


def _extras_equipes(cur, idfase, zonas):
    """Projecao IA, forma/sequencia e selos de 100% por equipe."""
    extras = {}

    try:
        cur.execute("""
            SELECT s.equipe, s.hist_jogos, s.seq_jogos, z.nome_zona, p.pt_fin_proj_ia
            FROM estats s
            LEFT JOIN fase_zonas z
              ON z.idfase = s.idfase AND s.pos_camp BETWEEN z.pos_inicio AND z.pos_fim
            LEFT JOIN projecoes_ia p
              ON p.idfase = s.idfase AND p.equipe = s.equipe AND p.rodada = s.rodada
            WHERE s.idfase = ? AND s.rodada = (
                SELECT MAX(s2.rodada) FROM estats s2
                WHERE s2.idfase = s.idfase AND s2.equipe = s.equipe
            )
        """, (idfase,))
    except Exception:
        cur.execute("""
            SELECT s.equipe, s.hist_jogos, s.seq_jogos, NULL, NULL
            FROM estats s
            WHERE s.idfase = ? AND s.rodada = (
                SELECT MAX(s2.rodada) FROM estats s2
                WHERE s2.idfase = s.idfase AND s2.equipe = s.equipe
            )
        """, (idfase,))

    for equipe, hist, seq, _zona, proj in cur.fetchall():
        extras[equipe] = {
            'hist': hist or '',
            'seq': _para_int(seq) or 0,
            'proj': '{0:.1f}'.format(proj) if proj is not None else '-',
        }

    # Selos C/R e campeao (probabilidade 100% na ultima rodada).
    try:
        cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (idfase,))
        row_r = cur.fetchone()
        rodada = row_r[0] if row_r and row_r[0] else 1

        cur.execute("""
            SELECT p.equipe, e.apelido, p.nome_faixa, p.probabilidade
            FROM projecoes_faixa p
            JOIN equipes e ON e.idequipe = p.equipe
            WHERE p.idfase = ? AND p.rodada = ? AND p.probabilidade >= 0.9999
        """, (idfase, rodada))
        rows = cur.fetchall()

        if rows:
            try:
                from .garantias import analisar_garantias
            except ImportError:
                analisar_garantias = None
            if analisar_garantias:
                resultado = analisar_garantias(rows, zonas)
                campeao_id = resultado['campeao'][0] if resultado['campeao'] else None
                for equipe in extras:
                    extra = extras[equipe]
                    extra['campeao'] = bool(campeao_id and equipe == campeao_id)
                    garantia = resultado['garantias'].get(equipe)
                    extra['selo'] = garantia['letra'] if garantia else ''
                    extra['selo_cor'] = garantia['cor'] if garantia else ''
                    extra['selo_titulo'] = garantia['titulo'] if garantia else ''
    except Exception:
        pass

    return extras


def montar_bn_fase(cur, idfase, nomefase, tipo_fase, rodadas, ida_e_volta):
    """Monta o payload de UMA fase (sem chave externa)."""
    # --- zonas ---
    cur.execute("SELECT COUNT(DISTINCT equipe) FROM estats WHERE idfase = ?", (idfase,))
    row = cur.fetchone()
    total_times = row[0] if row and row[0] else 20

    zonas = []
    cur.execute("""
        SELECT DISTINCT nome_zona, pos_inicio, pos_fim
        FROM fase_zonas
        WHERE idfase = ?
        ORDER BY pos_inicio ASC
    """, (idfase,))
    for nome, ini, fim in cur.fetchall():
        zonas.append({
            'nome': nome,
            'pos_inicio': _para_int(ini),
            'pos_fim': _para_int(fim),
            'cor': _cor_zona(fim, total_times),
            'slug': _slug(nome),
        })

    # --- jogos ---
    cur.execute("""
        SELECT j.idjogo, j.rodada, j.data, j.hora,
               j.idmandante, j.idvisitante,
               em.apelido AS mandante, ev.apelido AS visitante,
               j.gol_mandante, j.gol_visitante, j.penalti1, j.penalti2,
               j.realizado, j.jogo_volta, j.grupo
        FROM jogos j
        JOIN equipes em ON j.idmandante = em.idequipe
        JOIN equipes ev ON j.idvisitante = ev.idequipe
        WHERE j.idfase = ?
        ORDER BY j.rodada, j.data, j.idjogo
    """, (idfase,))
    colunas = [d[0] for d in cur.description]
    jogos_db = [dict(zip(colunas, r)) for r in cur.fetchall()]

    fase = {
        'idx': str(idfase),
        'idfase': idfase,
        'nome': nomefase,
        'tipo': tipo_fase,
        'rodadas': _para_int(rodadas) or 0,
        'ida_e_volta': bool(ida_e_volta),
        'zonas': zonas,
        'grupos': [],
        'mata_mata': {},
        'placeholders': [],
    }

    if tipo_fase in ('pontos_corridos', 'grupos'):
        # Equipes: uniao entre estats e jogos, preservando ordem de classificacao.
        cur.execute("""
            SELECT DISTINCT s.grupo, s.equipe, e.apelido
            FROM estats s
            JOIN equipes e ON s.equipe = e.idequipe
            WHERE s.idfase = ? AND s.rodada = (
                SELECT MAX(s2.rodada) FROM estats s2
                WHERE s2.idfase = s.idfase AND s2.equipe = s.equipe
            )
            ORDER BY s.grupo, s.pos_camp ASC
        """, (idfase,))
        grupos = {}
        for grupo, idequipe, apelido in cur.fetchall():
            nome_grupo = grupo or 'Unico'
            grupos.setdefault(nome_grupo, {})[idequipe] = apelido

        for j in jogos_db:
            nome_grupo = j['grupo'] or 'Unico'
            gr = grupos.setdefault(nome_grupo, {})
            if j['idmandante'] is not None:
                gr.setdefault(j['idmandante'], j['mandante'] or 'Equipe %s' % j['idmandante'])
            if j['idvisitante'] is not None:
                gr.setdefault(j['idvisitante'], j['visitante'] or 'Equipe %s' % j['idvisitante'])

        for nome_grupo in sorted(grupos.keys()):
            times = [
                {'id': idequipe, 'apelido': apelido, 'grupo': nome_grupo}
                for idequipe, apelido in grupos[nome_grupo].items()
            ]
            jogos_grupo = [
                _jogo_json(j) for j in jogos_db
                if (j['grupo'] or 'Unico') == nome_grupo
            ]
            fase['grupos'].append({
                'nome': nome_grupo,
                'times': times,
                'jogos': jogos_grupo,
            })

        # --- enriquecimento: projecao IA, forma, sequencia e selos ---
        extras = _extras_equipes(cur, idfase, zonas)
        for grupo_obj in fase['grupos']:
            for t in grupo_obj['times']:
                extra = extras.get(t['id'])
                if extra:
                    t.update(extra)

    elif tipo_fase == 'mata_mata':
        for j in jogos_db:
            chave = j['grupo'] or 'Jogos'
            fase['mata_mata'].setdefault(chave, []).append(_jogo_json(j))

        # Fase sem nenhum jogo (sorteio pendente): placeholders derivados do nome.
        if not jogos_db:
            try:
                from .placeholders import gerar_placeholders
            except ImportError:
                gerar_placeholders = None
            if gerar_placeholders:
                fase['placeholders'] = gerar_placeholders(
                    nomefase, tipo_fase, fase['ida_e_volta']
                )

    return fase


def montar_bn_data(conex, idtemporada):
    """Payload completo de uma temporada: {fases: [...]}."""
    cur = conex.cursor()
    try:
        cur.execute("""
            SELECT idfase, nomefase, tipo_fase, rodadas, ida_e_volta
            FROM fases
            WHERE idtemporada = ?
            ORDER BY idfase ASC
        """, (idtemporada,))
        fases_db = cur.fetchall()
    except Exception:
        cur.execute("""
            SELECT idfase, nome, tipo_fase, rodadas, 0
            FROM fases
            WHERE idtemporada = ?
            ORDER BY idfase ASC
        """, (idtemporada,))
        fases_db = cur.fetchall()

    fases = []
    for idfase, nomefase, tipo_fase, rodadas, ida_e_volta in fases_db:
        try:
            fases.append(montar_bn_fase(
                cur, idfase, nomefase, tipo_fase, rodadas, ida_e_volta
            ))
        except Exception as e:
            print('[Simulador] AVISO fase {0}: {1}'.format(idfase, e))
    return {'fases': fases}
