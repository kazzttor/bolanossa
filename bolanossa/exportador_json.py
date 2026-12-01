#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Exportador de Dados para JSON
Versão: 1.0.0

Exporta dados do banco de dados para estrutura de arquivos JSON:
- dados/indice.json - índice de campeonatos e temporadas
- dados/campeonatos/{slug}/temporadas/{ano}/fase_{idfase}.json

JSON da fase contém:
- tipo_fase (mata-mata, grupos, pontos-corridos)
- jogos
- classificações (para fases de grupos ou pontos-corridos)
"""

import sqlite3
import json
import os
import sys
import colorsys
import unicodedata
import re
import shutil
from datetime import datetime

try:
    from .garantias import analisar_garantias, eh_titulo, normalizar
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from .garantias import analisar_garantias, eh_titulo, normalizar

try:
    from .placeholders import gerar_placeholders
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from .placeholders import gerar_placeholders

try:
    from .simulador import montar_bn_fase
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from .simulador import montar_bn_fase

from .config import DB_FILE, DATA_OUTPUT_DIR

# Legacy constant
DADOS_DIR = DATA_OUTPUT_DIR
CAMPEONATOS_DIR = os.path.join(DATA_OUTPUT_DIR, 'campeonatos')


class ExportadorJSON:
    """Classe para exportar dados do banco para JSON."""

    def __init__(self, conex=None):
        """Inicializa o exportador."""
        self.conex = conex if conex else sqlite3.connect(DB_FILE)
        self.cur = self.conex.cursor()

    def gerar_slug(self, nome):
        """Gera um slug a partir do nome do campeonato."""
        import re
        slug = nome.lower()
        slug = re.sub(r'[^a-z0-9]+', '-', slug)
        slug = slug.strip('-')
        return slug

    def _cor_zona(self, pos_fim, total_times):
        """Mesma cor dinâmica usada no SSG (azul -> vermelho)."""
        if not total_times:
            return "#666666"
        pos_fim = min(int(pos_fim or 0), int(total_times))
        ratio = pos_fim / float(total_times)
        hue = 0.66 * (1.0 - ratio)
        r, g, b = colorsys.hsv_to_rgb(hue, 0.9, 0.85)
        return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255), int(b * 255))

    def _ultima_rodada(self, idfase):
        self.cur.execute(
            "SELECT MAX(rodada) FROM jogos WHERE idfase=? AND realizado=1",
            (idfase,)
        )
        row = self.cur.fetchone()
        return row[0] if row and row[0] else 1

    def obter_probabilidades(self, idfase, rodada):
        """Probabilidades por faixa na última rodada realizada."""
        self.cur.execute("""
            SELECT e.apelido, p.probabilidade, p.nome_faixa
            FROM projecoes_faixa p
            JOIN equipes e ON e.idequipe = p.equipe
            WHERE p.idfase = ? AND p.rodada = ? AND p.probabilidade > 0
            ORDER BY p.nome_faixa, p.probabilidade DESC
        """, (idfase, rodada))
        probabilidades = {}
        for apelido, prob, faixa in self.cur.fetchall():
            probabilidades.setdefault(faixa, []).append({
                'apelido': apelido,
                'probabilidade': float(prob)
            })
        return probabilidades

    def obter_garantias(self, idfase, rodada, zonas):
        """Calcula 🏆/C/R para 100% de probabilidade."""
        self.cur.execute("""
            SELECT p.equipe, e.apelido, p.nome_faixa, p.probabilidade
            FROM projecoes_faixa p
            JOIN equipes e ON e.idequipe = p.equipe
            WHERE p.idfase = ? AND p.rodada = ? AND p.probabilidade >= 1.0
            ORDER BY p.nome_faixa, e.apelido
        """, (idfase, rodada))
        rows = [
            (int(r[0]), r[1], r[2], r[3]) for r in self.cur.fetchall()
        ]

        self.cur.execute("""
            SELECT s.equipe, z.nome_zona
            FROM estats s
            LEFT JOIN fase_zonas z
              ON z.idfase = s.idfase AND s.pos_camp BETWEEN z.pos_inicio AND z.pos_fim
            WHERE s.idfase = ? AND s.rodada = ?
        """, (idfase, rodada))
        zonas_por_equipe = {
            int(eq): nome for eq, nome in self.cur.fetchall() if nome
        }

        zonas_fmt = [
            {
                'nome': z['nome'],
                'cor': z.get('cor', '#666666'),
                'pos_inicio': z.get('pos_inicio', 0)
            }
            for z in (zonas or [])
        ]
        return analisar_garantias(rows, zonas_fmt, zonas_por_equipe=zonas_por_equipe)

    def exportar_indice(self):
        """Exporta o índice de campeonatos e temporadas."""
        try:
            self.cur.execute("""
                SELECT c.idcampeonato, c.nome, c.nomecurto, c.tipo_campeonato,
                       c.genero, c.slug
                FROM campeonatos c
                ORDER BY c.nome
            """)

            campeonatos = []
            for row in self.cur.fetchall():
                idcamp, nome, nomecurto, tipo, genero, slug = row

                # Gerar slug se não existir
                if not slug:
                    slug = self.gerar_slug(nome)

                # Obter temporadas do campeonato
                self.cur.execute("""
                    SELECT t.idtemporada, t.ano, t.bienal, t.arquivo, ci.valor_ibn
                    FROM temporadas t
                    LEFT JOIN campeonato_ibn ci ON t.idtemporada = ci.idtemporada
                    WHERE t.idcampeonato = ?
                    ORDER BY t.ano DESC
                """, (idcamp,))

                temporadas = []
                for trow in self.cur.fetchall():
                    idtemp, ano, bienal, arquivo, ibn = trow

                    # Obter fases da temporada
                    # Ordem cronologica: data do primeiro jogo de cada fase;
                    # fases sem jogos (mata-mata nao sorteado) vao para o fim.
                    self.cur.execute("""
                        SELECT f.idfase, f.nomefase, f.tipo_fase, f.rodadas
                        FROM fases f
                        LEFT JOIN (
                            SELECT idfase, MIN(NULLIF(data, '')) AS primeira_data FROM jogos GROUP BY idfase
                        ) j ON j.idfase = f.idfase
                        WHERE f.idtemporada = ?
                        ORDER BY CASE WHEN j.primeira_data IS NULL OR j.primeira_data = '' THEN 1 ELSE 0 END,
                                 j.primeira_data ASC,
                                 f.idfase ASC
                    """, (idtemp,))

                    fases = []
                    for frow in self.cur.fetchall():
                        fases.append({
                            'idfase': frow[0],
                            'nome': frow[1],
                            'tipo': frow[2],
                            'rodadas': frow[3],
                            'arquivo_json': f"fase_{frow[0]}.json"
                        })

                    temporadas.append({
                        'idtemporada': idtemp,
                        'ano': ano,
                        'bienal': bool(bienal),
                        'arquivo': bool(arquivo),
                        'ibn': round(float(ibn), 4) if ibn else None,
                        'fases': fases
                    })

                campeonatos.append({
                    'idcampeonato': idcamp,
                    'nome': nome,
                    'nomecurto': nomecurto,
                    'tipo': tipo,
                    'genero': genero,
                    'slug': slug,
                    'temporadas': temporadas
                })

            indice = {
                'versao': '1.0.0',
                'gerado_em': datetime.now().isoformat(),
                'campeonatos': campeonatos
            }

            # Salvar arquivo de índice
            os.makedirs(DADOS_DIR, exist_ok=True)
            indice_path = os.path.join(DADOS_DIR, 'indice.json')

            with open(indice_path, 'w', encoding='utf-8') as f:
                json.dump(indice, f, ensure_ascii=False, indent=2)

            print(f"[INFO] Índice exportado: {indice_path}")
            return True

        except Exception as e:
            print(f"[ERRO] Erro ao exportar índice: {e}", file=sys.stderr)
            return False

    def exportar_fase(self, idfase, slug_campeonato, ano):
        """Exporta os dados de uma fase específica."""
        try:
            # Obter dados da fase
            self.cur.execute("""
                SELECT f.idfase, f.nomefase, f.tipo_fase, f.rodadas,
                       f.ida_e_volta, f.elimina_jogo_volta
                FROM fases f
                WHERE f.idfase = ?
            """, (idfase,))

            result = self.cur.fetchone()
            if not result:
                print(f"[AVISO] Fase {idfase} não encontrada")
                return False

            idfase, nomefase, tipo_fase, rodadas, ida_e_volta, elimina_jogo_volta = result

            # Obter jogos da fase
            jogos = []
            self.cur.execute("""
                SELECT j.idjogo, j.coduol_jogo, j.data, j.hora, j.local, j.cidade,
                       j.gol_mandante, j.gol_visitante, j.penalti1, j.penalti2,
                       j.realizado, j.rodada, j.jogo_volta, j.grupo,
                       e1.idequipe, e2.idequipe,
                       e1.nome as mandante_nome, e2.nome as visitante_nome,
                       e1.apelido as mandante_apelido, e2.apelido as visitante_apelido
                FROM jogos j
                JOIN equipes e1 ON j.idmandante = e1.idequipe
                JOIN equipes e2 ON j.idvisitante = e2.idequipe
                WHERE j.idfase = ?
                ORDER BY j.grupo, j.rodada, j.data
            """, (idfase,))

            for row in self.cur.fetchall():
                jogo = {
                    'idjogo': row[0],
                    'coduol': row[1],
                    'data': row[2],
                    'hora': row[3],
                    'local': row[4],
                    'cidade': row[5],
                    'gol_mandante': row[6],
                    'gol_visitante': row[7],
                    'penalti1': row[8],
                    'penalti2': row[9],
                    'realizado': bool(row[10]),
                    'rodada': row[11],
                    'jogo_volta': bool(row[12]),
                    'grupo': row[13],
                    'mandante': {
                        'id': row[14],
                        'nome': row[16],
                        'apelido': row[18]
                    },
                    'visitante': {
                        'id': row[15],
                        'nome': row[17],
                        'apelido': row[19]
                    }
                }
                jogos.append(jogo)

            # Obter dados de zonas (se existirem) e suas cores dinâmicas
            zonas = self.obter_zonas(idfase) or []
            self.cur.execute(
                "SELECT COUNT(DISTINCT equipe) FROM estats WHERE idfase = ?",
                (idfase,)
            )
            row_times = self.cur.fetchone()
            total_times = row_times[0] if row_times and row_times[0] else 20
            for zona in zonas:
                zona['cor'] = self._cor_zona(zona['pos_fim'], total_times)

            # Probabilidades e selos de certeza (100%)
            rodada_atual = self._ultima_rodada(idfase)
            probabilidades = self.obter_probabilidades(idfase, rodada_atual)
            garantia_info = self.obter_garantias(idfase, rodada_atual, zonas)
            campeao = garantia_info['campeao'][1] if garantia_info['campeao'] else None
            if garantia_info['campeao']:
                for faixa in list(probabilidades):
                    if eh_titulo(faixa):
                        del probabilidades[faixa]

            # Obter classificações (se for fase de grupos ou pontos-corridos)
            classificacoes = None
            if tipo_fase in ['grupos', 'pontos_corridos']:
                classificacoes = self.obter_classificacoes(
                    idfase,
                    garantias=garantia_info['garantias'],
                    campeao_id=(
                        garantia_info['campeao'][0] if garantia_info['campeao'] else None
                    )
                )

            # Montar JSON da fase
            fase_json = {
                'idfase': idfase,
                'nome': nomefase,
                'tipo_fase': tipo_fase,
                'rodadas': rodadas,
                'ida_e_volta': bool(ida_e_volta),
                'elimina_jogo_volta': bool(elimina_jogo_volta),
                'jogos': jogos,
                'classificacoes': classificacoes,
                'zonas': zonas if zonas else None,
                'probabilidades': probabilidades,
                'legenda_status': garantia_info['legenda'],
                'campeao': campeao,
                'campeao_definido': garantia_info['campeao'] is not None
            }

            # Payload consumido por web_app.js (tabela/turno/returno/ultimos 10
            # e chaveamento com placeholders).
            try:
                fase_json['simulador'] = montar_bn_fase(
                    self.cur, idfase, nomefase, tipo_fase, rodadas, ida_e_volta
                )
            except Exception as e_sim:
                print(f"[AVISO] Simulador da fase {idfase}: {e_sim}", file=sys.stderr)

            # Criar diretório
            campeonato_dir = os.path.join(CAMPEONATOS_DIR, slug_campeonato)
            temporada_dir = os.path.join(campeonato_dir, 'temporadas', str(ano))
            os.makedirs(temporada_dir, exist_ok=True)

            # Salvar arquivo
            arquivo_path = os.path.join(temporada_dir, f'fase_{idfase}.json')
            with open(arquivo_path, 'w', encoding='utf-8') as f:
                json.dump(fase_json, f, ensure_ascii=False, indent=2)

            print(f"[INFO] Fase {idfase} ({nomefase}) exportada: {arquivo_path}")
            return True

        except Exception as e:
            print(f"[ERRO] Erro ao exportar fase {idfase}: {e}", file=sys.stderr)
            return False

    def obter_classificacoes(self, idfase, garantias=None, campeao_id=None):
        """Obtém a classificação atual de uma fase, com os selos de 100%."""
        try:
            garantias = garantias or {}
            self.cur.execute("""
                SELECT e.nome, e.apelido, s.pos_camp, s.pts_ganhos, s.jogos,
                       s.vitorias, s.empates, s.derrotas, s.gols_pro, s.gols_contra,
                       s.saldo_gols, s.aprov_total, s.grupo, s.equipe,
                       z.nome_zona, z.pos_fim
                FROM estats s
                JOIN equipes e ON s.equipe = e.idequipe
                LEFT JOIN fase_zonas z
                  ON z.idfase = s.idfase AND s.pos_camp BETWEEN z.pos_inicio AND z.pos_fim
                WHERE s.idfase = ? AND s.idestat IN (
                    SELECT MAX(s2.idestat)
                    FROM estats s2
                    WHERE s2.idfase = ? AND s2.equipe = s.equipe
                )
                ORDER BY s.grupo, s.pos_camp ASC
            """, (idfase, idfase))
            linhas = self.cur.fetchall()

            self.cur.execute(
                "SELECT COUNT(DISTINCT equipe) FROM estats WHERE idfase = ?",
                (idfase,)
            )
            row_times = self.cur.fetchone()
            total_times = row_times[0] if row_times and row_times[0] else 20

            classificacoes = []
            for row in linhas:
                id_equipe = int(row[13])
                garantia = garantias.get(id_equipe)
                nome_zona = row[14]
                classificacoes.append({
                    'equipe': {
                        'nome': row[0],
                        'apelido': row[1]
                    },
                    'id_equipe': id_equipe,
                    'posicao': row[2],
                    'pontos': row[3],
                    'jogos': row[4],
                    'vitorias': row[5],
                    'empates': row[6],
                    'derrotas': row[7],
                    'gols_pro': row[8],
                    'gols_contra': row[9],
                    'saldo_gols': row[10],
                    'aprovacao': row[11],
                    'grupo': row[12],
                    'nome_zona': nome_zona,
                    'zona': self.gerar_slug(nome_zona) if nome_zona else '',
                    'cor_zona': self._cor_zona(row[15], total_times) if nome_zona else '',
                    'campeao': campeao_id is not None and id_equipe == campeao_id,
                    'selo': garantia['letra'] if garantia else '',
                    'selo_cor': garantia['cor'] if garantia else '',
                    'selo_titulo': garantia['titulo'] if garantia else ''
                })

            return classificacoes if classificacoes else None

        except Exception as e:
            print(f"[ERRO] Erro ao obter classificações: {e}", file=sys.stderr)
            return None

    def obter_zonas(self, idfase):
        """Obtém as zonas de uma fase (faixas de classificação)."""
        try:
            self.cur.execute("""
                SELECT idzona, nome_zona, pos_inicio, pos_fim, rodada_fim_vigencia
                FROM fase_zonas
                WHERE idfase = ?
                ORDER BY pos_inicio
            """, (idfase,))

            zonas = []
            for row in self.cur.fetchall():
                zonas.append({
                    'idzona': row[0],
                    'nome': row[1],
                    'pos_inicio': row[2],
                    'pos_fim': row[3],
                    'rodada_fim': row[4]
                })

            return zonas if zonas else None

        except Exception as e:
            print(f"[ERRO] Erro ao obter zonas: {e}", file=sys.stderr)
            return None

    def exportar_tudo(self):
        """Exporta todos os dados para JSON."""
        try:
            print("[INFO] Iniciando exportação completa...")

            # Exportar índice
            if not self.exportar_indice():
                return False

            # Obter todas as fases
            self.cur.execute("""
                SELECT f.idfase, c.slug, c.nomecurto, t.ano
                FROM fases f
                JOIN temporadas t ON f.idtemporada = t.idtemporada
                JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
                ORDER BY t.ano DESC, f.idfase
            """)

            fases = self.cur.fetchall()
            print(f"[INFO] Exportando {len(fases)} fases...")

            exportadas = 0
            erros = 0

            for idfase, slug, nomecurto, ano in fases:
                if not slug:
                    slug = self.gerar_slug(nomecurto)

                if self.exportar_fase(idfase, slug, ano):
                    exportadas += 1
                else:
                    erros += 1

            print(f"[INFO] Exportação concluída: {exportadas} fases exportadas, {erros} erros")
            return erros == 0

        except Exception as e:
            print(f"[ERRO] Erro na exportação: {e}", file=sys.stderr)
            return False

    def fechar(self):
        """Fecha a conexão com o banco de dados."""
        if self.conex:
            self.conex.close()


def exportar_completo():
    """Exporta todos os dados para JSON."""
    exportador = ExportadorJSON()
    sucesso = exportador.exportar_tudo()
    exportador.fechar()
    return sucesso


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Exporta dados do banco para JSON')
    parser.add_argument('--tudo', action='store_true', help='Exportar todos os dados')
    parser.add_argument('--indice', action='store_true', help='Exportar apenas o índice')
    parser.add_argument('--fase', type=int, help='Exportar fase específica')
    parser.add_argument('--slug', type=str, help='Slug do campeonato (obrigatório com --fase)')
    parser.add_argument('--ano', type=int, help='Ano da temporada (obrigatório com --fase)')

    args = parser.parse_args()

    if args.tudo:
        exportar_completo()
    elif args.indice:
        exportador = ExportadorJSON()
        exportador.exportar_indice()
        exportador.fechar()
    elif args.fase:
        if not args.slug or not args.ano:
            print("[ERRO] --slug e --ano são obrigatórios com --fase")
            sys.exit(1)
        exportador = ExportadorJSON()
        exportador.exportar_fase(args.fase, args.slug, args.ano)
        exportador.fechar()
    else:
        print("Use --tudo, --indice ou --fase <idfase> --slug <slug> --ano <ano>")
