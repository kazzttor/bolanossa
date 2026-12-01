#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Critérios de desempate configuráveis por campeonato/fase.

A ordem dos critérios VARIA entre competições (ex.: Brasileirão usa vitórias
antes do saldo de gols; Premier League usa saldo de gols direto; La Liga e
Serie A usam confronto direto antes do saldo geral). Esta função centraliza
as regras para que o Monte Carlo não aplique a regra do Brasileirão a todas
as ligas.

Prioridade na resolução:
    1. fases.criterios_desempate        (override específico da fase)
    2. campeonatos.criterios_desempate  (padrão do campeonato)
    3. PRESETS_POR_SLUG                 (regra conhecida da competição)
    4. heurística por país (BRA -> regra CBF, demais -> regra internacional)
"""

import json
import re
import sqlite3
import sys

# Critérios aceitos. 'pontos' é sempre o primeiro, implicitamente.
CRITERIOS_VALIDOS = {
    'pontos': 'Mais pontos (sempre o primeiro)',
    'vitorias': 'Mais vitórias',
    'saldo_gols': 'Melhor saldo de gols',
    'gols_pro': 'Mais gols pró',
    'confronto_direto': 'Confronto direto (pontos, saldo e gols no duelo)',
    'cartoes_vermelhos': 'Menos cartões vermelhos (sem dados no BD)',
    'cartoes_amarelos': 'Menos cartões amarelos (sem dados no BD)',
    'ordem_tabela': 'Ordem atual da tabela (substitui o sorteio)',
}

# Regra oficial das competições já cadastradas. Aplicada quando não há
# configuração explícita no banco.
PRESETS_POR_SLUG = {
    'brasileirao':     ['vitorias', 'saldo_gols', 'gols_pro', 'confronto_direto'],
    'serieb':          ['vitorias', 'saldo_gols', 'gols_pro', 'confronto_direto'],
    'seriec':          ['vitorias', 'saldo_gols', 'gols_pro', 'confronto_direto'],
    'premierleague':   ['saldo_gols', 'gols_pro'],
    'laliga':          ['confronto_direto', 'saldo_gols', 'gols_pro'],
    'calcio':          ['confronto_direto', 'saldo_gols', 'gols_pro'],
    'bundesliga':      ['saldo_gols', 'gols_pro'],
    'ligue1':          ['saldo_gols', 'gols_pro', 'confronto_direto'],
    'libertadores':    ['saldo_gols', 'gols_pro', 'confronto_direto'],
    'ucl':             ['saldo_gols', 'gols_pro', 'confronto_direto'],
    'copadobrasil':    ['saldo_gols', 'gols_pro', 'confronto_direto'],
    'copadomundo':     ['saldo_gols', 'gols_pro', 'confronto_direto'],
}

PADRAO_BRA = ['vitorias', 'saldo_gols', 'gols_pro', 'confronto_direto']
PADRAO_INTERNACIONAL = ['saldo_gols', 'gols_pro', 'confronto_direto']


def normalizar(valor):
    """Converte JSON, lista ou string separada por vírgula em lista validada.

    Retorna None quando não há configuração. Levanta ValueError se algum
    critério for desconhecido.
    """
    if valor is None or valor == '':
        return None
    if isinstance(valor, (list, tuple)):
        itens = list(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if texto.startswith('['):
            try:
                itens = json.loads(texto)
            except (ValueError, TypeError) as e:
                raise ValueError(f"JSON inválido em --criterios: {e}")
            if not isinstance(itens, list):
                raise ValueError("--criterios em JSON deve ser uma lista de strings.")
        else:
            itens = re.split(r'[,;]', texto)
    else:
        raise ValueError("Formato de --criterios não reconhecido.")

    resultado = []
    for item in itens:
        chave = str(item).strip().lower().replace(' ', '_').replace('-', '_')
        if not chave:
            continue
        if chave not in CRITERIOS_VALIDOS:
            raise ValueError(
                f"Critério desconhecido: '{item}'. "
                f"Válidos: {', '.join(CRITERIOS_VALIDOS)}"
            )
        if chave not in resultado:
            resultado.append(chave)
    return resultado or None


def formatar(criterios):
    """Lista -> string legível para exibição/CLI."""
    if not criterios:
        return '(vazio)'
    return ' > '.join(['pontos'] + [c for c in criterios if c != 'pontos'])


def _coluna_existe(cur, tabela, coluna):
    try:
        cur.execute(f"PRAGMA table_info({tabela})")
        return coluna in [r[1] for r in cur.fetchall()]
    except sqlite3.Error:
        return False


def resolver(conex, idfase):
    """Retorna (criterios, origem) para a fase informada.

    Origens possíveis: 'fase', 'campeonato', 'preset:<slug>', 'pais:<sigla>'.
    Funciona também em bancos antigos, sem as colunas novas.
    """
    cur = conex.cursor()
    try:
        cur.execute("""
            SELECT f.criterios_desempate AS crit_fase,
                   c.criterios_desempate AS crit_camp,
                   c.slug, c.pais
            FROM fases f
            JOIN temporadas t ON f.idtemporada = t.idtemporada
            JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
            WHERE f.idfase = ?
        """, (idfase,))
        row = cur.fetchone()
    except sqlite3.OperationalError:
        row = None

    if row:
        crit_fase, crit_camp, slug, pais = row
        for valor, origem in ((crit_fase, 'fase'), (crit_camp, 'campeonato')):
            try:
                criterios = normalizar(valor)
            except ValueError as e:
                print(f"[AVISO] Critérios de desempate inválidos ({origem}): {e}", file=sys.stderr)
                criterios = None
            if criterios:
                return criterios, origem
        if slug and slug in PRESETS_POR_SLUG:
            return list(PRESETS_POR_SLUG[slug]), f'preset:{slug}'
        if pais == 'BRA':
            return list(PADRAO_BRA), 'pais:BRA'
        return list(PADRAO_INTERNACIONAL), 'padrão internacional'

    # Banco sem as colunas novas: tenta apenas o slug.
    try:
        cur.execute("""
            SELECT c.slug, c.pais
            FROM fases f
            JOIN temporadas t ON f.idtemporada = t.idtemporada
            JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
            WHERE f.idfase = ?
        """, (idfase,))
        basico = cur.fetchone()
    except sqlite3.OperationalError:
        basico = None
    if basico:
        slug, pais = basico
        if slug and slug in PRESETS_POR_SLUG:
            return list(PRESETS_POR_SLUG[slug]), f'preset:{slug}'
        if pais == 'BRA':
            return list(PADRAO_BRA), 'pais:BRA'
    return list(PADRAO_INTERNACIONAL), 'padrão internacional'
