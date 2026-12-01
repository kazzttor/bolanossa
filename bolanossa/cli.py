#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa 5.6.1 - Orquestrador Principal
VERSÃO 5.6.1

- [REFATORAÇÃO] Novo fluxo de sincronização:
  - SofaScore como fonte primária
  - Terra como fallback
  - Removido suporte a UOL e TheSportsDB
- (Baseado na v5.6.0)
"""
import csv
import shutil
import sqlite3
import datetime 
import sys
import argparse
import os
import traceback
import time 
import re
import requests
import json
import unicodedata

# --- MÓDULOS DO PROJETO BOLA NOSSA ---
# Scripts estão na pasta 'functions', usamos import relativo
# --- M�DULOS DO PROJETO BOLA NOSSA ---
try:
    from . import enriquecimento
    from . import criar_schema
    from . import publicador
    from . import criterios_desempate
except Exception:
    # Fallback for direct script execution / legacy flat layout
    from . import enriquecimento  # type: ignore
    from . import criar_schema  # type: ignore
    from . import publicador  # type: ignore
    from . import criterios_desempate  # type: ignore

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

# --- CONFIGURAÇÕES GLOBAIS ---
from .config import DB_FILE, SCHEMA_VERSION, SOFASCORE_ENABLED, TERRA_ENABLED


# Verifica se o extrator SofaScore realmente pode ser usado.
# O módulo functions/campeonatosofascore.py importa sofascore_wrapper + curl_cffi,
# não o sofascore_api (que pode estar instalado sem permitir a extração).
PYSOFASCORE_DISPONIVEL = False
if SOFASCORE_ENABLED:
    try:
        from sofascore_wrapper.api import SofascoreAPI  # noqa: F401
        from sofascore_wrapper.search import Search  # noqa: F401
        import curl_cffi  # noqa: F401
        PYSOFASCORE_DISPONIVEL = True
    except ImportError:
        PYSOFASCORE_DISPONIVEL = False

def converter_data_iso(valor):
    """Converte DD/MM/YYYY para YYYY-MM-DD."""
    if not valor: return None
    valor = valor.strip()
    # Regex para DD/MM/YYYY
    match = re.match(r'(\d{2})/(\d{2})/(\d{4})', valor)
    if match:
        d, m, y = match.groups()
        return f"{y}-{m}-{d}"
    return valor # Retorna original se já estiver ok ou for outro formato

def converter_hora_iso(valor):
    """Converte HH:MM:SS para HH:MM."""
    if not valor: return None
    valor = valor.strip()
    # Pega apenas os primeiros 5 caracteres (HH:MM)
    if len(valor) >= 5 and ':' in valor:
        return valor[:5]
    return valor

# --- FUNÇÕES DE PERSISTÊNCIA E ADMINISTRAÇÃO ---

def get_ou_criar_campeonato(cur, nomecurto, nome_completo, tipo, genero):
    """ Funções de auxílio administrativo (incluir) """
    sql_select = "SELECT idcampeonato FROM campeonatos WHERE nomecurto = ?"
    cur.execute(sql_select, (nomecurto,))
    camp_row = cur.fetchone()
    if camp_row:
        return camp_row[0]
    else:
        if not nome_completo:
            raise Exception(f"Campeonato '{nomecurto}' não existe. Forneça --nome para criá-lo.")
        sql_insert = """
        INSERT INTO campeonatos (nome, nomecurto, tipo_campeonato, genero, arquivo) 
        VALUES (?, ?, ?, ?, 0)
        """
        cur.execute(sql_insert, (nome_completo, nomecurto, tipo, genero))
        return cur.lastrowid

def get_ou_criar_temporada(cur, idcampeonato, ano, bienal):
    """ Funções de auxílio administrativo (incluir) """
    sql_select = "SELECT idtemporada FROM temporadas WHERE idcampeonato = ? AND ano = ?"
    cur.execute(sql_select, (idcampeonato, ano))
    temp_row = cur.fetchone()
    if temp_row:
        print(f"  > Temporada {ano} já existe (ID: {temp_row[0]}). Pulando.")
        return temp_row[0]
    else:
        sql_insert = "INSERT INTO temporadas (idcampeonato, ano, bienal, arquivo) VALUES (?, ?, ?, 0)"
        cur.execute(sql_insert, (idcampeonato, ano, bienal))
        print(f"  > Nova temporada {ano} criada (ID: {cur.lastrowid}).")
        return cur.lastrowid

def _executar_incluir_temporada(conex, cur, args):
    """ 
    [v5.6.1] Lógica central de inclusão.
    Agora independente de fonte externa (UOL/TheSportsDB).
    """
    
    if not args.temporada:
        print("Erro interno: _executar_incluir_temporada chamada sem 'args.temporada'.")
        return
        
    try:
        if not args.nomecurto:
            print("Erro: --incluir requer --nomecurto.")
            return

        nomecurto = args.nomecurto
        nome_completo = args.nome or nomecurto
        
        idcampeonato = get_ou_criar_campeonato(
            cur, nomecurto, nome_completo,
            args.tipo_campeonato, args.genero
        )
        
        bienal = 1 if args.bienal else 0
        
        get_ou_criar_temporada(
            cur, idcampeonato, args.temporada, bienal
        )
        
        conex.commit()
        print(f"Sucesso! Temporada {args.temporada} incluída para '{nomecurto}' (ID: {idcampeonato}).")
    
    except Exception as e:
        print(f"[ERRO CRÍTICO] Falha ao incluir temporada {args.temporada}: {e}")
        traceback.print_exc(file=sys.stderr)
        conex.rollback()
        raise e
        
        conex.commit()
        print(f"Sucesso! Temporada {args.temporada} incluída para '{nome_completo}' (ID: {idcampeonato}).")
    
    except Exception as e:
        print(f"[ERRO CRÍTICO] Falha ao incluir temporada {args.temporada}: {e}")
        traceback.print_exc(file=sys.stderr)
        conex.rollback()
        raise e

# --- FUNÇÕES CORE (Sincronização e Lote) ---

def _inserir_ou_atualizar_zona(cur, idfase, zona_info):
    """ 
    [v5.5.7] Usa a coluna 'idzona' (conforme criar_schema.py).
    """
    sql_select = "SELECT idzona FROM fase_zonas WHERE idfase = ? AND nome_zona = ?"
    
    cur.execute(sql_select, (idfase, zona_info.nome))
    zona_row = cur.fetchone()
    
    rodada_fim_vigencia = 0 
    
    if zona_row:
        id_zona_existente = zona_row[0]
        sql_update = """
        UPDATE fase_zonas 
        SET pos_inicio = ?, pos_fim = ?, rodada_fim_vigencia = ?
        WHERE idzona = ? 
        """
        cur.execute(sql_update, (zona_info.pos_ini, zona_info.pos_fim, rodada_fim_vigencia, id_zona_existente)) 
    else:
        sql_insert = """
        INSERT INTO fase_zonas (idfase, nome_zona, pos_inicio, pos_fim, rodada_fim_vigencia) 
        VALUES (?, ?, ?, ?, ?)
        """
        cur.execute(sql_insert, (idfase, zona_info.nome, zona_info.pos_ini, zona_info.pos_fim, rodada_fim_vigencia))

def _reconciliar_zonas(cur, idfase, nomes_atuais):
    """
    [v5.6.2] Remove zonas órfãs de vigência total (rodada_fim_vigencia=0)
    cujo nome não está no conjunto atual do extrator. Preserva zonas manuais
    (rodada_fim_vigencia > 0) e zonas criadas via --adicionar-zona.
    """
    if nomes_atuais:
        placeholders = ','.join('?' for _ in nomes_atuais)
        sql = f"DELETE FROM fase_zonas WHERE idfase = ? AND rodada_fim_vigencia = 0 AND nome_zona NOT IN ({placeholders})"
        cur.execute(sql, [idfase] + list(nomes_atuais))
    else:
        cur.execute("DELETE FROM fase_zonas WHERE idfase = ? AND rodada_fim_vigencia = 0", (idfase,))
    if cur.rowcount:
        print(f"   > [ZONAS] Removidas {cur.rowcount} zona(s) órfã(s) da fase.")

def _inserir_ou_atualizar_jogo(cur, idfase, jogo_info, id_map_equipes, modofull=False):
    """ 
    Insere ou atualiza um jogo.
    [MODIFICADO] Respeita a flag 'manual'. Se manual='S', ignora atualizações do robô.
    """
    coduol_jogo = jogo_info.coduol_jogo
    idmandante = id_map_equipes.get(jogo_info.time1_coduol) 
    idvisitante = id_map_equipes.get(jogo_info.time2_coduol)
    
    if not idmandante or not idvisitante:
        return # Não tem como cadastrar sem os times

    # 1. Busca jogo existente (Tenta por ID e depois por Fingerprint)
    sql_select = "SELECT idjogo, manual FROM jogos WHERE coduol_jogo = ? AND idfase = ?"
    cur.execute(sql_select, (coduol_jogo, idfase))
    jogo_row = cur.fetchone()
    
    if not jogo_row:
        # [MIGRAÇÃO] Tenta Fingerprint: Data + Mandante + Visitante
        sql_fingerprint = "SELECT idjogo, manual FROM jogos WHERE data = ? AND idmandante = ? AND idvisitante = ? AND idfase = ?"
        cur.execute(sql_fingerprint, (jogo_info.data, idmandante, idvisitante, idfase))
        jogo_row = cur.fetchone()
        if jogo_row:
            print(f"   > [MIGRAÇÃO] Jogo localizado por fingerprint (Data/Equipes). Atualizando ID externo para {coduol_jogo}.")
            cur.execute("UPDATE jogos SET coduol_jogo = ? WHERE idjogo = ?", (coduol_jogo, jogo_row[0]))

    if not jogo_row:
        # [v5.6.0] Tenta Rodada + Mandante + Visitante (fonte Terra pode diferir na data)
        sql_fp_rodada = "SELECT idjogo, manual FROM jogos WHERE rodada = ? AND idmandante = ? AND idvisitante = ? AND idfase = ?"
        cur.execute(sql_fp_rodada, (jogo_info.rodada, idmandante, idvisitante, idfase))
        jogo_row = cur.fetchone()
        if jogo_row:
            print(f"   > [MIGRAÇÃO] Jogo localizado por fingerprint (Rodada/Equipes). Atualizando data e ID externo para {coduol_jogo}.")
            cur.execute("UPDATE jogos SET coduol_jogo = ?, data = ? WHERE idjogo = ?", (coduol_jogo, jogo_info.data, jogo_row[0]))
    
    # Tratamento de dados nulos do extrator
    placar1 = int(jogo_info.placar1) if jogo_info.placar1 is not None and jogo_info.realizado else None
    placar2 = int(jogo_info.placar2) if jogo_info.placar2 is not None and jogo_info.realizado else None
    
    penalti1 = int(jogo_info.penalti1) if jogo_info.penalti1 is not None and jogo_info.realizado else None
    penalti2 = int(jogo_info.penalti2) if jogo_info.penalti2 is not None and jogo_info.realizado else None
    
    if jogo_row:
        # Jogo já existe no banco
        id_jogo_bd = jogo_row[0]
        is_manual = jogo_row[1]

        # --- AQUI ESTÁ A TRAVA DE SEGURANÇA ---
        if is_manual == 'S' and modofull == False:
            # Se for manual, o robô NÃO toca.
            print(f"   -> Jogo {id_jogo_bd} protegido (Manual). Pulando update.")
            return 
        # --------------------------------------

        sql_update = """
        UPDATE jogos SET 
            data=?, hora=?, local=?, cidade=?, gol_mandante=?, gol_visitante=?, realizado=?, 
            rodada=?, idmandante=?, idvisitante=?, grupo=?,
            penalti1=?, penalti2=?
        WHERE idjogo = ?
        """
        cur.execute(sql_update, (
            jogo_info.data, jogo_info.horario, jogo_info.estadio, jogo_info.cidade, placar1, placar2,
            1 if jogo_info.realizado else 0, 
            jogo_info.rodada, idmandante, idvisitante, 
            jogo_info.grupo, 
            penalti1, penalti2,
            id_jogo_bd
        ))
    else:
        # Jogo Novo: Nasce com manual = 'N'
        sql_insert = """
        INSERT INTO jogos (idfase, coduol_jogo, data, hora, local, cidade,
                           gol_mandante, gol_visitante, realizado, rodada, 
                           idmandante, idvisitante, grupo, penalti1, penalti2, manual)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'N')
        """
        cur.execute(sql_insert, (
            idfase, coduol_jogo, jogo_info.data, jogo_info.horario, 
            jogo_info.estadio, jogo_info.cidade, placar1, placar2, 
            1 if jogo_info.realizado else 0, 
            jogo_info.rodada, idmandante, idvisitante, 
            jogo_info.grupo,
            penalti1, penalti2            
        ))

def _normalizar_nome_equipe(nome):
    """Normaliza um nome de equipe para comparação (minúsculas, sem acentos, sem pontuação)."""
    if not nome:
        return ''
    return unicodedata.normalize('NFKD', str(nome)).encode('ascii', 'ignore').decode('utf-8', 'ignore').lower().strip()


def _tokenizar_nome(nome):
    """Conjunto de tokens (palavras de 3+ letras) de um nome normalizado."""
    nome_n = _normalizar_nome_equipe(nome)
    return {t for t in re.findall(r'[a-z0-9]{3,}', nome_n)}


def _get_ou_criar_equipe(cur, coduol_equipe, nome_completo, nome_comum, tipo_equipe, brasao=None, idfase=None):
    """ 
    [v5.5.9 - FIX ITEM 7] Busca ou insere a equipe.
    [v5.6.0] Fallback por NOME (normalizado/por tokens) quando o coduol não é achado,
    preferindo equipes já usadas na fase atual (para não multiplicar duplicatas).
    Se achar por nome com coduol diferente, migra o coduol da equipe encontrada
    (equipes.coduol é identificador "por-fonte"; após o match, passa a apontar para a fonte Terra).
    """
    
    # 1. Checagem de redirecionamento (De/Para)
    sql_redirect = "SELECT idequipe_nova FROM de_para_equipes WHERE coduol_antigo = ?"
    cur.execute(sql_redirect, (coduol_equipe,))
    redirect_row = cur.fetchone()
    if redirect_row:
        return redirect_row[0]

    # 2. Busca equipe existente
    sql_select = "SELECT idequipe, brasao FROM equipes WHERE coduol = ?"
    cur.execute(sql_select, (coduol_equipe,))
    equipe_row = cur.fetchone()

    # [v5.6.0] 2b. Fallback: busca por NOME normalizado
    if not equipe_row and (nome_completo or nome_comum):
        chave_nome = _normalizar_nome_equipe(nome_completo or nome_comum)
        tokens_alvo = _tokenizar_nome(nome_completo or nome_comum)
        favoritas = set()
        if idfase:
            cur.execute("""
                SELECT DISTINCT e.idequipe
                FROM jogos j JOIN equipes e ON e.idequipe IN (j.idmandante, j.idvisitante)
                WHERE j.idfase = ?
            """, (idfase,))
            favoritas = {r[0] for r in cur.fetchall()}

        cur.execute("SELECT idequipe, nome, apelido, coduol FROM equipes")
        candidatos = []
        for idequipe, nome_db, apelido_db, coduol_db in cur.fetchall():
            if not (nome_db or apelido_db):
                continue
            norm_db = _normalizar_nome_equipe(nome_db or apelido_db)
            norm_apelido = _normalizar_nome_equipe(apelido_db or nome_db)
            if not chave_nome or not norm_db:
                continue
            # Score: nome/apelido normalizado exato é máxima prioridade
            if chave_nome == norm_apelido or chave_nome == norm_db:
                score = 1000
            else:
                tokens_db = _tokenizar_nome(nome_db or apelido_db) | _tokenizar_nome(apelido_db or nome_db)
                # Jaccard de tokens, se houver algum
                if tokens_alvo and tokens_db:
                    inter = len(tokens_alvo & tokens_db)
                    uni = len(tokens_alvo | tokens_db) or 1
                    score = round(100 * inter / uni)
                else:
                    score = 0
            em_fase = idequipe in favoritas
            # Favoritas da fase aceitam match parcial (>=25); fora dela exige match forte (>=60).
            exata = (chave_nome == norm_apelido or chave_nome == norm_db)
            if not exata and score < (25 if em_fase else 60):
                continue
            # Penaliza duplicatas _uol (preferir a linha canônica sem sufixo)
            if str(coduol_db or '').endswith('_uol'):
                score -= 50
            candidatos.append((em_fase, score, idequipe, nome_db, apelido_db, coduol_db))

        # Prioriza equipes já usadas na fase atual (continuidade) e, dentre elas, maior score.
        # Favoritas aceitam match parcial (>=25); fora da fase exige match forte (>=60).
        candidatos.sort(key=lambda x: (-(1 if x[0] else 0), -x[1], x[2]))
        if candidatos:
            limiar = 25 if candidatos[0][0] else 60
            if candidatos[0][1] >= limiar:
                melhor_idequipe, nome_melhor, apelido_melhor, coduol_melhor = candidatos[0][2], candidatos[0][3], candidatos[0][4], candidatos[0][5]
                # Migra o coduol da equipe encontrada para o da fonte atual (se couber)
                if str(coduol_melhor or '') != str(coduol_equipe) and len(str(coduol_equipe)) <= 10:
                    try:
                        cur.execute("UPDATE equipes SET coduol = ? WHERE idequipe = ?", (coduol_equipe, melhor_idequipe))
                    except Exception as e:
                        print(f"  > [AVISO] Falha ao migrar coduol de {nome_melhor}: {e}")
                equipe_row = (melhor_idequipe, None)

    # Definição de nomes para inserção ou log
    nome_final = nome_completo or nome_comum 
    if not nome_comum:
         nome_comum = nome_final 

    if equipe_row:
        idequipe_existente = equipe_row[0]
        brasao_db = equipe_row[1]

        # --- LÓGICA DE ATUALIZAÇÃO (FIX ITEM 7) ---
        # Se o extrator trouxe um brasão válido E (o banco está vazio OU é diferente)
        if brasao and (not brasao_db or brasao_db != brasao):
            try:
                sql_update = "UPDATE equipes SET brasao = ? WHERE idequipe = ?"
                cur.execute(sql_update, (brasao, idequipe_existente))
                # Nota: O commit será feito pela função chamadora (sincronizar_fase)
            except Exception as e:
                print(f"  > [AVISO] Falha ao atualizar brasão da equipe {nome_comum}: {e}")

        return idequipe_existente
    else:
        # 3. Inserção de Nova Equipe (Caso não exista)
        sql_insert = "INSERT INTO equipes (nome, apelido, coduol, tipo_equipe, brasao) VALUES (?, ?, ?, ?, ?)"
        cur.execute(sql_insert, (nome_final, nome_comum, coduol_equipe, tipo_equipe, brasao))
        return cur.lastrowid

def sincronizar_fase(conex, cur, args, extrator, idtemporada, idcampeonato, campeonato_tipo_fallback, fase_coduol, nome_fase_extrator, modofull=False, fases_disponiveis=None):
    """ 
    [v5.5.6] Sincroniza uma fase (Update Não Destrutivo) e aciona Modo Manual se solicitado.
    """
    
    # 1. Processamento Automático (Extrator)
    if not extrator.processar_dados(fase_coduol):
         return False, None, None

    # [GUARD] Alguns feeds (ex.: Série B/Terra) passam a publicar somente os
    # jogos dos playoffs no mesmo ID de campeonato. Sem isso, uma fase de
    # pontos corridos já consolidada é re-sincronizada com 4 jogos e o
    # enriquecimento apaga todo o histórico de estats/projeções.
    lista_jogos_extrator = extrator.get_jogos(fase_coduol)
    cur.execute(
        "SELECT idfase FROM fases WHERE coduol_fase = ? AND idtemporada = ?",
        (fase_coduol, idtemporada)
    )
    _fase_existente = cur.fetchone()
    if _fase_existente:
        cur.execute("SELECT COUNT(*) FROM jogos WHERE idfase = ?", (_fase_existente[0],))
        _total_bd = cur.fetchone()[0]
        if _total_bd >= 50 and len(lista_jogos_extrator) < max(10, _total_bd // 5):
            print(f"   > [AVISO] Feed regressou: {len(lista_jogos_extrator)} jogos recebidos "
                  f"para fase {_fase_existente[0]} com {_total_bd} jogos no BD. "
                  "Sincronização ignorada para preservar o histórico.")
            return False, _fase_existente[0], int(extrator.rodada_info.atual)

    nome_fase = nome_fase_extrator 
    tipo_fase = extrator.tipo_fase 
    rodada_atual = int(extrator.rodada_info.atual)
    
    # Busca ou Cria a Fase (Lógica Inteligente de Migração v6.0)
    sql_select_fase = "SELECT idfase, coduol_fase FROM fases WHERE coduol_fase = ? AND idtemporada = ?"
    cur.execute(sql_select_fase, (fase_coduol, idtemporada))
    fase_row = cur.fetchone()
    
    if fase_row:
        idfase = fase_row[0]
        # Atualiza metadados da fase
        sql_update_fase = "UPDATE fases SET nomefase = ?, tipo_fase = ?, rodadas = ? WHERE idfase = ?"
        cur.execute(sql_update_fase, (nome_fase, tipo_fase, extrator.rodada_info.total, idfase))
    else:
        # [MIGRAÇÃO] Se não achou pelo ID, tenta reaproveitar UMA fase existente cujo coduol
        # NÃO está na lista de fases que o extrator fornece nesta execução (ex: código antigo '1'
        # virando 'fase-XXXX' ou 'fase_unica'). Fases que já serão fornecidas pelo extrator
        # NUNCA são reutilizadas — evita colapso de campeonatos multi-fase numa única fase.
        fases_existentes = []
        cur.execute("SELECT idfase, coduol_fase FROM fases WHERE idtemporada = ?", (idtemporada,))
        fases_existentes = cur.fetchall()
        
        cods_extrator = set(fases_disponiveis.keys()) if fases_disponiveis else set()
        fase_antiga = next((f for f in fases_existentes if str(f[1] or '') not in cods_extrator), None)
        
        if fase_antiga:
            idfase = fase_antiga[0]
            print(f"  > [MIGRAÇÃO] Reaproveitando fase existente ID {idfase} (Antigo: {fase_antiga[1]} -> Novo: {fase_coduol})")
            cur.execute("UPDATE fases SET coduol_fase = ?, nomefase = ?, tipo_fase = ? WHERE idfase = ?", (fase_coduol, nome_fase, tipo_fase, idfase))
        else:
            # Cria nova fase
            print(f"  > Criando nova fase: {nome_fase}")
            sql_insert_fase = "INSERT INTO fases (idtemporada, nomefase, tipo_fase, rodadas, coduol_fase) VALUES (?, ?, ?, ?, ?)"
            cur.execute(sql_insert_fase, (idtemporada, nome_fase, tipo_fase, extrator.rodada_info.total, fase_coduol))
            idfase = cur.lastrowid
    
    # Mapeamento de Equipes
    id_map_equipes = {}
    for coduol_equipe, equipe_info in extrator.equipes.items():
        idequipe = _get_ou_criar_equipe(
            cur, 
            coduol_equipe, 
            equipe_info.nome_completo,
            equipe_info.nome_comum,
            equipe_info.tipo_equipe or campeonato_tipo_fallback,
            idfase=idfase
        )
        id_map_equipes[coduol_equipe] = idequipe
        
    # Sincronização dos Jogos (Com proteção de Update)
    print(f"   > Sincronizando {len(lista_jogos_extrator)} jogos do extrator...")
    for jogo_info in lista_jogos_extrator:
        _inserir_ou_atualizar_jogo(cur, idfase, jogo_info, id_map_equipes, modofull=modofull)

    # Sincronização de Zonas
    for zona_info in extrator.zonas:
        _inserir_ou_atualizar_zona(cur, idfase, zona_info)
    _reconciliar_zonas(cur, idfase, [z.nome for z in extrator.zonas])
        
    conex.commit() # Confirma os dados do extrator antes do modo manual

    # --- 2. MODO MANUAL INTERATIVO (Se solicitado via --manual) ---
    if getattr(args, 'manual', False):
        print(f"\n--- MODO MANUAL ATIVADO: {nome_fase} ---")
        print("Buscando partidas pendentes (não realizadas) e passadas...")
        
        hoje = datetime.date.today().strftime('%Y-%m-%d')
        
        # Seleciona jogos não realizados OU sem data, ordenados por rodada
        sql_man = """
            SELECT j.idjogo, j.rodada, t1.nomecomum, t2.nomecomum, j.data, j.hora
            FROM jogos j
            JOIN equipes t1 ON j.idmandante = t1.idequipe
            JOIN equipes t2 ON j.idvisitante = t2.idequipe
            WHERE j.idfase = ? 
              AND (j.realizado = 0 OR j.realizado IS NULL)
              AND (j.data < ? OR j.data IS NULL) -- Jogos passados ou sem data
            ORDER BY j.rodada, j.data
        """
        cur.execute(sql_man, (idfase, hoje))
        pendentes = cur.fetchall()
        
        if not pendentes:
            print("   > Nenhuma partida pendente para ajuste manual.")
        else:
            print(f"   > {len(pendentes)} partidas encontradas para revisão.")
            print("   > Comandos: [Placar A-B] | [d: Data] | [Enter: Pular] | [s: Sair]")
            
            alterou_algo = False
            for p in pendentes:
                idj, rod, t1, t2, dt, hr = p
                dt_str = dt if dt else "SEM DATA"
                
                print(f"\n   [R{rod}] {t1} x {t2} ({dt_str} {hr})")
                entrada = input("   > Opção: ").strip().lower()
                
                if entrada == 's':
                    print("   > Saindo do modo manual.")
                    break
                
                if not entrada:
                    continue
                
                # Ajuste de Data
                if entrada == 'd':
                    nova_data = input("     Nova Data (AAAA-MM-DD): ")
                    nova_hora = input("     Nova Hora (HH:MM): ")
                    if nova_data:
                        # Se alterar data, ainda não marca como realizado, mas marca como manual
                        cur.execute("UPDATE jogos SET data=?, hora=?, manual='S' WHERE idjogo=?", (nova_data, nova_hora, idj))
                        print("     > Data atualizada.")
                        alterou_algo = True
                        # Opcional: permitir digitar o placar logo em seguida
                        entrada = input("     > Digitar placar agora? (A-B ou Enter): ").strip()
                        if not entrada: continue

                # Ajuste de Placar
                if '-' in entrada:
                    try:
                        g_m, g_v = entrada.split('-')
                        cur.execute("""
                            UPDATE jogos 
                            SET gol_mandante=?, gol_visitante=?, realizado=1, manual='S' 
                            WHERE idjogo=?
                        """, (int(g_m), int(g_v), idj))
                        print(f"     > Registrado: {t1} {g_m}x{g_v} {t2}")
                        alterou_algo = True
                    except ValueError:
                        print("     > Erro: Formato inválido.")

            if alterou_algo:
                conex.commit()
                print("   > Alterações manuais salvas.")

    # --- 3. Pipeline de Enriquecimento ---
    deve_treinar = args.treinar_ml 
    
    print(f"\n[ENRIQUECIMENTO] Iniciando pipeline (Stats, MC, IA) para {nome_fase} (Rodada {rodada_atual})...")
    print(f"[ENRIQUECIMENTO] Treinamento de Modelo ML: {'ATIVADO' if deve_treinar else 'DESATIVADO (Padrão)'}")
    try:
        enriquecimento.enriquecer_fase_completa(
            conex, 
            idfase, 
            rodada_atual, 
            treinar_modelo=deve_treinar, modofull=modofull 
        )
        print(f"[ENRIQUECIMENTO] Pipeline concluído com sucesso para {nome_fase}.")
    except Exception as e:
        print(f"[ERRO CRÍTICO] Falha no pipeline de enriquecimento para idfase {idfase}: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
    
    return True, idfase, extrator.rodada_info.total

def sincronizar_temporada(conex, cur, args, nomecurto_camp, ano_temporada, coduol_fase_alvo=None, modofull=False):
    """ 
    [v5.5.9] Sincroniza uma temporada.
    Lógica: Busca 'codterra' na tabela TEMPORADAS (específico do ano).
    """
    print(f"Iniciando sincronização para: {nomecurto_camp} {ano_temporada}")
    
    # [FIX] Join para pegar dados do championship E da temporada (v6.0.0)
    sql_dados = """
    SELECT c.idcampeonato, c.nome, c.tipo_campeonato,
           t.idtemporada, t.codterra, t.bienal, t.codsofascore
    FROM temporadas t
    JOIN Campeonatos c ON t.idcampeonato = c.idcampeonato
    WHERE (c.nomecurto = ? OR c.nome = ?) AND t.ano = ?
    """
    
    conex.row_factory = sqlite3.Row
    cur = conex.cursor()
    cur.execute(sql_dados, (nomecurto_camp, nomecurto_camp, ano_temporada))
    row = cur.fetchone()
    conex.row_factory = None 
    
    if not row:
        print(f"[ERRO] Campeonato/Temporada '{nomecurto_camp} {ano_temporada}' não encontrada no BD.")
        return

    idcampeonato = row['idcampeonato']
    idtemporada = row['idtemporada']
    codterra_temp = row['codterra']
    codsofascore = args.codsofascore or row['codsofascore']
    cmponato_tipo_fallback = row['tipo_campeonato'] or 'clube'
    
    # --- TENTATIVA 1: PYSOFASCORE (Primária - se disponível) ---
    extrator = None
    usando_terra = False
    usando_sofascore = False
    fases_disponiveis = {}

    if not SOFASCORE_ENABLED:
        print("  > SofaScore desabilitado pela configuração.")
    if PYSOFASCORE_DISPONIVEL and codsofascore:
        try:
            print(f"  > Tentando SofaScore (Torneio ID: {codsofascore})...")
            from .campeonatosofascore import CampeonatoSofascore

            extrator = CampeonatoSofascore(codsofascore, str(ano_temporada))
            fases_disponiveis = extrator.get_fases_disponiveis()
            usando_sofascore = True

        except ImportError:
            print("  > Erro: Módulo campeonatosofascore não encontrado.")
        except Exception as e:
            print(f"  > [FALHA SofaScore] Erro: {e}")
            extrator = None

    # --- TENTATIVA 2: TERRA (Fallback) ---
    if not extrator and codterra_temp:
        if not TERRA_ENABLED:
            print("  > Terra desabilitado pela configuração.")
        else:
            try:
                print(f"  > Tentando TERRA (ID Temporada: {codterra_temp})...")
                from . import campeonatoterra
                extrator = campeonatoterra.CampeonatoTerra(codterra_temp, str(ano_temporada))
                fases_disponiveis = extrator.get_fases_disponiveis()
                usando_terra = True

            except ImportError:
                print("  > Erro: Módulo campeonatoterra não instalado.")
            except Exception as e:
                print(f"  > [FALHA TERRA] Erro ao acessar Terra: {e}")

    if not extrator:
        print("  > Erro: Nenhuma fonte habilitada/configurada retornou dados para esta temporada.")
        return

    # --- PROCESSAMENTO ---
    if not fases_disponiveis:
        print(f"[ERRO FINAL] Falha em obter fases para {nomecurto_camp}.")
        return

    print(f"Fonte de Dados Ativa: {'TERRA' if usando_terra else ('SOFASCORE' if usando_sofascore else 'UNKNOWN')}")
    print(f"Encontradas {len(fases_disponiveis)} fases.")
    
    for cod_fase, fase_info in fases_disponiveis.items():
        if coduol_fase_alvo and cod_fase != coduol_fase_alvo:
            continue
            
        print(f"\n--- Processando Fase: {fase_info['nome']} (ID Fonte: {cod_fase}) ---")
        try:
            sucesso, idfase, max_rodada = sincronizar_fase(
                conex, cur, args, extrator, idtemporada, 
                idcampeonato, cmponato_tipo_fallback,
                cod_fase, fase_info['nome'], modofull=modofull,
                fases_disponiveis=fases_disponiveis
            )
        except Exception as e:
            print(f"[ERRO CRÍTICO] Falha ao sincronizar fase {cod_fase}: {e}")
            traceback.print_exc(file=sys.stderr)
            conex.rollback()
            
    print(f"\nSincronização concluída.")
    conex.commit()

def executar_sincronizacao_em_lote(conex, cur, args, apenas_ativas):
    """ [v5.5.4] Executa o lote, passando 'args' para 'sincronizar_temporada'. """
    modofull = False
    if apenas_ativas:
        print("--- MODO: Sincronizar Temporadas ATIVAS (arquivo=0) ---")
        sql = """
            SELECT c.nomecurto, t.ano
            FROM temporadas t
            JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
            WHERE t.arquivo = 0
            ORDER BY c.nomecurto, t.ano DESC
        """
    else:
        print("--- MODO: Sincronizar TODAS as Temporadas (Full Update) ---")
        sql = """
            SELECT c.nomecurto, t.ano
            FROM temporadas t
            JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
            ORDER BY c.nomecurto, t.ano DESC
        """
        modofull = True
        
    conex.row_factory = sqlite3.Row
    cur = conex.cursor() 
    cur.execute(sql)
    temporadas = cur.fetchall()
    conex.row_factory = None 
    
    if not temporadas:
        print("Nenhuma temporada encontrada para sincronizar.")
        return
        
    print(f"Encontradas {len(temporadas)} temporadas para sincronizar.")
    
    for temporada in temporadas:
        try:
            sincronizar_temporada(conex, cur, args, temporada['nomecurto'], temporada['ano'], modofull=modofull)
        except Exception as e:
            print(f"[ERRO CRÍTICO] Falha inesperada no Full Update para {temporada['nomecurto']} {temporada['ano']}: {e}")
            traceback.print_exc(file=sys.stderr)
            
    print("\n--- Sincronização em Lote Concluída ---")

# --- FUNÇÕES DE ADMINISTRAÇÃO (Metadados, Zonas, Probe) [v5.5.4] ---

def atualizar_campeonato_meta(conex, cur, args):
    """ Implementa a lógica do --update-championship (v5.5.2) """
    if not args.campeonato:
        print("Erro: --update-championship requer -c (campeonato).")
        return
        
    print(f"--- MODO: Atualizar Metadados do Campeonato [{args.campeonato}] ---")
    
    updates = []
    params = []
    if args.genero:
        updates.append("genero = ?"); params.append(args.genero)
    if args.tipo_campeonato:
        updates.append("tipo_campeonato = ?"); params.append(args.tipo_campeonato)
    if args.nome:
        updates.append("nome = ?"); params.append(args.nome)
    if args.nomecurto:
        print(f"AVISO: Alterar 'nomecurto' pode quebrar links. {args.campeonato} -> {args.nomecurto}")
        updates.append("nomecurto = ?"); params.append(args.nomecurto)
    if not updates:
        print("Nenhuma ação de atualização especificada (ex: --nome, --genero, --nomecurto).")
        return
        
    params.append(args.campeonato)
    
    sql = f"UPDATE campeonatos SET {', '.join(updates)} WHERE nomecurto = ?"
    cur.execute(sql, params)
    conex.commit()
    print(f"Sucesso: 'campeonatos' atualizado (Linhas: {cur.rowcount}).")

def atualizar_temporada_meta(conex, cur, args):
    """ Implementa a lógica do --update-season (v5.5.9) """
    if not args.campeonato:
        print("Erro: --update-season requer -c (campeonato).")
        return
    print(f"--- MODO: Atualizar Metadados da Temporada [{args.campeonato}] ---")
    updates = []
    params = []
    
    if args.archive_status:
        updates.append("arquivo = ?"); params.append(int(args.archive_status))
    if args.bienal:
        updates.append("bienal = 1")
    if args.anual:
        updates.append("bienal = 0")
    
    # [NOVO] Atualiza o código do Terra específico da temporada
    if args.set_codterra:
        print(f"  > Definindo ID Terra da temporada para: {args.set_codterra}")
        updates.append("codterra = ?"); params.append(args.set_codterra)

    # [NOVO] Atualiza o código do Sofascore específico da temporada
    if args.codsofascore:
        print(f"  > Definindo ID Sofascore da temporada para: {args.codsofascore}")
        updates.append("codsofascore = ?"); params.append(args.codsofascore)

    if not updates:
        print("Nenhuma ação de atualização especificada (ex: --archive-status, --set-codterra).")
        return
        
    where_sql = "WHERE idcampeonato = (SELECT idcampeonato FROM campeonatos WHERE nomecurto = ?)"
    params.append(args.campeonato)
    
    if args.temporada:
        where_sql += " AND ano = ?"
        params.append(args.temporada)
    else:
        print("Aviso: Sem -t, a alteração afetará TODAS as temporadas desse campeonato (Cuidado!).")
        
    sql = f"UPDATE temporadas SET {', '.join(updates)} {where_sql}"
    cur.execute(sql, params)
    conex.commit()
    print(f"Sucesso: 'temporadas' atualizado (Linhas: {cur.rowcount}).")

def get_idfase_por_coduol(conex, cur, nomecurto, ano, coduol_fase):
    """ Helper para encontrar idfase (v5.5.1) """
    
    conex.row_factory = sqlite3.Row
    cur = conex.cursor()
    cur.execute("""
        SELECT f.idfase
        FROM fases f
        JOIN temporadas t ON f.idtemporada = t.idtemporada
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        WHERE c.nomecurto = ? AND t.ano = ? AND f.coduol_fase = ?
    """, (nomecurto, ano, coduol_fase))
    row = cur.fetchone()
    conex.row_factory = None 
    
    return row['idfase'] if row else None
    
def get_idfase(conex, cur, nomecurto, ano):    
    conex.row_factory = sqlite3.Row
    cur = conex.cursor()
    cur.execute("""
        SELECT f.idfase
        FROM fases f
        JOIN temporadas t ON f.idtemporada = t.idtemporada
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        WHERE c.nomecurto = ? AND t.ano = ?
    """, (nomecurto, ano))
    row = cur.fetchone()
    conex.row_factory = None 
    
    return row['idfase'] if row else None

def listar_zonas_fase(conex, cur, idfase):
    """ Implementa --listar-zonas (v5.5.1) """
    print(f"--- Zonas de Classificação para idfase {idfase} ---")
    
    conex.row_factory = sqlite3.Row
    cur = conex.cursor()
    # [v5.5.7] Corrigido DDL: idzona
    cur.execute("SELECT idzona, nome_zona, pos_inicio, pos_fim, rodada_fim_vigencia FROM fase_zonas WHERE idfase = ? ORDER BY rodada_fim_vigencia, pos_inicio", (idfase,))
    zonas = cur.fetchall()
    conex.row_factory = None
    
    if not zonas: print("Nenhuma zona de classificação cadastrada para esta fase.")
    for zona in zonas:
        vigencia = f"fixa (até rodada {zona['rodada_fim_vigencia']})" if zona['rodada_fim_vigencia'] > 0 else "total"
        # [v5.5.7] Corrigido DDL: idzona
        print(f"  > ID {zona['idzona']}: '{zona['nome_zona']}' (Pos: {zona['pos_inicio']}-{zona['pos_fim']}) - Vigência: {vigencia}")

def adicionar_zona_fase(conex, cur, idfase, args):
    """ Implementa --adicionar-zona (v5.5.1) """
    try:
        if not (args.nome_zona and args.pos_inicio is not None and args.pos_fim is not None):
            print("Erro: --adicionar-zona requer --nome-zona, --pos-inicio e --pos-fim.")
            return
        cur.execute(
            """INSERT INTO fase_zonas (idfase, nome_zona, pos_inicio, pos_fim, rodada_fim_vigencia)
               VALUES (?, ?, ?, ?, ?)""",
            (idfase, args.nome_zona, args.pos_inicio, args.pos_fim, args.ate_rodada)
        )
        conex.commit()
        print(f"  > Sucesso! Nova zona '{args.nome_zona}' adicionada.")
        listar_zonas_fase(conex, cur, idfase)
    except Exception as e:
        print(f"[ERRO Admin] Falha ao adicionar zona: {e}")
        conex.rollback()

def remover_zona_fase(conex, cur, id_zona):
    """ Implementa --remover-zona (v5.5.1) """
    try:
        print(f"--- MODO: Remover Zona [ID: {id_zona}] ---")
        # [v5.5.7] Corrigido DDL: idzona
        cur.execute("DELETE FROM fase_zonas WHERE idzona = ?", (id_zona,))
        if cur.rowcount == 0:
            print(f"Erro: Nenhuma zona encontrada com o ID {id_zona}.")
        else:
            conex.commit()
            print(f"Sucesso! Zona {id_zona} removida.")
    except Exception as e:
        print(f"[ERRO Admin] Falha ao remover zona: {e}")
        conex.rollback()


def _mostrar_desempate_fase(conex, cur, idfase, rotulo=""):
    criterios, origem = criterios_desempate.resolver(conex, idfase)
    prefixo = f"{rotulo} " if rotulo else ""
    print(f"  > {prefixo}fase {idfase} [{origem}]: {criterios_desempate.formatar(criterios)}")


def listar_desempate(conex, cur, args):
    """Implementa --listar-desempate (v7.5.0)."""
    try:
        if args.campeonato:
            cur.execute("SELECT idcampeonato, nomecurto, criterios_desempate FROM campeonatos WHERE nomecurto = ? OR nome = ?",
                        (args.campeonato, args.campeonato))
            camp = cur.fetchone()
            if not camp:
                print(f"Erro: campeonato '{args.campeonato}' não encontrado.")
                return
            idcamp, nomecurto, crit_camp = camp
            print(f"--- Critérios de desempate: {nomecurto} ---")
            print(f"  > Configurado no campeonato: {crit_camp or '(herdado do preset)'}")
            if args.temporada and args.fase_coduol:
                idfase = get_idfase_por_coduol(conex, cur, nomecurto, args.temporada, args.fase_coduol)
                if not idfase:
                    print(f"Erro: fase '{args.fase_coduol}' não encontrada em {args.temporada}.")
                    return
                cur.execute("SELECT criterios_desempate FROM fases WHERE idfase = ?", (idfase,))
                print(f"  > Configurado na fase: {cur.fetchone()[0] or '(herdado)'}")
                _mostrar_desempate_fase(conex, cur, idfase, f"{args.temporada}/{args.fase_coduol}")
            else:
                cur.execute("""SELECT f.idfase, t.ano, f.coduol_fase, f.criterios_desempate
                               FROM fases f JOIN temporadas t ON f.idtemporada = t.idtemporada
                               WHERE t.idcampeonato = ? AND (? IS NULL OR t.ano = ?)
                               ORDER BY t.ano DESC, f.idfase""",
                            (idcamp, args.temporada, args.temporada))
                fases = cur.fetchall()
                if not fases:
                    print("  > Nenhuma fase cadastrada.")
                for idfase, ano, codfase, crit_fase in fases:
                    _mostrar_desempate_fase(conex, cur, idfase, f"{ano}/{codfase}")
        else:
            print("--- Critérios de desempate por campeonato ---")
            for row in cur.execute("SELECT nomecurto, slug, criterios_desempate FROM campeonatos ORDER BY nomecurto"):
                nomecurto, slug, crit = row
                print(f"  > {nomecurto:20s} (slug={slug or '-'}): {crit or '(preset/herdado)'}")
        print("\nCritérios válidos: " + ", ".join(criterios_desempate.CRITERIOS_VALIDOS))
    except Exception as e:
        print(f"[ERRO Admin] Falha ao listar critérios: {e}")
        conex.rollback()


def configurar_desempate(conex, cur, args):
    """Implementa --set-desempate (v7.5.0).

    Sem -t/-f configura o campeonato; com -t e -f configura apenas a fase.
    Use --criterios herdar para remover o override e voltar a herdar.
    """
    try:
        if not args.campeonato or not args.criterios:
            print("Erro: --set-desempate requer -c e --criterios.")
            return

        herdar = args.criterios.strip().lower() == 'herdar'
        try:
            criterios = None if herdar else criterios_desempate.normalizar(args.criterios)
        except ValueError as e:
            print(f"Erro: {e}")
            return
        valor = None if herdar else ','.join(criterios)

        cur.execute("SELECT idcampeonato, nomecurto FROM campeonatos WHERE nomecurto = ? OR nome = ?",
                    (args.campeonato, args.campeonato))
        camp = cur.fetchone()
        if not camp:
            print(f"Erro: campeonato '{args.campeonato}' não encontrado.")
            return
        idcamp, nomecurto = camp

        if args.temporada and args.fase_coduol:
            idfase = get_idfase_por_coduol(conex, cur, nomecurto, args.temporada, args.fase_coduol)
            if not idfase:
                print(f"Erro: fase '{args.fase_coduol}' não encontrada em {args.temporada}.")
                return
            cur.execute("UPDATE fases SET criterios_desempate = ? WHERE idfase = ?", (valor, idfase))
            conex.commit()
            alvo = f"fase {idfase} ({args.temporada}/{args.fase_coduol})"
            _mostrar_desempate_fase(conex, cur, idfase, "EFETIVO:")
        else:
            cur.execute("UPDATE campeonatos SET criterios_desempate = ? WHERE idcampeonato = ?", (valor, idcamp))
            conex.commit()
            alvo = f"campeonato {nomecurto}"
            print(f"  > Critérios configurados no {alvo}: {criterios_desempate.formatar(criterios) if criterios else '(herdar preset)'}")
            print(f"  > Critérios válidos: {', '.join(criterios_desempate.CRITERIOS_VALIDOS)}")
        print(f"  > Sucesso! Configuração atualizada ({alvo}).")
        print("  > Para aplicar: python bolanossa.py --calcular-ia -c NOME -t ANO -f COD_FASE")
    except Exception as e:
        print(f"[ERRO Admin] Falha ao configurar critérios: {e}")
        conex.rollback()


def probe_sofascore(termo):
    """ Implementa --probe-sofascore: busca IDs de torneios no Sofascore."""
    try:
        from .campeonatosofascore import search_tournaments
        
        print(f"--- PROBE SOFASCORE: '{termo}' ---")
        results = search_tournaments(termo)
        
        if not results:
            print(f"Nenhum torneio encontrado para '{termo}'.")
            return
            
        for r in results:
            print(f"  [{r['id']}] {r['name']} (Slug: {r['slug']})")
            
        print(f"\nEncontrados: {len(results)} torneios")
        print("\nPara associar a uma temporada:")
        print("  python bolanossa.py --update-season -c NOME -t ANO --codsofascore ID")
    except Exception as e:
        print(f"[ERRO] {e}")

# --- PROBE TERRA: descobre o idChampionship (coduol_id) no HTML da página do campeonato ---
# Restrito à temporada vigente (item mais recente). A busca do site Terra é Google CSE
# (client-side), então resolve-se o termo via catálogo crawleado das páginas-hub.

ALIASES_PAGINAS_TERRA = {
    'premier league': 'https://www.terra.com.br/esportes/futebol/internacional/inglaterra/campeonato-ingles/',
    'premier': 'https://www.terra.com.br/esportes/futebol/internacional/inglaterra/campeonato-ingles/',
    'bundesliga': 'https://www.terra.com.br/esportes/futebol/internacional/alemanha/campeonato-alemao/',
    'la liga': 'https://www.terra.com.br/esportes/futebol/internacional/espanha/campeonato-espanhol/',
    'liga espanhola': 'https://www.terra.com.br/esportes/futebol/internacional/espanha/campeonato-espanhol/',
    'ligue 1': 'https://www.terra.com.br/esportes/futebol/internacional/franca/campeonato-frances/',
    'campeonato frances': 'https://www.terra.com.br/esportes/futebol/internacional/franca/campeonato-frances/',
    'champions': 'https://www.terra.com.br/esportes/futebol/internacional/liga-dos-campeoes/',
    'liga dos campeoes': 'https://www.terra.com.br/esportes/futebol/internacional/liga-dos-campeoes/',
    'copa do mundo feminina': 'https://www.terra.com.br/esportes/futebol/copa-feminina/',
}

HUB_TERRA = [
    'https://www.terra.com.br/esportes/futebol/',
    'https://www.terra.com.br/esportes/futebol/internacional/',
    'https://www.terra.com.br/esportes/futebol/internacional/alemanha/',
    'https://www.terra.com.br/esportes/futebol/internacional/inglaterra/',
    'https://www.terra.com.br/esportes/futebol/internacional/espanha/',
    'https://www.terra.com.br/esportes/futebol/internacional/italia/',
    'https://www.terra.com.br/esportes/futebol/internacional/franca/',
    'https://www.terra.com.br/esportes/futebol/internacional/argentina/',
    'https://www.terra.com.br/esportes/futebol/internacional/mexico/',
    'https://www.terra.com.br/esportes/futebol/internacional/eua/',
]

PADRAO_PAGINA_CAMPEONATO = re.compile(
    r'(/esportes/futebol/)(?:(internacional/[a-z0-9-]+)/)?'
    r'(campeonato-[a-z0-9]+|brasileiro-serie-[a-d]|libertadores|copa-[a-z0-9-]+|'
    r'mls|liga-dos-campeoes|futebol-feminino)/?$'
)

def _normalizar_termo_probe(texto):
    """Lowercase + remove acentos, útil para casar termos com nomes de páginas."""
    if not texto: return ""
    import unicodedata
    texto = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode('utf-8')
    return re.sub(r'[^a-z0-9]+', ' ', texto.lower()).strip()

MAPA_ESPECIAL_TERRA = {
    'brasileirao': 'https://www.terra.com.br/esportes/futebol/brasileiro-serie-a/',
    'brasileirão': 'https://www.terra.com.br/esportes/futebol/brasileiro-serie-a/',
    'série b': 'https://www.terra.com.br/esportes/futebol/brasileiro-serie-b/',
    'serie b': 'https://www.terra.com.br/esportes/futebol/brasileiro-serie-b/',
    'alemão': 'https://www.terra.com.br/esportes/futebol/internacional/alemanha/campeonato-alemao/',
    'alemao': 'https://www.terra.com.br/esportes/futebol/internacional/alemanha/campeonato-alemao/',
    'espanhol': 'https://www.terra.com.br/esportes/futebol/internacional/espanha/campeonato-espanhol/',
    'francês': 'https://www.terra.com.br/esportes/futebol/internacional/franca/campeonato-frances/',
    'frances': 'https://www.terra.com.br/esportes/futebol/internacional/franca/campeonato-frances/',
    'inglês': 'https://www.terra.com.br/esportes/futebol/internacional/inglaterra/campeonato-ingles/',
    'ingles': 'https://www.terra.com.br/esportes/futebol/internacional/inglaterra/campeonato-ingles/',
    'italiano': 'https://www.terra.com.br/esportes/futebol/internacional/italia/campeonato-italiano/',
    'libertadores': 'https://www.terra.com.br/esportes/futebol/libertadores/',
    'liga dos campeões': 'https://www.terra.com.br/esportes/futebol/internacional/liga-dos-campeoes/',
    'liga dos campeoes': 'https://www.terra.com.br/esportes/futebol/internacional/liga-dos-campeoes/',
    'copa do brasil': 'https://www.terra.com.br/esportes/futebol/copa-do-brasil/',
    'copa do mundo': None,  # Terra não possui página para o masculino
    'série c': None,        # Terra não possui página dedicada
    'serie c': None,        # Terra não possui página dedicada
}

def _catalogar_campeonatos_terra():
    """Crawlea as páginas-hub do Terra e mapeia URL -> nome exibido do campeonato."""
    from . import campeonatoterra
    catalog = {}
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    for hub in HUB_TERRA:
        try:
            r = requests.get(hub, headers=headers, timeout=15)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.content, 'html.parser')
            for a in soup.find_all('a', href=True):
                href = a['href'].strip().rstrip('/') + '/'
                if 'equipes/' in href:
                    continue
                if re.search(r'\.html/?$', href, re.I):
                    continue
                if not PADRAO_PAGINA_CAMPEONATO.search(href):
                    continue
                nome = ' '.join(a.get_text(' ', strip=True).split()) or href.rstrip('/').split('/')[-1].replace('-', ' ')
                catalog[href] = nome
        except Exception:
            continue
    return catalog

def _extrair_id_championship(base_url):
    """Tenta extrair idChampionship do HTML. O código só existe na página '/tabela/'."""
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    candidatos = [base_url, base_url.rstrip('/') + '/tabela/']
    padroes = [
        r'data-idchampionship="(\d+)"',
        r'idChampionship["\']?\s*[:=]\s*["\']?(\d+)',
        r'idChampionship=(\d+)',
    ]
    for cand in candidatos:
        try:
            r = requests.get(cand, headers=headers, timeout=15)
            if r.status_code != 200:
                continue
            ids = set()
            for p in padroes:
                ids |= set(re.findall(p, r.text, re.I))
            if ids:
                return ids
        except Exception:
            continue
    return set()

def _validar_api_terra(codigo):
    """Confirma que o idChampionship responde na API musa-soccer."""
    from . import campeonatoterra
    try:
        url = campeonatoterra.URL_TERRA_API.format(codigo)
        r = requests.get(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}, timeout=15)
        if r.status_code == 200 and len(r.content) > 200:
            return True
    except Exception:
        return False
    return False

def _eh_bloqueado_terra(termo):
    """True se o termo está explicitamente bloqueado no MAPA (valor None)."""
    norm = _normalizar_termo_probe(termo)
    for chave, alvo in MAPA_ESPECIAL_TERRA.items():
        if alvo is None and _normalizar_termo_probe(chave) == norm:
            return True
    return False

def _resolver_url_terra(termo, catalog):
    """Resolve um termo (nome/nomecurto de campeonato) em URLs de páginas do Terra.
    Retorna lista de (url, rotulo). Se o termo for explicitamente bloqueado no
    MAPA_ESPECIAL_TERRA (ex: 'copa do mundo', 'série c'), retorna []."""
    norm = _normalizar_termo_probe(termo)
    if not norm:
        return []

    # 0) mapa especial é AUTORITATIVO: se bater exato, usa (ou bloqueia com None)
    for chave, alvo in MAPA_ESPECIAL_TERRA.items():
        if _normalizar_termo_probe(chave) == norm:
            return [(alvo, chave)] if alvo else []

    alvos = []
    seen = set()
    # 1) aliases manuais (nomes que não batem com o texto das hubs)
    for chave, alvo in ALIASES_PAGINAS_TERRA.items():
        if _normalizar_termo_probe(chave) in norm and alvo not in seen:
            alvos.append((alvo, chave))
            seen.add(alvo)
    # 2) catálogo crawleado das páginas-hub
    if catalog:
        for href, nome in catalog.items():
            haystack = _normalizar_termo_probe(nome + ' ' + href)
            if norm and norm in haystack and href not in seen:
                alvos.append((href, nome))
                seen.add(href)
    return alvos

def probe_terra(termo=None, url=None, catalog=None):
    """ Implementa --probe-terra (modo manual): descobre o idChampionship de um campeonato no Terra.
    Restrito ao item mais recente (a página só exibe a temporada vigente).
    Se catalog=None, faz o crawl das hubs. Se catalog for fornecido, reutiliza."""
    from . import campeonatoterra
    try:
        if BeautifulSoup is None:
            print("Erro: beautifulsoup4 não instalado. Execute: pip install beautifulsoup4")
            return
        alvos = {}
        if url:
            alvos[url.strip().rstrip('/') + '/'] = 'URL fornecida'
        else:
            if not termo:
                print("Erro: --probe-terra requer --search TERMO ou --url URL.")
                return
            print(f"--- PROBE TERRA: '{termo}' ---")
            if catalog is None:
                catalog = _catalogar_campeonatos_terra()
            for base_url, rotulo in _resolver_url_terra(termo, catalog):
                alvos[base_url] = rotulo
        if not alvos:
            print(f"Nenhum campeonato encontrado para '{termo or url}'.")
            print("Sugestão: informe a URL da página do campeonato com --url (ex: --url https://www.terra.com.br/esportes/futebol/brasileiro-serie-a/).")
            return

        encontrados = 0
        for base_url, rotulo in alvos.items():
            ids = _extrair_id_championship(base_url)
            for cid in sorted(ids):
                ok = _validar_api_terra(cid)
                status = "API OK" if ok else "API SEM RESPOSTA"
                print(f"  [{cid}] {rotulo} ({status})")
                print(f"     {base_url}tabela/")
                encontrados += 1
        if encontrados:
            print("\nPara associar a uma temporada vigente (item mais recente):")
            print("  python bolanossa.py --update-season -c NOME -t ANO --set-codterra ID")
        else:
            print(f"Nenhum idChampionship encontrado para '{termo or url}'.")
            print("Verifique se a página informada é a do campeonato (ex: .../esportes/futebol/<slug>/).")
    except Exception as e:
        print(f"[ERRO] {e}")

def probe_terra_base(conex, cur):
    """Modo automático: itera campeonatos da base, resolve idChampionship e configura codterra
    na temporada mais recente de cada um. Restrito ao item mais recente (vigente)."""
    if BeautifulSoup is None:
        print("Erro: beautifulsoup4 não instalado. Execute: pip install beautifulsoup4")
        return
    print("--- PROBE TERRA (automático: campeonatos da base) ---")

    # 1) carrega campeonatos distintos
    cur.execute("SELECT c.idcampeonato, c.nome, c.nomecurto FROM campeonatos c ORDER BY c.nomecurto")
    campeonatos = cur.fetchall()
    if not campeonatos:
        print("Nenhum campeonato encontrado na base.")
        return

    # 2) resolve cada campeonato (MAPA/aliases primeiro; crawl do catálogo só p/ quem faltar)
    catalog = None
    pendentes = []
    nao_encontrados = []
    resolvidos = {}
    for (idc, nome, nomecurto) in campeonatos:
        alvo = None
        rotulo = None
        for t in (nomecurto, nome):
            res = _resolver_url_terra(t, None)
            if res:
                alvo, rotulo = res[0]
                break
        if alvo:
            resolvidos[idc] = (nomecurto, alvo, rotulo)
        elif _eh_bloqueado_terra(nomecurto) or _eh_bloqueado_terra(nome):
            nao_encontrados.append(nomecurto)
        else:
            pendentes.append((idc, nomecurto, nome))

    if pendentes:
        catalog = _catalogar_campeonatos_terra()
        for (idc, nomecurto, nome) in pendentes:
            alvo = None
            rotulo = None
            for t in (nomecurto, nome):
                res = _resolver_url_terra(t, catalog)
                if res:
                    alvo, rotulo = res[0]
                    break
            if alvo:
                resolvidos[idc] = (nomecurto, alvo, rotulo)
            else:
                nao_encontrados.append(nomecurto)

    # campeonatos sem página no Terra: limpa codterra incorreto (ex: Copa do Mundo)
    for (idc, nome, nomecurto) in campeonatos:
        if not _eh_bloqueado_terra(nomecurto) and not _eh_bloqueado_terra(nome):
            continue
        cur.execute("SELECT idtemporada FROM temporadas WHERE idcampeonato = ? ORDER BY ano DESC LIMIT 1", (idc,))
        row_block = cur.fetchone()
        if not row_block:
            continue
        cur.execute("SELECT codterra FROM temporadas WHERE idtemporada = ?", (row_block[0],))
        atual_block = cur.fetchone()
        if atual_block and atual_block[0]:
            cur.execute("UPDATE temporadas SET codterra = NULL WHERE idtemporada = ?", (row_block[0],))
            print(f"  [!] {nomecurto}: Terra não possui página para este campeonato. codterra antigo ({atual_block[0]}) removido.")
    conex.commit()

    ativos = [(idc, nc, url, rot) for idc, (nc, url, rot) in resolvidos.items()]

    # 3) para cada um com URL, extrai ID e encontra a temporada mais recente
    atualizados = 0
    falhas = []
    for idc, nomecurto, base_url, rotulo in ativos:
        if not base_url:
            falhas.append(nomecurto)
            continue
        ids = _extrair_id_championship(base_url)
        if not ids:
            falhas.append(nomecurto)
            continue
        cid = sorted(ids)[-1]  # pega o maior se houver mais de um
        ok = _validar_api_terra(cid)
        if not ok:
            print(f"  [!] {nomecurto}: idChampionship {cid} extraído mas API não respondeu. Ignorando.")
            continue

        # encontra a temporada mais recente deste campeonato
        cur.execute("SELECT idtemporada, ano FROM temporadas WHERE idcampeonato = ? ORDER BY ano DESC LIMIT 1", (idc,))
        row_temp = cur.fetchone()
        if not row_temp:
            print(f"  [!] {nomecurto}: nenhum idChampionship encontrado no Terra.")
            falhas.append(nomecurto)
            continue
        idtemp, ano = row_temp

        # só atualiza se codterra estiver NULL ou diferente
        cur.execute("SELECT codterra FROM temporadas WHERE idtemporada = ?", (idtemp,))
        atual = cur.fetchone()
        if atual and atual[0] and str(atual[0]) == str(cid):
            print(f"  [{cid}] {nomecurto} ({rotulo}) - ano {ano} - já configurado. OK.")
            continue

        cur.execute("UPDATE temporadas SET codterra = ? WHERE idtemporada = ?", (str(cid), idtemp))
        print(f"  [{cid}] {nomecurto} ({rotulo}) - temporada {ano} - codterra configurado. OK.")
        atualizados += 1

    conex.commit()

    print(f"\n--- Resultado ---")
    print(f"  Atualizados: {atualizados}")
    if nao_encontrados:
        print(f"  Sem página no Terra: {', '.join(nao_encontrados)}")
    if falhas:
        print(f"  Falha técnica (rede/extração): {', '.join(falhas)}")
    print("  Restrição: Terra só fornece o idChampionship da temporada vigente (item mais recente).")

# --- [v5.5.3] FUNÇÕES DE GESTÃO DE EQUIPAS ---

def executar_atualizar_equipe(conex, cur, args):
    """ Implementa --atualizar-equipe (v5.5.3) """
    if not args.atualizar_equipe:
        print("Erro: --atualizar-equipe requer o nome/apelido da equipa.")
        return
        
    print(f"--- MODO: Atualizar Metadados da Equipa [{args.atualizar_equipe}] ---")
    
    updates = []
    params = []
    if args.estado:
        updates.append("estado = ?"); params.append(args.estado)
    if args.ano_fundacao:
        updates.append("ano_fundacao = ?"); params.append(args.ano_fundacao)
    if args.tipo_equipe_meta: 
        updates.append("tipo_equipe = ?"); params.append(args.tipo_equipe_meta)
    if args.pais:
        updates.append("pais = ?"); params.append(args.pais)
    if args.cidade_sede:
        updates.append("cidade_sede = ?"); params.append(args.cidade_sede)
    if args.estadio_sede:
        updates.append("estadio_sede = ?"); params.append(args.estadio_sede)
        
    if not updates:
        print("Nenhuma ação de atualização especificada (ex: --estado, --cidade-sede).")
        return
        
    params.append(args.atualizar_equipe)
    params.append(args.atualizar_equipe)
    
    sql = f"UPDATE equipes SET {', '.join(updates)} WHERE nome = ? OR apelido = ?"
    cur.execute(sql, params)
    conex.commit()
    print(f"Sucesso: 'equipes' atualizado (Linhas: {cur.rowcount}).")
    if cur.rowcount == 0:
        print(f"Aviso: Nenhuma equipa encontrada com nome ou apelido '{args.atualizar_equipe}'.")

def executar_enriquecer_equipe(conex, cur, args):
    """ Implementa --enriquecer-equipe (v5.5.3) """
    if not args.enriquecer_equipe:
        print("Erro: --enriquecer-equipe requer o nome/apelido da equipa.")
        return
    if not args.url_wiki:
        print("Erro: --enriquecer-equipe requer --url-wiki.")
        return

    print(f"--- MODO: Enriquecer Equipa [{args.enriquecer_equipe}] ---")
    print(f"  > Buscando dados da Wikipedia: {args.url_wiki}")
    
    try:
        dados_wiki = enriquecimento.enriquecer_dados_wikipedia(args.url_wiki)
        
        if not dados_wiki:
            print("  > Falha: Não foi possível extrair dados da URL.")
            return

        updates = []
        params = []
        
        if dados_wiki.get('ano_fundacao'):
            updates.append("ano_fundacao = ?"); params.append(dados_wiki['ano_fundacao'])
        if dados_wiki.get('cidade_sede'):
            updates.append("cidade_sede = ?"); params.append(dados_wiki['cidade_sede'])
        if dados_wiki.get('estadio_sede'):
            updates.append("estadio_sede = ?"); params.append(dados_wiki['estadio_sede'])
        if dados_wiki.get('estado'): 
            updates.append("estado = ?"); params.append(dados_wiki['estado'])
        if dados_wiki.get('pais'):
            updates.append("pais = ?"); params.append(dados_wiki['pais'])

        if not updates:
            print("  > Falha: Nenhum dado útil foi extraído da página.")
            return

        params.append(args.enriquecer_equipe)
        params.append(args.enriquecer_equipe)
        
        sql = f"UPDATE equipes SET {', '.join(updates)} WHERE nome = ? OR apelido = ?"
        cur.execute(sql, params)
        conex.commit()
        
        print(f"Sucesso: 'equipes' atualizado (Linhas: {cur.rowcount}).")
        if cur.rowcount == 0:
            print(f"Aviso: Nenhuma equipa encontrada com nome ou apelido '{args.enriquecer_equipe}'.")

    except Exception as e:
        print(f"[ERRO CRÍTICO] Falha ao enriquecer equipa: {e}")
        traceback.print_exc(file=sys.stderr)
        conex.rollback()

# --- [v5.5.4] FUNÇÕES DE GESTÃO DE BD (IMPLEMENTADAS) ---

def executar_cleanup_equipes(conex, cur, args):
    """ Implementa --cleanup-equipes (v5.5.4) """
    print("--- MODO: Limpeza de Equipas Órfãs ---")
    print("Procurando equipas que não estão em nenhum jogo (mandante ou visitante)...")
    
    sql = """
        DELETE FROM equipes
        WHERE idequipe NOT IN (SELECT DISTINCT idmandante FROM jogos WHERE idmandante IS NOT NULL)
          AND idequipe NOT IN (SELECT DISTINCT idvisitante FROM jogos WHERE idvisitante IS NOT NULL)
    """
    try:
        cur.execute(sql)
        conex.commit()
        print(f"Limpeza concluída. {cur.rowcount} equipas órfãs removidas.")
    except Exception as e:
        print(f"[ERRO] Falha na limpeza: {e}")
        conex.rollback()

def executar_auto_archive(conex, cur, args):
    """ Implementa --auto-archive (v5.5.4) """
    print("--- MODO: Arquivamento Automático de Temporadas ---")
    try:
        ano_atual = datetime.date.today().year
        print(f"Ano atual detectado: {ano_atual}")
        
        sql_anual = "UPDATE temporadas SET arquivo = 1 WHERE arquivo = 0 AND bienal = 0 AND ano < ?"
        cur.execute(sql_anual, (ano_atual,))
        count_anual = cur.rowcount
        
        sql_bienal = "UPDATE temporadas SET arquivo = 1 WHERE arquivo = 0 AND bienal = 1 AND (ano + 1) < ?"
        cur.execute(sql_bienal, (ano_atual,))
        count_bienal = cur.rowcount
        
        conex.commit()
        print("Arquivamento concluído.")
        print(f"  > {count_anual} temporadas anuais (ex: {ano_atual-1}) arquivadas.")
        print(f"  > {count_bienal} temporadas bienais (ex: {ano_atual-2}/{ano_atual-1}) arquivadas.")
        
    except Exception as e:
        print(f"[ERRO] Falha no arquivamento: {e}")
        conex.rollback()

def executar_treino_ml_completo(conex, cur, args):
    """ Implementa --treinar-ml (modo autónomo) (v5.5.4) """
    print("--- MODO: Treinamento de ML Completo (Todas as Fases) ---")
    print("Aviso: Isto pode demorar vários minutos...")
    
    sql = """
        SELECT f.idfase, MAX(e.rodada) as max_rodada, c.nomecurto, t.ano, f.nomefase
        FROM fases f
        JOIN estats e ON f.idfase = e.idfase
        JOIN temporadas t ON f.idtemporada = t.idtemporada
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        GROUP BY f.idfase
        ORDER BY c.nomecurto, t.ano
    """
    try:
        conex.row_factory = sqlite3.Row
        cur = conex.cursor()
        cur.execute(sql)
        fases_para_treinar = cur.fetchall()
        conex.row_factory = None
        
        print(f"Encontradas {len(fases_para_treinar)} fases com estatísticas para (re)treinar.")
        
        for i, fase in enumerate(fases_para_treinar):
            print(f"\n({i+1}/{len(fases_para_treinar)}) Treinando: {fase['nomecurto']} {fase['ano']} - {fase['nomefase']} (id={fase['idfase']})")
            try:
                enriquecimento.enriquecer_fase_completa(
                    conex, 
                    fase['idfase'], 
                    fase['max_rodada'], 
                    treinar_modelo=True 
                )
            except Exception as e:
                print(f"[ERRO] Falha ao treinar fase {fase['idfase']}: {e}")
        
        print("\n--- Treinamento Completo Concluído ---")
    
    except sqlite3.OperationalError as e:
        if "no such table" in str(e):
            print("[ERRO] Tabelas (ex: 'estats') não encontradas. Rode um '--update' primeiro.", file=sys.stderr)
        else:
            print(f"[ERRO] {e}", file=sys.stderr)
    except Exception as e:
        print(f"[ERRO] Falha ao buscar fases para treino: {e}", file=sys.stderr)

def executar_merge_equipe(conex, cur, args):
    """ Implementa --merge-equipe (v5.5.4) """
    if not args.merge_equipe or not args.para:
        print("Erro: --merge-equipe requer o apelido da equipe 'ruim' e --para com o apelido da 'boa'.")
        return
    
    apelido_ruim = args.merge_equipe
    apelido_bom = args.para
    
    print("--- MODO: Merge de Equipas ---")
    print(f"  > De: {apelido_ruim}")
    print(f"  > Para: {apelido_bom}")

    try:
        cur.execute("SELECT idequipe, coduol FROM equipes WHERE nome = ? OR apelido = ?", (apelido_ruim, apelido_ruim))
        equipe_ruim = cur.fetchone()
        cur.execute("SELECT idequipe FROM equipes WHERE nome = ? OR apelido = ?", (apelido_bom, apelido_bom))
        equipe_boa = cur.fetchone()

        if not equipe_ruim:
            print(f"Erro: Equipe 'ruim' ({apelido_ruim}) não encontrada.")
            return
        if not equipe_boa:
            print(f"Erro: Equipe 'boa' ({apelido_bom}) não encontrada.")
            return
        
        id_ruim = equipe_ruim[0]
        coduol_ruim = equipe_ruim[1]
        id_boa = equipe_boa[0]

        if id_ruim == id_boa:
            print("Erro: A equipe de origem e destino são a mesma.")
            return
        
        if not coduol_ruim:
             print(f"Aviso: Equipe 'ruim' ({apelido_ruim}) não possui 'coduol'. O redirecionamento pode falhar em futuras sincronizações.")
        
        print("Iniciando transação de merge...")
        print(f"  > Atualizando 'jogos' (idmandante)...")
        cur.execute("UPDATE jogos SET idmandante = ? WHERE idmandante = ?", (id_boa, id_ruim))
        print(f"  > Atualizando 'jogos' (idvisitante)...")
        cur.execute("UPDATE jogos SET idvisitante = ? WHERE idvisitante = ?", (id_boa, id_ruim))
        
        print(f"  > Atualizando 'estats'...")
        cur.execute("UPDATE estats SET equipe = ? WHERE equipe = ?", (id_boa, id_ruim))
        
        print(f"  > Atualizando 'projecoes_mc'...")
        cur.execute("UPDATE projecoes_mc SET equipe = ? WHERE equipe = ?", (id_boa, id_ruim))
        print(f"  > Atualizando 'projecoes_ia'...")
        cur.execute("UPDATE projecoes_ia SET equipe = ? WHERE equipe = ?", (id_boa, id_ruim))
        print(f"  > Atualizando 'projecoes_faixa'...")
        cur.execute("UPDATE projecoes_faixa SET equipe = ? WHERE equipe = ?", (id_boa, id_ruim))

        if coduol_ruim:
            print(f"  > Criando registro DE-PARA (coduol {coduol_ruim} -> id {id_boa})...")
            cur.execute("INSERT OR REPLACE INTO de_para_equipes (coduol_antigo, idequipe_nova) VALUES (?, ?)", (coduol_ruim, id_boa))
        else:
             print(f"  > Pulando registro DE-PARA (coduol não existe).")

        print(f"  > Removendo equipe 'ruim' (id {id_ruim})...")
        cur.execute("DELETE FROM equipes WHERE idequipe = ?", (id_ruim,))
        
        conex.commit()
        print("\n--- Merge Concluído com Sucesso ---")

    except sqlite3.IntegrityError as e:
        print(f"[ERRO DE INTEGRIDADE] Falha no Merge: {e}")
        print("  > Causa provável: Registos duplicados (ex: 'estats') após o merge.")
        print("  > Ação: Corrigir dados manualmente. Rollback executado.")
        conex.rollback()
    except Exception as e:
        print(f"[ERRO CRÍTICO] Falha ao executar merge: {e}")
        traceback.print_exc(file=sys.stderr)
        conex.rollback()

def acao_modo_manual(conex, cur, args):
    """
    Modo interativo para inserir resultados manualmente.
    Funcionalidades:
    1. Substituição automática de 'Coringas' baseada na tabela de-para (Escopo Global, Campeonato ou Fase).
    2. Edição de qualquer jogo não realizado OU jogo manual (mesmo se já realizado).
    """
    print(f"--- MODO MANUAL: {args.campeonato} / {args.temporada} ---")

    # 1. Identificar Contexto (Campeonato e Fase)
    sql_busca_fase = """
        SELECT f.idfase, f.tipo_fase, c.idcampeonato
        FROM fases f
        JOIN temporadas t ON f.idtemporada = t.idtemporada
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        WHERE c.nomecurto = ? AND t.ano = ?
        ORDER BY f.idfase DESC LIMIT 1
    """
    cur.execute(sql_busca_fase, (args.campeonato, args.temporada))
    res = cur.fetchone()
    
    if not res:
        print("ERRO: Campeonato/Temporada não encontrados ou sem fases cadastradas.")
        return
    
    idfase, tipo_fase, idcampeonato = res
    
    # -------------------------------------------------------------
    # 2. SUBSTITUIÇÃO AUTOMÁTICA DE TIMES (DE-PARA)
    # -------------------------------------------------------------
    print("\nVerificando substituições de times coringas...")
    
    # Busca mapeamentos válidos para este contexto.
    # Fazemos JOIN com 'equipes' para pegar o 'idequipe' do coringa (baseado no coduol_antigo)
    # pois a tabela 'jogos' usa idequipe, não coduol.
    sql_depara = """
        SELECT e_old.idequipe, dp.idequipe_nova, e_old.nome, e_new.nome
        FROM de_para_equipes dp
        JOIN equipes e_old ON dp.coduol_antigo = e_old.coduol
        JOIN equipes e_new ON dp.idequipe_nova = e_new.idequipe
        WHERE (dp.id_campeonato IS NULL OR dp.id_campeonato = ?)
          AND (dp.id_fase IS NULL OR dp.id_fase = ?)
    """
    cur.execute(sql_depara, (idcampeonato, idfase))
    regras_substituicao = cur.fetchall()

    subs_count = 0
    if regras_substituicao:
        for id_coringa, id_real, nome_coringa, nome_real in regras_substituicao:
            # Atualiza Mandantes
            cur.execute("""
                UPDATE jogos SET idmandante = ? 
                WHERE idfase = ? AND idmandante = ?
            """, (id_real, idfase, id_coringa))
            c_mand = cur.rowcount

            # Atualiza Visitantes
            cur.execute("""
                UPDATE jogos SET idvisitante = ? 
                WHERE idfase = ? AND idvisitante = ?
            """, (id_real, idfase, id_coringa))
            c_vis = cur.rowcount
            
            if c_mand > 0 or c_vis > 0:
                print(f" > Substituído '{nome_coringa}' por '{nome_real}' em {c_mand + c_vis} jogo(s).")
                subs_count += 1
        
        if subs_count > 0:
            conex.commit()
            print(f"Total de substituições aplicadas: {subs_count}")
    else:
        print("Nenhuma regra de substituição encontrada para este contexto.")

    # -------------------------------------------------------------
    # 3. LISTAR JOGOS PARA EDIÇÃO
    # -------------------------------------------------------------
    # Critério atualizado:
    # - Jogos não realizados (realizado = 0) de QUALQUER data.
    # - Jogos já realizados MAS marcados como manuais (manual = 'S').
    
    sql_jogos = """
        SELECT 
            j.idjogo, j.rodada, 
            t1.nome as mandante, t2.nome as visitante, 
            j.data, j.hora, j.manual,
            j.gol_mandante, j.gol_visitante, j.realizado
        FROM jogos j
        JOIN equipes t1 ON j.idmandante = t1.idequipe
        JOIN equipes t2 ON j.idvisitante = t2.idequipe
        WHERE j.idfase = ? 
          AND (j.realizado = 0 OR j.manual = 'S')
        ORDER BY j.rodada, j.data, j.hora
    """
    
    cur.execute(sql_jogos, (idfase,))
    lista_jogos = cur.fetchall()
    
    if not lista_jogos:
        print("\nNenhum jogo disponível para edição manual.")
        return

    print(f"\nEncontrados {len(lista_jogos)} jogos editáveis.")
    print("Comandos: [Placar A-B] | [d: Alterar Data] | [Enter: Pular] | [s: Sair]")
    
    # Se houve substituição automática, já marcamos para recalcular no final
    alteracoes_feitas = (subs_count > 0)

    for jogo in lista_jogos:
        id_jogo, rodada, time_m, time_v, data_jogo, hora_jogo, is_manual, gm_atual, gv_atual, realizado = jogo
        
        # Formatação visual
        str_data = data_jogo if data_jogo else "SEM DATA"
        str_hora = hora_jogo if hora_jogo else ""
        
        # Mostra status atual
        status_txt = ""
        if realizado == 1:
            status_txt = f"[{gm_atual}x{gv_atual}] "
        
        tag_manual = "[MANUAL]" if is_manual == 'S' else "[ABERTO]"
        
        print(f"\n>> R{rodada} | {str_data} {str_hora} | {time_m} x {time_v} | {status_txt}{tag_manual}")
        
        entrada = input("   Opção: ").strip().lower()
        
        if entrada == 's':
            break
        
        if entrada == '':
            continue
            
        # --- Alterar DATA ---
        if entrada == 'd':
            nova_data = input("   Nova Data (AAAA-MM-DD): ").strip()
            nova_hora = input("   Nova Hora (HH:MM): ").strip()
            
            # Validação simples de data
            if len(nova_data) == 10:
                # Ao editar manualmente, forçamos manual='S' para proteger do robô
                sql_update_data = "UPDATE jogos SET data = ?, hora = ?, manual = 'S' WHERE idjogo = ?"
                cur.execute(sql_update_data, (nova_data, nova_hora, id_jogo))
                conex.commit()
                print("   > Data atualizada.")
                alteracoes_feitas = True
                
                # Oportunidade de já colocar placar
                entrada = input("   Deseja informar o placar agora? (A-B ou Enter): ").strip()
                if not entrada: continue

        # --- Alterar PLACAR ---
        if '-' in entrada:
            try:
                gols = entrada.split('-')
                gm = int(gols[0])
                gv = int(gols[1])
                
                sql_update_placar = """
                    UPDATE jogos 
                    SET gol_mandante = ?, gol_visitante = ?, realizado = 1, manual = 'S'
                    WHERE idjogo = ?
                """
                cur.execute(sql_update_placar, (gm, gv, id_jogo))
                conex.commit()
                print(f"   > Sucesso: {time_m} {gm} x {gv} {time_v} salvo.")
                alteracoes_feitas = True
            except ValueError:
                print("   > Erro: Formato inválido. Use A-B (ex: 2-1).")

    # 4. RECALCULAR ESTATÍSTICAS
    if alteracoes_feitas:
        print("\nRecalculando classificação e estatísticas...")
        from . import enriquecimento
        
        # Pega a maior rodada realizada para limitar o cálculo, ou calcula tudo
        cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (idfase,))
        r = cur.fetchone()
        rodada_calc = r[0] if r and r[0] else 1
        
        # Chama sua função de recálculo
        enriquecimento.enriquecer_fase_completa(conex, idfase, rodada_calc)
        print("Cálculo concluído.")

def acao_batch_gerar(conex, args):
    """Gera um arquivo CSV de lote para edição manual externa."""
    cur = conex.cursor()
    print(f"\n--- BATCH UPDATE: Gerando Lote para {args.campeonato} {args.temporada} ---")

    # 1. Identificar Temporada
    cur.execute("""
        SELECT t.idtemporada 
        FROM temporadas t
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        WHERE c.nomecurto = ? AND t.ano = ?
    """, (args.campeonato, args.temporada))
    res = cur.fetchone()
    
    if not res:
        print(f"ERRO: Campeonato '{args.campeonato}' ou Temporada '{args.temporada}' não encontrados.")
        return

    id_temporada = res[0]

    # 2. Buscar dados (Join para trazer nomes legíveis nas colunas de referência)
    sql = """
        SELECT 
            j.*,
            t1.nome as _REF_MANDANTE,
            t2.nome as _REF_VISITANTE,
            f.nomefase as _REF_FASE,
            f.tipo_fase as _REF_TIPO
        FROM jogos j
        JOIN fases f ON j.idfase = f.idfase
        LEFT JOIN equipes t1 ON j.idmandante = t1.idequipe
        LEFT JOIN equipes t2 ON j.idvisitante = t2.idequipe
        WHERE f.idtemporada = ?
        ORDER BY j.data, j.hora, j.idjogo
    """
    cur.execute(sql, (id_temporada,))
    rows = cur.fetchall()

    if not rows:
        print("Nenhum jogo encontrado para esta temporada.")
        return

    # 3. Definir nome do arquivo
    nome_arquivo = args.batchfile if args.batchfile else f"lote_{args.campeonato.replace(' ', '_')}_{args.temporada}.csv"

    # 4. Escrever CSV
    try:
        col_names = [description[0] for description in cur.description]
        
        with open(nome_arquivo, 'w', newline='', encoding='utf-8-sig') as csvfile:
            # Usa ponto e vírgula para abrir fácil no Excel em português
            writer = csv.writer(csvfile, delimiter=';') 
            writer.writerow(col_names)
            writer.writerows(rows)
            
        print(f"Sucesso! Arquivo gerado: {nome_arquivo}")
        print("Edite este arquivo e use --batchupdate --batchfile \"nome\" para aplicar.")
        print("NOTA: Colunas iniciadas com '_REF_' são apenas informativas e serão ignoradas na importação.")
        
    except IOError as e:
        print(f"Erro de I/O ao gravar arquivo: {e}")

def acao_batch_carregar(conex, args):
    """Carrega CSV, corrige datas e recalcula estatísticas."""
    if not os.path.exists(args.batchfile):
        print(f"ERRO: Arquivo '{args.batchfile}' não encontrado.")
        return

    print(f"\n--- BATCH: Aplicando {args.batchfile} em {args.campeonato} {args.temporada} ---")

    # 1. Backup
    shutil.copy("bolanossa.db", "bolanossa.db.backup_batch")
    
    cur = conex.cursor()

    # 2. Valida Temporada Alvo (Segurança)
    cur.execute("""
        SELECT t.idtemporada FROM temporadas t JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        WHERE c.nomecurto = ? AND t.ano = ?
    """, (args.campeonato, args.temporada))
    res = cur.fetchone()
    if not res:
        print("ERRO: Campeonato/Temporada alvo não encontrados.")
        return
    id_temporada_alvo = res[0]

    # 3. Processamento
    try:
        with open(args.batchfile, 'r', encoding='utf-8-sig') as csvfile:
            reader = csv.DictReader(csvfile, delimiter=';')
            
            if reader.fieldnames and 'idjogo' not in reader.fieldnames:
                print("ERRO: CSV sem coluna 'idjogo'.")
                return

            linhas_lidas = 0
            linhas_afetadas = 0
            
            for row in reader:
                linhas_lidas += 1
                id_jogo = row['idjogo']
                campos = []
                vals = []

                for col, val in row.items():
                    if col.startswith('_REF_') or col == 'idjogo': continue
                    
                    # Tratamento de Nulos
                    if val is None or val.strip() == '' or val.lower() == 'null':
                        val = None
                    else:
                        # --- CONVERSÃO DE FORMATOS (Excel BR -> ISO DB) ---
                        if 'data' in col: val = converter_data_iso(val)
                        if 'hora' in col: val = converter_hora_iso(val)

                    campos.append(f"{col} = ?")
                    vals.append(val)
                
                if not campos: continue

                # UPDATE Seguro
                sql = f"UPDATE jogos SET {', '.join(campos)} WHERE idjogo = ? AND idfase IN (SELECT idfase FROM fases WHERE idtemporada = ?)"
                vals.append(id_jogo)
                vals.append(id_temporada_alvo)

                cur.execute(sql, vals)
                linhas_afetadas += cur.rowcount
            
            conex.commit()
            print(f"Concluído: {linhas_afetadas} jogos atualizados de {linhas_lidas} lidos.")

            # 4. RECÁLCULO DE ESTATÍSTICAS
            if linhas_afetadas > 0:
                print("\nIniciando recálculo de estatísticas...")
                
                # Busca todas as fases desta temporada para atualizar
                cur.execute("SELECT idfase, nomefase FROM fases WHERE idtemporada = ?", (id_temporada_alvo,))
                fases = cur.fetchall()
                
                from . import enriquecimento # Import aqui
                
                for id_fase, nome_fase in fases:
                    print(f" > Recalculando Fase: {nome_fase} (ID {id_fase})...")
                    # Define rodada base (última realizada ou 1)
                    cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (id_fase,))
                    r = cur.fetchone()
                    rodada_calc = r[0] if r and r[0] else 1
                    
                    try:
                        enriquecimento.enriquecer_fase_completa(conex, id_fase, rodada_calc)
                    except Exception as e:
                        print(f"   [Erro ao calcular fase {id_fase}]: {e}")
                
                print("Recálculo finalizado com sucesso.")

    except csv.Error as e:
        print(f"Erro no CSV: {e}")
    except Exception as e:
        conex.rollback()
        print(f"ERRO CRÍTICO: {e}")
        traceback.print_exc()

# --- FUNÇÃO PRINCIPAL (COM ARGPARSE COMPLETO) --
def main():
    """Ponto de entrada do orquestrador."""
    
    # --- 0. ESTRUTURA ARGPARSE COMPLETA (v5.5.8) ---
    parser = argparse.ArgumentParser(
        description=f"Bola Nossa - Orquestrador (v{SCHEMA_VERSION})",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    # --- GRUPO 0: Administração [ATUALIZADO v5.5.4] ---
    g_admin = parser.add_argument_group('Administração do Banco de Dados (v5.5.x)')
    g_admin.add_argument("--init-db", help="[v5.5.0] Inicializa um novo banco de dados (só funciona se o BD não existir).", action='store_true')
    g_admin.add_argument("--update-db", help="[v5.5.0] Migra (atualiza) um banco de dados existente para o schema mais recente.", action='store_true')
    g_admin.add_argument("--force", help="Força uma ação (ex: --init-db --force para apagar e recriar o BD).", action='store_true')
    g_admin.add_argument("--cleanup-equipes", help="[v5.5.4] Remove equipas mestre órfãs (sem vínculo a jogos).", action='store_true') 
    g_admin.add_argument("--auto-archive", help="[v5.5.4] Arquiva temporadas antigas (ano < atual).", action='store_true')

    # --- GRUPO 1: Ações de Inclusão e Atualização [ATUALIZADO v5.5.6] ---
    g_actions = parser.add_argument_group('Ações de Inclusão e Atualização')
    g_actions.add_argument("--incluir", help="Inclui uma nova temporada. Requer --nomecurto. Use -t OU (--ano-inicio e --ano-fim).", action='store_true')
    g_actions.add_argument("--ano-inicio", type=int, help="[incluir] Ano inicial para inclusão em lote.")
    g_actions.add_argument("--ano-fim", type=int, help="[incluir] Ano final para inclusão em lote.")
    
    g_actions.add_argument("--update-championship", action='store_true', help="Atualiza metadados do CAMPEONATO mestre. Requer -c. Use --nome, --genero, --nomecurto, etc. para definir novos valores.")
    g_actions.add_argument("--update-season", action='store_true', help="Atualiza metadados da TEMPORADA. Requer -c e -t. Use --archive-status, --bienal, etc.")
    
    # --- GRUPO 2: Gerenciamento de Equipes (Metadados) [RESTAURADO v5.5.3] ---
    g_equipe = parser.add_argument_group('Gerenciamento de Equipes (Metadados)')
    g_equipe.add_argument("--atualizar-equipe", metavar="APELIDO", help="Atualiza metadados de uma equipe (ex: 'Flamengo')")
    g_equipe.add_argument("--enriquecer-equipe", metavar="APELIDO", help="Busca dados da Wikipédia para uma equipe (requer --url-wiki).")
    g_equipe.add_argument("--url-wiki", help="[enriquecer-equipe] URL exata da Wikipédia para o scraping.")
    g_equipe.add_argument("--merge-equipe", metavar="APELIDO_RUIM", help="[v5.5.4] Funde uma equipe 'ruim' numa 'boa' (requer --para).")
    g_equipe.add_argument("--para", metavar="APELIDO_BOM", help="[merge-equipe] A equipe mestre 'boa' que será mantida no merge.")
    # (Argumentos de --atualizar-equipe)
    g_equipe.add_argument("--estado", help="[atualizar-equipe] Novo estado (ex: 'SP')")
    g_equipe.add_argument("--ano-fundacao", type=int, help="[atualizar-equipe] Novo ano de fundação (ex: 1914)")
    g_equipe.add_argument("--tipo-equipe-meta", choices=['clube', 'selecao'], help="[atualizar-equipe] Novo tipo (clube ou selecao)")
    g_equipe.add_argument("--pais", help="[atualizar-equipe] Novo país (ex: 'Brasil')")
    g_equipe.add_argument("--cidade-sede", help="[atualizar-equipe] Nova cidade-sede (ex: 'São Paulo')")
    g_equipe.add_argument("--estadio-sede", help="[atualizar-equipe] Novo estádio-sede (ex: 'Neo Quimica Arena')")
    
# --- GRUPO 3: Atributos de Metadados (Unificados) [REFATORADO v5.5.2] ---
    g_meta = parser.add_argument_group('Atributos de Metadados (Unificados)')
    g_meta.add_argument("--nome", help="Nome completo (ex: 'Campeonato Brasileiro')")
    g_meta.add_argument("--nomecurto", help="Nome curto/apelido (ex: 'Brasileirao')")
    g_meta.add_argument("--codsofascore", help="Código Sofascore (ex: 1 para Premier League)")
    g_meta.add_argument("--genero", help="Gênero do championship", choices=['masculino', 'feminino'])
    g_meta.add_argument("--tipo-campeonato", help="Define o tipo (clube ou selecao)", choices=['clube', 'selecao'])
    g_meta.add_argument("--archive-status", choices=['0', '1'], help="Define o status de arquivamento (0=ativo, 1=arquivado).")
    g_meta.add_argument("--bienal", action='store_true', help="Define a temporada como bienal (ex: 2024/25).")
    g_meta.add_argument("--anual", action='store_true', help="Define a temporada como anual (ano corrido).")
    g_meta.add_argument("--set-codterra", metavar="CODIGO_ID", help="[update-season] Define o ID do Terra para esta temporada específica.")

    # --- GRUPO 4: Gerenciamento de Zonas (Linhas de Corte) [RECUPERADO v5.5.1] ---
    g_zona = parser.add_argument_group('Gerenciamento de Zonas (Linhas de Corte)')
    g_zona.add_argument("--adicionar-zona", action='store_true', help="[MANUAL] Adiciona uma nova zona de classificação (linha de corte) a uma fase. Requer -c, -t, -f.")
    g_zona.add_argument("--nome-zona", help="[adicionar-zona] Nome da zona (ex: 'Libertadores', 'Rebaixamento').")
    g_zona.add_argument("--pos-inicio", type=int, help="[adicionar-zona] Posição inicial da zona (ex: 1, 17).")
    g_zona.add_argument("--pos-fim", type=int, help="[adicionar-zona] Posição final da zona (ex: 4, 20).")
    g_zona.add_argument("--ate-rodada", type=int, default=0, help="[adicionar-zona] Define uma rodada de fim de vigência (padrão 0 = permanente).")
    g_zona.add_argument("--listar-zonas", action='store_true', help="Lista as zonas de classification de uma fase. Requer -c, -t, -f.")
    g_zona.add_argument("--remover-zona", type=int, metavar="ID_ZONA", help="Remove uma zona de classification pelo seu ID (use --listar-zonas para ver os IDs).")

    # --- GRUPO 4b: Critérios de Desempate (v7.5.0) ---
    g_desempate = parser.add_argument_group('Critérios de Desempate (v7.5.0)')
    g_desempate.add_argument("--set-desempate", action='store_true', help="Define a ordem dos critérios de desempate. Requer -c e --criterios. Com -t e -f, configura apenas a fase.")
    g_desempate.add_argument("--listar-desempate", action='store_true', help="Mostra os critérios efetivos por campeonato/fase.")
    g_desempate.add_argument("--criterios", metavar="LISTA", help="[set-desempate] Ordem separada por vírgula: vitorias,saldo_gols,gols_pro,confronto_direto. Use 'herdar' para remover o override.")

    # --- GRUPO 5: Extração e Processamento [REFATORADO v5.6.1] ---
    g_proc = parser.add_argument_group('Processamento de Dados (Identificadores e Ações)')
    g_proc.add_argument("-c", "--campeonato", help="Identificador: nomecurto do campeonato (ex: 'Brasileirao').", action='store')
    g_proc.add_argument("-t", "--temporada", type=int, help="Identificador: ano da temporada (ex: 2024).", action='store')
    g_proc.add_argument("-f", "--fase-coduol", help="Identificador: ID ou código da fase.", action='store')
    g_proc.add_argument('--batchfile', type=str, help='Caminho do arquivo CSV para importação no modo batchupdate')
    g_proc.add_argument("--update", help="Sincroniza dados. (Padrão: apenas 1 temporada (-c, -t). Sem -c, -t: sincroniza ATIVAS).", action='store_true')
    g_proc.add_argument("--full-update", help="Sincroniza TODAS as temporadas cadastradas (ignora 'arquivo=1').", action='store_true')
    g_proc.add_argument('--manual', action='store_true', help='Modo manual: inserir placares pendentes.')
    g_proc.add_argument('--batchupdate', action='store_true', help='Modo de edição em lote (CSV)')

    # --- GRUPO 5b: Import/Export de Configuração e Dados ---
    g_io = parser.add_argument_group('Importação/Exportação (TOML/CSV/Excel)')
    g_io.add_argument('--exportar-campeonato', metavar='ARQUIVO', help='Exporta configuração do campeonato (-c obrigatório, -t opcional) para TOML.')
    g_io.add_argument('--importar-campeonato', metavar='ARQUIVO', help='Importa campeonato/temporadas/fases/jogos de um TOML.')
    g_io.add_argument('--incluir-jogos', action='store_true', help='[exportar-campeonato] Inclui jogos no TOML exportado.')
    g_io.add_argument('--exportar-jogos', metavar='ARQUIVO', help='Exporta jogos da temporada (-c -t) para CSV.')
    g_io.add_argument('--importar-jogos', metavar='ARQUIVO', help='Importa jogos de CSV/XLSX. Usa -c/-t como fallback quando o arquivo não traz campeonato/ano.')
    
    # --- Grupo 7: Publicação e Mídia (v5.6.1) ---
    g_pub = parser.add_argument_group("Grupo 7: Publicação e Mídia (v6.0)")
    g_pub.add_argument("--publicar", action="store_true", help="[Ação] Ativa o módulo de publicação (requer -c -t ou --ssg).")
    # Modo 1: Rodada Específica
    g_pub.add_argument("--formatos", 
                       nargs='+', 
                       default=['html', 'imagem'], 
                       choices=['html', 'imagem', 'audio', 'video', 'social', 'texto', 'todos'], # Adicionado 'texto'
                       help="[Modo Rodada] Define quais formatos de saída gerar (requer -c -t).")
                       
    # Modo 2: Site Estático Completo (SSG)
    g_pub.add_argument("--ssg", action="store_true", help="[Modo SSG] Gera o site estático completo.")
    g_pub.add_argument("--site-dir", 
                       type=str, 
                       default=publicador.PATH_OUTPUT_RAIZ, # Pega o padrão do publicador
                       help=f"[Modo SSG] Pasta de destino para o site estático (padrão: {publicador.PATH_OUTPUT_RAIZ})")
    
    # --- GRUPO 8: Inteligência Artificial (IA) [ATUALIZADO v5.6.0] ---
    g_ia = parser.add_argument_group('Inteligência Artificial (IA) (v6.0)')
    g_ia.add_argument("--calcular-ia", help="[v5.5.0] RE-EXECUTA o pipeline (Stats, MC, IA) em uma fase. Requer -c, -t, -f.", action="store_true")
    g_ia.add_argument("--treinar-ml", help="[v5.5.4] (Autónomo) Re-treina o modelo de IA para TODAS as fases no BD. (Modificador) Se usado com --update, ativa o treino durante a sincronização.", action='store_true')
    g_ia.add_argument("--recalculate-all", help="[v6.0] Força o enriquecimento completo (Stats, MC, IA) de TODAS as temporadas no banco (incluindo arquivadas).", action="store_true")

    # --- GRUPO 9: Utilitários ---
    g_util = parser.add_argument_group('Utilitários de Descoberta')
    g_util.add_argument("--probe-sofascore", help="Busca IDs de torneios no Sofascore. Use --search para buscar por nome (ex: 'premier').", action='store_true')
    g_util.add_argument("--probe-terra", help="Descobre o ID Terra (idChampionship) de um campeonato lendo o HTML da página '/tabela/'. Use --search (termo) ou --url (página do campeonato). Restrito ao item mais recente.", action='store_true')
    g_util.add_argument("--search", metavar="TERMO", help="[probe-sofascore/probe-terra] Termo de busca.")
    g_util.add_argument("--url", metavar="URL", help="[probe-terra] URL direta da página do campeonato no Terra (ex: '.../esportes/futebol/brasileiro-serie-a/').")

    args = parser.parse_args()
    
    # 1. TRATAMENTO DO COMANDO --update-db e --init-db (GRUPO 0)
    if args.init_db or args.update_db:
        print("--- GERENCIAMENTO DE BANCO DE DADOS ---")
        try:
            criar_schema.main(run_update=args.update_db, force_create=args.init_db or args.force)
        except Exception as e:
            print(f"ERRO CRÍTICO durante a atualização do schema: {e}", file=sys.stderr)
        sys.exit(0)
    
    # 2. CONEXÃO COM O BANCO
    conex = None
    try:
        if not os.path.exists(DB_FILE):
            print(f"ERRO: Banco de dados '{DB_FILE}' não encontrado.")
            print("Execute o comando '--init-db' para criar um novo banco de dados.")
            sys.exit(1)
            
        conex = sqlite3.connect(DB_FILE)
        conex.text_factory = str
        cur = conex.cursor()
        
        schema_ok = True
        try:
            cur.execute("SELECT 1 FROM de_para_equipes LIMIT 1")
        except sqlite3.OperationalError:
            schema_ok = False
            
        if not schema_ok:
            print(f"ERRO: O schema do seu banco de dados está desatualizado (falta a tabela 'de_para_equipes').", file=sys.stderr)
            print("Execute o comando 'bolanossa2.py --update-db' para migrar.", file=sys.stderr)
            conex.close()
            sys.exit(1)


        # 3. TRATAMENTO DOS COMANDOS PRINCIPAIS (ROTEADOR v5.5.8)
        
        # Grupo 0: Administração de BD [v5.5.4]
        if args.cleanup_equipes:
            executar_cleanup_equipes(conex, cur, args)
        elif args.auto_archive:
            executar_auto_archive(conex, cur, args)

        # Grupo 1: Inclusão de Dados
        elif args.incluir:
            if not args.nomecurto:
                print("Erro: --incluir requer --nomecurto.")
                sys.exit(1)

            if args.ano_inicio and args.ano_fim:
                # MODO LOTE
                print(f"--- MODO: Incluir Temporadas em Lote ({args.nomecurto}) ---")
                if args.ano_inicio > args.ano_fim:
                    print("Erro: --ano-inicio deve ser menor ou igual a --ano-fim.")
                    sys.exit(1)

                args_base = argparse.Namespace(**vars(args))

                for ano in range(args_base.ano_inicio, args_base.ano_fim + 1):
                    print(f"\n--- Processando inclusão para o ano: {ano} ---")
                    args_ano_especifico = argparse.Namespace(**vars(args_base))
                    args_ano_especifico.temporada = ano

                    try:
                        _executar_incluir_temporada(conex, cur, args_ano_especifico)
                    except Exception as e:
                        print(f"[ERRO LOTE] Falha ao incluir {ano}. Continuando...")
                        conex.rollback() # Desfaz a transação *para este ano*

                print("\n--- Inclusão em Lote Concluída ---")

            elif args.temporada:
                # MODO ÚNICO
                print(f"--- MODO: Incluir Nova Temporada ({args.temporada}) ---")
                _executar_incluir_temporada(conex, cur, args)

            else:
                print("Erro: --incluir requer -t (temporada) OU --ano-inicio e --ano-fim.")
                sys.exit(1)

        # Grupo 2: Gestão de Equipas [IMPLEMENTADO v5.5.3]
        elif args.atualizar_equipe:
            executar_atualizar_equipe(conex, cur, args)
        elif args.enriquecer_equipe:
            executar_enriquecer_equipe(conex, cur, args)
        elif args.merge_equipe:
            executar_merge_equipe(conex, cur, args) # [v5.5.4]

        # Grupo 3: Gerenciamento de Metadados [REFATORADO v5.5.2]
        elif args.update_championship:
            atualizar_campeonato_meta(conex, cur, args)
        elif args.update_season:
            atualizar_temporada_meta(conex, cur, args)

        # Grupo 4: Gerenciamento de Zonas [v5.5.7]
        elif args.adicionar_zona or args.listar_zonas or args.remover_zona:
            if not (args.campeonato and args.temporada and args.fase_coduol):
                 print("Erro: Os comandos de zona requerem -c, -t e -f.")
                 sys.exit(1)
            
            idfase = get_idfase_por_coduol(conex, cur, args.campeonato, args.temporada, args.fase_coduol)
            if not idfase:
                print(f"Erro: Fase {args.fase_coduol} não encontrada no BD.")
                sys.exit(1)
            
            if args.listar_zonas:
                listar_zonas_fase(conex, cur, idfase)
            elif args.adicionar_zona:
                adicionar_zona_fase(conex, cur, idfase, args)
            elif args.remover_zona:
                remover_zona_fase(conex, cur, args.remover_zona)

        # Grupo 4b: Critérios de Desempate [v7.5.0]
        elif args.set_desempate or args.listar_desempate:
            if args.set_desempate:
                configurar_desempate(conex, cur, args)
            else:
                listar_desempate(conex, cur, args)

        # Grupo 5: Extração e Processamento (--update, --full-update)
        elif args.update or args.full_update:
            if args.treinar_ml:
                 print("[INFO] Flag --treinar-ml detectada. O treinamento será ATIVADO durante a sincronização.")
            else:
                 print("[INFO] O treinamento de ML está DESATIVADO por padrão. Use --treinar-ml com --update para ativá-lo.")

            if args.update and (args.campeonato and args.temporada):
                 sincronizar_temporada(conex, cur, args, args.campeonato, args.temporada, args.fase_coduol)
            elif args.update:
                executar_sincronizacao_em_lote(conex, cur, args, apenas_ativas=True)
            elif args.full_update:
                executar_sincronizacao_em_lote(conex, cur, args, apenas_ativas=False)

        elif args.manual:
            # Validação: Modo manual exige contexto específico
            if not (args.campeonato and args.temporada):
                print("ERRO: O modo manual exige -c (campeonato) e -t (temporada).")
                sys.exit(1)
            
            acao_modo_manual(conex, cur, args)

        # --- Import/Export de configuração e dados ---
        elif getattr(args, 'exportar_campeonato', None):
            if not args.campeonato:
                print("Erro: --exportar-campeonato requer -c.")
                sys.exit(1)
            from . import campeonato_config
            arq = campeonato_config.exportar_campeonato_toml(args.campeonato, ano=args.temporada, arquivo=args.exportar_campeonato, incluir_jogos=getattr(args, 'incluir_jogos', False))
            print(f"[OK] Campeonato exportado: {arq}")

        elif getattr(args, 'importar_campeonato', None):
            from . import campeonato_config
            idcamp = campeonato_config.importar_campeonato_toml(args.importar_campeonato)
            print(f"[OK] Campeonato importado/atualizado (id={idcamp}).")

        elif getattr(args, 'exportar_jogos', None):
            if not args.campeonato or not args.temporada:
                print("Erro: --exportar-jogos requer -c e -t.")
                sys.exit(1)
            from . import campeonato_config
            arq, n = campeonato_config.exportar_jogos_csv(args.campeonato, args.temporada, arquivo=args.exportar_jogos)
            print(f"[OK] {n} jogos exportados: {arq}")

        elif getattr(args, 'importar_jogos', None):
            from . import campeonato_config
            n = campeonato_config.importar_jogos_tabela(args.importar_jogos, nomecurto=args.campeonato, ano=args.temporada)
            print(f"[OK] {n} linhas atualizadas a partir de {args.importar_jogos}.")

        # --- LÓGICA DO BATCH UPDATE ---
        elif args.batchupdate:
            if not args.campeonato or not args.temporada:
                print("Erro: O modo --batchupdate requer -c (Campeonato) e -t (Temporada).")
                sys.exit(1)
            
            if args.batchfile:
                # Se tem arquivo, CARREGA (Importação)
                acao_batch_carregar(conex, args)
            else:
                # Se não tem arquivo, GERA (Exportação)
                acao_batch_gerar(conex, args)

        # Grupo 6: Publicação
        elif args.publicar:
            # [v5.6.0] Lógica de Publicação
            
            if args.ssg:
                # MODO 2: Gerar Site Estático Completo
                print(f"--- MODO: Publicação (SSG) v6.0 ---")
                print(f"Gerando site estático completo em: {args.site_dir}")
                # Chama a função principal do SSG no publicador
                publicador.construir_site_estatico(conex, args.site_dir)
                
            elif args.campeonato and args.temporada:
                # MODO 1: Gerar Mídia de Rodada Específica
                print(f"--- MODO: Publicação (Rodada Específica) v6.0 ---")
                print(f"Publicando para: {args.campeonato} {args.temporada}")

                # 1. Encontrar a fase principal (pontos corridos / grupos)
                idfase_interno = get_idfase(conex, cur, args.campeonato, args.temporada)
                if not idfase_interno:
                    print(f"ERRO: Nenhuma fase principal (pontos_corridos/grupos) encontrada para {args.campeonato} {args.temporada}.", file=sys.stderr)
                    sys.exit(1)

                # 2. Encontrar a rodada atual (última rodada com jogos realizados)
                cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (idfase_interno,))
                res = cur.fetchone()
                rodada_atual = res[0] if res and res[0] is not None else 0
                
                if rodada_atual == 0:
                    # Se não houver estats, busca a rodada atual da UOL (tabela 'fases')
                    cur.execute("SELECT rodadas FROM fases WHERE idfase = ?", (idfase_interno,))
                    res_fase = cur.fetchone()
                    rodada_atual_fase = res_fase[0] if res_fase else 1
                    
                    if rodada_atual_fase > 1: # Se a UOL diz que é > 1 mas não temos estats
                         print(f"AVISO: Nenhuma estatística encontrada para a fase {idfase_interno}. Rode o --update primeiro.")
                         rodada_atual = 1
                    else:
                         rodada_atual = rodada_atual_fase or 1
                
                print(f"Publicando Fase {idfase_interno} (Rodada {rodada_atual}) com formatos: {args.formatos}")
                
                # 3. Chama a função de publicação de rodada
                publicador.publicar_rodada_especifica(
                    conex, 
                    idfase_interno, 
                    rodada_atual, 
                    args.formatos
                )
            
            else:
                print("ERRO: --publicar requer -c e -t (para modo de rodada) ou --ssg (para modo de site completo).", file=sys.stderr)
                sys.exit(1)
                
        # Grupo 8: Inteligência Artificial (--calcular-ia, --treinar-ml) [v5.5.4]
        elif args.calcular_ia:
            if not (args.campeonato and args.temporada and args.fase_coduol):
                print("Erro: O comando --calcular-ia requer -c, -t e -f.")
                sys.exit(1)
                
            sql_get_idfase = """
            SELECT f.idfase 
            FROM fases f 
            JOIN temporadas t ON f.idtemporada = t.idtemporada 
            JOIN campeonatos c ON t.idcampeonato = c.idcampeonato 
            WHERE c.nomecurto = ? AND t.ano = ? AND f.coduol_fase = ?
            """
            cur.execute(sql_get_idfase, (args.campeonato, args.temporada, args.fase_coduol))
            fase_row = cur.fetchone()
            
            if fase_row:
                 idfase_interno = fase_row[0]
                 sql_max_rodada = "SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1"
                 cur.execute(sql_max_rodada, (idfase_interno,))
                 rodada_atual = cur.fetchone()[0] or 1 
                 
                 print(f"--- MODO: Recálculo de IA/MC para Fase {idfase_interno} (Rodada {rodada_atual}) ---")
                 enriquecimento.enriquecer_fase_completa(conex, idfase_interno, rodada_atual, treinar_modelo=True)
            else:
                 print(f"Erro: Fase com coduol {args.fase_coduol} não encontrada no banco de dados.")

        elif args.treinar_ml:
            executar_treino_ml_completo(conex, cur, args)

        elif args.recalculate_all:
            print("--- MODO: Recálculo Completo da Base Histórica ---")
            print("[Aviso] Este processo re-executará Stats, Monte Carlo e IA para TODAS as temporadas.")
            try:
                cur.execute("""
                    SELECT t.idtemporada, c.nome, t.ano 
                    FROM temporadas t 
                    JOIN campeonatos c ON t.idcampeonato = c.idcampeonato 
                    ORDER BY t.ano ASC, c.nome ASC
                """)
                temporadas = cur.fetchall()
                total_processadas = 0
                for idtemp, nome_camp, ano in temporadas:
                    print(f"\n[Recalcular] {nome_camp} ({ano})...")
                    cur.execute("SELECT idfase FROM fases WHERE idtemporada = ?", (idtemp,))
                    fases = cur.fetchall()
                    for row_fase in fases:
                        idfase_recalc = row_fase[0]
                        cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (idfase_recalc,))
                        r_max_recalc = cur.fetchone()[0] or 1
                        print(f"  > Fase {idfase_recalc}: Rodada {r_max_recalc}")
                        enriquecimento.enriquecer_fase_completa(conex, idfase_recalc, r_max_recalc, treinar_modelo=True, modofull=True)
                        total_processadas += 1
                print(f"\n--- Recálculo Concluído: {total_processadas} fases atualizadas ---")
            except Exception as e:
                print(f"[ERRO CRÍTICO] Falha no recálculo global: {e}")
                traceback.print_exc()

        # Grupo 9: Utilitários (--probe-sofascore)
        elif args.probe_sofascore:
            if not PYSOFASCORE_DISPONIVEL:
                print("Erro: pysofascore não instalado. Execute: pip install pysofascore")
                sys.exit(1)
            
            termo = args.search or ""
            if not termo:
                print("Erro: --probe-sofascore requer --search.")
                sys.exit(1)
            
            probe_sofascore(termo)

        # Grupo 9: Utilitários (--probe-terra)
        elif args.probe_terra:
            if args.search or args.url:
                probe_terra(termo=args.search, url=args.url)
            else:
                probe_terra_base(conex, cur)

        else:
            if len(sys.argv) == 1:
                parser.print_help()
            else:
                print("Nenhuma ação principal (ex: --incluir, --update, --update-db) foi especificada.")
        
    except sqlite3.Error as e:
        print(f"ERRO de Banco de Dados: {e}", file=sys.stderr)
        if conex: conex.rollback()
        sys.exit(1)
        
    except Exception as e:
        print(f"\n[ERRO FATAL] {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
        
    finally:
        if conex:
            conex.close()
            print("\nConexão com o banco de dados fechada.")

if __name__ == '__main__':
    start_time = time.time()
    main()
    end_time = time.time()
    elapsed = end_time - start_time
    
    hours = int(elapsed // 3600)
    minutes = int((elapsed % 3600) // 60)
    seconds = elapsed % 60
    
    if hours > 0:
        print(f"\nTempo total de execução: {hours}h {minutes}m {seconds:.2f}s")
    elif minutes > 0:
        print(f"\nTempo total de execução: {minutes}m {seconds:.2f}s")
    else:
        print(f"\nTempo total de execução: {seconds:.2f}s")