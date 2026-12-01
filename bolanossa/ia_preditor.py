#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa 5.5.2 - Módulo Preditivo (IA)
Versão 5.6.1

- [FIX CRÍTICO] Corrige 'KeyError: "['equipe'] not in index"'
  ao remover 'drop=True' da função 'reset_index()'.
- [FIX CRÍTICO] Corrige lógica circular de definição de alvos.
  - O script não lê mais 'projecoes_faixa' (resultados)
    para definir os alvos de treino.
  - O script agora lê 'fase_zonas' (definições) e usa
    'ALVO_posicao_final' para criar os alvos de treino
    corretamente.
- (Baseado na v5.5.1)
"""

import pandas as pd
from sklearn.linear_model import LinearRegression, LogisticRegression, HuberRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
import numpy as np
import sqlite3
import sys
import re
from collections import defaultdict
from functools import cmp_to_key
import unicodedata
try:
    from . import calculo_forca
    from . import criterios_desempate
except (ImportError, ValueError):
    from . import calculo_forca  # type: ignore
    from . import criterios_desempate  # type: ignore

# Parâmetros para controle do treinamento
LOGISTIC_REGRESSION_PARAMS = {
    'class_weight': 'balanced', 
    'max_iter': 1000,
    'solver': 'liblinear', 
    'random_state': 42
}

# --- Constante de Simulação ---
# 100 mil simulações dão resolução de 0,001% e permitem capturar combinações
# raras de resultados (ex.: um time com ~0,03% de risco de rebaixamento).
NUM_SIMULACOES = 100000
# Fases inteiras (380 jogos) não precisam de tanta resolução e estourariam
# memória/CPU. Limita o total de desfechos simulados por fase.
MAX_DESFECHOS_MC = 8_000_000

# (Copie as funções de lógica de Regressão Logística existentes, se houver)
# ex: LOGISTIC_REGRESSION_PARAMS = {...}

# --- [INÍCIO] Funções do Motor Monte Carlo (NOVAS) ---
# (Toda esta lógica é nova para este ficheiro)

def _get_dados_simulacao_mc(conex, idfase):
    """
    (v5.6.1) Busca os dados essenciais para a simulação MC.
    (Esta função vive agora no ia_preditor.py)
    """
    try:
        cur = conex.cursor()
        cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (idfase,))
        res_rodada = cur.fetchone()
        rodada_atual = res_rodada[0] if res_rodada and res_rodada[0] is not None else 0
        
        if rodada_atual == 0:
            print(f"[MC] Fase {idfase} sem jogos realizados. Inicializando equipes para predição pré-torneio...")
            # Busca equipes da fase através da tabela de jogos
            sql_equipes = """
                SELECT DISTINCT idmandante as idequipe FROM jogos WHERE idfase = ?
                UNION
                SELECT DISTINCT idvisitante as idequipe FROM jogos WHERE idfase = ?
            """
            df_equipes_fase = pd.read_sql(sql_equipes, conex, params=(idfase, idfase))
            
            if df_equipes_fase.empty:
                print("[MC] ERRO: Nenhuma equipe encontrada para esta fase. Abortando MC.", file=sys.stderr)
                return None, None, None, None, None
            
            # Cria DataFrame inicial (Zerado)
            df_class = pd.DataFrame({
                'equipe': df_equipes_fase['idequipe'],
                'grupo': 'Único',
                'pts_ganhos': 0, 'vitorias': 0, 'empates': 0, 'derrotas': 0,
                'gols_pro': 0, 'gols_contra': 0, 'saldo_gols': 0, 'jogos': 0
            }).set_index('equipe')
            
            # Tenta recuperar grupos reais se existirem
            cur.execute("SELECT DISTINCT idmandante, grupo FROM jogos WHERE idfase = ?", (idfase,))
            grupos_map = {r[0]: r[1] for r in cur.fetchall()}
            for eq_id in df_class.index:
                if eq_id in grupos_map: df_class.at[eq_id, 'grupo'] = grupos_map[eq_id]
        else:
            sql_class = """
            SELECT equipe, grupo, pts_ganhos, vitorias, empates, derrotas, 
                   gols_pro, gols_contra, (gols_pro - gols_contra) as saldo_gols, jogos
            FROM estats
            WHERE idfase = ? AND rodada = ?
            """
            df_class = pd.read_sql(sql_class, conex, params=(idfase, rodada_atual))
            df_class = df_class.set_index('equipe')
        
    except Exception as e:
        print(f"[MC] ERRO ao buscar dados iniciais: {e}", file=sys.stderr)
        return None, None, None, None, None

    sql_jogos = "SELECT idjogo, idmandante, idvisitante, rodada, grupo FROM jogos WHERE idfase = ? AND realizado = 0 ORDER BY rodada"
    df_jogos_futuros = pd.read_sql(sql_jogos, conex, params=(idfase,))
    
    sql_zonas = "SELECT nome_zona, pos_inicio, pos_fim FROM fase_zonas WHERE idfase = ? AND (rodada_fim_vigencia = 0 OR rodada_fim_vigencia IS NULL)"
    df_zonas = pd.read_sql(sql_zonas, conex, params=(idfase,))

    try:
        cur.execute("SELECT tipo_fase FROM fases WHERE idfase = ?", (idfase,))
        tipo_fase_db = cur.fetchone()[0]
    except Exception:
        tipo_fase_db = 'pontos_corridos'

    # [FIX v5.6.1] Adiciona "Título" virtual e corrige o erro .append()
    # [FIX] Fases classificatórias (ex.: fase de liga da UCL) não decidem título:
    # as zonas são vagas de oitavas/playoffs. Não criar "Título" nesses casos.
    if tipo_fase_db == 'pontos_corridos' or (tipo_fase_db == 'grupos' and len(df_class['grupo'].unique()) == 1):
        nomes_zonas = [str(z).lower() for z in df_zonas['nome_zona'].tolist()]
        titulo_existente = any(
            any(k in n for k in ('título', 'titulo', 'campe')) for n in nomes_zonas
        )
        classificatoria = any(
            any(k in n for k in ('oitava', 'playoff', 'eliminat', 'quartas', 'semi', 'final'))
            for n in nomes_zonas
        )
        if not titulo_existente and not classificatoria:
            print("[MC] (Info) Adicionando zona 'Título' virtual.")
            df_titulo_novo = pd.DataFrame([{'nome_zona':'Título', 'pos_inicio':1, 'pos_fim':1}])
            # [FIX v5.5.4] Troca .append por pd.concat
            df_zonas = pd.concat([df_zonas, df_titulo_novo], ignore_index=True)

    return df_class, df_jogos_futuros, df_zonas, tipo_fase_db, rodada_atual

def _sanitize_key_internal(name):
    """
    Sanitiza apenas para uso INTERNO (chave de dicionário/cálculo).
    O usuário final nunca verá isso.
    """
    if not name: return "z_desc"
    name = unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode('utf-8')
    name = re.sub(r'[\s\-\(\)/]+', '_', name).lower()
    return re.sub(r'[^\w_]', '', name)

def _get_confrontos_diretos_mc(conex, idfase, idx):
    """Confrontos diretos já realizados na fase.

    Retorna {(indice_lo, indice_hi): [pontos_lo, pontos_hi, gols_lo, gols_hi]}.
    É o critério 4 do regulamento (após vitórias, saldo e gols pró).
    """
    duelos = {}
    cur = conex.cursor()
    cur.execute("""
        SELECT idmandante, idvisitante, gol_mandante, gol_visitante
        FROM jogos
        WHERE idfase = ? AND realizado = 1
          AND gol_mandante IS NOT NULL AND gol_visitante IS NOT NULL
    """, (idfase,))
    for idm, idv, gm, gv in cur.fetchall():
        if idm not in idx or idv not in idx:
            continue
        a, b = idx[idm], idx[idv]
        lo, hi = min(a, b), max(a, b)
        d = duelos.setdefault((lo, hi), [0, 0, 0, 0])
        pa, pb = (gm, gv) if a == lo else (gv, gm)
        d[0] += 3 if pa > pb else (1 if pa == pb else 0)
        d[1] += 3 if pb > pa else (1 if pa == pb else 0)
        d[2] += pa
        d[3] += pb
    return duelos

def _lambdas_gols_mc(forca):
    """Transforma a 'força' em médias de gols (Poisson) para mandante/visitante."""
    base = 1.35 * (np.asarray(forca, dtype=float) / 5.0) ** 0.8
    return np.clip(base * 1.08, 0.25, 3.5), np.clip(base, 0.25, 3.5)

def _posicoes_finais_mc(pts, vits, gf, gc, grupos, duelos, tipo_fase, criterios):
    """Classificação final aplicando os critérios configurados para a fase.

    'criterios' vem de criterios_desempate.resolver(): fase > campeonato >
    preset da liga > padrão. 'pontos' é sempre o primeiro e 'ordem_tabela'
    o último (substitui o sorteio, que não é simulável).
    """
    n = len(pts)
    crits = [c for c in (criterios or []) if c in criterios_desempate.CRITERIOS_VALIDOS]
    if 'pontos' not in crits:
        crits.insert(0, 'pontos')
    if 'ordem_tabela' not in crits:
        crits.append('ordem_tabela')

    def h2h(x, lo, hi, d):
        if x == lo:
            return (d[0], d[2] - d[3], d[2])
        return (d[1], d[3] - d[2], d[3])

    def cmp_equipes(a, b):
        for criterio in crits:
            if criterio == 'pontos':
                if pts[a] != pts[b]:
                    return -1 if pts[a] > pts[b] else 1
            elif criterio == 'vitorias':
                if vits[a] != vits[b]:
                    return -1 if vits[a] > vits[b] else 1
            elif criterio == 'saldo_gols':
                sa, sb = gf[a] - gc[a], gf[b] - gc[b]
                if sa != sb:
                    return -1 if sa > sb else 1
            elif criterio == 'gols_pro':
                if gf[a] != gf[b]:
                    return -1 if gf[a] > gf[b] else 1
            elif criterio == 'confronto_direto':
                lo, hi = (a, b) if a < b else (b, a)
                d = duelos.get((lo, hi))
                if d:
                    ta, tb = h2h(a, lo, hi, d), h2h(b, lo, hi, d)
                    for x, y in zip(ta, tb):
                        if x != y:
                            return -1 if x > y else 1
            elif criterio in ('cartoes_vermelhos', 'cartoes_amarelos'):
                # Não há cartões no banco; critério ignorado (vide aviso abaixo).
                continue
            elif criterio == 'ordem_tabela':
                return -1 if a < b else (1 if a > b else 0)
        return 0

    chave_cmp = cmp_to_key(cmp_equipes)
    posicoes = [0] * n
    if tipo_fase == 'grupos':
        por_grupo = defaultdict(list)
        for i, g in enumerate(grupos):
            por_grupo[g].append(i)
        for membros in por_grupo.values():
            for pos, i in enumerate(sorted(membros, key=chave_cmp), 1):
                posicoes[i] = pos
    else:
        for pos, i in enumerate(sorted(range(n), key=chave_cmp), 1):
            posicoes[i] = pos
    return posicoes

def gerar_alvos_monte_carlo(conex, idfase):
    """
    Simula o campeonato N vezes com placares (Poisson) e aplica os critérios
    de desempate configurados para a fase (fase > campeonato > preset da liga).
    """
    print(f"[MC] Iniciando Monte Carlo (N={NUM_SIMULACOES}) para idfase {idfase}...")
    criterios, origem = criterios_desempate.resolver(conex, idfase)
    print(f"[MC] Desempate ({origem}): {criterios_desempate.formatar(criterios)}")
    if any(c in criterios for c in ('cartoes_vermelhos', 'cartoes_amarelos')):
        print("[MC] AVISO: cartões não estão no banco; critério ignorado.", file=sys.stderr)

    df_class_atual, df_jogos_futuros, df_zonas, tipo_fase, rodada_atual = _get_dados_simulacao_mc(conex, idfase)
    if df_class_atual is None:
        return None
    if df_jogos_futuros.empty:
        return None

    print("[MC] Calculando pesos históricos...")
    fator_hist = {}
    try:
        fator_hist = calculo_forca.obter_forca_historica(conex, idfase)
    except Exception as e:
        print(f"[MC] Aviso: Falha ao obter força histórica ({e}). Usando apenas dados atuais.")

    zonas_map_interno = []
    mapa_reversao = {}  # chave interna -> nome original da zona
    for zona in df_zonas.itertuples():
        chave_clean = _sanitize_key_internal(zona.nome_zona)
        zonas_map_interno.append((chave_clean, zona.pos_inicio, zona.pos_fim))
        mapa_reversao[chave_clean] = zona.nome_zona

    lista_equipes = df_class_atual.index.tolist()
    idx = {eq: i for i, eq in enumerate(lista_equipes)}
    n = len(lista_equipes)

    def _coluna_int(nome, padrao=0):
        if nome in df_class_atual.columns:
            return np.array([int(df_class_atual.loc[eq, nome] or 0) for eq in lista_equipes], dtype=np.int32)
        return np.full(n, padrao, dtype=np.int32)

    pts0 = _coluna_int('pts_ganhos')
    vit0 = _coluna_int('vitorias')
    gf0 = _coluna_int('gols_pro')
    gc0 = _coluna_int('gols_contra')
    jogos0 = _coluna_int('jogos', 1)
    grupos = ([df_class_atual.loc[eq, 'grupo'] for eq in lista_equipes]
              if 'grupo' in df_class_atual.columns else ['Único'] * n)

    forca_base = np.array([
        (pts0[i] / (jogos0[i] * 3)) * 10 if jogos0[i] > 0 else 5.0
        for i in range(n)
    ], dtype=float)
    forca = forca_base * np.array([fator_hist.get(eq, 1.0) for eq in lista_equipes], dtype=float)

    jogos_lista = [(idx[j.idmandante], idx[j.idvisitante])
                   for j in df_jogos_futuros.itertuples()
                   if j.idmandante in idx and j.idvisitante in idx]
    if not jogos_lista:
        return None

    # Fases com poucos jogos pendentes mantêm a resolução alta (importante para
    # capturar combinações raras na última rodada); fases inteiras são limitadas
    # para não estourar memória nem tempo.
    n_sims = NUM_SIMULACOES
    if n_sims * len(jogos_lista) > MAX_DESFECHOS_MC:
        n_sims = max(2000, MAX_DESFECHOS_MC // len(jogos_lista))
        print(f"[MC] (Info) {len(jogos_lista)} jogos pendentes: reduzindo para N={n_sims}.")

    lam_m, lam_v = _lambdas_gols_mc(forca)
    gerador = np.random.default_rng()
    gols_m = gerador.poisson(lam_m[[m for m, _ in jogos_lista]], size=(n_sims, len(jogos_lista)))
    gols_v = gerador.poisson(lam_v[[v for _, v in jogos_lista]], size=(n_sims, len(jogos_lista)))
    duelos_base = _get_confrontos_diretos_mc(conex, idfase, idx)

    # Contadores
    pontos_finais_por_equipe = defaultdict(list)
    contagem_zonas_interna = defaultdict(lambda: defaultdict(int))

    # --- 2. LOOP SIMULAÇÃO ---
    print("[MC] Simulando...")
    for s in range(n_sims):
        pts = pts0.copy()
        vits = vit0.copy()
        gf = gf0.copy()
        gc = gc0.copy()
        duelos = {k: v.copy() for k, v in duelos_base.items()}

        for j, (m, v) in enumerate(jogos_lista):
            gm, gv = int(gols_m[s, j]), int(gols_v[s, j])
            pts[m] += 3 if gm > gv else (1 if gm == gv else 0)
            pts[v] += 3 if gv > gm else (1 if gm == gv else 0)
            if gm > gv:
                vits[m] += 1
            elif gv > gm:
                vits[v] += 1
            gf[m] += gm; gc[m] += gv
            gf[v] += gv; gc[v] += gm

            lo, hi = (m, v) if m < v else (v, m)
            d = duelos.setdefault((lo, hi), [0, 0, 0, 0])
            pa, pb = (gm, gv) if m == lo else (gv, gm)
            d[0] += 3 if pa > pb else (1 if pa == pb else 0)
            d[1] += 3 if pb > pa else (1 if pa == pb else 0)
            d[2] += pa
            d[3] += pb

        posicoes = _posicoes_finais_mc(pts, vits, gf, gc, grupos, duelos, tipo_fase, criterios)
        for i, pos in enumerate(posicoes):
            equipe_id = lista_equipes[i]
            pontos_finais_por_equipe[equipe_id].append(int(pts[i]))
            for chave_clean, ini, fim in zonas_map_interno:
                if ini <= pos <= fim:
                    contagem_zonas_interna[equipe_id][chave_clean] += 1

    # --- 3. REVERSÃO E COMPILAÇÃO (VOLTA PARA O NOME ORIGINAL) ---
    print(f"[MC] Compilando resultados com nomes originais...")
    resultados_finais = []
    
    # Palavras-chave para agrupar V/E/D (usando as chaves limpas para checagem segura)
    keys_titulo = ['titulo', 'campeao']
    keys_rebaixamento = ['rebaixamento', 'rebaixados', 'serie_b']
    
    for equipe_id in df_class_atual.index:
        # Stats Pontos
        lista_pts = pontos_finais_por_equipe[equipe_id]
        if lista_pts:
            pt_avg = np.mean(lista_pts)
            pt_max = np.max(lista_pts)
            pt_min = np.min(lista_pts)
        else:
            pt_avg = pt_max = pt_min = df_class_atual.loc[equipe_id, 'pts_ganhos']

        # Stats Zonas (Reverte a chave)
        probs_zonas = {}
        prob_vitoria_calc = 0.0
        prob_derrota_calc = 0.0
        
        for chave_clean, nome_original in mapa_reversao.items():
            # Recupera contagem usando chave interna
            contagem = contagem_zonas_interna[equipe_id].get(chave_clean, 0)
            prob = contagem / n_sims
            
            # Cria coluna de saída com prefixo 'prob_' + NOME ORIGINAL (ex: prob_Classificados para a Libertadores)
            # Isso permite que o .melt() no enriquecimento capture a coluna, mas mantenha o nome bonito.
            coluna_saida = f"prob_{nome_original}" 
            probs_zonas[coluna_saida] = prob
            
            # Agrupamento V/E/D
            if any(k in chave_clean for k in keys_titulo):
                prob_vitoria_calc += prob
            elif any(k in chave_clean for k in keys_rebaixamento):
                prob_derrota_calc += prob
        
        prob_empate_calc = max(0.0, 1.0 - (prob_vitoria_calc + prob_derrota_calc))
        
        res = {
            'idfase': idfase,
            'rodada': rodada_atual,
            'equipe': equipe_id,
            'simulacoes': n_sims,
            'pt_max': int(pt_max),
            'pt_min': int(pt_min),
            'pt_avg': float(pt_avg),
            'pt_fin_proj': int(round(pt_avg)),
            'prob_vitoria': float(prob_vitoria_calc),
            'prob_empate': float(prob_empate_calc),
            'prob_derrota': float(prob_derrota_calc)
        }
        res.update(probs_zonas) # Adiciona as colunas com nomes originais
        resultados_finais.append(res)

    return pd.DataFrame(resultados_finais)

# --- [FIM] Funções do Motor Monte Carlo ---

def _get_features(conex, idfase, df_alvos_mc):
    """
    (MODIFICADA v5.6.1)
    Busca 'estats' e junta com os Alvos (targets) do Monte Carlo.
    """
    print(f"[IA-Preditor] 1. Buscando dados da 'estats' para idfase {idfase}...")
    try:
        sql = """
        SELECT 
            idfase, rodada, equipe, pos_camp, pts_ganhos, vitorias, gols_pro, saldo_gols,
            grupo
        FROM estats
        WHERE idfase = ?
        ORDER BY equipe, rodada
        """
        df = pd.read_sql(sql, conex, params=(idfase,))
    except Exception as e:
        print(f"ERRO CRÍTICO ao buscar dados de 'estats': {e}", file=sys.stderr)
        return pd.DataFrame(), [], []

    if df.empty:
        print("[IA-Preditor] Aviso: Nenhum dado de 'estats' encontrado.")
        return pd.DataFrame(), [], []

    print(f"[IA-Preditor] 2. Criando 'features' (ex: momentum)...")
    
    df = df.set_index(['equipe', 'rodada']).sort_index()
    
    df_diff = df.groupby(level='equipe')[['pts_ganhos', 'gols_pro']].diff().fillna(0)
    df['momentum_5j'] = df_diff.groupby(level='equipe')['pts_ganhos'].rolling(5, min_periods=1).sum().reset_index(level=0, drop=True)
    df['media_gols_pro'] = df_diff.groupby(level='equipe')['gols_pro'].rolling(5, min_periods=1).mean().reset_index(level=0, drop=True)
    
    df['momentum_5j'] = df['momentum_5j'].fillna(0)
    df['media_gols_pro'] = df['media_gols_pro'].fillna(0)

    print(f"[IA-Preditor] 3. Usando Alvos (Targets) do Monte Carlo...")
    
    if df_alvos_mc is None or df_alvos_mc.empty:
        print("[IA-Preditor] ERRO: Dados do Monte Carlo (Alvos) não recebidos. Abortando IA.", file=sys.stderr)
        return pd.DataFrame(), [], []

    alvos_cols = [c for c in df_alvos_mc.columns if c.startswith('prob_') or c.startswith('pos_fin_proj')]
    mapa_renomear_alvos = {}
    
    if 'pos_fin_proj_mc' in df_alvos_mc.columns:
         mapa_renomear_alvos['pos_fin_proj_mc'] = 'ALVO_posicao_final_mc'
         
    target_faixa_info = [] # (NomeAlvo, NomeOriginal)

    for col in alvos_cols:
        if col.startswith('prob_'):
            nome_original = col.replace('prob_', '', 1)
            nome_alvo = f'ALVO_{col}'
            mapa_renomear_alvos[col] = nome_alvo
            target_faixa_info.append((nome_alvo, nome_original))

    df_alvos = df_alvos_mc[['equipe'] + list(mapa_renomear_alvos.keys())].copy()
    df_alvos = df_alvos.rename(columns=mapa_renomear_alvos)

    df = df.reset_index().merge(df_alvos, on='equipe', how='left')
    
    alvos_existentes = [col for col in df.columns if col.startswith('ALVO_')]
    if not alvos_existentes:
         print("[IA-Preditor] ERRO: Nenhum alvo (ALVO_*) foi gerado/juntado.")
         return pd.DataFrame(), [], []

    return df, alvos_existentes, target_faixa_info

def treinar_e_prever_fase(conex, idfase, df_alvos_mc):
    
    """
    (MODIFICADA v5.6.2)
    Recebe os dados do MC (df_alvos_mc) para treinar.
    [FIX] Usa LinearRegression (REGRESSOR) em vez de
    LogisticRegression (CLASSIFICADOR) para treinar os
    alvos de probabilidade (contínuos) vindos do MC.
    """
    
    df, alvos_existentes, target_faixa_info = _get_features(conex, idfase, df_alvos_mc)
    
    if df.empty:
        return None
        
    if not target_faixa_info:
         print("[IA-Preditor] Aviso: Nenhum alvo de faixa (ALVO_prob_*) encontrado. Pulando treino de classificação.")
         
    features_list = ['pos_camp', 'pts_ganhos', 'vitorias', 'gols_pro', 'saldo_gols', 'momentum_5j', 'media_gols_pro']

    for col in features_list:
        if col not in df:
            df[col] = np.nan
            
    df_treino = df.dropna(subset=alvos_existentes).copy() 
    
    if df_treino.empty:
        print("[IA-Preditor] Aviso: Nenhum dado de treino válido (IA/MC). Impossível treinar.")
        return None
        
    if df_treino['rodada'].nunique() < 2 and len(df_treino) < 50:
        print(f"[IA-Preditor] Aviso: Poucos dados de treino ({len(df_treino)} linhas). O modelo pode ser impreciso.")
        if df['rodada'].max() < 5:
             print("[IA-Preditor] Pulando treino de IA (muito cedo).")
             return None

    print(f"[IA-Preditor] 4. Pré-processando e Treinando Modelos...")
    
    imputer = SimpleImputer(strategy='median')
    scaler = StandardScaler()

    X_treino_raw = df_treino[features_list]
    X_treino = imputer.fit_transform(X_treino_raw)
    X_treino = scaler.fit_transform(X_treino)

    modelos = {}

    # --- Treinamento ---
    alvo_pontos_nome = 'ALVO_posicao_final_mc'
    
    if alvo_pontos_nome in df_treino.columns:
        model_pontos = LinearRegression()
        model_pontos.fit(X_treino, df_treino[alvo_pontos_nome])
        modelos['pt_fin_proj_ia'] = model_pontos
    else:
        print(f"[IA-Preditor] Aviso: Alvo '{alvo_pontos_nome}' não encontrado.")

    for (alvo_col_nome_limpo, alvo_nome_original) in target_faixa_info:
        model_name = f'prob_{alvo_nome_original}'
        
        if alvo_col_nome_limpo not in df_treino.columns:
             print(f"  > Pulando treino para '{alvo_nome_original}': Alvo não encontrado.")
             continue
             
        # --- [FIX v5.6.2] ---
        # O alvo (alvo_col_nome_limpo) é CONTÍNUO (ex: 0.75)
        # vindo do Monte Carlo. Não podemos usar LogisticRegression (Classificador).
        # Devemos usar LinearRegression (Regressor).
        
        # [CÓDIGO ANTIGO (ERRADO)]
        # if df_treino[alvo_col_nome_limpo].nunique() < 2:
        #    print(f"  > Pulando treino para '{alvo_nome_original}': Sem variação (MC).")
        #    continue
        # model = LogisticRegression(**LOGISTIC_REGRESSION_PARAMS)
        
        # [CÓDIGO NOVO (CORRETO)]
        print(f"  > Treinando Regressor Linear para: {model_name}")
        model = LinearRegression()
        # --- [FIM DO FIX] ---
        
        model.fit(X_treino, df_treino[alvo_col_nome_limpo])
        modelos[model_name] = model

    if not modelos:
        print("[IA-Preditor] ERRO: Nenhum modelo foi treinado com sucesso.")
        return None

    # --- Geração de Previsões ---
    print(f"[IA-Preditor] 5. Gerando previsões para todas as rodadas...")
    
    X_prever_raw = df[features_list]
    X_prever = imputer.transform(X_prever_raw)
    X_prever = scaler.transform(X_prever)

    df_resultados = df[['idfase', 'rodada', 'equipe']].copy()
    
    for model_name, model in modelos.items():
        if model_name.startswith('prob_'):
            
            # --- [FIX v5.6.2] ---
            # LinearRegression não tem '.predict_proba()'.
            # Usamos '.predict()'
            
            # [CÓDIGO ANTIGO (ERRADO)]
            # df_resultados[model_name] = model.predict_proba(X_prever)[:, 1]
            
            # [CÓDIGO NOVO (CORRETO)]
            df_resultados[model_name] = model.predict(X_prever)
            # --- [FIM DO FIX] ---
            
        else:
            df_resultados[model_name] = model.predict(X_prever)

    # --- LÓGICA DE NORMALIZAÇÃO (v5.5.4) ---
    # (Esta lógica já trata valores < 0 ou > 1 que 
    # a LinearRegression possa prever)
    
    prob_cols_total = [c for c in df_resultados.columns if c.startswith('prob_')]
    
    if prob_cols_total:
        titulo_col = [c for c in prob_cols_total if 'título' in c.lower() or 'titulo' in c.lower()]
        zonas_exclusivas_cols = [c for c in prob_cols_total if c not in titulo_col]

        if zonas_exclusivas_cols:
            # Garante que as previsões não sejam negativas
            df_resultados[zonas_exclusivas_cols] = df_resultados[zonas_exclusivas_cols].clip(lower=0.0)
            soma_zonas = df_resultados[zonas_exclusivas_cols].sum(axis=1)
            # Garante que a Zona Neutra não seja negativa
            df_resultados['prob_Zona Neutra'] = (1.0 - soma_zonas).clip(lower=0.0)

            zonas_para_normalizar = zonas_exclusivas_cols + ['prob_Zona Neutra']
            soma_total_normalizar = df_resultados[zonas_para_normalizar].sum(axis=1)
            soma_total_normalizar[soma_total_normalizar == 0] = 1.0
            
            df_resultados[zonas_para_normalizar] = df_resultados[zonas_para_normalizar].div(soma_total_normalizar, axis=0)

        if titulo_col:
             # Garante que o Título fique entre 0 e 1
             df_resultados[titulo_col] = df_resultados[titulo_col].clip(lower=0.0, upper=1.0)

    print(f"[IA-Preditor] 6. Previsões de IA concluídas.")
    return df_resultados
    
def treinar_e_prever_pontuacao(conex, idfase_atual):
    """
    1. Busca histórico de TODAS as fases de pontos corridos arquivadas (arquivo=1).
    2. Treina um modelo de Regressão (HuberRegressor - robusto a outliers).
    3. Prevê a pontuação final para a fase atual.
    """
    print(f"[IA-Preditor] Iniciando projeção de pontos (Treino Global)...")

    # --- 1. COLETA DE DADOS DE TREINO (HISTÓRICO) ---
    # Buscamos dados de temporadas passadas para ensinar a IA
    # O 'target' (y) será a pontuação final real que o time obteve.
    sql_treino = """
    SELECT 
        e.rodada, 
        e.pt_ganhos as pontos_atuais, 
        e.vitorias, 
        e.saldo_gols,
        e.aprov_mandante,
        e.aprov_visitante,
        -- O alvo é o máximo de pontos que aquele time fez naquela fase
        (SELECT MAX(pt_ganhos) FROM estats e2 WHERE e2.idfase = e.idfase AND e2.equipe = e.equipe) as target_pontos_finais
    FROM estats e
    JOIN fases f ON e.idfase = f.idfase
    JOIN temporadas t ON f.idtemporada = t.idtemporada
    WHERE t.arquivo = 1 -- Apenas campeonatos finalizados
      AND f.tipo_fase = 'pontos_corridos'
      AND e.rodada > 5 -- Ignora rodadas muito iniciais (muito ruído)
    """
    
    try:
        df_treino = pd.read_sql(sql_treino, conex)
    except Exception as e:
        print(f"[IA] Erro ao ler histórico: {e}")
        df_treino = pd.DataFrame()

    # Se não tiver histórico suficiente, usamos um modelo heurístico simples
    tem_historico = len(df_treino) > 100
    
    if tem_historico:
        print(f"[IA] Treinando com {len(df_treino)} registros históricos...")
        X_train = df_treino[['rodada', 'pontos_atuais', 'vitorias', 'saldo_gols', 'aprov_mandante', 'aprov_visitante']]
        y_train = df_treino['target_pontos_finais']
        
        # Modelo Robusto (Huber) ignora times muito fora da curva ao treinar
        modelo = make_pipeline(SimpleImputer(strategy='mean'), StandardScaler(), HuberRegressor())
        modelo.fit(X_train, y_train)
    else:
        print("[IA] Histórico insuficiente. Usando projeção linear simples.")
        modelo = None

    # --- 2. PREPARAÇÃO DOS DADOS ATUAIS (FASE ATUAL) ---
    sql_atual = """
    SELECT 
        equipe,
        rodada, 
        pt_ganhos as pontos_atuais, 
        vitorias, 
        saldo_gols,
        aprov_mandante,
        aprov_visitante
    FROM estats 
    WHERE idfase = ?
    AND rodada = (SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1)
    """
    df_atual = pd.read_sql(sql_atual, conex, params=(idfase_atual, idfase_atual))
    
    if df_atual.empty:
        return None

    # --- 3. PREDIÇÃO ---
    if modelo:
        X_pred = df_atual[['rodada', 'pontos_atuais', 'vitorias', 'saldo_gols', 'aprov_mandante', 'aprov_visitante']]
        df_atual['projecao_ia'] = modelo.predict(X_pred)
    else:
        # Fallback: Regra de 3 simples se não tiver IA (Pontos / Rodadas * TotalRodadas)
        # Assumindo 38 rodadas como padrão se não souber
        df_atual['projecao_ia'] = (df_atual['pontos_atuais'] / df_atual['rodada']) * 38

    # Arredonda para inteiro (ninguém faz 55.4 pontos)
    df_atual['projecao_ia'] = df_atual['projecao_ia'].round().astype(int)
    
    # Retorna DataFrame apenas com Equipe e Projeção
    return df_atual[['equipe', 'projecao_ia']]