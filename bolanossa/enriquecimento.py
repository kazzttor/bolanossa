#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Módulo de Enriquecimento (v6.2.2 - FIX PERSISTÊNCIA MC)
Funções para calcular estatísticas, projeções e IA.

VERSÃO 6.2.2:
- [FIX CRÍTICO 1] Corrige a chamada do IA para passar df_projecoes_mc.
- [FIX CRÍTICO 2] Corrige o erro 'no such column: horario' em _organizar_mata_mata, 
  utilizando a coluna 'hora'.
- [FIX PERSISTÊNCIA MC] Implementa o salvamento completo dos resultados brutos 
  do Monte Carlo na tabela projecoes_mc.
"""

import sqlite3
import pandas as pd
import numpy as np
import sys
import traceback
import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime
import json 

# Importa os módulos de cálculo (opcional - se falhar, funções de IA não estarão disponíveis)
try:
    from . import ia_preditor
    IA_PREDITOR_DISPONIVEL = True
except ImportError:
    IA_PREDITOR_DISPONIVEL = False
    # ia_preditor opcional; funções de IA desabilitadas


# --- [INÍCIO] LÓGICA DE SCRAPING WIKIPEDIA (v1.1.1) ---

# Mapa para converter nome completo do estado em sigla
ESTADO_MAP = {
    'Acre': 'AC', 'Alagoas': 'AL', 'Amapá': 'AP', 'Amazonas': 'AM',
    'Bahia': 'BA', 'Ceará': 'CE', 'Distrito Federal': 'DF', 'Espírito Santo': 'ES',
    'Goiás': 'GO', 'Maranhão': 'MA', 'Mato Grosso': 'MT', 'Mato Grosso do Sul': 'MS',
    'Minas Gerais': 'MG', 'Pará': 'PA', 'Paraíba': 'PB', 'Paraná': 'PR',
    'Pernambuco': 'PE', 'Piauí': 'PI', 'Rio de Janeiro': 'RJ', 'Rio Grande do Norte': 'RN',
    'Rio Grande do Sul': 'RS', 'Rondônia': 'RO', 'Roraima': 'RR', 'Santa Catarina': 'SC',
    'São Paulo': 'SP', 'Sergipe': 'SE', 'Tocantins': 'TO',
}

def _map_estado_to_sigla(nome_estado):
    """Converte nome de estado (ou sigla) para sigla canônica."""
    if not nome_estado: return None
    if len(nome_estado) == 2 and nome_estado.isupper(): return nome_estado
    return ESTADO_MAP.get(nome_estado, nome_estado)

def enriquecer_dados_wikipedia(url):
    """Busca dados de uma infobox de clube na Wikipédia."""
    print(f"[Enriquecimento] Buscando URL: {url}...")
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        response = requests.get(url, headers=headers, timeout=5)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        
        infobox = soup.find('table', {'class': 'infobox_v2'})
        if not infobox:
            print("[Enriquecimento] ERRO: Infobox v2 não encontrada na página.")
            return None

        dados = {}
        
        # Busca Ano de Fundação
        th_fundacao = infobox.find('th', string=re.compile(r'Fundação'))
        if th_fundacao:
            td_fundacao = th_fundacao.find_next_sibling('td')
            if td_fundacao:
                match = re.search(r'\b(\d{4})\b', td_fundacao.get_text())
                if match: dados['ano_fundacao'] = int(match.group(1))

        # Busca Estádio
        th_estadio = infobox.find('th', string=re.compile(r'Estádio'))
        if th_estadio:
            td_estadio = th_estadio.find_next_sibling('td')
            if td_estadio:
                for a in td_estadio.find_all('a'):
                    if a.get('href', '').startswith('#'): a.decompose()
                texto_estadio = td_estadio.get_text(strip=True).split('(')[0]
                dados['estadio_sede'] = texto_estadio.strip()

        # Busca Localização
        th_local = infobox.find('th', string=re.compile(r'Localização'))
        if th_local:
            td_local = th_local.find_next_sibling('td')
            if td_local:
                for span in td_local.find_all('span', {'class': 'flagicon'}): span.decompose()
                partes = [s.strip() for s in td_local.get_text(separator=',').split(',') if s.strip()]
                if len(partes) >= 1: dados['cidade_sede'] = partes[0]
                if len(partes) >= 2: dados['estado'] = partes[1]
                if len(partes) >= 3: dados['pais'] = partes[2]
                
                if 'pais' not in dados:
                     th_pais = infobox.find('th', string=re.compile(r'País'))
                     if th_pais:
                         td_pais = th_pais.find_next_sibling('td')
                         if td_pais: dados['pais'] = td_pais.get_text(strip=True)

        # Normalização de Estado
        if 'cidade_sede' in dados and 'estado' not in dados:
            cidades_estados = {
                'Rio de Janeiro': 'Rio de Janeiro', 'São Paulo': 'São Paulo',
                'Belo Horizonte': 'Minas Gerais', 'Porto Alegre': 'Rio Grande do Sul',
                'Curitiba': 'Paraná'
            }
            dados['estado'] = cidades_estados.get(dados['cidade_sede'])
                
        if 'estado' in dados:
            dados['estado'] = _map_estado_to_sigla(dados['estado'])

        print(f"[Enriquecimento] Dados extraídos: {dados}")
        return dados if dados else None

    except Exception as e:
        print(f"[Enriquecimento] ERRO Wiki: {e}", file=sys.stderr)
        return None

# --- [FIM] LÓGICA DE SCRAPING WIKIPEDIA ---

# --- [INÍCIO] LÓGICA DE CÁLCULO DE ESTATÍSTICAS E PROJEÇÃO MATEMÁTICA ---

def _calcular_estatisticas_por_grupo(conex, idfase, nome_grupo, rodada_teto):
    """
    [v6.4.0 OTIMIZADA] Calcula estatísticas acumuladas.
    Otimização: Bulk fetch de stats anteriores para evitar queries em loop.
    """
    
    # 1. Busca jogos realizados DO GRUPO até a rodada teto
    sql_jogos = """
        SELECT 
            idjogo, rodada, grupo,
            idmandante, idvisitante, 
            gol_mandante, gol_visitante,
            realizado
        FROM jogos 
        WHERE idfase = ? AND rodada <= ? AND realizado = 1
    """
    params = [idfase, rodada_teto]
    if nome_grupo:
        sql_jogos += " AND (grupo = ? OR grupo IS NULL)"
        params.append(nome_grupo)
    sql_jogos += " ORDER BY data ASC, hora ASC, rodada ASC"

    df_jogos = pd.read_sql(sql_jogos, conex, params=tuple(params))
    if df_jogos.empty: return 0, pd.DataFrame()

    # 2. Inicializa stats
    equipes = set(df_jogos['idmandante']).union(set(df_jogos['idvisitante']))
    cur = conex.cursor()
    cur.execute("SELECT rodadas FROM fases WHERE idfase = ?", (idfase,))
    rodadas_db = cur.fetchone()
    total_rodadas = rodadas_db[0] if rodadas_db and rodadas_db[0] else (len(equipes) - 1) * 2

    stats = {eq: {
        'pts': 0, 'j': 0, 'v': 0, 'e': 0, 'd': 0, 'gp': 0, 'gc': 0, 
        'pts_m': 0, 'j_m': 0, 'pts_v': 0, 'j_v': 0, 'hist_lista': [], 'seq_atual': 0,     
        'grupo': nome_grupo if nome_grupo else 'Único', 'mando_atual': 'N', 'idjogo': 0, 'adversario_atual': None
    } for eq in equipes}

    # 3. Loop de Acumulação
    for _, jogo in df_jogos.iterrows():
        rod, idj, m, v, gm, gv = jogo['rodada'], jogo['idjogo'], jogo['idmandante'], jogo['idvisitante'], int(jogo['gol_mandante']), int(jogo['gol_visitante'])
        
        if rod == rodada_teto:
            stats[m].update({'mando_atual': 'M', 'idjogo': idj, 'adversario_atual': v})
            stats[v].update({'mando_atual': 'V', 'idjogo': idj, 'adversario_atual': m})

        res_m, res_v, pts_m, pts_v = ('V', 'D', 3, 0) if gm > gv else (('D', 'V', 0, 3) if gv > gm else ('E', 'E', 1, 1))

        for eq, res, p, gp_f, gc_f, is_m in [(m, res_m, pts_m, gm, gv, True), (v, res_v, pts_v, gv, gm, False)]:
            s = stats[eq]
            s['j'] += 1; s['gp'] += gp_f; s['gc'] += gc_f; s['pts'] += p
            if is_m: s['j_m'] += 1; s['pts_m'] += p
            else: s['j_v'] += 1; s['pts_v'] += p
            if res == 'V': s['v'] += 1
            elif res == 'E': s['e'] += 1
            else: s['d'] += 1
            s['hist_lista'].append(res)
            if len(s['hist_lista']) > 5: s['hist_lista'].pop(0)
            curr = s['seq_atual']
            if res == 'V': s['seq_atual'] = curr + 1 if curr >= 0 else 1 
            elif res == 'D': s['seq_atual'] = curr - 1 if curr <= 0 else -1
            else: s['seq_atual'] = curr + 1 if curr >= 0 else curr - 1

    # 4. Rankeamento
    lista_final, lista_proj = [], []
    for idequipe, d in stats.items():
        saldo = d['gp'] - d['gc']
        aprov_tot = (d['pts'] / (d['j']*3)) * 100 if d['j'] > 0 else 0
        aprov_man = (d['pts_m'] / (d['j_m']*3)) * 100 if d['j_m'] > 0 else 50.0 
        aprov_vis = (d['pts_v'] / (d['j_v']*3)) * 100 if d['j_v'] > 0 else 33.3 
        jogos_rest = max(0, total_rodadas - d['j'])
        pts_proj = d['pts'] + ((jogos_rest/2) * 3 * (aprov_man/100)) + ((jogos_rest/2) * 3 * (aprov_vis/100))
        pt_max = d['pts'] + (jogos_rest * 3)
        pts_proj = max(d['pts'], min(pt_max, pts_proj))

        lista_final.append({
            'equipe': idequipe, 'grupo': d['grupo'], 'pts': d['pts'], 'v': d['v'], 'sg': saldo, 'gp': d['gp'], 
            'j': d['j'], 'e': d['e'], 'd': d['d'], 'gc': d['gc'], 'aprov_total': aprov_tot, 'aprov_mandante': aprov_man, 
            'aprov_visitante': aprov_vis, 'hist_jogos': "".join(d['hist_lista']), 'seq_jogos': d['seq_atual'], 
            'mando': d['mando_atual'], 'idjogo': d['idjogo'], 'adversario': d['adversario_atual'],
            'var_pos': 0, 'status_adv': 0, 'confr_direto': 0
        })
        lista_proj.append({'idfase': idfase, 'rodada': rodada_teto, 'equipe': idequipe, 'pt_fin_proj_ia': int(pts_proj), 'pt_max': int(pt_max)})

    df_rank = pd.DataFrame(lista_final).sort_values(by=['pts', 'v', 'sg', 'gp'], ascending=False)
    if df_rank.empty: return 0, pd.DataFrame()
    df_rank['pos_camp'] = range(1, len(df_rank) + 1)

    # 5. BULK FETCH STATS ANTERIORES (Otimização Principal)
    sql_ant = """
        SELECT equipe, pos_camp, pts_ganhos, vitorias, MAX(rodada) 
        FROM estats WHERE idfase = ? AND rodada < ? GROUP BY equipe
    """
    df_ant = pd.read_sql(sql_ant, conex, params=(idfase, rodada_teto))
    stats_ant = {r['equipe']: (r['pos_camp'], r['pts_ganhos'], r['vitorias']) for _, r in df_ant.iterrows()}

    for idx, row in df_rank.iterrows():
        meu_id, adv_id = row['equipe'], row['adversario']
        pos_ant, pts_ant, v_ant = stats_ant.get(meu_id, (0, 0, 0))
        df_rank.at[idx, 'var_pos'] = pos_ant - row['pos_camp'] if pos_ant > 0 else 0
        
        if row['idjogo'] > 0 and adv_id:
            _, pts_ant_adv, v_ant_adv = stats_ant.get(adv_id, (0, 0, 0))
            diff_pts, diff_v = pts_ant - pts_ant_adv, v_ant - v_ant_adv
            df_rank.at[idx, 'confr_direto'] = (diff_pts * 10) + diff_v
            status = 1 if diff_pts > 0 or (diff_pts == 0 and diff_v > 0) else (-1 if diff_pts < 0 or (diff_pts == 0 and diff_v < 0) else 0)
            df_rank.at[idx, 'status_adv'] = status

    # 6. Salvamento
    # [FIX] Apaga linhas prévias da (idfase, rodada) para as equipes do grupo antes do INSERT OR REPLACE.
    # Evita duplicatas geradas pelo UNIQUE(idfase, rodada, equipe, idjogo) quando a mesma rodada foi
    # gravada antes como projeção (idjogo=0) e depois com o jogo real (idjogo=ID).
    if not df_rank.empty:
        equipes_grupo = [int(e) for e in equipes]
        placeholders = ",".join("?" * len(equipes_grupo))
        sql_del_antigas = f"DELETE FROM estats WHERE idfase=? AND rodada=? AND equipe IN ({placeholders})"
        cur.execute(sql_del_antigas, (idfase, rodada_teto, *equipes_grupo))

    sql_ins = """
        INSERT OR REPLACE INTO estats (idfase, rodada, equipe, grupo, pos_camp, pts_ganhos, jogos, vitorias, empates, derrotas, 
        gols_pro, gols_contra, saldo_gols, aprov_total, aprov_mandante, aprov_visitante, hist_jogos, seq_jogos, mando, var_pos, 
        status_adv, confr_direto, idjogo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """
    cur.executemany(sql_ins, [(idfase, rodada_teto, int(r['equipe']), r['grupo'], int(r['pos_camp']), int(r['pts']), int(r['j']), 
        int(r['v']), int(r['e']), int(r['d']), int(r['gp']), int(r['gc']), int(r['sg']), r['aprov_total'], r['aprov_mandante'], 
        r['aprov_visitante'], r['hist_jogos'], int(r['seq_jogos']), r['mando'], int(r['var_pos']), int(r['status_adv']), 
        int(r['confr_direto']), int(r['idjogo'])) for _, r in df_rank.iterrows()])
    conex.commit()
    return len(df_rank), pd.DataFrame(lista_proj)

# --- [FIM] LÓGICA DE ESTATÍSTICAS ---


# --- [INÍCIO] LÓGICA DE PROJEÇÕES (MC e IA) ---

def _get_grupos_da_fase(conex, idfase):
    try:
        df_grupos = pd.read_sql("SELECT DISTINCT grupo FROM jogos WHERE idfase = ?", conex, params=(idfase,))
        if df_grupos.empty: return ['Único']
        return df_grupos['grupo'].tolist()
    except Exception as e:
        print(f"Aviso: Não foi possível ler grupos da tabela 'jogos' ({e}). Usando 'Único'.")
        return ['Único']

def _get_faixas_projecao(conex, idfase):
    try:
        df_faixas = pd.read_sql("SELECT DISTINCT nome_zona FROM fase_zonas WHERE idfase = ?", conex, params=(idfase,))
        if df_faixas.empty: return []
        return df_faixas['nome_zona'].tolist()
    except:
        return []

def _salvar_projecoes_mc(conex, df_mc, idfase):
    """
    Salva na tabela projecoes_mc.
    [CORREÇÃO] SEM DELETE. Usa INSERT OR REPLACE para preservar histórico de outras rodadas.
    """
    if df_mc is None or df_mc.empty: return

    print("[Enriquecimento] Salvando tabela projecoes_mc (Upsert)...")

    cols_target = [
        'idfase', 'rodada', 'equipe', 'simulacoes', 
        'prob_vitoria', 'prob_empate', 'prob_derrota', 
        'pt_max', 'pt_min', 'pt_avg', 'pt_fin_proj'
    ]
    
    df_save = df_mc.copy()
    
    # Preenchimento de defaults
    for col in cols_target:
        if col not in df_save.columns:
            if col.startswith('prob_') or col == 'pt_avg': df_save[col] = 0.0
            else: df_save[col] = 0

    # Tipagem
    df_save['pt_fin_proj'] = df_save['pt_fin_proj'].fillna(0).round().astype(int)
    
    # Insert (Upsert)
    try:
        # NÃO FAZ DELETE GERAL! 
        # O INSERT OR REPLACE resolve conflitos na chave UNIQUE(idfase, rodada, equipe)
        
        df_final = df_save[cols_target]
        df_final.to_sql('projecoes_mc', conex, if_exists='append', index=False,
            method=lambda table, conn, keys, data_iter: conn.executemany(
                f"INSERT OR REPLACE INTO {table.name} ({', '.join(keys)}) VALUES ({', '.join(['?']*len(keys))})", 
                data_iter
            )
        )
        print(f"  > OK: {len(df_final)} registros atualizados em projecoes_mc.")
    except Exception as e:
        print(f"[ERRO] Falha ao salvar projecoes_mc: {e}")
        conex.rollback()
        raise e

def _salvar_projecoes(conex, df_projecoes, idfase, tipo_projecao='ia'):
    """
    Salva projecoes_ia e projecoes_faixa.
    [CORREÇÃO] SEM DELETE. Preserva histórico.
    [CORREÇÃO] Recupera o NOME ORIGINAL da zona removendo apenas o prefixo 'prob_'.
    """
    if df_projecoes is None or df_projecoes.empty: return
    
    try:
        # --- A. Tabela projecoes_ia ---
        # Lógica de prioridade para pontos
        col_origem_pts = None
        if 'pt_fin_proj_ia' in df_projecoes.columns: col_origem_pts = 'pt_fin_proj_ia'
        elif 'pt_fin_proj' in df_projecoes.columns: col_origem_pts = 'pt_fin_proj'
        elif 'pt_avg' in df_projecoes.columns: col_origem_pts = 'pt_avg'
            
        if col_origem_pts:
            cols_ia = ['idfase', 'rodada', 'equipe', 'pt_fin_proj_ia']
            df_ia = df_projecoes.copy()
            df_ia['pt_fin_proj_ia'] = df_ia[col_origem_pts].fillna(0).round().astype(int)
            df_ia['idfase'] = idfase
            
            df_ia[cols_ia].to_sql('projecoes_ia', conex, if_exists='append', index=False,
                method=lambda table, conn, keys, data_iter: conn.executemany(
                    f"INSERT OR REPLACE INTO {table.name} ({', '.join(keys)}) VALUES ({', '.join(['?']*len(keys))})", 
                    data_iter
                )
            )

        # --- B. Tabela projecoes_faixa ---
        # Identifica colunas de probabilidade (prob_...) que NÃO são as de MC (vit/emp/der)
        cols_mc_excluir = ['prob_vitoria', 'prob_empate', 'prob_derrota', 'prob_zona_neutra', 'prob_Zona Neutra', 'prob_Zona_Neutra']
        cols_faixas = [c for c in df_projecoes.columns if c.startswith('prob_') and c not in cols_mc_excluir]
        
        if cols_faixas:
            df_melted = df_projecoes.melt(
                id_vars=['idfase', 'rodada', 'equipe'],
                value_vars=cols_faixas,
                var_name='nome_faixa',
                value_name='probabilidade'
            )
            
            # RECUPERA O NOME ORIGINAL:
            # O ia_preditor agora retorna colunas como "prob_Classificados para a Libertadores"
            # Apenas removemos o prefixo "prob_" e temos o nome original pronto para exibição.
            df_melted['nome_faixa'] = df_melted['nome_faixa'].str.replace('prob_', '', 1)
            
            df_melted['probabilidade'] = df_melted['probabilidade'].fillna(0.0).astype(float)
            
            # Upsert para projecoes_faixa (UNIQUE na chave idfase, rodada, equipe, nome_faixa)
            df_melted.to_sql('projecoes_faixa', conex, if_exists='append', index=False,
                method=lambda table, conn, keys, data_iter: conn.executemany(
                    f"INSERT OR REPLACE INTO {table.name} ({', '.join(keys)}) VALUES ({', '.join(['?']*len(keys))})", 
                    data_iter
                )
            )
            
        conex.commit()
        
    except Exception as e:
        print(f"[ERRO] Falha ao salvar projecoes (IA/Faixa): {e}")
        conex.rollback()
        raise e

def _limpar_projecoes_antigas(conex, idfase, tipo_projecao, rodada_especifica=None):
    try:
        cur = conex.cursor()
        tabelas_pontos = ['projecoes_ia', 'projecoes_mc']
        
        # Limpa projecoes_ia, projecoes_mc e projecoes_faixa
        for tabela in tabelas_pontos:
             if rodada_especifica:
                 cur.execute(f"DELETE FROM {tabela} WHERE idfase = ? AND rodada = ?", (idfase, rodada_especifica))
             else:
                 cur.execute(f"DELETE FROM {tabela} WHERE idfase = ?", (idfase,))
                 
        if rodada_especifica:
            cur.execute(f"DELETE FROM projecoes_faixa WHERE idfase = ? AND rodada = ?", (idfase, rodada_especifica))
        else:
            cur.execute(f"DELETE FROM projecoes_faixa WHERE idfase = ?", (idfase,))
            
        print(f"  > (SQL DELETE) Projeções limpas para idfase {idfase} (Rodada: {rodada_especifica or 'TODAS'}).")
        
    except Exception as e:
        print(f"[ERRO DB] Falha ao preparar limpeza de projeções: {e}")
        conex.rollback()
        raise e

def _organizar_mata_mata(conex, idfase):
    """
    Organiza fases de mata-mata.
    [FIX CRÍTICO 2] Utiliza 'data' e 'hora' ao invés de 'data' e 'horario'.
    """
    print(f"[Enriquecimento] Organizando Mata-Mata para Fase {idfase}...")
    cur = conex.cursor()
    
    # [FIX] Troca horario por hora
    sql_jogos = """
        SELECT idjogo, idmandante, idvisitante, data, hora
        FROM jogos 
        WHERE idfase = ?
    """
    cur.execute(sql_jogos, (idfase,))
    jogos = cur.fetchall()
    
    confrontos = {}
    
    for j in jogos:
        id_jogo = j[0]
        t1 = j[1]
        t2 = j[2]
        # [FIX] Combina data (j[3]) e hora (j[4])
        data_hora_sort = f"{j[3] or '9999-12-31'} {j[4] or '23:59'}"
        
        chave_confronto = tuple(sorted([t1, t2]))
        
        if chave_confronto not in confrontos:
            confrontos[chave_confronto] = []
            
        confrontos[chave_confronto].append({
            'id': id_jogo,
            'data_hora': data_hora_sort, 
            't1': t1,
            't2': t2
        })
    
    updates = []
    
    for pair_ids, lista_jogos in confrontos.items():
        if len(lista_jogos) == 2:
            # Ordena pela data/hora combinada
            lista_jogos.sort(key=lambda x: x['data_hora'])
            
            jogo_ida = lista_jogos[0]
            jogo_volta = lista_jogos[1]
            
            nome_chave = f"Chave {pair_ids[0]}-{pair_ids[1]}"
            
            updates.append((nome_chave, 1, jogo_ida['id']))
            updates.append((nome_chave, 2, jogo_volta['id']))
            
        elif len(lista_jogos) == 1:
            nome_chave = f"Chave {pair_ids[0]}-{pair_ids[1]}"
            updates.append((nome_chave, 1, lista_jogos[0]['id']))

    if updates:
        sql_update = "UPDATE jogos SET grupo = ?, rodada = ? WHERE idjogo = ?"
        cur.executemany(sql_update, updates)
        conex.commit()
        print(f"  > Mata-mata organizado: {len(updates)} jogos atualizados.")
    else:
        print("  > Nenhum confronto de ida e volta detectado para organizar.")

def enriquecer_fase_completa(conex, idfase, rodada_final_sincronizada, treinar_modelo=True, modofull=False):
    """Pipeline completo: Mata-Mata -> Stats (com projeção matemática) -> MC -> IA."""
    print(f"[ENRIQUECIMENTO] Iniciando pipeline para Fase {idfase} (Rodada {rodada_final_sincronizada})...")
    
    # 0. Organiza Mata-Mata
    cur = conex.cursor()
    cur.execute("SELECT tipo_fase FROM fases WHERE idfase = ?", (idfase,))
    row = cur.fetchone()
    tipo_fase = row[0] if row else 'desconhecido'
    
    # [FIX] Purga linhas de rodadas FUTURAS (fantasmas) em estats/projecoes.
    # Ocasionado por calculos historicos que gravaram a rodada atual como sendo maior
    # que a ultima rodada com jogos realizados (ex.: --calcular-ia usando MAX(estats)).
    # Isso prendia o grafico/classificação numa rodada fixa (ghost row) e o MAX(rodada).
    try:
        cur.execute("DELETE FROM estats WHERE idfase = ? AND rodada > ?", (idfase, rodada_final_sincronizada))
        cur.execute("DELETE FROM projecoes_faixa WHERE idfase = ? AND rodada > ?", (idfase, rodada_final_sincronizada))
        cur.execute("DELETE FROM projecoes_ia WHERE idfase = ? AND rodada > ?", (idfase, rodada_final_sincronizada))
        cur.execute("DELETE FROM projecoes_mc WHERE idfase = ? AND rodada > ?", (idfase, rodada_final_sincronizada))
        conex.commit()
    except Exception as e:
        print(f"[AVISO] Falha ao purgar rodadas futuras de estats/projecoes: {e}", file=sys.stderr)

    # [FIX] Remove também linhas órfãs de equipes que não participam mais da
    # fase (ex.: um nome trocado criou um clone "América-RN" dentro da Série B).
    try:
        sql_eq = """
            SELECT idmandante FROM jogos WHERE idfase = ?
            UNION SELECT idvisitante FROM jogos WHERE idfase = ?
        """
        for tabela in ('estats', 'projecoes_ia', 'projecoes_mc', 'projecoes_faixa'):
            cur.execute(
                f"DELETE FROM {tabela} WHERE idfase = ? AND equipe NOT IN ({sql_eq})",
                (idfase, idfase, idfase)
            )
    except Exception as e:
        print(f"[AVISO] Falha ao purgar equipes órfãs: {e}", file=sys.stderr)
    
    if 'mata' in str(tipo_fase).lower() or 'pre' in str(tipo_fase).lower():
        try:
             _organizar_mata_mata(conex, idfase)
        except sqlite3.OperationalError as e:
             # Permite que a sync continue se for um problema de coluna (como 'hora')
             print(f"[ERRO CRÍTICO] Falha no pipeline de enriquecimento para idfase {idfase}: {e}", file=sys.stderr)
             traceback.print_exc(file=sys.stderr)
             return # Aborta o enriquecimento para esta fase

    # 1. Estatísticas e Projeção Matemática (Base)
    print(f"[Enriquecimento] Fase 1: Calculando Estatísticas e Projeção Matemática...")
    df_projecao_matematica = pd.DataFrame() 
    try:
        grupos = _get_grupos_da_fase(conex, idfase)
        for g in grupos:
            if modofull:
                for rodada in range(1, rodada_final_sincronizada + 1):
                    num_salvo, df_proj_grupo = _calcular_estatisticas_por_grupo(conex, idfase, g, rodada)
                    df_projecao_matematica = pd.concat([df_projecao_matematica, df_proj_grupo], ignore_index=True)
            else:
                num_salvo, df_proj_grupo = _calcular_estatisticas_por_grupo(conex, idfase, g, rodada_final_sincronizada)
                df_projecao_matematica = pd.concat([df_projecao_matematica, df_proj_grupo], ignore_index=True)
            
        print(f"  > OK: {len(df_projecao_matematica)} registros de 'estats' calculados.")
    except Exception as e:
        print(f"[ERRO] Falha stats: {e}"); traceback.print_exc(file=sys.stderr); return

    # 2. Monte Carlo (Guardrail) - Geração e PERSISTÊNCIA
    df_projecoes_mc = None
    if IA_PREDITOR_DISPONIVEL:
        try:
            df_projecoes_mc = ia_preditor.gerar_alvos_monte_carlo(conex, idfase)
            if df_projecoes_mc is not None and (isinstance(df_projecoes_mc, pd.DataFrame) and not df_projecoes_mc.empty):
                # [NOVA LINHA CRÍTICA] Salva o Monte Carlo completo AGORA na tabela dedicada.
                _salvar_projecoes_mc(conex, df_projecoes_mc, idfase)
                print(f"  > OK: Guardrail (MC) gerado e persistido.")
            else:
                 print("  > Aviso: Monte Carlo não gerou resultados válidos.")
                 df_projecoes_mc = None
        except Exception as e:
            print(f"[ERRO] Falha Monte Carlo: {e}. Usando Projeção Matemática como fallback.")
            df_projecoes_mc = None
    else:
        print("  > IA não disponível. Pulando Monte Carlo.")

    # 3. Definição de Alvos (Info) - Necessário para a IA
    faixas_projecao = _get_faixas_projecao(conex, idfase)

    # 4. IA (Histórico Rápido)
    df_projecoes_ia = None
    if treinar_modelo and IA_PREDITOR_DISPONIVEL:
        try:
            # FIX CRÍTICO: Removendo 'faixas_projecao' do argumento (4º argumento)
            df_projecoes_ia = ia_preditor.treinar_e_prever_fase(conex, idfase, df_projecoes_mc)
            if df_projecoes_ia is not None:
                 print(f"  > OK: IA gerou previsões para todas as rodadas.")
        except Exception as e:
            print(f"[ERRO] Falha IA: {e}"); traceback.print_exc(file=sys.stderr)

    # 5. Salvamento Híbrido (Orquestração)
    print("[Enriquecimento] Fase 5: Salvando projeções (Lógica Híbrida)...")
    try:
        # Limpa as projeções IA e Faixa, mas deixa o MC salvo (Passo 2)
        _limpar_projecoes_antigas(conex, idfase, tipo_projecao=None) 
        df_final = pd.DataFrame()
        
        # Pega o histórico da IA (se treinou)
        if df_projecoes_ia is not None and not df_projecoes_ia.empty:
            df_ia_hist = df_projecoes_ia[df_projecoes_ia['rodada'] != rodada_final_sincronizada].copy()
            df_final = pd.concat([df_final, df_ia_hist], ignore_index=True)
            print(f"  > Selecionado: Histórico da IA (Rodadas 1-{rodada_final_sincronizada-1})")

        # Pega o Guardrail (MC ou Matemática) para a rodada atual
        df_guardrail = df_projecoes_mc if df_projecoes_mc is not None and not df_projecoes_mc.empty else df_projecao_matematica

        if not df_guardrail.empty:
            if 'pt_fin_proj' in df_guardrail.columns: 
                df_guardrail = df_guardrail.rename(columns={'pt_fin_proj': 'pt_fin_proj_ia'})
            
            df_guardrail['rodada'] = rodada_final_sincronizada
            df_guardrail['idfase'] = idfase
            
            # Remove pt_max e outras colunas que não existem no schema de projecoes_ia antigo
            cols_to_keep = [c for c in df_guardrail.columns if c not in ['pt_max', 'pt_min', 'pt_avg']]
            df_guardrail = df_guardrail[cols_to_keep]
            
            df_final = pd.concat([df_final, df_guardrail], ignore_index=True)
            print(f"  > Selecionado: Guardrail (Rodada {rodada_final_sincronizada}).")
            
        # Salva o DataFrame Híbrido na tabela projecoes_ia
        if not df_final.empty:
            _salvar_projecoes(conex, df_final, idfase, 'ia')
            print(f"  > OK: Projeções Híbridas salvas com sucesso na tabela projecoes_ia.")
        else:
             print("  > Aviso: Nenhum dado de projeção (IA, MC ou Matemática) foi salvo.")

        conex.commit() 

    except Exception as e:
        print(f"[ERRO] Falha ao salvar projeções híbridas: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        conex.rollback()

    print(f"[Enriquecimento] Pipeline concluído para idfase {idfase}.")

if __name__ == "__main__":
    print("--- Teste do Enriquecimento ---")
    enriquecer_dados_wikipedia("https://pt.wikipedia.org/wiki/Clube_de_Regatas_do_Flamengo")