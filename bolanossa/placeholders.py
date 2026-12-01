#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Placeholders para fases eliminatórias ainda não sorteadas.

Alguns feeds (SofaScore/Terra) simplesmente não devolvem jogos para fases de
mata-mata que ainda não foram definidas. Sem isso a página fica vazia. Este
módulo infere uma estrutura mínima de confrontos a partir do nome da fase para
que a interface exiba um chaveamento com "A definir".
"""

import unicodedata


def _normalizar(texto):
    if not texto:
        return ''
    nfkd = unicodedata.normalize('NFKD', str(texto))
    return ''.join(c for c in nfkd if not unicodedata.combining(c)).lower()


def contar_confrontos(nomefase, tipo_fase='mata_mata'):
    """Retorna quantos confrontos (chaves) uma fase eliminatória deve ter.

    Retorna 0 quando não é possível inferir com segurança.
    """
    if tipo_fase != 'mata_mata':
        return 0
    n = _normalizar(nomefase)

    # Fases preliminares / repescagem com quantidade fixa conhecida.
    if 'playoff' in n or 'play-off' in n or 'repescagem' in n:
        return 8

    # Ordem importa: "semifinal" contém "final".
    if 'semi' in n:
        return 2
    if 'quart' in n:
        return 4
    if 'oitav' in n:
        return 8
    if '16 avos' in n or 'dezesseis avos' in n or 'round of 32' in n:
        return 16
    if 'round of 16' in n:
        return 8
    if 'quarter' in n:
        return 4
    if 'semi' in n:
        return 2
    if 'knockout' in n or 'eliminat' in n:
        # Copa do Mundo 2026: 48 seleções -> 32 classificados -> 16 avos.
        return 16
    if n.strip().endswith('final') or n.strip() == 'final' or 'final' in n:
        return 1
    return 0


def gerar_placeholders(nomefase, tipo_fase='mata_mata', ida_e_volta=False):
    """Gera a lista de confrontos placeholder de uma fase eliminatória."""
    total = contar_confrontos(nomefase, tipo_fase)
    return [
        {
            'nome': 'Confronto {0}'.format(i + 1),
            'ida_e_volta': bool(ida_e_volta),
        }
        for i in range(total)
    ]
