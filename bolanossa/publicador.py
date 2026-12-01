#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa 6.0.9 - Módulo Publicador (Motor de Mídia e SSG)
Versão 6.0.9

- [FIX] 'gerar_saida_texto' (Classificação): Remove o limite '[:5]'.
  Agora exibe a classificação completa, como solicitado.
- [FIX] 'gerar_saida_texto' (Probabilidades): Remove o limite '[:3]'.
- [RECURSO] 'gerar_saida_texto' (Probabilidades): Adiciona o filtro
  para exibir apenas equipas com probabilidade > 0, como solicitado.
- (Baseado na v6.0.8)
"""

import sqlite3
import pandas as pd
import numpy as np
import sys
import os
import json
import re 
import io 
import requests 
from datetime import datetime
import traceback
import unicodedata
import colorsys
import time
from functools import wraps

try:
    from .garantias import analisar_garantias, eh_titulo
except ImportError:  # execução a partir de outra pasta
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from .garantias import analisar_garantias, eh_titulo

try:
    from .simulador import montar_bn_data
except ImportError:  # execução a partir de outra pasta
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from .simulador import montar_bn_data

# --- Novas Ferramentas (requer instalação) ---
try:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
except ImportError:
    print("AVISO: 'Jinja2' não encontrado. Execute: pip install Jinja2")
    JINJA2_DISPONIVEL = False
else:
    JINJA2_DISPONIVEL = True

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("AVISO: 'Pillow' não encontrado. Execute: pip install Pillow")
    PIL_DISPONIVEL = False
else:
    PIL_DISPONIVEL = True

try:
    from gtts import gTTS
except ImportError:
    print("AVISO: 'gTTS' não encontrado. Execute: pip install gTTS")
    GTTS_DISPONIVEL = False
else:
    GTTS_DISPONIVEL = True

try:
    from moviepy import ImageClip, AudioFileClip, CompositeVideoClip
except ImportError:
    pass  # MoviePy opcional
    MOVIEPY_DISPONIVEL = False
else:
    MOVIEPY_DISPONIVEL = True

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("AVISO: 'Pillow' não encontrado. Execute: pip install Pillow")
    PIL_DISPONIVEL = False
else:
    PIL_DISPONIVEL = True

# --- Constantes ---
from .config import DB_FILE, TEMPLATES_DIR, SITE_OUTPUT_DIR, ASSETS_DIR, FONTS_DIR

_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_TEMPLATES = os.path.join(_PKG_DIR, "templates")

def _resolve_templates_dir():
    if os.path.isdir(TEMPLATES_DIR):
        return TEMPLATES_DIR
    if os.path.isdir(_DEFAULT_TEMPLATES):
        return _DEFAULT_TEMPLATES
    return TEMPLATES_DIR

PATH_OUTPUT_RAIZ = SITE_OUTPUT_DIR
PATH_TEMPLATES = TEMPLATES_DIR
PATH_ASSETS = ASSETS_DIR
PATH_FONTES = FONTS_DIR


# --- ============================================= ---
# --- PARTE 1: O COLETOR DE DADOS (O 'CÉREBRO')
# --- ============================================= ---
# (A Parte 1 (get_dados_publicacao v6.0.8) permanece idêntica)
def _formatar_probabilidade(prob):
    if prob is None: return "N/A"
    pct = prob * 100
    if pct <= 0: return "0%"
    if pct < 0.1: return f"{pct:.3f}%"
    if pct > 99.9: return "100%"
    return f"{pct:.1f}%"

def _get_tabela_cruzada(conex, idfase):
    print("[Coletor] Gerando tabela cruzada...")
    try:
        sql_equipes = "SELECT DISTINCT e.idequipe, e.apelido FROM equipes e JOIN jogos j ON (e.idequipe = j.idmandante OR e.idequipe = j.idvisitante) WHERE j.idfase = ?"
        df_equipes = pd.read_sql(sql_equipes, conex, params=(idfase,))
        if df_equipes.empty: return None
        mapa_apelidos = df_equipes.set_index('idequipe')['apelido'].to_dict()
        sql_jogos = "SELECT idmandante, idvisitante, gol_mandante, gol_visitante FROM jogos WHERE idfase = ? AND realizado = 1"
        df_jogos = pd.read_sql(sql_jogos, conex, params=(idfase,))
        if df_jogos.empty: return None
        df_jogos['placar'] = df_jogos['gol_mandante'].astype(str) + 'x' + df_jogos['gol_visitante'].astype(str)
        df_jogos['mandante'] = df_jogos['idmandante'].map(mapa_apelidos)
        df_jogos['visitante'] = df_jogos['idvisitante'].map(mapa_apelidos)
        df_pivot = df_jogos.pivot_table(index='mandante', columns='visitante', values='placar', aggfunc='first')
        todos_apelidos = sorted(mapa_apelidos.values())
        df_pivot = df_pivot.reindex(index=todos_apelidos, columns=todos_apelidos)
        np.fill_diagonal(df_pivot.values, '—')
        return df_pivot.fillna('')
    except Exception as e:
        print(f"[ERRO] Falha ao gerar tabela cruzada (Pivot): {e}", file=sys.stderr)
        return None

def get_dados_publicacao(conex, idfase, rodada_atual):
    print(f"[Coletor] Buscando dados para Fase {idfase}, Rodada {rodada_atual}...")
    conex.row_factory = sqlite3.Row
    cur = conex.cursor()
    dados = {
        "fase_info": {}, "grupos": {}, "classificacao": [], 
        "jogos_rodada": [], "probabilidades": {}, "tabela_cruzada": None
    }
    
    # 1. Info da Fase
    try:
        sql_fase = "SELECT f.idfase, f.nomefase, f.tipo_fase, f.rodadas as total_rodadas, t.ano, c.nome as nome_campeonato, c.nomecurto FROM fases f JOIN temporadas t ON f.idtemporada = t.idtemporada JOIN campeonatos c ON t.idcampeonato = c.idcampeonato WHERE f.idfase = ?"
        cur.execute(sql_fase, (idfase,))
        fase_info_row = cur.fetchone()
        if not fase_info_row:
            print(f"[ERRO Coletor] Fase {idfase} não encontrada.")
            return None
        dados['fase_info'] = dict(fase_info_row)
        dados['fase_info']['rodada_atual'] = rodada_atual
        tipo_fase = dados['fase_info']['tipo_fase']
    except Exception as e:
        print(f"[ERRO Coletor] Falha ao buscar info da fase: {e}", file=sys.stderr)
        return None

    # 2. Jogos e Classificação
    sql_jogos = "SELECT j.data, j.hora, j.local, j.cidade, j.grupo, j.realizado, j.gol_mandante, j.gol_visitante, m.apelido as mandante, v.apelido as visitante, m.idequipe as idmandante, v.idequipe as idvisitante FROM jogos j JOIN equipes m ON j.idmandante = m.idequipe JOIN equipes v ON j.idvisitante = v.idequipe WHERE j.idfase = ? AND j.rodada = ? ORDER BY j.grupo, j.data, j.hora"
    cur.execute(sql_jogos, (idfase, rodada_atual))
    jogos = [dict(row) for row in cur.fetchall()]
    
    classificacao = []
    if tipo_fase != 'mata_mata':
        sql_class = "SELECT t.pos_camp, t.pts_ganhos, t.jogos, t.vitorias, t.empates, t.derrotas, t.gols_pro, t.gols_contra, t.saldo_gols, t.seq_jogos, t.var_pos, e.apelido, e.idequipe FROM estats t JOIN equipes e ON t.equipe = e.idequipe WHERE t.idfase = ? AND t.rodada = ? ORDER BY t.pos_camp"
        cur.execute(sql_class, (idfase, rodada_atual))
        classificacao = [dict(row) for row in cur.fetchall()]

    if tipo_fase == 'mata_mata':
        dados['jogos_rodada'] = jogos
    elif tipo_fase == 'pontos_corridos':
        dados['classificacao'] = classificacao
        dados['jogos_rodada'] = jogos
    elif tipo_fase == 'grupos':
        sql_grupos_map = "SELECT idmandante as idequipe, grupo FROM jogos WHERE idfase = ? UNION SELECT idvisitante as idequipe, grupo FROM jogos WHERE idfase = ?"
        cur.execute(sql_grupos_map, (idfase, idfase))
        mapa_grupo_equipe = {row['idequipe']: row['grupo'] for row in cur.fetchall() if row['idequipe']}
        
        for equipe_class in classificacao:
            equipe_class['grupo'] = mapa_grupo_equipe.get(equipe_class['idequipe'], 'Grupo Desconhecido')
        
        nomes_grupos = sorted(list(set(mapa_grupo_equipe.values())))
        for nome_grupo in nomes_grupos:
            dados['grupos'][nome_grupo] = {
                'classificacao': [equipe for equipe in classificacao if equipe['grupo'] == nome_grupo],
                'jogos': [jogo for jogo in jogos if jogo['grupo'] == nome_grupo]
            }
        for nome_grupo in dados['grupos']:
            dados['grupos'][nome_grupo]['classificacao'].sort(key=lambda x: x['pos_camp'])

    # 3. Probabilidades (COM A CORREÇÃO)
    sql_probs = "SELECT p.nome_faixa, p.probabilidade, e.apelido FROM projecoes_faixa p JOIN equipes e ON p.equipe = e.idequipe WHERE p.idfase = ? AND p.rodada = ? ORDER BY p.nome_faixa, p.probabilidade DESC"
    cur.execute(sql_probs, (idfase, rodada_atual))
    for row in cur.fetchall():
        faixa = row['nome_faixa']
        if faixa not in dados['probabilidades']:
            dados['probabilidades'][faixa] = []
        dados['probabilidades'][faixa].append({
            'apelido': row['apelido'],
            'probabilidade': row['probabilidade'], # <--- ADICIONADO: O Template HTML precisa desta chave!
            'prob_valor': row['probabilidade'],    # Mantido para funções legadas (texto/imagem)
            'prob_str': _formatar_probabilidade(row['probabilidade'])
        })

    if tipo_fase == 'pontos_corridos':
        dados['tabela_cruzada'] = _get_tabela_cruzada(conex, idfase)
    
    conex.row_factory = None
    print(f"[Coletor] Coleta concluída para Fase {idfase}.")
    return dados

def _gerar_tabela_cruzada(df_jogos, lista_times):
    """
    Gera matriz (dicionário) Mandante x Visitante.
    Usa diretamente o campo 'data' para jogos futuros.
    """
    if not lista_times: return None
    
    # Inicializa a matriz
    matriz = {
        time: {adv: {'texto': '', 'class': 'vazio'} for adv in lista_times} 
        for time in lista_times
    }
    
    # Diagonal
    for t in lista_times: 
        matriz[t][t] = {'texto': '—', 'class': 'tc-diag'}
    
    for jogo in df_jogos:
        m = jogo.get('mandante')
        v = jogo.get('visitante')
        
        if m in matriz and v in matriz[m]:
            
            # 1. Jogo Realizado (Prioridade)
            if jogo.get('jogorealizado') == 1:
                try:
                    placar = f"{int(float(jogo['gols_m']))}x{int(float(jogo['gols_v']))}"
                    matriz[m][v] = {'texto': placar, 'class': 'tc-placar'}
                except:
                    matriz[m][v] = {'texto': 'Err', 'class': 'tc-adef'}
            
            # 2. Jogo Futuro (Data definida)
            # Verifica se existe data e se não é nula
            elif jogo.get('data') and len(str(jogo['data'])) > 5:
                try:
                    # O campo 'data' vem do SQL como YYYY-MM-DD
                    dt_str = str(jogo['data']).split()[0]
                    dt_obj = datetime.strptime(dt_str, "%Y-%m-%d")
                    # Formata apenas DD/MM para economizar espaço na tabela
                    txt = dt_obj.strftime("%d/%m")
                    matriz[m][v] = {'texto': txt, 'class': 'tc-data'}
                except:
                    matriz[m][v] = {'texto': 'A def.', 'class': 'tc-adef'}
            
            # 3. Sem Data
            else:
                matriz[m][v] = {'texto': 'A def.', 'class': 'tc-adef'}
            
    return {'times': lista_times, 'dados': matriz}
    
def gerar_ano_exibicao(ano, tipotemp):
    if tipotemp == 'bienal':
        try:
            ano_ini = int(ano) - 1
            ano_display = f"{ano_ini}/{ano}"
        except:
            ano_display = str(ano)
    else:
        ano_display = str(ano)
    return ano_display
    
def get_dados_campeonato_completo(conex, id_temporada):
    """
    Recupera TODOS os dados (Fases, Grupos, Classificação, Jogos, Cruzada, Mata-Mata, IA).
    [v6.8] Versão Restaurada: Correção do atributo 'seq' e lógica original de loop.
    """
    cur = conex.cursor()
    
    # 1. Informações Básicas do Campeonato
    cur.execute("""
        SELECT c.nome, t.ano, c.nomecurto, c.tipotemp 
        FROM temporadas t 
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato 
        WHERE t.idtemporada = ?
    """, (id_temporada,))
    meta = cur.fetchone()
    if not meta: return None
    
    dados_camp = {
        'nome': meta[0], 
        'ano': gerar_ano_exibicao(meta[1], meta[3]), 
        'nomecurto': meta[2],
        'slug': gerar_slug(meta[2]),
        'fases': []
    }

    # 2. Loop pelas Fases
    # Ordem cronologica: pela data do primeiro jogo de cada fase; fases ainda
    # sem jogos (mata-mata nao sorteado) vao para o fim, na ordem de criacao.
    try:
        cur.execute("""
            SELECT f.idfase, f.nomefase, f.tipo_fase, f.rodadas
            FROM fases f
            LEFT JOIN (
                SELECT idfase, MIN(NULLIF(data, '')) AS primeira_data FROM jogos GROUP BY idfase
            ) j ON j.idfase = f.idfase
            WHERE f.idtemporada = ?
            ORDER BY CASE WHEN j.primeira_data IS NULL OR j.primeira_data = '' THEN 1 ELSE 0 END,
                     j.primeira_data ASC,
                     f.idfase ASC
        """, (id_temporada,))
        fases_db = cur.fetchall()
    except sqlite3.OperationalError:
        # Fallback
        cur.execute("""
            SELECT f.idfase, f.nome, f.tipo_fase, 38
            FROM fases f
            LEFT JOIN (
                SELECT idfase, MIN(NULLIF(data, '')) AS primeira_data FROM jogos GROUP BY idfase
            ) j ON j.idfase = f.idfase
            WHERE f.idtemporada = ?
            ORDER BY CASE WHEN j.primeira_data IS NULL OR j.primeira_data = '' THEN 1 ELSE 0 END,
                     j.primeira_data ASC,
                     f.idfase ASC
        """, (id_temporada,))
        fases_db = cur.fetchall()

    for idfase, nome_fase, tipo_fase, total_rodadas_fase in fases_db:
        fase_obj = {
            'idfase': idfase, 
            'nome': nome_fase,
            'tipo': tipo_fase,
            'grupos': [], 
            'mata_mata': {}, 
            'probabilidades': {},
            'zonas_css': [],
            'cruzada': None,
            'zonas_legenda': [],
            'legenda_status': [],
            'campeao': None,
            'campeao_definido': False
        }

        # --- A. ZONAS E CORES ---
        try:
            cur.execute("SELECT COUNT(DISTINCT equipe) FROM estats WHERE idfase = ?", (idfase,))
            row_c = cur.fetchone()
            total_times = row_c[0] if row_c and row_c[0] > 0 else 20

            cur.execute("SELECT DISTINCT nome_zona, pos_fim FROM fase_zonas WHERE idfase = ? ORDER BY pos_inicio ASC", (idfase,))
            for nome_zona, pos_fim in cur.fetchall():
                fase_obj['zonas_css'].append({
                    'slug': gerar_slug(nome_zona),
                    'nome': nome_zona,
                    'cor': _calcular_cor_dinamica(pos_fim, total_times)
                })
                fase_obj['zonas_legenda'].append({
                    'nome_zona': nome_zona,
                    'cor': _calcular_cor_dinamica(pos_fim, total_times)
                })
        except: pass

        # --- B. PONTOS CORRIDOS / GRUPOS ---
        if tipo_fase in ['pontos_corridos', 'grupos']:
            try:
                cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (idfase,))
                r_max = cur.fetchone()[0] or 1

                cur.execute("SELECT DISTINCT grupo FROM estats WHERE idfase = ?", (idfase,))
                grupos = [r[0] for r in cur.fetchall() if r[0]] or ['Único']
                
                todos_jogos_fase = [] 

                for nome_grupo in grupos:
                    # 1. Query Classificação Completa (Incluindo s.seq_jogos)
                    sql_class = """
                        SELECT 
                            e.apelido,
                            s.equipe AS id_equipe,
                            s.pos_camp, s.pts_ganhos, s.jogos, 
                            s.vitorias, s.empates, s.derrotas, 
                            s.gols_pro, s.gols_contra, s.saldo_gols,
                            s.aprov_total, s.var_pos, 
                            s.hist_jogos, s.seq_jogos,
                            pia.pt_fin_proj_ia, 
                            z.nome_zona
                        FROM estats s 
                        JOIN equipes e ON s.equipe = e.idequipe
                        LEFT JOIN fase_zonas z ON (s.pos_camp BETWEEN z.pos_inicio AND z.pos_fim AND z.idfase = s.idfase)
                        LEFT JOIN projecoes_ia pia ON (s.idfase = pia.idfase AND s.rodada = pia.rodada AND s.equipe = pia.equipe)
                        WHERE s.idfase=? AND s.rodada=? AND (s.grupo=? OR s.grupo IS NULL)
                        ORDER BY s.pos_camp ASC
                    """
                    df_c = pd.read_sql(sql_class, conex, params=(idfase, r_max, nome_grupo))
                    
                    lista_class = []
                    if not df_c.empty:
                        for _, r in df_c.iterrows():
                            d = r.to_dict()
                            
                            # --- [FIX] GARANTIA DO ATRIBUTO SEQ ---
                            d['id_equipe'] = int(d.get('id_equipe') or 0)
                            d['seq'] = int(d.get('seq_jogos') or 0) 
                            d['var_pos'] = int(d.get('var_pos') or 0)
                            # Outros inteiros
                            d['pts'] = int(d.get('pts_ganhos') or 0)
                            d['j'] = int(d.get('jogos') or 0)
                            d['v'] = int(d.get('vitorias') or 0)
                            d['e'] = int(d.get('empates') or 0)
                            d['d'] = int(d.get('derrotas') or 0)
                            d['gp'] = int(d.get('gols_pro') or 0)
                            d['gc'] = int(d.get('gols_contra') or 0)
                            d['sg'] = int(d.get('saldo_gols') or 0)
                            
                            d['hist'] = d.get('hist_jogos') or ''
                            d['zona'] = gerar_slug(d.get('nome_zona')) if d.get('nome_zona') else ''
                            d['proj'] = f"{d['pt_fin_proj_ia']:.1f}" if d.get('pt_fin_proj_ia') else "-"

                            # Aproveitamento
                            if d['j'] > 0:
                                d['aprov'] = int((d['pts'] / (d['j'] * 3)) * 100)
                            else:
                                d['aprov'] = 0
                            
                            # Ponto Máximo
                            rodadas_totais = total_rodadas_fase if total_rodadas_fase else 38
                            jogos_restantes = max(0, rodadas_totais - d['j'])
                            d['pt_max'] = d['pts'] + (jogos_restantes * 3)

                            lista_class.append(d)

                    # 2. Query Jogos
                    sql_jogos = """
                        SELECT j.idjogo, j.rodada, j.data, j.hora,
                               em.apelido as mandante, ev.apelido as visitante,
                               j.gol_mandante as gols_m, j.gol_visitante as gols_v,
                               j.penalti1 as golsp_m, j.penalti2 as golsp_v,
                               j.realizado as jogorealizado
                        FROM jogos j 
                        JOIN equipes em ON j.idmandante = em.idequipe 
                        JOIN equipes ev ON j.idvisitante = ev.idequipe
                        WHERE j.idfase=? AND (j.grupo=? OR j.grupo IS NULL)
                        ORDER BY j.rodada, j.data, j.hora ASC
                    """
                    df_j = pd.read_sql(sql_jogos, conex, params=(idfase, nome_grupo))
                    
                    jogos_lista = []
                    for _, jogo in df_j.iterrows():
                        j_dict = jogo.to_dict()
                        
                        data = j_dict.get('data')
                        if data and len(str(data)) > 5:
                            try:
                                dt = datetime.strptime(str(data).split()[0], "%Y-%m-%d")
                                h_raw = str(j_dict.get('hora', ''))
                                hora = h_raw[:5] if len(h_raw) >= 5 else ""
                                j_dict['data_hora'] = f"{dt.strftime('%d/%m')} {hora}".strip()
                            except:
                                j_dict['data_hora'] = "A definir"
                        else:
                            j_dict['data_hora'] = "A definir"
                        
                        jogos_lista.append(j_dict)
                    
                    todos_jogos_fase.extend(df_j.to_dict('records'))

                    fase_obj['grupos'].append({
                        'nome': nome_grupo, 
                        'classificacao': lista_class, 
                        'jogos': jogos_lista
                    })

                # --- GERA TABELA CRUZADA ---
                equipes_len = len(df_c)
                rodadas_totais = total_rodadas_fase if total_rodadas_fase else 38
                # Exibe se for pontos corridos, grupo único e se número de times for compatível com campeonato completo
                if tipo_fase == 'pontos_corridos' and len(fase_obj['grupos']) == 1 and ((equipes_len - 1) <= rodadas_totais):
                    times_ordenados = [t['apelido'] for t in fase_obj['grupos'][0]['classificacao']]
                    fase_obj['cruzada'] = _gerar_tabela_cruzada(todos_jogos_fase, times_ordenados)

            except Exception as e:
                print(f"[Publicador] ERRO GRUPOS ({nome_fase}): {e}")

        # --- C. MATA-MATA ---
        elif tipo_fase == 'mata_mata':
            try:
                sql_mm = """
                    SELECT j.grupo as chave, j.rodada,
                           (IFNULL(j.data, '') || ' ' || IFNULL(j.hora, '')) as data_hora_raw,
                           j.data, j.hora,
                           em.apelido as mandante, ev.apelido as visitante, 
                           j.gol_mandante, j.gol_visitante,
                           j.penalti1 as golsp_m, j.penalti2 as golsp_v,
                           j.realizado as jogorealizado 
                    FROM jogos j 
                    JOIN equipes em ON j.idmandante = em.idequipe 
                    JOIN equipes ev ON j.idvisitante = ev.idequipe
                    WHERE j.idfase = ? 
                    ORDER BY j.grupo, j.rodada, j.data ASC
                """
                
                
                df_mm = pd.read_sql(sql_mm, conex, params=(idfase,))
                
                chaves_dict = {}
                for mm in df_mm.to_dict('records'):
                    chave_nome = mm['chave'] if mm['chave'] else 'Jogos'
                    if chave_nome not in chaves_dict: chaves_dict[chave_nome] = []
                    
                    raw_d = str(mm.get('data', '')).split()[0]
                    if len(raw_d) > 5:
                        try:
                            dt = datetime.strptime(raw_d, "%Y-%m-%d")
                            mm['data_hora'] = dt.strftime("%d/%m")
                        except: mm['data_hora'] = ""
                    else:
                        mm['data_hora'] = ""
                        
                    chaves_dict[chave_nome].append(mm)
                
                fase_obj['mata_mata'] = chaves_dict
            except Exception as e:
                print(f"[Publicador] ERRO MATA-MATA ({nome_fase}): {e}")

        # --- D. PROBABILIDADES E SELOS DE 100% ---
        r_prob = 1
        try:
            cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase=? AND realizado = 1", (idfase,))
            r_res = cur.fetchone()
            if r_res and r_res[0]:
                r_prob = r_res[0]

            cur.execute("SELECT DISTINCT nome_faixa FROM projecoes_faixa WHERE idfase = ?", (idfase,))
            faixas = [r[0] for r in cur.fetchall()]
            for faixa in faixas:
                sql_prob = """
                    SELECT e.apelido, p.probabilidade 
                    FROM projecoes_faixa p 
                    JOIN equipes e ON p.equipe = e.idequipe
                    WHERE p.idfase = ? AND p.nome_faixa = ? AND rodada = ? AND p.probabilidade > 0 
                    ORDER BY p.probabilidade DESC
                """
                df_p = pd.read_sql(sql_prob, conex, params=(idfase, faixa, r_prob))
                if not df_p.empty:
                    fase_obj['probabilidades'][faixa] = df_p.to_dict('records')

            # Linhas com certeza (100%) alimentam 🏆 / C / R.
            cur.execute("""
                SELECT p.equipe, e.apelido, p.nome_faixa, p.probabilidade
                FROM projecoes_faixa p
                JOIN equipes e ON e.idequipe = p.equipe
                WHERE p.idfase = ? AND p.rodada = ? AND p.probabilidade >= 1.0
                ORDER BY p.nome_faixa, e.apelido
            """, (idfase, r_prob))
            rows_certeza = [
                (int(r[0]), r[1], r[2], r[3]) for r in cur.fetchall()
            ]

            zonas_por_equipe = {}
            for grupo in fase_obj['grupos']:
                for time in grupo['classificacao']:
                    if time.get('nome_zona'):
                        zonas_por_equipe[time['id_equipe']] = time['nome_zona']

            resultado = analisar_garantias(
                rows_certeza,
                fase_obj['zonas_css'],
                zonas_por_equipe=zonas_por_equipe
            )
            fase_obj['campeao'] = resultado['campeao'][1] if resultado['campeao'] else None
            fase_obj['campeao_definido'] = resultado['campeao'] is not None
            fase_obj['legenda_status'] = resultado['legenda']

            if resultado['campeao']:
                # Título definido: não exibir mais a probabilidade de título.
                for faixa in list(fase_obj['probabilidades']):
                    if eh_titulo(faixa):
                        del fase_obj['probabilidades'][faixa]

            for grupo in fase_obj['grupos']:
                for time in grupo['classificacao']:
                    id_eq = time['id_equipe']
                    garantia = resultado['garantias'].get(id_eq)
                    time['campeao'] = bool(
                        resultado['campeao'] and id_eq == resultado['campeao'][0]
                    )
                    time['selo'] = garantia['letra'] if garantia else ''
                    time['selo_cor'] = garantia['cor'] if garantia else ''
                    time['selo_titulo'] = garantia['titulo'] if garantia else ''
        except Exception as e:
            print(f"[Publicador] AVISO selos 100% ({nome_fase}): {e}", file=sys.stderr)
        
        dados_camp['fases'].append(fase_obj)

    # --- PAYLOAD DO SIMULADOR (tabela/turno/returno/ultimos 10 e chaveamento) ---
    try:
        dados_camp['simulador'] = json.dumps(
            montar_bn_data(conex, id_temporada), ensure_ascii=False
        )
    except Exception as e:
        print(f"[Publicador] AVISO simulador: {e}", file=sys.stderr)
        dados_camp['simulador'] = '{"fases": []}'

    return dados_camp
    
# --- ============================================= ---
# --- PARTE 2: OS GERADORES DE MÍDIA (OS 'BRAÇOS')
# --- ============================================= ---

# --- Função Auxiliar de Slug (Nova) ---
def gerar_slug(texto):
    """
    Converte string para slug URL-friendly (ex: "São Paulo" -> "saopaulo").
    Remove acentos, espaços e caracteres especiais.
    """
    if not texto: return ""
    # Normaliza para KD (separa acentos)
    texto_norm = unicodedata.normalize('NFKD', str(texto))
    # Remove caracteres não ASCII (acentos)
    texto_ascii = texto_norm.encode('ASCII', 'ignore').decode('ASCII')
    # Remove tudo que não for letra ou número e converte para minúsculas
    slug = re.sub(r'[^a-z0-9]', '', texto_ascii.lower())
    return slug

def _formatar_data_hora(data_sql, hora_sql):
    """
    Converte '2025-11-21' e '09:23' para '21/11 09:23'.
    Trata casos de NULL ou formatos inválidos.
    """
    if not data_sql:
        return "-"
    
    try:
        # 1. Trata a DATA (YYYY-MM-DD)
        # As vezes o banco pode retornar '2025-11-21 00:00:00', pegamos só a data
        str_data = str(data_sql).split()[0]
        dt = datetime.strptime(str_data, "%Y-%m-%d")
        data_fmt = dt.strftime("%d/%m")
        
        # 2. Trata a HORA (HH:MM)
        hora_fmt = ""
        if hora_sql and str(hora_sql).strip():
            str_hora = str(hora_sql).strip()
            # Se vier HH:MM:SS, pega só HH:MM
            if len(str_hora) >= 5:
                hora_fmt = str_hora[:5]
        
        if hora_fmt:
            return f"{data_fmt} {hora_fmt}"
        return data_fmt

    except ValueError:
        # Se a data não estiver em YYYY-MM-DD, retorna como veio (fallback)
        return str(data_sql)

def _calcular_cor_dinamica(pos_fim, total_times):
    """
    Gera cor Hex (Azul->Vermelho) normalizada pela posição final.
    """
    if not total_times or total_times == 0:
        return "#999999"
    
    # Garante limite
    pos_fim = min(pos_fim, total_times)
    
    # Normalização (0.0 a 1.0) onde 1.0 é o último classificado
    ratio = pos_fim / float(total_times)
    
    # Inverte ratio para Hue: 
    # Começo (ratio ~0) = Azul (0.66) / Fim (ratio 1.0) = Vermelho (0.0)
    hue = 0.66 * (1.0 - ratio)
    
    # Converte para Hex
    r, g, b = colorsys.hsv_to_rgb(hue, 0.9, 0.85)
    return "#{:02x}{:02x}{:02x}".format(int(r*255), int(g*255), int(b*255))

# (Stubs de HTML, Imagem, e funções de Áudio/Vídeo idênticas)

# --- Geradores de HTML (Jinja2) ---

def _renderizar_html(template_nome, output_path, dados_render, rel_path_root):
    try:
        if not os.path.isdir(PATH_TEMPLATES):
            print(f"ERRO: Pasta '{PATH_TEMPLATES}' não encontrada.", file=sys.stderr)
            return False

        env = Environment(loader=FileSystemLoader(_resolve_templates_dir()))
        
        # Seus filtros personalizados
        # Verifica se 'gerar_slug' existe no escopo global, senão define um lambda simples
        if 'gerar_slug' in globals():
            env.filters['slug'] = gerar_slug
        else:
             env.filters['slug'] = lambda t: t.lower().replace(' ', '-')
             
        env.filters['formatar_float'] = lambda v: f"{v:.1f}" if v is not None else "-"

        # 1. Contexto Base (Variáveis universais)
        contexto = {
            'rel_path_root': rel_path_root,
            'data_geracao': datetime.now().strftime("%d/%m/%Y %H:%M"),
            
            # COMPATIBILIDADE: Mantemos 'camp' e 'fase' apontando para os dados
            # para que 'template_campeonato.html' continue funcionando
            'camp': dados_render,
            'fase': dados_render
        }

        # 2. CORREÇÃO DO ERRO:
        # Desempacotamos o dicionário dados_render para a raiz do contexto.
        # Isso faz com que a variável 'campeonatos' fique acessível diretamente
        # como o template_index.html espera.
        if isinstance(dados_render, dict):
            contexto.update(dados_render)

        template = env.get_template(template_nome)
        
        # Garante que o diretório de saída existe
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(template.render(contexto))
            
        return True
        
    except Exception as e:
        print(f"ERRO Renderização HTML ({template_nome}): {e}")
        traceback.print_exc()
        return False

def gerar_pagina_fase_html(dados_fase, output_path, rel_path_root):
    """
    Renderiza a página da fase (Dashboard/Campeonato) usando template Jinja2.
    """
    try:
        # Escolhe template. Sugiro padronizar como 'template_campeonato.html'
        # ou manter 'template_fase.html' se você já criou esse arquivo.
        template_name = 'template_campeonato.html' 
        
        # Passamos dados_fase diretamente.
        # O _renderizar_html vai colocar isso dentro da chave 'dados'.
        return _renderizar_html(template_name, output_path, dados_fase, rel_path_root)
        
    except Exception as e:
        print(f"[HTML] Falha ao gerar página da fase: {e}", file=sys.stderr)
        return None

def gerar_pagina_probabilidades_html(dados_fase, output_path, rel_path_root):
    """
    Renderiza a página específica de probabilidades.
    """
    try:
        template_name = 'template_probabilidades.html'
        
        # Passamos os mesmos dados da fase, o template filtra o que precisa
        return _renderizar_html(template_name, output_path, dados_fase, rel_path_root)
        
    except Exception as e:
        print(f"[HTML] Falha ao gerar página de probabilidades: {e}", file=sys.stderr)
        return None

# Adicione/Substitua estas funções no publicador.py

# --- Geradores de Imagem (Pillow) OTIMIZADO ---

# Cache de fontes para evitar recarregamento
_font_cache = {}

def performance_monitor(func):
    """Decorator para monitorar performance das funções de imagem."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        
        execution_time = end_time - start_time
        print(f"[Performance] {func.__name__}: {execution_time:.2f}s")
        
        return result
    return wrapper

def _get_font(nome_fonte, tamanho, fallback_default=True):
    """Tenta carregar uma fonte TTF com cache para performance."""
    cache_key = f"{nome_fonte}_{tamanho}"
    
    if cache_key in _font_cache:
        return _font_cache[cache_key]
    
    try:
        # Tenta múltiplos caminhos de fontes
        font_paths = [
            os.path.join('assets', 'fonts', nome_fonte),
            os.path.join('fontes', nome_fonte),
            os.path.join('.', nome_fonte),
            nome_fonte  # System font
        ]
        
        for font_path in font_paths:
            try:
                font = ImageFont.truetype(font_path, tamanho)
                _font_cache[cache_key] = font
                return font
            except:
                continue
                
    except Exception:
        pass
    
    if fallback_default:
        font = ImageFont.load_default()
        _font_cache[cache_key] = font
        return font
    
    return None

def _get_optimized_image_size(dados, tipo_imagem):
    """Calcula tamanho ótimo baseado nos dados."""
    if tipo_imagem == 'classificacao':
        classificacao = dados.get('classificacao', [])
        num_rows = min(len(classificacao), 20)  # Limitar para performance
        altura = 150 + (num_rows * 45)  # Header + linhas
        return (1000, min(altura, 2000))
    
    elif tipo_imagem == 'jogos':
        jogos = dados.get('jogos', []) or dados.get('mata_mata_dados', [])
        num_rows = min(len(jogos), 15)  # Limitar para performance
        altura = 120 + (num_rows * 70)
        return (1000, min(altura, 1500))
    
    elif tipo_imagem == 'probabilidades':
        return (800, 600)
    
    elif tipo_imagem == 'tabela_cruzada':
        return (1200, 800)
    
    return (1000, 800)  # Default
        
def _desenhar_com_pillow_otimizado(template_fundo, output_path, dados, logica_desenho_func, tipo_imagem='default'):
    """
    Motor gráfico otimizado: Calcula tamanho ideal, usa anti-aliasing, e salva com qualidade máxima.
    
    Args:
        template_fundo: Tupla RGB (ex: (255,255,255)) ou caminho de imagem.
        output_path: Caminho onde salvar o arquivo final.
        dados: Dicionário com os dados a serem desenhados.
        logica_desenho_func: Função callback(draw, width, height, dados) -> int (altura final).
        tipo_imagem: Tipo para cálculo otimizado de tamanho.
    """
    try:
        # 1. Calcula tamanho ótimo baseado nos dados
        width, height = _get_optimized_image_size(dados, tipo_imagem)
        
        # Define cor de fundo
        bg_color = template_fundo if isinstance(template_fundo, tuple) else (245, 245, 245)
        
        # 2. Cria imagem com otimizações
        img = Image.new('RGB', (width, height), color=bg_color)
        draw = ImageDraw.Draw(img)  # Pillow usa anti-aliasing por padrão
        
        # 3. Executa a lógica específica
        y_final = logica_desenho_func(draw, width, height, dados)
        
        # 4. Crop inteligente (só se necessário)
        if y_final and isinstance(y_final, int) and y_final < height:
            margin = 20
            img = img.crop((0, 0, width, min(y_final + margin, height)))
        
        # 5. Salva com qualidade máxima e otimização
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        # Salva com qualidade máxima e otimização para web
        save_kwargs = {
            'format': 'PNG',
            'optimize': True,
            'compress_level': 6  # Balance entre tamanho e velocidade
        }
        
        img.save(output_path, **save_kwargs)
        return output_path

    except Exception as e:
        print(f"[Imagem] ERRO ao gerar {output_path}: {e}", file=sys.stderr)
        traceback.print_exc()
        return None

def _desenhar_com_pillow(template_fundo, output_path, dados, logica_desenho_func):
    """Wrapper para compatibilidade com código existente."""
    return _desenhar_com_pillow_otimizado(template_fundo, output_path, dados, logica_desenho_func, 'default')
    
# --- FUNÇÕES DE LÓGICA DE DESENHO ---

@performance_monitor
def gerar_imagem_classificacao(dados_fase, output_path, top_n=20):
    """Gera imagem de classificação otimizada com design moderno."""
    if not PIL_DISPONIVEL:
        print("[AVISO] Pillow não disponível. Pulando geração de imagem.")
        return None
    
    def logica_desenhar_tabela_otimizada(draw, w, h, dados):
        classificacao = dados.get('classificacao', [])
        info = dados.get('fase_info', {})
        
        # Limita para performance
        classificacao = classificacao[:top_n]
        
        # Paleta de cores moderna
        cores = {
            'header_bg': (52, 73, 94),
            'header_text': (255, 255, 255),
            'zebra_light': (248, 249, 250),
            'zebra_dark': (233, 236, 239),
            'libertadores': (0, 123, 255),
            'rebaixamento': (220, 53, 69),
            'text_primary': (33, 37, 41),
            'text_secondary': (108, 117, 125),
            'accent': (255, 193, 7)
        }
        
        # Fontes com tamanhos otimizados
        font_title = _get_font('Roboto-Bold.ttf', 28)
        font_head = _get_font('Roboto-Bold.ttf', 16)
        font_row = _get_font('Roboto-Regular.ttf', 15)
        
        # Header gradiente (simulado com retângulos)
        draw.rectangle([0, 0, w, 90], fill=cores['header_bg'])
        
        # Título com subtítulo
        titulo = f"{info.get('nome_campeonato','')}"
        subtitulo = f"{info.get('nomefase','')} - Rodada {info.get('rodada_atual','')}"
        
        # Centraliza título
        title_bbox = draw.textbbox((0, 0), titulo, font=font_title)
        title_width = title_bbox[2] - title_bbox[0]
        title_x = (w - title_width) // 2
        
        draw.text((title_x, 20), titulo, font=font_title, fill=cores['header_text'])
        
        # Subtítulo
        sub_bbox = draw.textbbox((0, 0), subtitulo, font=font_head)
        sub_width = sub_bbox[2] - sub_bbox[0]
        sub_x = (w - sub_width) // 2
        
        draw.text((sub_x, 55), subtitulo, font=font_head, fill=cores['accent'])
        
        y = 110
        # Cabeçalho com colunas otimizadas
        margin = 25
        cols = [
            ("#", margin),
            ("Equipe", margin + 40),
            ("P", margin + 300),
            ("J", margin + 360),
            ("V", margin + 420),
            ("E", margin + 480),
            ("D", margin + 540),
            ("SG", margin + 600),
            ("Proj", margin + 680)
        ]
        
        # Header background
        draw.rectangle([margin-5, y, w-margin+5, y+35], fill=cores['zebra_light'])
        draw.line([(margin-5, y+35), (w-margin+5, y+35)], fill=cores['text_secondary'], width=1)
        
        for txt, x in cols:
            draw.text((x, y+8), txt, font=font_head, fill=cores['text_primary'])
        y += 40
        
        # Linhas com design melhorado
        for i, time in enumerate(classificacao):
            # Zebra pattern
            bg = cores['zebra_light'] if i % 2 == 0 else cores['zebra_dark']
            draw.rectangle([margin-5, y, w-margin+5, y+35], fill=bg)
            
            # Cores de posição baseadas em zonas
            pos = time.get('pos_camp', i+1)
            total_times = len(classificacao)
            
            if pos <= 4:  # Libertadores
                cor_pos = cores['libertadores']
            elif pos >= total_times - 4:  # Rebaixamento
                cor_pos = cores['rebaixamento']
            else:
                cor_pos = cores['text_primary']
            
            # Dados com alinhamento melhor
            nome = (time.get('apelido') or time.get('equipe_nome') or 'Time')[:15]  # Limita tamanho
            if len(time.get('apelido', '')) > 15:
                nome += "..."
            
            proj = f"{time.get('pt_fin_proj_ia',0):.1f}" if time.get('pt_fin_proj_ia') else "-"
            
            # Desenha os dados
            draw.text((margin, y+8), str(pos), font=font_row, fill=cor_pos)
            draw.text((margin + 40, y+8), nome, font=font_row, fill=cores['text_primary'])
            draw.text((margin + 300, y+8), str(time.get('pts_ganhos',0)), font=font_head, fill=cores['text_primary'])
            draw.text((margin + 360, y+8), str(time.get('jogos',0)), font=font_row, fill=cores['text_secondary'])
            draw.text((margin + 420, y+8), str(time.get('vitorias',0)), font=font_row, fill=cores['text_secondary'])
            draw.text((margin + 480, y+8), str(time.get('empates',0)), font=font_row, fill=cores['text_secondary'])
            draw.text((margin + 540, y+8), str(time.get('derrotas',0)), font=font_row, fill=cores['text_secondary'])
            draw.text((margin + 600, y+8), str(time.get('saldo_gols',0)), font=font_row, fill=cores['text_secondary'])
            draw.text((margin + 680, y+8), proj, font=font_row, fill=cores['accent'])
            
            y += 35
            
        return y + 10  # Retorna altura final

    # Chamada ao motor otimizado
    return _desenhar_com_pillow_otimizado((248, 249, 250), output_path, dados_fase, logica_desenhar_tabela_otimizada, 'classificacao')

@performance_monitor
def gerar_imagem_jogos_rodada(dados_fase, output_path):
    """Gera imagem de jogos com design card-based moderno."""
    if not PIL_DISPONIVEL:
        print("[AVISO] Pillow não disponível. Pulando geração de imagem.")
        return None
    
    def logica_desenhar_jogos_otimizada(draw, w, h, dados):
        jogos = dados.get('jogos', []) or dados.get('mata_mata_dados', [])
        if not jogos: 
            return 80
        
        # Limita para performance
        jogos = jogos[:12]  # Máximo 12 jogos por imagem
        
        # Paleta moderna
        cores = {
            'header_bg': (46, 125, 50),
            'header_text': (255, 255, 255),
            'card_bg': (255, 255, 255),
            'card_border': (223, 226, 229),
            'text_primary': (33, 37, 41),
            'text_secondary': (108, 117, 125),
            'score_realized': (76, 175, 80),
            'score_pending': (108, 117, 125),
            'date_bg': (248, 249, 250)
        }
        
        # Fontes
        font_title = _get_font('Roboto-Bold.ttf', 26)
        font_team = _get_font('Roboto-Regular.ttf', 18)
        font_score = _get_font('Roboto-Bold.ttf', 22)
        font_date = _get_font('Roboto-Regular.ttf', 12)
        
        # Header
        draw.rectangle([0, 0, w, 70], fill=cores['header_bg'])
        draw.text((30, 22), "Jogos da Rodada", font=font_title, fill=cores['header_text'])
        
        y = 90
        card_height = 65
        card_spacing = 10
        margin = 20
        
        for j in jogos:
            t1 = (j.get('mandante') or 'Mandante')[:18]
            t2 = (j.get('visitante') or 'Visitante')[:18]
            
            # Verifica se jogo foi realizado
            realizado = j.get('realizado', False)
            gols_m = j.get('gol_mandante') or j.get('placar_mandante')
            gols_v = j.get('gol_visitante') or j.get('placar_visitante')
            
            if realizado and gols_m is not None and gols_v is not None:
                placar = f"{int(gols_m)} x {int(gols_v)}"
                score_color = cores['score_realized']
            else:
                placar = "vs"
                score_color = cores['score_pending']
            
            # Formata data
            data_raw = j.get('data', '')
            if data_raw and len(str(data_raw)) > 5:
                try:
                    dt = datetime.strptime(str(data_raw).split()[0], "%Y-%m-%d")
                    data_fmt = dt.strftime("%d/%m")
                except:
                    data_fmt = "A definir"
            else:
                data_fmt = "A definir"
            
            # Card background com borda arredondada (simulado)
            draw.rectangle([margin, y, w-margin, y+card_height], fill=cores['card_bg'], outline=cores['card_border'], width=1)
            
            # Times
            draw.text((margin + 15, y+22), t1, font=font_team, fill=cores['text_primary'])
            draw.text((w - margin - 15 - len(t2)*8, y+22), t2, font=font_team, fill=cores['text_primary'])
            
            # Placar centralizado
            score_bbox = draw.textbbox((0, 0), placar, font=font_score)
            score_width = score_bbox[2] - score_bbox[0]
            score_x = (w - score_width) // 2
            draw.text((score_x, y+20), placar, font=font_score, fill=score_color)
            
            # Data em badge
            data_bbox = draw.textbbox((0, 0), data_fmt, font=font_date)
            data_width = data_bbox[2] - data_bbox[0]
            data_x = (w - data_width) // 2
            
            # Background da data
            draw.rectangle([data_x-5, y+45, data_x+data_width+5, y+58], fill=cores['date_bg'])
            draw.text((data_x, y+46), data_fmt, font=font_date, fill=cores['text_secondary'])
            
            y += card_height + card_spacing
            
        return y + 10

    return _desenhar_com_pillow_otimizado((250, 250, 250), output_path, dados_fase, logica_desenhar_jogos_otimizada, 'jogos')

@performance_monitor
def gerar_imagem_tabela_cruzada(dados_fase, output_path):
    """Gera tabela cruzada com design de matriz moderna."""
    if not PIL_DISPONIVEL:
        print("[AVISO] Pillow não disponível. Pulando geração de imagem.")
        return None
    
    def logica_desenhar_matriz_otimizada(draw, w, h, dados):
        # Tenta obter dados da tabela cruzada
        tabela_cruzada = dados.get('tabela_cruzada')
        if tabela_cruzada is None or not tabela_cruzada.get('dados'):
            # Fallback para jogos de mata-mata
            return _logica_desenhar_mata_mata_fallback(draw, w, h, dados)
        
        matriz = tabela_cruzada['dados']
        times = tabela_cruzada.get('times', [])
        info = dados.get('fase_info', {})
        
        if not times or len(times) > 20:  # Limita para performance
            return 100
        
        # Paleta moderna
        cores = {
            'header_bg': (52, 73, 94),
            'header_text': (255, 255, 255),
            'cell_bg': (255, 255, 255),
            'cell_border': (223, 226, 229),
            'diag_bg': (248, 249, 250),
            'placar_bg': (76, 175, 80),
            'placar_text': (255, 255, 255),
            'data_bg': (255, 193, 7),
            'data_text': (33, 37, 41),
            'text_primary': (33, 37, 41),
            'text_secondary': (108, 117, 125)
        }
        
        # Fontes
        font_title = _get_font('Roboto-Bold.ttf', 24)
        font_header = _get_font('Roboto-Bold.ttf', 14)
        font_cell = _get_font('Roboto-Regular.ttf', 12)
        
        # Cálculo de tamanhos
        num_times = len(times)
        cell_size = min(50, (w - 100) // (num_times + 1))  # Tamanho dinâmico da célula
        start_x = 80
        start_y = 100
        
        # Header
        draw.rectangle([0, 0, w, 80], fill=cores['header_bg'])
        titulo = f"{info.get('nome_campeonato','')} - Tabela Cruzada"
        title_bbox = draw.textbbox((0, 0), titulo, font=font_title)
        title_width = title_bbox[2] - title_bbox[0]
        title_x = (w - title_width) // 2
        
        draw.text((title_x, 25), titulo, font=font_title, fill=cores['header_text'])
        
        # Cabeçalho da matriz (times)
        for i, time in enumerate(times):
            x = start_x + (i + 1) * cell_size
            y = start_y
            
            # Background do header
            draw.rectangle([x, y, x + cell_size, y + cell_size], fill=cores['header_bg'])
            
            # Texto do time (vertical se necessário)
            time_short = time[:8] if len(time) > 8 else time
            text_bbox = draw.textbbox((0, 0), time_short, font=font_header)
            text_width = text_bbox[2] - text_bbox[0]
            text_x = x + (cell_size - text_width) // 2
            text_y = y + (cell_size - 14) // 2
            
            draw.text((text_x, text_y), time_short, font=font_header, fill=cores['header_text'])
        
        # Linha de times (mandante)
        for i, time in enumerate(times):
            x = start_x
            y = start_y + (i + 1) * cell_size
            
            # Background do header lateral
            draw.rectangle([x, y, x + cell_size, y + cell_size], fill=cores['header_bg'])
            
            # Texto do time
            time_short = time[:8] if len(time) > 8 else time
            text_bbox = draw.textbbox((0, 0), time_short, font=font_header)
            text_width = text_bbox[2] - text_bbox[0]
            text_x = x + (cell_size - text_width) // 2
            text_y = y + (cell_size - 14) // 2
            
            draw.text((text_x, text_y), time_short, font=font_header, fill=cores['header_text'])
            
            # Células da matriz
            for j, visitante in enumerate(times):
                cell_x = start_x + (j + 1) * cell_size
                
                # Diagonal
                if i == j:
                    draw.rectangle([cell_x, y, cell_x + cell_size, y + cell_size], 
                                 fill=cores['diag_bg'], outline=cores['cell_border'])
                    draw.text((cell_x + cell_size//2 - 5, y + cell_size//2 - 8), "—", 
                             font=font_cell, fill=cores['text_secondary'])
                else:
                    # Dados do confronto
                    confronto = matriz.get(time, {}).get(visitante, {})
                    texto = confronto.get('texto', '')
                    classe = confronto.get('class', '')
                    
                    # Background baseado no tipo
                    if classe == 'tc-placar':
                        bg_color = cores['placar_bg']
                        text_color = cores['placar_text']
                    elif classe == 'tc-data':
                        bg_color = cores['data_bg']
                        text_color = cores['data_text']
                    else:
                        bg_color = cores['cell_bg']
                        text_color = cores['text_primary']
                    
                    draw.rectangle([cell_x, y, cell_x + cell_size, y + cell_size], 
                                 fill=bg_color, outline=cores['cell_border'])
                    
                    # Texto centralizado
                    if texto:
                        text_bbox = draw.textbbox((0, 0), texto, font=font_cell)
                        text_width = text_bbox[2] - text_bbox[0]
                        text_x = cell_x + (cell_size - text_width) // 2
                        text_y = y + (cell_size - 12) // 2
                        
                        draw.text((text_x, text_y), texto, font=font_cell, fill=text_color)
        
        return start_y + (num_times + 1) * cell_size + 20
    
    def _logica_desenhar_mata_mata_fallback(draw, w, h, dados):
        """Fallback para mata-mata com design melhorado."""
        jogos = dados.get('mata_mata_dados', [])
        if not jogos: return 80
        
        # Agrupa jogos
        agrupados = {}
        for j in jogos:
            k = j.get('chave', 'Confrontos')
            if k not in agrupados: agrupados[k] = []
            agrupados[k].append(j)
        
        # Paleta moderna
        cores = {
            'header_bg': (44, 62, 80),
            'header_text': (255, 255, 255),
            'card_bg': (52, 73, 94),
            'card_border': (108, 117, 125),
            'team_text': (255, 255, 255),
            'score_text': (255, 193, 7),
            'key_text': (200, 200, 200)
        }
        
        font_title = _get_font('Roboto-Bold.ttf', 28)
        font_key = _get_font('Roboto-Regular.ttf', 14)
        font_team = _get_font('Roboto-Bold.ttf', 20)
        
        # Header
        draw.rectangle([0, 0, w, 80], fill=cores['header_bg'])
        draw.text((30, 25), "Fase Final", font=font_title, fill=cores['header_text'])
        
        y = 100
        card_height = 100
        card_spacing = 15
        margin = 30
        
        for chave, lista in agrupados.items():
            if len(lista) == 0:
                continue
                
            # Card
            draw.rectangle([margin, y, w-margin, y+card_height], 
                         fill=cores['card_bg'], outline=cores['card_border'], width=2)
            
            # Chave
            draw.text((margin + 15, y + 10), str(chave), font=font_key, fill=cores['key_text'])
            
            # Primeiro jogo
            j1 = lista[0]
            t1 = (j1.get('mandante') or 'Time 1')[:20]
            t2 = (j1.get('visitante') or 'Time 2')[:20]
            s1 = str(j1.get('placar_mandante', ''))
            s2 = str(j1.get('placar_visitante', ''))
            
            # Se há jogo de volta
            if len(lista) > 1:
                j2 = lista[1]
                s1 += f" ({j2.get('placar_visitante','')})"
                s2 += f" ({j2.get('placar_mandante','')})"
            
            # Times e placar
            draw.text((margin + 15, y + 35), t1, font=font_team, fill=cores['team_text'])
            draw.text((margin + 15, y + 60), t2, font=font_team, fill=cores['team_text'])
            
            # Placar centralizado
            placar = f"{s1} X {s2}" if s1 or s2 else "X"
            score_bbox = draw.textbbox((0, 0), placar, font=font_team)
            score_width = score_bbox[2] - score_bbox[0]
            score_x = (w - score_width) // 2
            
            draw.text((score_x, y + 47), placar, font=font_team, fill=cores['score_text'])
            
            y += card_height + card_spacing
        
        return y + 20

    return _desenhar_com_pillow_otimizado((30, 30, 35), output_path, dados_fase, logica_desenhar_matriz_otimizada, 'tabela_cruzada')

@performance_monitor
def gerar_imagens_probabilidades(dados_fase, output_path_base, top_n=8):
    """Gera imagens de probabilidades com design de barras de progresso."""
    outputs = []
    try:
        probs = dados_fase.get('probabilidades', {})
        
        for faixa, lista in probs.items():
            if not lista:
                continue
                
            faixa_slug = re.sub(r'\W+', '_', faixa)
            path = f"{output_path_base}_{faixa_slug}.png"
            
            # Limita para performance
            lista = lista[:top_n]
            
            # Calcula altura baseada no número de equipes
            altura = 120 + (len(lista) * 45)
            largura = 900
            
            img = Image.new('RGB', (largura, altura), color=(255,255,255))
            draw = ImageDraw.Draw(img)
            
            # Paleta moderna
            cores = {
                'header_bg': (52, 73, 94),
                'header_text': (255, 255, 255),
                'bar_bg': (233, 236, 239),
                'bar_fill': (0, 123, 255),
                'text_primary': (33, 37, 41),
                'text_secondary': (108, 117, 125),
                'border': (206, 212, 218)
            }
            
            # Fontes
            font_title = _get_font('Roboto-Bold.ttf', 24)
            font_team = _get_font('Roboto-Regular.ttf', 16)
            font_prob = _get_font('Roboto-Bold.ttf', 18)
            
            # Header
            draw.rectangle([0, 0, largura, 70], fill=cores['header_bg'])
            
            # Centraliza título
            title = f"Probabilidades — {faixa}"
            title_bbox = draw.textbbox((0, 0), title, font=font_title)
            title_width = title_bbox[2] - title_bbox[0]
            title_x = (largura - title_width) // 2
            
            draw.text((title_x, 23), title, font=font_title, fill=cores['header_text'])
            
            y = 90
            margin = 30
            bar_width = 400
            bar_height = 25
            
            # Encontra a maior probabilidade para normalização
            max_prob = max([eq.get('prob_valor', 0) for eq in lista]) if lista else 1
            
            for i, eq in enumerate(lista):
                prob = eq.get('prob_valor', 0)
                prob_pct = prob * 100
                prob_str = _formatar_probabilidade(prob)
                
                nome_time = (eq.get('apelido', 'N/A')[:25])
                if len(eq.get('apelido', '')) > 25:
                    nome_time += "..."
                
                # Posição
                draw.text((margin, y+5), f"{i+1}.", font=font_team, fill=cores['text_secondary'])
                
                # Nome do time
                draw.text((margin + 35, y+5), nome_time, font=font_team, fill=cores['text_primary'])
                
                # Barra de progresso
                bar_x = margin + 280
                bar_y = y
                
                # Background da barra
                draw.rectangle([bar_x, bar_y, bar_x + bar_width, bar_y + bar_height], 
                             fill=cores['bar_bg'], outline=cores['border'])
                
                # Preenchimento da barra (normalizado)
                if max_prob > 0:
                    fill_width = int((prob / max_prob) * bar_width)
                    draw.rectangle([bar_x, bar_y, bar_x + fill_width, bar_y + bar_height], 
                                 fill=cores['bar_fill'])
                
                # Probabilidade
                prob_bbox = draw.textbbox((0, 0), prob_str, font=font_prob)
                prob_width = prob_bbox[2] - prob_bbox[0]
                prob_x = bar_x + bar_width + 20
                
                draw.text((prob_x, y+3), prob_str, font=font_prob, fill=cores['text_primary'])
                
                y += 45
            
            # Salva com otimização
            os.makedirs(os.path.dirname(path), exist_ok=True)
            img.save(path, format='PNG', optimize=True, compress_level=6)
            outputs.append(path)
            
    except Exception as e:
        print(f"[Imagem] Erro gerar_imagens_probabilidades: {e}", file=sys.stderr)
        traceback.print_exc()
    
    return outputs
    

# --- Funções de Otimização e Batch ---

def gerar_imagens_em_lote(dados_fase, output_dir, formatos=['imagem'], max_workers=2):
    """
    Gera múltiplas imagens em paralelo para melhor performance.
    Usa threading para I/O bound operations.
    """
    import concurrent.futures
    import threading
    
    outputs = {}
    lock = threading.Lock()
    
    def gerar_task(nome_func, *args, **kwargs):
        """Wrapper para thread-safe image generation."""
        try:
            result = nome_func(*args, **kwargs)
            with lock:
                if result:
                    if isinstance(result, list):
                        outputs[nome_func.__name__] = result
                    else:
                        outputs[nome_func.__name__] = [result]
        except Exception as e:
            print(f"[ERRO] Falha em {nome_func.__name__}: {e}", file=sys.stderr)
    
    # Prepara tarefas
    tarefas = []
    
    if 'imagem' in formatos or 'todos' in formatos:
        # Classificação
        path_class = os.path.join(output_dir, 'classificacao.png')
        tarefas.append((gerar_task, gerar_imagem_classificacao, dados_fase, path_class))
        
        # Jogos
        path_jogos = os.path.join(output_dir, 'jogos.png')
        tarefas.append((gerar_task, gerar_imagem_jogos_rodada, dados_fase, path_jogos))
        
        # Probabilidades
        path_probs_base = os.path.join(output_dir, 'probabilidades')
        tarefas.append((gerar_task, gerar_imagens_probabilidades, dados_fase, path_probs_base))
        
        # Tabela Cruzada
        path_cruzada = os.path.join(output_dir, 'tabela_cruzada.png')
        tarefas.append((gerar_task, gerar_imagem_tabela_cruzada, dados_fase, path_cruzada))
    
    # Executa em paralelo
    if tarefas:
        print(f"[Imagem] Gerando {len(tarefas)} imagens em lote (max_workers={max_workers})...")
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(task[0], *task[1:]) for task in tarefas]
            
            for future in concurrent.futures.as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    print(f"[ERRO] Falha em thread: {e}", file=sys.stderr)
        
        print(f"[Imagem] Geração em lote concluída. {len(outputs)} conjuntos gerados.")
    
    return outputs

def otimizar_imagem_existente(path_imagem, qualidade=85):
    """
    Otimiza uma imagem existente reduzindo tamanho mantendo qualidade.
    """
    try:
        if not os.path.exists(path_imagem):
            return False
            
        # Abre a imagem
        with Image.open(path_imagem) as img:
            # Converte para RGB se necessário (para JPEG)
            if img.mode in ('RGBA', 'LA', 'P'):
                img = img.convert('RGB')
            
            # Salva otimizada
            temp_path = path_imagem + '.tmp'
            img.save(temp_path, format='JPEG', quality=qualidade, optimize=True)
            
            # Substitui original se for menor
            if os.path.getsize(temp_path) < os.path.getsize(path_imagem):
                os.replace(temp_path, path_imagem)
                print(f"[Imagem] Otimizada: {path_imagem} (-{os.path.getsize(path_imagem) - os.path.getsize(temp_path)} bytes)")
                return True
            else:
                os.remove(temp_path)
                return False
                
    except Exception as e:
        print(f"[ERRO] Falha ao otimizar {path_imagem}: {e}", file=sys.stderr)
        return False

# --- Geradores de Mídia (Áudio, Vídeo, JSON, Texto) ---
def gerar_saida_audio(dados_fase, output_path):
    if not GTTS_DISPONIVEL:
        print("[AVISO] gTTS não disponível. Pulando geração de áudio.")
        return None
    print(f"[Audio] Gerando áudio: {output_path}")
    try:
        info = dados_fase.get('fase_info', {})
        texto_resumo = f"Resumo do {info.get('nome_campeonato', '')}, rodada {info.get('rodada_atual', '')}."
        if dados_fase.get('classificacao'):
            texto_resumo += f" O líder é o {dados_fase['classificacao'][0]['apelido']}."
    except Exception: texto_resumo = "Resumo do Bola Nossa."
    try:
        tts = gTTS(text=texto_resumo, lang='pt-br', slow=False)
        tts.save(output_path)
        print(f"[Audio] Áudio salvo com sucesso: {output_path}")
        return output_path
    except Exception as e:
        print(f"[ERRO Audio] Falha ao gerar áudio com gTTS: {e}", file=sys.stderr)
        return None

def gerar_saida_video(imagem_path, audio_path, output_path, fps=24):
    if not MOVIEPY_DISPONIVEL or not PIL_DISPONIVEL:
        print("[AVISO] MoviePy/PIL não disponível. Pulando geração de vídeo.")
        return None
    print(f"[Video] Gerando vídeo: {output_path}")
    if not imagem_path or not os.path.exists(imagem_path): return None
    if not audio_path or not os.path.exists(audio_path): return None
    audio_clip, img_clip = None, None
    try:
        audio_clip = AudioFileClip(audio_path)
        img_clip = ImageClip(imagem_path).set_duration(audio_clip.duration)
        if audio_clip.duration is None or audio_clip.duration == 0:
            return None
        video_clip = img_clip.set_audio(audio_clip)
        video_clip.write_videofile(output_path, codec='libx264', audio_codec="aac", fps=fps, logger=None)
        print(f"[Video] Vídeo salvo com sucesso: {output_path}")
        return output_path
    except Exception as e:
        print(f"[ERRO Video] Falha ao gerar vídeo com MoviePy: {e}", file=sys.stderr)
        return None
    finally:
        if audio_clip: audio_clip.close()
        if img_clip: img_clip.close()

def gerar_saida_social(dados_fase, caminhos_midia, output_path):
    print(f"[JSON] (Stub) Gerando Metadados: {output_path}")
    return output_path

def gerar_saida_texto(dados_fase, nome_base_arquivo):
    """
    (Saída 6 - v6.0.9) Exibe um resumo dos dados no console.
    [FIX] Mostra classificação completa (sem '[:5]').
    [FIX] Mostra probs > 0 (sem '[:3]').
    """
    print("\n--- [Formato Texto] Resumo dos Dados ---")
    
    try:
        # 1. Info Fase
        info = dados_fase.get('fase_info', {})
        print(f"\n== {info.get('nome_campeonato', 'N/A')} {info.get('ano', '')} - {info.get('nomefase', 'N/A')} ==")
        print(f"Rodada: {info.get('rodada_atual', 'N/A')} de {info.get('total_rodadas', 'N/A')}")
        print(f"Tipo: {info.get('tipo_fase', 'N/A')}")

        tipo_fase = info.get('tipo_fase')

        # 2. Classificação / Grupos
        if tipo_fase == 'pontos_corridos':
            classificacao = dados_fase.get('classificacao', [])
            if classificacao:
                # [FIX v6.0.9] Removido "Top 5"
                print("\n-- Classificação --")
                # [FIX v6.0.9] Removido '[:5]'
                for i, eq in enumerate(classificacao):
                    print(f" {eq.get('pos_camp', i+1)}. {eq.get('apelido', 'N/A'):<15} {eq.get('pts_ganhos', 0):>3} Pts")
        
        elif tipo_fase == 'grupos':
            grupos = dados_fase.get('grupos', {})
            print("\n-- Classificação por Grupos --")
            if not grupos:
                print("   (Dados de grupo não disponíveis)")
            for nome_grupo, dados_grupo in grupos.items():
                print(f"  Grupo: {nome_grupo}")
                classificacao_grupo = dados_grupo.get('classificacao', [])
                if not classificacao_grupo:
                    print("   (Nenhuma equipe encontrada para este grupo)")
                # [FIX v6.0.9] Removido '[:3]'
                for i, eq in enumerate(classificacao_grupo):
                     print(f"   {eq.get('pos_camp', i+1)}. {eq.get('apelido', 'N/A'):<15} {eq.get('pts_ganhos', 0):>3} Pts")

        # 3. Jogos da Rodada (Idêntico)
        jogos = dados_fase.get('jogos_rodada', [])
        if jogos:
            print(f"\n-- Jogos da Rodada {info.get('rodada_atual', 'N/A')} --")
            for jogo in jogos:
                placar = f"{jogo.get('gol_mandante', '-'):>1}x{jogo.get('gol_visitante', '-'):<1}" if jogo.get('realizado') else " vs "
                print(f"  {jogo.get('mandante', 'N/t'):>12} {placar} {jogo.get('visitante', 'N/A'):<12} ({jogo.get('data', 'N/A')})")

        # 4. Probabilidades
        probs = dados_fase.get('probabilidades', {})
        if probs:
            print("\n-- Probabilidades (IA / Monte Carlo) --")
            for faixa_nome, lista_equipes in probs.items():
                # [FIX v6.0.9] Removido "(Top 3)"
                print(f"  Faixa: {faixa_nome}")
                
                equipes_na_faixa = 0
                # [FIX v6.0.9] Removido '[:3]'
                for i, eq in enumerate(lista_equipes):
                    # [RECURSO v6.0.9] Filtro para > 0
                    if eq.get('prob_valor', 0) > 0:
                        print(f"   {eq.get('apelido', 'N/A'):<15} {eq.get('prob_str', 'N/A')}")
                        equipes_na_faixa += 1
                
                if equipes_na_faixa == 0:
                    print("   (Nenhuma equipe com prob > 0 para esta faixa)")
        
        # 5. Tabela Cruzada (Idêntico)
        if dados_fase.get('tabela_cruzada') is not None:
            print("\n-- Tabela Cruzada --")
            print("  (Gerada, disponível para os formatos html/imagem)")

        print("\n--- Fim [Formato Texto] ---")
        return f"[Texto] Informações exibidas no console para {nome_base_arquivo}."

    except Exception as e:
        print(f"[ERRO] Falha ao gerar saída de texto: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return "[Texto] ERRO ao exibir informações."


# --- ============================================= ---
# --- PARTE 3: O GERADOR DE SITE ESTÁTICO (SSG)
# --- ============================================= ---
# (Funções implementadas do SSG v6.0.8 permanecem idênticas)
def _criar_pastas_ssg(pasta_raiz):
    os.makedirs(os.path.join(pasta_raiz, 'campeonatos'), exist_ok=True)
    os.makedirs(os.path.join(pasta_raiz, 'assets'), exist_ok=True)

def _gerar_css_js(pasta_raiz):
    print("[SSG] Gerando assets (style.css)...")
    css_content = """
body { font-family: sans-serif; line-height: 1.6; background-color: #f4f4f4; margin: 0; padding: 0; }
.container { max-width: 960px; margin: 20px auto; padding: 20px; background-color: #fff; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
header { border-bottom: 2px solid #005a9c; margin-bottom: 20px; }
header h1 { color: #003366; margin: 0; }
footer { text-align: center; margin-top: 20px; font-size: 0.9em; color: #777; }
.nav-index { list-style: none; padding: 0; }
.nav-index > li { margin-bottom: 20px; border: 1px solid #ddd; padding: 15px; border-radius: 5px; }
.nav-index h2 { margin: 0 0 10px 0; color: #005a9c; }
.nav-index ul { list-style: none; padding: 0; display: flex; flex-wrap: wrap; gap: 10px; }
.nav-index ul li a { display: block; padding: 8px 12px; background-color: #eef; border-radius: 4px; text-decoration: none; color: #003366; font-weight: bold; }
.nav-index ul li a:hover { background-color: #dde; }
.nav-index ul li a.arquivado { background-color: #f0f0f0; color: #888; }
.nav-index ul li a.arquivado:hover { background-color: #e0e0e0; }
"""
    try:
        path_assets = os.path.join(pasta_raiz, 'assets')
        os.makedirs(path_assets, exist_ok=True)
        with open(os.path.join(path_assets, 'style.css'), 'w', encoding='utf-8') as f:
            f.write(css_content.strip())
    except Exception as e:
        print(f"[ERRO SSG] Falha ao gerar style.css: {e}", file=sys.stderr)

def _gerar_pagina_campeonato(conex, pasta_raiz, idtemporada):
    """
    Gera uma página simples por temporada (lista de fases).
    """
    try:
        conex.row_factory = sqlite3.Row
        cur = conex.cursor()
        # busca info de fases/temporada
        cur.execute("""
            SELECT f.idfase, f.nomefase, f.tipo_fase, c.nomecurto, t.ano
            FROM fases f
            JOIN temporadas t ON f.idtemporada = t.idtemporada
            JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
            WHERE t.idtemporada = ?
            ORDER BY f.nomefase
        """, (idtemporada,))
        fases = [dict(r) for r in cur.fetchall()]
        conex.row_factory = None
        dados_render = {'fases': fases}
        outdir = os.path.join(pasta_raiz, 'campeonatos', str(idtemporada))
        os.makedirs(outdir, exist_ok=True)
        output_path = os.path.join(outdir, 'index.html')
        _renderizar_html('template_campeonato.html', output_path, dados_render, '..')
    except Exception as e:
        print(f"[SSG] Falha em _gerar_pagina_campeonato({idtemporada}): {e}", file=sys.stderr)

# ==============================================================================
# 1. FUNÇÃO PARA GERAR A CAPA (INDEX.HTML)
# ==============================================================================

def gerar_index_html(conex, pasta_raiz):
    """
    Gera o arquivo index.html principal na pasta raiz.
    [FIX] Garante que a chave 'campeonatos' exista no contexto do Jinja.
    """
    print("[Publicador] Gerando Página Inicial (index.html)...")
    
    sql_index = """
        SELECT c.nomecurto, c.nome AS nome_campeonato, c.tipotemp,
               t.ano, t.arquivo 
        FROM temporadas t 
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato 
        ORDER BY c.nome, t.ano DESC
    """
    
    campeonatos = {}
    
    try:
        # Salva o factory atual para restaurar depois
        old_factory = conex.row_factory
        conex.row_factory = sqlite3.Row
        cur = conex.cursor()
        cur.execute(sql_index)
        registros = cur.fetchall()
        conex.row_factory = old_factory # Restaura factory padrão
        
        print(f"[DEBUG] Total de temporadas encontradas para o index: {len(registros)}")

        for row in registros:
            d = dict(row) # Converte Row para Dict puro
            
            nomecurto = str(d['nomecurto'])
            ano_real = int(d['ano'])
            arquivo = int(d['arquivo']) if d['arquivo'] is not None else 1
            tipotemp = str(d['tipotemp'] or '').lower()

            if nomecurto not in campeonatos:
                campeonatos[nomecurto] = {
                    'nome_completo': str(d['nome_campeonato']), 
                    'temporadas': [],
                    'tem_ativo': False
                }
            
            # Lógica Bienal (2026 -> 25/26)
            if 'bienal' in tipotemp:
                ano_inicio = str(ano_real - 1)[-2:]
                ano_fim = str(ano_real)[-2:]
                label_ano = f"{ano_inicio}/{ano_fim}"
            else:
                label_ano = str(ano_real)

            # Lógica CSS
            eh_ativo = (arquivo == 0)
            classe_css = "btn-ativo" if eh_ativo else "btn-arquivo"
            
            if eh_ativo:
                campeonatos[nomecurto]['tem_ativo'] = True
                
            campeonatos[nomecurto]['temporadas'].append({
                'link': f"{gerar_slug(nomecurto)}/{ano_real}/index.html",
                'label': label_ano,
                'class': classe_css
            })
            
        # CONTEXTO PARA O JINJA
        # É crucial que a chave 'campeonatos' exista aqui
        dados_render = {
            'campeonatos': campeonatos,
            'data_geracao': datetime.now().strftime("%d/%m/%Y %H:%M")
        }
        
        output_path = os.path.join(pasta_raiz, 'index.html')
        
        # Chama a função de renderização passando o dicionário completo
        _renderizar_html('template_index.html', output_path, dados_render, '.')
        print(f"[Publicador] Index gerado com sucesso: {output_path}")
        
    except Exception as e:
        print(f"[ERRO Publicador] Falha no Index: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)

# ==============================================================================
# 2. FUNÇÃO GERENTE (ORQUESTRADOR DO SITE)
# ==============================================================================

def construir_site_estatico(conex_externa=None, diretorio_saida=None, idtemporada_alvo=None, apenas_ativos=False):
    """
    Gera o site estático.
    [v6.5.0 OTIMIZADA] Suporte a processamento parcial.
    """
    dir_final = diretorio_saida if diretorio_saida else (PATH_OUTPUT_RAIZ if 'PATH_OUTPUT_RAIZ' in globals() else 'site_estatico')
    
    print(f"\n[SSG] Iniciando construção em '{dir_final}'...")
    if not os.path.exists(dir_final): os.makedirs(dir_final)

    # Assets compartilhados (camada interativa: tabelas/simulador/chaveamento)
    try:
        assets_dir = os.path.join(dir_final, 'assets')
        os.makedirs(assets_dir, exist_ok=True)
        origem_js = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web_app.js')
        if os.path.exists(origem_js):
            import shutil
            shutil.copyfile(origem_js, os.path.join(assets_dir, 'web_app.js'))
            print("[SSG] Asset copiado: assets/web_app.js")
    except Exception as e:
        print(f"[SSG] AVISO ao copiar assets: {e}", file=sys.stderr)
    
    usar_conexao_local = False
    if conex_externa:
        conex = conex_externa
    else:
        conex = sqlite3.connect(DB_FILE if 'DB_FILE' in globals() else 'bolanossa.db')
        usar_conexao_local = True
    
    try:
        # --- PASSO 1: A CAPA (INDEX) ---
        gerar_index_html(conex, dir_final)

        # --- PASSO 2: PÁGINAS INTERNAS ---
        cur = conex.cursor()
        
        sql_internas = """
            SELECT c.nome, c.nomecurto, t.ano, t.idtemporada
            FROM temporadas t 
            JOIN campeonatos c ON t.idcampeonato = c.idcampeonato 
            WHERE 1=1
        """
        params = []
        if idtemporada_alvo:
            sql_internas += " AND t.idtemporada = ?"
            params.append(idtemporada_alvo)
        elif apenas_ativos:
            sql_internas += " AND t.arquivo = 0"
            
        sql_internas += " ORDER BY c.nome ASC, t.ano DESC"
        cur.execute(sql_internas, params)
        rows = cur.fetchall() 
        
        if not rows:
            print("  > [SSG] Nenhuma temporada encontrada com os filtros atuais.")
        
        for nome, nomecurto, ano, idtemp in rows:
            slug = gerar_slug(nomecurto)
            path_dir = os.path.join(dir_final, slug, str(ano))
            path_index = os.path.join(path_dir, 'index.html')
            
            # [FIX] A antiga lógica "Smart Build" comparava o mtime do index.html
            # com a DATA do último jogo (meia-noite). Como o HTML é gerado depois
            # do jogo, ele sempre ficava "mais novo" e o site nunca era
            # atualizado. A reconstrução é barata: sempre regera a página.

            print(f"  > Processando interna: {nome} {ano}...")
            
            # Busca dados completos
            dados = get_dados_campeonato_completo(conex, idtemp)
            if not dados: continue
            
            os.makedirs(path_dir, exist_ok=True)
            _renderizar_html('template_campeonato.html', path_index, dados, '../../')

        print("[SSG] Construção concluída.")

    except Exception as e:
        print(f"[ERRO GERAL SSG] {e}")
        traceback.print_exc()
    finally:
        if usar_conexao_local:
            conex.close()

# --- ============================================= ---
# --- PARTE 4: PONTO DE ENTRADA (EXECUÇÃO)
# --- ============================================= ---
# (Idêntica)

def publicar_rodada_especifica(conex, idfase, rodada, formatos):
    dados = get_dados_publicacao(conex, idfase, rodada)
    if not dados:
        print("[Publicador] Falha ao coletar dados. Publicação abortada.")
        return
        
    nome_base = f"f{idfase}_r{rodada}"
    output_dir = os.path.join(PATH_OUTPUT_RAIZ, 'media_rodada')
    os.makedirs(output_dir, exist_ok=True)
    
    caminhos = {
        'html_fase': None, 'html_prob': None, 'img_class': None,
        'img_jogos': None, 'img_probs': None, 'img_cruzada': None,
        'audio': None, 'video': None, 'social': None, 'texto': None 
    }
    gerar_todos = 'todos' in formatos

    if 'texto' in formatos or gerar_todos:
        caminhos['texto'] = gerar_saida_texto(dados, nome_base)
    if 'html' in formatos or gerar_todos:
        caminhos['html_fase'] = gerar_pagina_fase_html(dados, os.path.join(output_dir, f"{nome_base}.html"), "..")
        caminhos['html_prob'] = gerar_pagina_probabilidades_html(dados, os.path.join(output_dir, f"{nome_base}_probs.html"), "..")
    if 'imagem' in formatos or gerar_todos or 'video' in formatos:
        # Usa geração em lote otimizada
        imagens_geradas = gerar_imagens_em_lote(dados, output_dir, ['imagem'])
        
        # Mapeia resultados para compatibilidade
        if 'gerar_imagem_classificacao' in imagens_geradas:
            caminhos['img_class'] = imagens_geradas['gerar_imagem_classificacao'][0]
        if 'gerar_imagem_jogos_rodada' in imagens_geradas:
            caminhos['img_jogos'] = imagens_geradas['gerar_imagem_jogos_rodada'][0]
        if 'gerar_imagens_probabilidades' in imagens_geradas:
            caminhos['img_probs'] = imagens_geradas['gerar_imagens_probabilidades']
        if 'gerar_imagem_tabela_cruzada' in imagens_geradas:
            caminhos['img_cruzada'] = imagens_geradas['gerar_imagem_tabela_cruzada'][0]
    if 'audio' in formatos or gerar_todos or 'video' in formatos:
        caminhos['audio'] = gerar_saida_audio(dados, os.path.join(output_dir, f"{nome_base}_audio.mp3"))
    if 'video' in formatos or gerar_todos:
        img_para_video = caminhos['img_class']
        audio_para_video = caminhos['audio']
        caminhos['video'] = gerar_saida_video(img_para_video, audio_para_video, os.path.join(output_dir, f"{nome_base}_video.mp4"))
    if 'social' in formatos or gerar_todos:
        caminhos['social'] = gerar_saida_social(dados, caminhos, os.path.join(output_dir, f"{nome_base}_social.json"))

    print("\n[Publicador] Geração de mídia da rodada concluída.")
    print(json.dumps(caminhos, indent=2, default=str))


if __name__ == '__main__':
    print("--- Teste do Módulo Publicador (SSG v6.0.9) ---")
    try:
        if not os.path.isdir(PATH_TEMPLATES):
            os.makedirs(PATH_TEMPLATES)
            print(f"AVISO: Criando pasta '{PATH_TEMPLATES}'. Por favor, adicione 'template_base.html' e 'template_index.html'.")
        if not os.path.isdir(PATH_ASSETS):
             os.makedirs(PATH_ASSETS)
             print(f"AVISO: Criando pasta '{PATH_ASSETS}'.")

        print("\n--- Testando construir_site_estatico ---")
        conex = sqlite3.connect(DB_FILE)
        construir_site_estatico(conex, PATH_OUTPUT_RAIZ)
        conex.close()
        print(f"\nTeste do SSG concluído. Verifique a pasta '{PATH_OUTPUT_RAIZ}'.")
    except Exception as e:
        print(f"ERRO no teste: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)