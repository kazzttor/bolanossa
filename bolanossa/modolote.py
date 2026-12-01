import sqlite3
import csv
import argparse
import os
import shutil
import re
import sys
import traceback
from datetime import datetime

# --- CONFIGURAÇÃO ---
from .config import DB_FILE

# --- FUNÇÕES DE CONVERSÃO ---
def converter_data_iso(valor):
    """Converte DD/MM/YYYY (Excel BR) para YYYY-MM-DD (ISO Banco)."""
    if not valor: return None
    valor = valor.strip()
    # Regex para capturar dia/mês/ano
    match = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})', valor)
    if match:
        d, m, y = match.groups()
        # zfill garante que 1/1/2026 vire 2026-01-01
        return f"{y}-{m.zfill(2)}-{d.zfill(2)}"
    return valor # Retorna original se já estiver no formato correto

def converter_hora_iso(valor):
    """Remove segundos indesejados (HH:MM:SS -> HH:MM)."""
    if not valor: return None
    valor = valor.strip()
    # Se tiver tamanho suficiente e os dois pontos nos lugares certos (ex: 16:00:00)
    if len(valor) >= 8 and valor[2] == ':' and valor[5] == ':':
        return valor[:5]
    return valor

def conectar():
    return sqlite3.connect(DB_FILE)

# --- FUNÇÕES PRINCIPAIS ---

def gerar_lote(campeonato, ano, output_file):
    conn = conectar()
    cur = conn.cursor()

    print(f"--- GERAR LOTE: {campeonato} {ano} ---")

    # 1. Busca IDs para filtro
    cur.execute("""
        SELECT c.idcampeonato, t.idtemporada
        FROM campeonatos c
        JOIN temporadas t ON c.idcampeonato = t.idcampeonato
        WHERE c.nomecurto = ? AND t.ano = ?
    """, (campeonato, ano))
    
    res = cur.fetchone()
    if not res:
        print("Erro: Campeonato ou Temporada não encontrados.")
        conn.close()
        return
    
    id_temp = res[1]

    # 2. Busca todas as colunas da tabela jogos
    sql = """
        SELECT 
            j.*,
            t1.nome as _REF_MANDANTE,
            t2.nome as _REF_VISITANTE,
            f.nomefase as _REF_FASE
        FROM jogos j
        JOIN fases f ON j.idfase = f.idfase
        LEFT JOIN equipes t1 ON j.idmandante = t1.idequipe
        LEFT JOIN equipes t2 ON j.idvisitante = t2.idequipe
        WHERE f.idtemporada = ?
        ORDER BY j.data, j.hora, j.idjogo
    """
    
    cur.execute(sql, (id_temp,))
    rows = cur.fetchall()
    
    if not rows:
        print("Nenhum jogo encontrado para exportar.")
        conn.close()
        return

    # Pega nomes das colunas
    col_names = [description[0] for description in cur.description]

    # 3. Escreve no CSV
    if not output_file:
        output_file = f"lote_{campeonato.replace(' ', '_')}_{ano}.csv"

    try:
        with open(output_file, 'w', newline='', encoding='utf-8-sig') as csvfile:
            writer = csv.writer(csvfile, delimiter=';') 
            writer.writerow(col_names)
            writer.writerows(rows)
        
        print(f"Sucesso! Arquivo gerado: {output_file}")
        print("DICA: As colunas iniciadas com '_REF_' são apenas para leitura.")
    except IOError as e:
        print(f"Erro ao gravar arquivo: {e}")
    finally:
        conn.close()

def carregar_lote(input_file, campeonato=None, ano=None):
    """
    Carrega CSV, trata datas do Excel e recalcula estatísticas se informado camp/ano.
    """
    if not os.path.exists(input_file):
        print(f"Erro: Arquivo '{input_file}' não encontrado.")
        return

    print(f"--- CARREGAR LOTE: {input_file} ---")
    
    # 1. Backup de Segurança
    backup_db = f"{DB_FILE}.backup_lote"
    try:
        shutil.copy(DB_FILE, backup_db)
        print(f"Backup do banco criado em: {backup_db}")
    except Exception as e:
        print(f"Aviso: Falha ao criar backup ({e})")

    conn = conectar()
    cur = conn.cursor()

    try:
        with open(input_file, 'r', encoding='utf-8-sig') as csvfile:
            reader = csv.DictReader(csvfile, delimiter=';')
            
            # Validação básica
            if 'idjogo' not in reader.fieldnames:
                print("ERRO: O CSV não tem a coluna 'idjogo'. Impossível sincronizar.")
                return

            linhas_atualizadas = 0
            
            for row in reader:
                id_jogo = row['idjogo']
                
                campos_update = []
                valores = []
                
                for col, val in row.items():
                    # Ignora colunas de referência e a chave primária
                    if col.startswith('_REF_') or col == 'idjogo':
                        continue
                    
                    # Trata vazios como NULL
                    if val is None or val.strip() == '' or val.lower() == 'null':
                        val = None
                    else:
                        # --- AQUI ESTÁ A CORREÇÃO SOLICITADA ---
                        # Identifica e converte formatos do Excel
                        if 'data' in col:
                            val = converter_data_iso(val)
                        elif 'hora' in col:
                            val = converter_hora_iso(val)
                    
                    campos_update.append(f"{col} = ?")
                    valores.append(val)
                
                if not campos_update:
                    continue

                # Adiciona o ID para o WHERE
                valores.append(id_jogo)
                
                sql = f"UPDATE jogos SET {', '.join(campos_update)} WHERE idjogo = ?"
                cur.execute(sql, valores)
                linhas_atualizadas += cur.rowcount

            conn.commit()
            print(f"Sucesso! {linhas_atualizadas} registros processados/atualizados.")

            # --- 4. RECÁLCULO DE ESTATÍSTICAS (Enriquecimento) ---
            if linhas_atualizadas > 0 and campeonato and ano:
                print("\nIniciando recálculo automático das estatísticas...")
                try:
                    # Importação tardia para evitar erro circular se não precisar
                    from . import enriquecimento
                    
                    # Busca ID da Temporada
                    cur.execute("""
                        SELECT t.idtemporada 
                        FROM temporadas t JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
                        WHERE c.nomecurto = ? AND t.ano = ?
                    """, (campeonato, ano))
                    res_temp = cur.fetchone()
                    
                    if res_temp:
                        id_temp = res_temp[0]
                        # Busca todas as fases dessa temporada
                        cur.execute("SELECT idfase, nomefase FROM fases WHERE idtemporada = ?", (id_temp,))
                        fases = cur.fetchall()
                        
                        for id_fase, nome_fase in fases:
                            print(f" > Atualizando tabelas: {nome_fase}...")
                            # Pega última rodada realizada ou 1
                            cur.execute("SELECT MAX(rodada) FROM jogos WHERE idfase = ? AND realizado = 1", (id_fase,))
                            r = cur.fetchone()
                            rodada_calc = r[0] if r and r[0] else 1
                            
                            enriquecimento.enriquecer_fase_completa(conn, id_fase, rodada_calc)
                        
                        print("Recálculo concluído com sucesso!")
                    else:
                        print("Aviso: Campeonato/Temporada não encontrados para recálculo.")

                except ImportError:
                    print("AVISO: Módulo 'enriquecimento.py' não encontrado. Tabelas não recalculadas.")
                except Exception as e:
                    print(f"ERRO no recálculo: {e}")
                    traceback.print_exc()

    except Exception as e:
        conn.rollback()
        print(f"ERRO CRÍTICO durante a importação: {e}")
        traceback.print_exc()
        print("As alterações foram desfeitas (rollback).")
    finally:
        conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Gerenciador de Lote para Bola Nossa')
    
    # Flags de Ação
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--gerar-lote', action='store_true', help='Gera CSV com os jogos para edição')
    group.add_argument('--carregar-lote', action='store_true', help='Carrega CSV editado para o banco')

    # Parâmetros
    parser.add_argument('-c', '--campeonato', type=str, help='Nome curto do campeonato (ex: "Copa do Mundo")')
    parser.add_argument('-t', '--temporada', type=int, help='Ano da temporada (ex: 2026)')
    parser.add_argument('-f', '--arquivo', type=str, help='Caminho do arquivo CSV (entrada ou saída)')

    args = parser.parse_args()

    if args.gerar_lote:
        if not args.campeonato or not args.temporada:
            print("Erro: Para gerar lote, informe -c e -t.")
        else:
            gerar_lote(args.campeonato, args.temporada, args.arquivo)
            
    elif args.carregar_lote:
        if not args.arquivo:
            print("Erro: Para carregar lote, informe o arquivo com -f.")
        else:
            # Passamos campeonato e temporada para permitir o recálculo
            if not args.campeonato or not args.temporada:
                print("Aviso: Sem -c e -t, as estatísticas NÃO serão recalculadas automaticamente.")
            
            carregar_lote(args.arquivo, args.campeonato, args.temporada)