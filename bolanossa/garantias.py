#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Regras compartilhadas de selos de campeão/classificado/rebaixado.

Uma equipe é considerada matematicamente garantida quando a probabilidade
na faixa correspondente é 100% (com tolerância para arredondamento do MC).
"""

import re
import unicodedata

CERTEZA = 0.9999


def normalizar(nome):
    """Normaliza um nome de faixa/zona para comparação (sem acentos)."""
    if not nome:
        return ""
    texto = unicodedata.normalize("NFKD", str(nome))
    texto = texto.encode("ASCII", "ignore").decode("ASCII").lower()
    return re.sub(r"[^a-z0-9]", "", texto)


def eh_titulo(nome):
    """Identifica faixas de título/campeonato."""
    alvo = normalizar(nome)
    return any(chave in alvo for chave in ("titulo", "campeao", "champion", "winner"))


def eh_rebaixamento(nome):
    """Identifica faixas de rebaixamento."""
    alvo = normalizar(nome)
    return any(chave in alvo for chave in ("rebaix", "releg", "descenso", "zona De Baixo".replace(" ", "")))


def analisar_garantias(rows, zonas, zonas_por_equipe=None):
    """Analisa probabilidades de 100% e devolve os selos a exibir.

    Parâmetros
    ----------
    rows : iterable de (equipe_id, apelido, nome_faixa, probabilidade)
    zonas : iterable de dicts com ``nome``, ``cor`` e ``pos_inicio``
    zonas_por_equipe : dict opcional {equipe_id: nome_da_zona_atual}

    Retorno
    -------
    dict com:
      - campeao: (equipe_id, apelido) ou None
      - garantias: {equipe_id: {letra, cor, faixa, titulo}}
      - legenda: [{simbolo, cor, rotulo}]
    """
    zonas = list(zonas or [])
    zonas_por_equipe = zonas_por_equipe or {}
    cor_por_faixa = {normalizar(z.get("nome")): z.get("cor", "#666666") for z in zonas}
    ordem_faixa = {normalizar(z.get("nome")): idx for idx, z in enumerate(zonas)}

    titulo_por_equipe = {}
    garantia_candidatos = {}

    for equipe_id, apelido, faixa, probabilidade in rows:
        try:
            prob = float(probabilidade)
        except (TypeError, ValueError):
            continue
        if prob < CERTEZA:
            continue

        if eh_titulo(faixa):
            titulo_por_equipe[equipe_id] = apelido
            continue

        candidatos = garantia_candidatos.setdefault(equipe_id, [])
        candidatos.append((normalizar(faixa), faixa, apelido))

    campeao = None
    if len(titulo_por_equipe) == 1:
        campeao = next(iter(titulo_por_equipe.items()))

    garantias = {}
    for equipe_id, candidatos in garantia_candidatos.items():
        zona_atual = normalizar(zonas_por_equipe.get(equipe_id))

        def prioridade(item):
            faixa_norm, _faixa, _apelido = item
            casa = 0 if faixa_norm == zona_atual else 1
            ordem = ordem_faixa.get(faixa_norm, 9999)
            return (casa, ordem)

        faixa_norm, faixa, apelido = sorted(candidatos, key=prioridade)[0]
        rebaixado = eh_rebaixamento(faixa)
        cor = cor_por_faixa.get(faixa_norm)
        if not cor:
            cor = cor_por_faixa.get(zona_atual, "#666666")

        garantias[equipe_id] = {
            "letra": "R" if rebaixado else "C",
            "cor": cor,
            "faixa": faixa,
            "apelido": apelido,
            "titulo": ("Rebaixado" if rebaixado else "Classificado") + " com 100% - " + faixa,
        }

    # Legenda: sempre explica os símbolos; quando há faixa correspondente,
    # usa a cor da própria faixa.
    legenda = []
    if campeao is not None:
        legenda.append({
            "simbolo": "🏆",
            "cor": "",
            "rotulo": "Campeão (título definido com 100%)",
        })

    # Só explica C/R quando a fase tem zonas (ou algum time garantido);
    # fases eliminatórias vazias não precisam de legenda de classificação.
    if zonas or garantias:
        cor_classificacao = "#2e7d32"
        cor_rebaixamento = "#c62828"
        for z in zonas:
            if eh_rebaixamento(z.get("nome")):
                cor_rebaixamento = z.get("cor") or cor_rebaixamento
            elif not eh_titulo(z.get("nome")):
                cor_classificacao = z.get("cor") or cor_classificacao

        legenda.append({
            "simbolo": "C",
            "cor": cor_classificacao,
            "rotulo": "Classificado matematicamente (100%)",
        })
        legenda.append({
            "simbolo": "R",
            "cor": cor_rebaixamento,
            "rotulo": "Rebaixado matematicamente (100%)",
        })

    return {
        "campeao": campeao,
        "garantias": garantias,
        "legenda": legenda,
    }
