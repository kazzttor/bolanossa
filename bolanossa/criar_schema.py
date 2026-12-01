#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Módulo de Schema do Banco de Dados
Versão do Schema: 7.5.0

Novidades:
- [v7.2.0] Move 'codterra' para a tabela 'temporadas' (ID varia por ano).
- [v7.5.0] Critérios de desempate configuráveis em campeonatos/fases e
  colunas de 'ida e volta' que já existiam no banco vivo.
"""

import sqlite3
import sys
import os

from .config import DB_FILE, SCHEMA_VERSION

SCHEMA = {
    "campeonatos": {
        "columns": {
            "idcampeonato": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "nome": "VARCHAR(100) NOT NULL",
            "nomecurto": "VARCHAR(20) NOT NULL UNIQUE",
            "tipo_campeonato": "VARCHAR(10) DEFAULT 'clube'",
            "genero": "VARCHAR(10) DEFAULT 'masculino'",
            "tipotemp": "VARCHAR(10) DEFAULT 'anual'",
            "arquivo": "BOOLEAN DEFAULT 0",
            "pais": "VARCHAR(3) DEFAULT 'BRA'",
            "slug": "VARCHAR(50)",
            "criterios_desempate": "TEXT"
        },
        "constraints": []
    },
"temporadas": {
        "columns": {
            "idtemporada": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idcampeonato": "INTEGER NOT NULL",
            "ano": "INTEGER NOT NULL",
            "bienal": "BOOLEAN DEFAULT 0",
            "arquivo": "BOOLEAN DEFAULT 0",
            "codterra": "VARCHAR(20)",
            "codsofascore": "INTEGER"
        },
        "constraints": [
            "FOREIGN KEY(\"idcampeonato\") REFERENCES \"campeonatos\"(\"idcampeonato\")",
            "UNIQUE(idcampeonato, ano)"
        ]
    },
    # ... (Demais tabelas: equipes, de_para_equipes, fases, jogos, etc. permanecem iguais)
    "equipes": {
        "columns": {
            "idequipe": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "nome": "VARCHAR(100) NOT NULL",
            "apelido": "VARCHAR(50) NOT NULL",
            "coduol": "VARCHAR(10) UNIQUE",
            "codsofascore": "VARCHAR(10) UNIQUE",
            "brasao": "VARCHAR(100)",
            "tipo_equipe": "VARCHAR(10) DEFAULT 'clube'",
            "pais": "VARCHAR(50)",
            "estado": "CHAR(2)",
            "cidade_sede": "VARCHAR(100)",
            "estadio_sede": "VARCHAR(100)",
            "ano_fundacao": "SMALLINT"
        },
        "constraints": []
    },
    "de_para_equipes": {
        "columns": {
            "coduol_antigo": "VARCHAR(20) NOT NULL", 
            "idequipe_nova": "INTEGER NOT NULL",
            "id_campeonato": "INTEGER DEFAULT NULL",
            "id_fase": "INTEGER DEFAULT NULL"
        },
        "constraints": [
            "FOREIGN KEY(\"idequipe_nova\") REFERENCES \"equipes\"(\"idequipe\")",
            "FOREIGN KEY(\"id_campeonato\") REFERENCES \"campeonatos\"(\"idcampeonato\")",
            "FOREIGN KEY(\"id_fase\") REFERENCES \"fases\"(\"idfase\")",
            "UNIQUE(coduol_antigo, id_campeonato, id_fase)" 
        ]
    },
    "fases": {
        "columns": {
            "idfase": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idtemporada": "INTEGER NOT NULL",
            "nomefase": "VARCHAR(100) NOT NULL",
            "tipo_fase": "VARCHAR(20) NOT NULL",
            "rodadas": "INTEGER DEFAULT 0",
            "coduol_fase": "VARCHAR(20)",
            "codterra_fase": "VARCHAR(20)",
            "ida_e_volta": "BOOLEAN DEFAULT 0",
            "elimina_jogo_volta": "BOOLEAN DEFAULT 0",
            "criterios_desempate": "TEXT"
        },
        "constraints": [
            "FOREIGN KEY(\"idtemporada\") REFERENCES \"temporadas\"(\"idtemporada\")",
            "UNIQUE(idtemporada, coduol_fase)"
        ]
    },
    "jogos": {
        "columns": {
            "idjogo": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idfase": "INTEGER NOT NULL",
            "coduol_jogo": "VARCHAR(20) NOT NULL",
            "data": "DATE",
            "hora": "TIME",
            "local": "VARCHAR(100)",
            "cidade": "VARCHAR(100)",
            "gol_mandante": "TINYINT",
            "gol_visitante": "TINYINT",
            "penalti1": "TINYINT",
            "penalti2": "TINYINT",
            "realizado": "BOOLEAN DEFAULT 0",
            "rodada": "INTEGER NOT NULL",
            "idmandante": "INTEGER NOT NULL",
            "idvisitante": "INTEGER NOT NULL",
            "grupo": "VARCHAR(10) DEFAULT 'Único'",
            "manual": "VARCHAR(1) DEFAULT 'N'",
            "jogo_volta": "BOOLEAN DEFAULT 0"
        },
        "constraints": [
            "FOREIGN KEY(\"idfase\") REFERENCES \"fases\"(\"idfase\")",
            "FOREIGN KEY(\"idmandante\") REFERENCES \"equipes\"(\"idequipe\")",
            "FOREIGN KEY(\"idvisitante\") REFERENCES \"equipes\"(\"idequipe\")",
            "UNIQUE(idfase, coduol_jogo)"
        ]
    },
    "fase_zonas": {
        "columns": {
            "idzona": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idfase": "INTEGER NOT NULL",
            "nome_zona": "VARCHAR(100) NOT NULL",
            "pos_inicio": "INTEGER NOT NULL",
            "pos_fim": "INTEGER NOT NULL",
            "rodada_fim_vigencia": "INTEGER DEFAULT 0"
        },
        "constraints": [
            "FOREIGN KEY(\"idfase\") REFERENCES \"fases\"(\"idfase\")"
        ]
    },
    "estats": {
        "columns": {
            "idestat": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idfase": "INTEGER NOT NULL",
            "rodada": "INTEGER NOT NULL",
            "idjogo": "INTEGER NOT NULL",
            "equipe": "INTEGER NOT NULL",
            "grupo": "VARCHAR(50) DEFAULT 'Único'",
            "pos_camp": "INTEGER",
            "pts_ganhos": "INTEGER",
            "jogos": "INTEGER",
            "vitorias": "INTEGER",
            "empates": "INTEGER",
            "derrotas": "INTEGER",
            "gols_pro": "INTEGER",
            "gols_contra": "INTEGER",
            "saldo_gols": "INTEGER",
            "aprov_total": "REAL",
            "aprov_mandante": "REAL",
            "aprov_visitante": "REAL",
            "var_pos": "INTEGER",
            "hist_jogos": "VARCHAR(5)",
            "seq_jogos": "INTEGER",
            "mando": "CHAR(1)",
            "status_adv": "VARCHAR(100)",
            "confr_direto": "VARCHAR(100)"
        },
        "constraints": [
            "FOREIGN KEY(\"idfase\") REFERENCES \"fases\"(\"idfase\")",
            "FOREIGN KEY(\"equipe\") REFERENCES \"equipes\"(\"idequipe\")",
            "FOREIGN KEY(\"idjogo\") REFERENCES \"jogos\"(\"idjogo\")",
            "UNIQUE(idfase, rodada, equipe, idjogo)"
        ]
    },
    "projecoes_mc": {
        "columns": {
            "idproj_mc": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idfase": "INTEGER NOT NULL",
            "rodada": "INTEGER NOT NULL",
            "equipe": "INTEGER NOT NULL",
            "simulacoes": "INTEGER",
            "prob_vitoria": "REAL",
            "prob_empate": "REAL",
            "prob_derrota": "REAL",
            "pt_max": "INTEGER",
            "pt_min": "INTEGER",
            "pt_avg": "REAL",
            "pt_fin_proj": "REAL"
        },
        "constraints": [
            "FOREIGN KEY(\"idfase\") REFERENCES \"fases\"(\"idfase\")",
            "FOREIGN KEY(\"equipe\") REFERENCES \"equipes\"(\"idequipe\")",
            "UNIQUE(idfase, rodada, equipe)"
        ]
    },
    "projecoes_faixa": {
        "columns": {
            "idproj_faixa": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idfase": "INTEGER NOT NULL",
            "rodada": "INTEGER NOT NULL",
            "equipe": "INTEGER NOT NULL",
            "nome_faixa": "VARCHAR(100) NOT NULL",
            "probabilidade": "REAL"
        },
        "constraints": [
            "FOREIGN KEY(\"idfase\") REFERENCES \"fases\"(\"idfase\")",
            "FOREIGN KEY(\"equipe\") REFERENCES \"equipes\"(\"idequipe\")",
            "UNIQUE(idfase, rodada, equipe, nome_faixa)"
        ]
    },
    "projecoes_ia": {
        "columns": {
            "idproj_ia": "INTEGER NOT NULL UNIQUE PRIMARY KEY AUTOINCREMENT",
            "idfase": "INTEGER NOT NULL",
            "rodada": "INTEGER NOT NULL",
            "equipe": "INTEGER NOT NULL",
            "pt_fin_proj_ia": "REAL"
        },
        "constraints": [
            "FOREIGN KEY(\"idfase\") REFERENCES \"fases\"(\"idfase\")",
            "FOREIGN KEY(\"equipe\") REFERENCES \"equipes\"(\"idequipe\")",
            "UNIQUE(idfase, rodada, equipe)"
        ]
    },
    "schema_versao": {
        "columns": {
            "versao": "VARCHAR(20) NOT NULL UNIQUE PRIMARY KEY"
        },
        "constraints": []
    }
}

# --- FUNÇÕES AUXILIARES ---
def _coluna_existe(cur, tabela, coluna):
    try:
        cur.execute(f"PRAGMA table_info({tabela})")
        colunas_existentes = [row[1] for row in cur.fetchall()]
        return coluna in colunas_existentes
    except Exception:
        return False

def _tabela_existe(cur, tabela):
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tabela,))
    return cur.fetchone() is not None

def get_current_schema_version(cur):
    if not _tabela_existe(cur, 'schema_versao'):
        return "0.0.0"
    try:
        cur.execute("SELECT versao FROM schema_versao ORDER BY versao DESC LIMIT 1")
        row = cur.fetchone()
        return row[0] if row else "0.0.0"
    except:
        return "0.0.0"

# --- MIGRAÇÃO ---
def run_migrations(conex, cur, current_version):
    print(f"Iniciando migração de v{current_version} para v{SCHEMA_VERSION}...")
    
    for nome_tabela, estrutura in SCHEMA.items():
        if _tabela_existe(cur, nome_tabela):
            for nome_coluna, definicao in estrutura['columns'].items():
                if not _coluna_existe(cur, nome_tabela, nome_coluna):
                    try:
                        alter_sql = f"ALTER TABLE {nome_tabela} ADD COLUMN {nome_coluna} {definicao}"
                        # Ajustes para SQLite
                        if "NOT NULL" in definicao and "DEFAULT" not in definicao:
                            if "INTEGER" in definicao:
                                alter_sql = alter_sql.replace("NOT NULL", "DEFAULT 0 NOT NULL")
                            else:
                                alter_sql = alter_sql.replace("NOT NULL", "DEFAULT '' NOT NULL")
                        
                        print(f"  > Adicionando coluna '{nome_coluna}' em '{nome_tabela}'...")
                        cur.execute(alter_sql)
                    except Exception as e:
                        print(f"    [AVISO] Falha ao adicionar '{nome_coluna}': {e}")
        else:
            print(f"  > Tabela '{nome_tabela}' será criada.")
    conex.commit()

def criar_tabelas_se_nao_existirem(conex, cur):
    for nome_tabela, estrutura in SCHEMA.items():
        if not _tabela_existe(cur, nome_tabela):
            print(f"Criando tabela: {nome_tabela}")
            cols = []
            for c_nome, c_def in estrutura['columns'].items():
                cols.append(f"\"{c_nome}\" {c_def}")
            cols_str = ",\n    ".join(cols)
            constraints_str = ""
            if estrutura['constraints']:
                constraints_str = ",\n    " + ",\n    ".join(estrutura['constraints'])
            sql = f"CREATE TABLE \"{nome_tabela}\" (\n    {cols_str}{constraints_str}\n);"
            cur.execute(sql)
            
    # --- [NOVO] CRIAÇÃO DE ÍNDICES PARA PERFORMANCE ---
    print("Criando índices de performance...")
    indices = [
        "CREATE INDEX IF NOT EXISTS idx_jogos_fase_rodada ON jogos (idfase, rodada)",
        "CREATE INDEX IF NOT EXISTS idx_estats_fase_rodada ON estats (idfase, rodada)",
        "CREATE INDEX IF NOT EXISTS idx_estats_equipe ON estats (equipe)",
        "CREATE INDEX IF NOT EXISTS idx_projecoes_mc_fase_rodada ON projecoes_mc (idfase, rodada)",
        "CREATE INDEX IF NOT EXISTS idx_projecoes_ia_fase_rodada ON projecoes_ia (idfase, rodada)"
    ]
    for idx_sql in indices:
        cur.execute(idx_sql)
    conex.commit()

def main(run_update=False, force_create=False):
    conex = None
    try:
        conex = sqlite3.connect(DB_FILE)
        cur = conex.cursor()
        current_version = get_current_schema_version(cur)
        
        if current_version == "0.0.0" or force_create:
            print(f"Inicializando BD v{SCHEMA_VERSION}...")
            criar_tabelas_se_nao_existirem(conex, cur)
        elif run_update:
            run_migrations(conex, cur, current_version)
            criar_tabelas_se_nao_existirem(conex, cur)
        elif current_version != SCHEMA_VERSION:
            print(f"AVISO: Schema BD (v{current_version}) != Código (v{SCHEMA_VERSION}). Use --update-db.")
            return

        cur.execute("DELETE FROM schema_versao")
        cur.execute("INSERT INTO schema_versao (versao) VALUES (?)", (SCHEMA_VERSION,))
        conex.commit()
        print(f"Schema v{SCHEMA_VERSION} ok.")

    except Exception as e:
        print(f"Erro fatal: {e}")
        if conex: conex.rollback()
    finally:
        if conex: conex.close()

if __name__ == '__main__':
    _update = '--update' in sys.argv or '--update-db' in sys.argv
    _force = '--force' in sys.argv
    main(run_update=_update, force_create=_force)