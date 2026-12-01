#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Cálculo de Força Histórica (v1.0.0)
Implementa pesos baseados no histórico:
- Clubes: Últimos 10 anos.
- Seleções/Copas: Últimas 5 edições.
"""

import sqlite3
import pandas as pd
from datetime import datetime

def obter_forca_historica(conex, idfase):
    """
    Calcula o aproveitamento histórico das equipes da fase.
    Retorna um dicionário {idequipe: fator_forca}.
    """
    cur = conex.cursor()
    
    # 1. Identifica o tipo de campeonato e a temporada atual
    cur.execute("""
        SELECT c.idcampeonato, c.nome, c.tipo_campeonato, t.ano, t.idtemporada
        FROM fases f
        JOIN temporadas t ON f.idtemporada = t.idtemporada
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        WHERE f.idfase = ?
    """, (idfase,))
    info = cur.fetchone()
    if not info: return {}
    
    id_camp, nome_camp, tipo_camp, ano_atual, id_temp_atual = info
    is_copa = "Copa do Mundo" in nome_camp or tipo_camp == 'selecao'
    
    # 2. Define a janela de busca
    if is_copa:
        # Busca as últimas 5 edições (temporadas) deste campeonato
        cur.execute("""
            SELECT idtemporada FROM temporadas 
            WHERE idcampeonato = ? AND ano <= ?
            ORDER BY ano DESC LIMIT 5
        """, (id_camp, ano_atual))
        ids_historico = [r[0] for r in cur.fetchall()]
        print(f"[Força] Modo Seleção: Analisando as últimas {len(ids_historico)} edições.")
    else:
        # Busca os últimos 10 anos
        ano_limite = ano_atual - 10
        cur.execute("""
            SELECT idtemporada FROM temporadas 
            WHERE idcampeonato = ? AND ano >= ? AND ano <= ?
        """, (id_camp, ano_limite, ano_atual))
        ids_historico = [r[0] for r in cur.fetchall()]
        print(f"[Força] Modo Clube: Analisando histórico desde {ano_limite}.")

    if not ids_historico:
        return {}

    # 3. Calcula aproveitamento médio no histórico (apenas jogos realizados)
    # Filtramos para não pegar a temporada atual se ela estiver muito no início? 
    # Não, pegamos tudo para compor a "foto" mais recente.
    
    placeholder = ",".join(["?"] * len(ids_historico))
    sql_hist = f"""
        SELECT equipe, SUM(pts_ganhos) as pts, SUM(jogos) as j
        FROM estats e
        JOIN fases f ON e.idfase = f.idfase
        WHERE f.idtemporada IN ({placeholder})
        GROUP BY equipe
    """
    df_hist = pd.read_sql(sql_hist, conex, params=tuple(ids_historico))
    
    if df_hist.empty:
        return {}

    # Calcula aproveitamento (0.0 a 1.0)
    # Evita divisão por zero
    df_hist = df_hist[df_hist['j'] > 0]
    df_hist['aprov'] = df_hist['pts'] / (df_hist['j'] * 3)
    
    # Normaliza para um fator (0.8 a 1.2) para não distorcer demais a simulação atual
    # Se o time tem 100% de aproveitamento histórico, ganha bonus de 20%.
    # Se tem 0%, perde 20%.
    df_hist['fator'] = 0.8 + (df_hist['aprov'] * 0.4)
    
    return df_hist.set_index('equipe')['fator'].to_dict()
