#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Import/export de configuração e dados de campeonatos (TOML/CSV/Excel)."""
from __future__ import annotations

import csv
import os
import sqlite3
from datetime import datetime

from .config import DB_FILE

try:
    import tomllib
except Exception:
    try:
        import tomli as tomllib
    except Exception:
        tomllib = None

try:
    import tomli_w
except Exception:
    tomli_w = None


def _require_tomllib():
    if tomllib is None:
        raise RuntimeError("Leitura TOML indisponível: instale 'tomli' ou use Python 3.11+.")


def _require_tomli_w():
    if tomli_w is None:
        raise RuntimeError("Escrita TOML indisponível: instale 'tomli-w' (pip install tomli-w).")


def conectar(db_file=None):
    return sqlite3.connect(db_file or DB_FILE)


def _slugify(nome):
    import re, unicodedata
    n = unicodedata.normalize('NFKD', str(nome or '')).encode('ascii', 'ignore').decode('ascii')
    n = re.sub(r'[^a-zA-Z0-9]+', '-', n).strip('-').lower()
    return n or 'campeonato'


def _get_campeonato(cur, nomecurto=None, idcampeonato=None):
    if idcampeonato:
        cur.execute("SELECT * FROM campeonatos WHERE idcampeonato=?", (idcampeonato,))
    else:
        cur.execute("SELECT * FROM campeonatos WHERE nomecurto=? OR nome=?", (nomecurto, nomecurto))
    row = cur.fetchone()
    if not row:
        return None
    cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


def exportar_campeonato_toml(nomecurto, ano=None, arquivo=None, incluir_jogos=False, db_file=None):
    _require_tomli_w()
    conn = conectar(db_file)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    camp = _get_campeonato(cur, nomecurto=nomecurto)
    if not camp:
        conn.close()
        raise ValueError(f"Campeonato não encontrado: {nomecurto}")

    out = {
        'bolanossa': {'formato': 'campeonato', 'versao': 1, 'gerado_em': datetime.now().isoformat(timespec='seconds')},
        'campeonato': {k: camp[k] for k in ['nome', 'nomecurto', 'tipo_campeonato', 'genero', 'tipotemp', 'arquivo', 'pais', 'slug', 'criterios_desempate'] if k in camp.keys() and camp[k] is not None},
        'temporadas': [],
    }

    params = [camp['idcampeonato']]
    sql_t = "SELECT * FROM temporadas WHERE idcampeonato=?"
    if ano:
        sql_t += " AND ano=?"
        params.append(ano)
    sql_t += " ORDER BY ano"
    cur.execute(sql_t, params)
    for t in [dict(r) for r in cur.fetchall()]:
        t_obj = {k: t[k] for k in ['ano', 'bienal', 'arquivo', 'codterra', 'codsofascore'] if k in t.keys() and t[k] is not None}
        t_obj['fases'] = []
        cur.execute("SELECT * FROM fases WHERE idtemporada=? ORDER BY idfase", (t['idtemporada'],))
        for f in [dict(r) for r in cur.fetchall()]:
            f_obj = {k: f[k] for k in ['coduol_fase', 'nomefase', 'tipo_fase', 'rodadas', 'ida_e_volta', 'elimina_jogo_volta', 'criterios_desempate'] if k in f.keys() and f[k] is not None}
            cur.execute("SELECT nome_zona,pos_inicio,pos_fim,rodada_fim_vigencia FROM fase_zonas WHERE idfase=? ORDER BY pos_inicio,nome_zona", (f['idfase'],))
            zonas = [{k: v for k, v in dict(r).items() if v is not None} for r in cur.fetchall()]
            if zonas:
                f_obj['zonas'] = zonas
            if incluir_jogos:
                cur.execute(
                    """SELECT j.coduol_jogo,j.data,j.hora,j.local,j.cidade,j.gol_mandante,j.gol_visitante,
                              j.penalti1,j.penalti2,j.realizado,j.rodada,j.grupo,j.manual,j.jogo_volta,
                              em.apelido as mandante, ev.apelido as visitante, em.nome as mandante_nome, ev.nome as visitante_nome
                       FROM jogos j
                       LEFT JOIN equipes em ON j.idmandante=em.idequipe
                       LEFT JOIN equipes ev ON j.idvisitante=ev.idequipe
                       WHERE j.idfase=? ORDER BY j.rodada, j.data, j.hora, j.idjogo""",
                    (f['idfase'],),
                )
                jogos = []
                for r in cur.fetchall():
                    jd = dict(r)
                    jogo = {k: jd[k] for k in ['coduol_jogo', 'data', 'hora', 'local', 'cidade', 'rodada', 'grupo', 'manual'] if jd.get(k) is not None}
                    for k in ['gol_mandante', 'gol_visitante', 'penalti1', 'penalti2']:
                        if jd.get(k) is not None:
                            jogo[k] = int(jd[k])
                    for k in ['realizado', 'jogo_volta']:
                        if jd.get(k) is not None:
                            jogo[k] = bool(jd[k])
                    jogo['mandante'] = jd.get('mandante') or jd.get('mandante_nome')
                    jogo['visitante'] = jd.get('visitante') or jd.get('visitante_nome')
                    if jogo.get('mandante') and jogo.get('visitante'):
                        jogos.append(jogo)
                f_obj['jogos'] = jogos
            t_obj['fases'].append(f_obj)
        out['temporadas'].append(t_obj)

    conn.close()
    if not arquivo:
        base = _slugify(camp['nomecurto'] or camp['nome'])
        arquivo = f"{base}{'-' + str(ano) if ano else ''}.campeonato.toml"
    os.makedirs(os.path.dirname(arquivo) or '.', exist_ok=True)
    with open(arquivo, 'wb') as f:
        tomli_w.dump(out, f)
    return arquivo


def _upsert_campeonato(cur, c):
    cur.execute("SELECT idcampeonato FROM campeonatos WHERE nomecurto=?", (c.get('nomecurto'),))
    row = cur.fetchone()
    campos = ['nome', 'nomecurto', 'tipo_campeonato', 'genero', 'tipotemp', 'arquivo', 'pais', 'slug', 'criterios_desempate']
    vals = {k: c.get(k) for k in campos if k in c}
    vals.setdefault('nome', vals.get('nomecurto'))
    if not vals.get('nomecurto'):
        raise ValueError('campeonato.nomecurto é obrigatório')
    if row:
        sets = ', '.join([f"{k}=?" for k in vals.keys()])
        cur.execute(f"UPDATE campeonatos SET {sets} WHERE idcampeonato=?", (*vals.values(), row[0]))
        return row[0]
    cols = ','.join(vals.keys())
    qs = ','.join(['?'] * len(vals))
    cur.execute(f"INSERT INTO campeonatos ({cols}) VALUES ({qs})", tuple(vals.values()))
    return cur.lastrowid


def _upsert_temporada(cur, idcampeonato, t):
    ano = t.get('ano')
    if ano is None:
        raise ValueError('temporada.ano é obrigatório')
    cur.execute("SELECT idtemporada FROM temporadas WHERE idcampeonato=? AND ano=?", (idcampeonato, ano))
    row = cur.fetchone()
    bienal = int(bool(t.get('bienal', False)))
    arquivo_flag = int(bool(t.get('arquivo', False)))
    codterra = t.get('codterra')
    codsofascore = t.get('codsofascore')
    if row:
        cur.execute(
            "UPDATE temporadas SET bienal=?, arquivo=?, codterra=COALESCE(?,codterra), codsofascore=COALESCE(?,codsofascore) WHERE idtemporada=?",
            (bienal, arquivo_flag, codterra, codsofascore, row[0]),
        )
        return row[0]
    cur.execute(
        "INSERT INTO temporadas (idcampeonato,ano,bienal,arquivo,codterra,codsofascore) VALUES (?,?,?,?,?,?)",
        (idcampeonato, ano, bienal, arquivo_flag, codterra, codsofascore),
    )
    return cur.lastrowid


def _get_or_create_equipe(cur, nome, tipo='clube'):
    if not nome:
        return None
    nome = str(nome).strip()
    cur.execute("SELECT idequipe FROM equipes WHERE apelido=? OR nome=?", (nome, nome))
    r = cur.fetchone()
    if r:
        return r[0]
    cur.execute("INSERT INTO equipes (nome, apelido, tipo_equipe) VALUES (?,?,?)", (nome, nome, tipo))
    return cur.lastrowid


def importar_campeonato_toml(arquivo, db_file=None):
    _require_tomllib()
    with open(arquivo, 'rb') as f:
        data = tomllib.load(f)
    c = data.get('campeonato') or {}
    if not c.get('nomecurto'):
        raise ValueError('TOML inválido: campeonato.nomecurto ausente')
    conn = conectar(db_file)
    cur = conn.cursor()
    try:
        idcamp = _upsert_campeonato(cur, c)
        for t in data.get('temporadas', []):
            idtemp = _upsert_temporada(cur, idcamp, t)
            for f in t.get('fases', []):
                cod = f.get('coduol_fase') or f.get('codfase') or 'fase_unica'
                cur.execute("SELECT idfase FROM fases WHERE idtemporada=? AND coduol_fase=?", (idtemp, cod))
                row = cur.fetchone()
                vals = (
                    f.get('nomefase') or cod,
                    f.get('tipo_fase') or 'pontos_corridos',
                    f.get('rodadas'),
                    int(bool(f.get('ida_e_volta', False))),
                    int(bool(f.get('elimina_jogo_volta', False))),
                    f.get('criterios_desempate'),
                )
                if row:
                    idfase = row[0]
                    cur.execute(
                        "UPDATE fases SET nomefase=?,tipo_fase=?,rodadas=COALESCE(?,rodadas),ida_e_volta=?,elimina_jogo_volta=?,criterios_desempate=? WHERE idfase=?",
                        (*vals, idfase),
                    )
                else:
                    cur.execute(
                        "INSERT INTO fases (idtemporada,nomefase,tipo_fase,rodadas,coduol_fase,ida_e_volta,elimina_jogo_volta,criterios_desempate) VALUES (?,?,?,?,?,?,?,?)",
                        (idtemp, *vals[:3], cod, *vals[3:]),
                    )
                    idfase = cur.lastrowid
                for z in f.get('zonas', []):
                    nome_z = z.get('nome_zona')
                    if not nome_z:
                        continue
                    cur.execute("SELECT idzona FROM fase_zonas WHERE idfase=? AND nome_zona=?", (idfase, nome_z))
                    zr = cur.fetchone()
                    if zr:
                        cur.execute(
                            "UPDATE fase_zonas SET pos_inicio=?,pos_fim=?,rodada_fim_vigencia=? WHERE idzona=?",
                            (z.get('pos_inicio'), z.get('pos_fim'), z.get('rodada_fim_vigencia', 0), zr[0]),
                        )
                    else:
                        cur.execute(
                            "INSERT INTO fase_zonas (idfase,nome_zona,pos_inicio,pos_fim,rodada_fim_vigencia) VALUES (?,?,?,?,?)",
                            (idfase, nome_z, z.get('pos_inicio'), z.get('pos_fim'), z.get('rodada_fim_vigencia', 0)),
                        )
                for j in f.get('jogos', []):
                    idm = _get_or_create_equipe(cur, j.get('mandante') or j.get('idmandante_nome'))
                    idv = _get_or_create_equipe(cur, j.get('visitante') or j.get('idvisitante_nome'))
                    if not idm or not idv:
                        continue
                    codj = j.get('coduol_jogo')
                    jr = None
                    if codj:
                        cur.execute("SELECT idjogo, manual FROM jogos WHERE idfase=? AND coduol_jogo=?", (idfase, codj))
                        jr = cur.fetchone()
                    if not jr:
                        cur.execute(
                            "SELECT idjogo, manual FROM jogos WHERE idfase=? AND rodada=? AND idmandante=? AND idvisitante=?",
                            (idfase, j.get('rodada', 1), idm, idv),
                        )
                        jr = cur.fetchone()
                    realizado = 1 if j.get('realizado') else 0
                    valsj = (
                        j.get('data'), j.get('hora'), j.get('local'), j.get('cidade'), j.get('gol_mandante'), j.get('gol_visitante'),
                        j.get('penalti1'), j.get('penalti2'), realizado, j.get('rodada', 1), idm, idv, j.get('grupo'),
                        str(j.get('manual', 'N')).upper()[:1], 1 if j.get('jogo_volta') else 0,
                    )
                    if jr:
                        if (jr[1] or 'N') == 'S' and str(j.get('manual', 'N')).upper() != 'S':
                            continue
                        cur.execute(
                            """UPDATE jogos SET data=?,hora=?,local=?,cidade=?,gol_mandante=?,gol_visitante=?,penalti1=?,penalti2=?,realizado=?,rodada=?,idmandante=?,idvisitante=?,grupo=?,manual=?,jogo_volta=?
                               WHERE idjogo=?""",
                            (*valsj, jr[0]),
                        )
                    else:
                        cur.execute(
                            """INSERT INTO jogos (idfase,coduol_jogo,data,hora,local,cidade,gol_mandante,gol_visitante,penalti1,penalti2,realizado,rodada,idmandante,idvisitante,grupo,manual,jogo_volta)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (idfase, codj, *valsj),
                        )
        conn.commit()
        return idcamp
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def exportar_jogos_csv(nomecurto, ano, arquivo=None, db_file=None):
    conn = conectar(db_file)
    cur = conn.cursor()
    cur.execute(
        """SELECT j.idjogo,c.nomecurto as campeonato,t.ano,f.coduol_fase,f.nomefase,f.tipo_fase,j.rodada,j.data,j.hora,
                  em.apelido as mandante,ev.apelido as visitante,j.gol_mandante,j.gol_visitante,j.penalti1,j.penalti2,j.realizado,j.manual,j.grupo,j.local,j.cidade,j.coduol_jogo,j.jogo_volta
           FROM jogos j
           JOIN fases f ON j.idfase=f.idfase
           JOIN temporadas t ON f.idtemporada=t.idtemporada
           JOIN campeonatos c ON t.idcampeonato=c.idcampeonato
           LEFT JOIN equipes em ON j.idmandante=em.idequipe
           LEFT JOIN equipes ev ON j.idvisitante=ev.idequipe
           WHERE c.nomecurto=? AND t.ano=?
           ORDER BY f.idfase,j.rodada,j.data,j.hora,j.idjogo""",
        (nomecurto, ano),
    )
    rows = cur.fetchall()
    cols = [d[0] for d in cur.description]
    conn.close()
    if not arquivo:
        arquivo = f"lote_{_slugify(nomecurto)}_{ano}.csv"
    os.makedirs(os.path.dirname(arquivo) or '.', exist_ok=True)
    with open(arquivo, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(cols)
        for r in rows:
            w.writerow(['' if v is None else v for v in r])
    return arquivo, len(rows)


def _read_table(arquivo):
    ext = os.path.splitext(arquivo)[1].lower()
    if ext == '.csv':
        with open(arquivo, 'r', encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f, delimiter=';')
            return list(reader), reader.fieldnames
    if ext in ('.xlsx', '.xlsm', '.xls'):
        try:
            import openpyxl
        except Exception as e:
            raise RuntimeError('Para importar Excel instale openpyxl (pip install openpyxl).') from e
        wb = openpyxl.load_workbook(arquivo)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return [], []
        headers = [str(h).strip() if h is not None else '' for h in rows[0]]
        data = [{headers[i]: ('' if r[i] is None else r[i]) for i in range(min(len(headers), len(r)))} for r in rows[1:]]
        return data, headers
    raise ValueError(f'Formato não suportado: {ext}. Use .csv, .xlsx, .xlsm')


def importar_jogos_tabela(arquivo, nomecurto=None, ano=None, db_file=None):
    rows, _headers = _read_table(arquivo)
    if not rows:
        return 0
    conn = conectar(db_file)
    cur = conn.cursor()
    atualizados = 0
    try:
        for row in rows:
            row = {str(k).strip(): v for k, v in row.items()}
            camp = row.get('campeonato') or nomecurto
            temporada = row.get('ano') or ano
            if not camp or not temporada:
                continue
            cur.execute(
                """SELECT f.idfase FROM fases f
                   JOIN temporadas t ON f.idtemporada=t.idtemporada
                   JOIN campeonatos c ON t.idcampeonato=c.idcampeonato
                   WHERE c.nomecurto=? AND t.ano=? AND (? IS NULL OR f.coduol_fase=? OR f.nomefase=?)
                   ORDER BY f.idfase LIMIT 1""",
                (camp, int(temporada), row.get('coduol_fase'), row.get('coduol_fase'), row.get('nomefase')),
            )
            fr = cur.fetchone()
            if not fr:
                continue
            idfase = fr[0]
            jr = None
            idjogo = row.get('idjogo')
            if idjogo not in (None, ''):
                try:
                    cur.execute('SELECT idjogo, manual FROM jogos WHERE idjogo=? AND idfase=?', (int(float(idjogo)), idfase))
                    jr = cur.fetchone()
                except Exception:
                    jr = None
            if not jr and row.get('mandante') and row.get('visitante'):
                cur.execute(
                    """SELECT j.idjogo, j.manual FROM jogos j
                       JOIN equipes em ON j.idmandante=em.idequipe
                       JOIN equipes ev ON j.idvisitante=ev.idequipe
                       WHERE j.idfase=? AND j.rodada=? AND em.apelido=? AND ev.apelido=?""",
                    (idfase, int(float(row.get('rodada') or 1)), str(row.get('mandante')).strip(), str(row.get('visitante')).strip()),
                )
                jr = cur.fetchone()
            if not jr:
                continue
            if (jr[1] or 'N') == 'S' and str(row.get('manual', 'N')).upper() != 'S':
                continue

            def _ival(k):
                v = row.get(k)
                if v in (None, ''):
                    return None
                try:
                    return int(float(v))
                except Exception:
                    return None

            realizado = row.get('realizado')
            if realizado in ('', None):
                realizado = None
            else:
                realizado = 1 if str(realizado).strip() in ('1', 'True', 'true', 'S', 's') else 0
            manual = str(row.get('manual')).upper()[:1] if row.get('manual') not in (None, '') else None
            cur.execute(
                """UPDATE jogos SET data=COALESCE(?,data), hora=COALESCE(?,hora),
                          gol_mandante=?, gol_visitante=?, penalti1=?, penalti2=?,
                          realizado=COALESCE(?,realizado), manual=COALESCE(?,manual)
                   WHERE idjogo=?""",
                (
                    str(row.get('data')).strip() or None if row.get('data') not in (None, '') else None,
                    str(row.get('hora')).strip() or None if row.get('hora') not in (None, '') else None,
                    _ival('gol_mandante'), _ival('gol_visitante'), _ival('penalti1'), _ival('penalti2'),
                    realizado, manual, jr[0],
                ),
            )
            atualizados += cur.rowcount
        conn.commit()
        return atualizados
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
