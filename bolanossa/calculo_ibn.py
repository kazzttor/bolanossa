#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Cálculo do Índice de Competitividade (IBN)
Versão: 1.0.0

O IBN (Índice de Competitividade) mede o grau de imprevisibilidade
e competitividade de um torneio baseado em três componentes:

1. DC - Dispersão de Campeões
2. EI - Equilíbrio Interno
3. RP - Rotatividade Histórica

Fórmula IBN_torneio = Σ(wf * IBN_f) onde wf é o peso estrutural da fase
"""

import sqlite3
import statistics
import sys
from datetime import datetime

from .config import DB_FILE


class CalculoIBN:
    """Classe para cálculo do Índice de Competitividade (IBN)."""

    def __init__(self, conex=None):
        """Inicializa o cálculo do IBN."""
        self.conex = conex if conex else sqlite3.connect(DB_FILE)
        self.cur = self.conex.cursor()

    def calcular_ibn_temporada(self, idtemporada):
        """Calcula o IBN para uma temporada inteira."""
        try:
            self.cur.execute("""
                SELECT idfase, nomefase, tipo_fase, rodadas
                FROM fases
                WHERE idtemporada = ?
                ORDER BY rodadas
            """, (idtemporada,))

            fases = self.cur.fetchall()
            if not fases:
                return None

            # Calcular IBN para cada fase
            resultados_fases = []
            total_participantes = 0

            for idfase, nomefase, tipo_fase, rodadas in fases:
                ibn_fase = self.calcular_ibn_fase(idfase, tipo_fase)
                participantes = self.obter_num_participantes_fase(idfase)
                total_participantes += participantes

                resultados_fases.append({
                    'idfase': idfase,
                    'nomefase': nomefase,
                    'tipo_fase': tipo_fase,
                    'ibn': ibn_fase,
                    'participantes': participantes
                })

            # Calcular peso estrutural de cada fase (wf)
            for fase in resultados_fases:
                if total_participantes > 0:
                    fase['peso'] = fase['participantes'] / total_participantes
                else:
                    fase['peso'] = 0

            # Calcular IBN do torneio
            ibn_torneio = 0.0
            dc_media = 0.0
            ei_media = 0.0
            rp_media = 0.0
            total_peso = 0.0

            for fase in resultados_fases:
                if fase['ibn']:
                    ibn_torneio += fase['peso'] * fase['ibn']['total']
                    dc_media += fase['peso'] * fase['ibn']['dc']
                    ei_media += fase['peso'] * fase['ibn']['ei']
                    rp_media += fase['peso'] * fase['ibn']['rp']
                    total_peso += fase['peso']

            # Médias ponderadas
            if total_peso > 0:
                dc_media /= total_peso
                ei_media /= total_peso
                rp_media /= total_peso

            return {
                'total': round(ibn_torneio, 4),
                'dc': round(dc_media, 4),
                'ei': round(ei_media, 4),
                'rp': round(rp_media, 4),
                'fases': resultados_fases
            }

        except Exception as e:
            print(f"[ERRO] Erro ao calcular IBN da temporada: {e}", file=sys.stderr)
            return None

    def calcular_ibn_fase(self, idfase, tipo_fase):
        """Calcula o IBN para uma fase específica."""
        try:
            dc = self.calcular_dc(idfase, tipo_fase)
            ei = self.calcular_ei(idfase, tipo_fase)
            rp = self.calcular_rp(idfase)

            # Energia Resultante: ER = EI * RP
            er = ei * rp

            # IBN da fase: IBN_f = (1/3)*DC + (2/3)*ER
            ibn_fase = (1/3) * dc + (2/3) * er

            return {
                'dc': dc,
                'ei': ei,
                'rp': rp,
                'er': er,
                'total': round(ibn_fase, 4)
            }

        except Exception as e:
            print(f"[ERRO] Erro ao calcular IBN da fase {idfase}: {e}", file=sys.stderr)
            return None

    def calcular_dc(self, idfase, tipo_fase):
        """
        Calcula DC - Dispersão de Campeões.
        DC = |Cf| / |Pf|

        Onde:
        - Pf = participantes da fase
        - Cf = participantes ainda vivos para o título
        """
        try:
            # Participantes da fase
            self.cur.execute("""
                SELECT COUNT(DISTINCT idmandante)
                FROM jogos
                WHERE idfase = ?
            """, (idfase,))

            num_participantes = self.cur.fetchone()[0]
            if num_participantes == 0:
                return 0.0

            # Campeões em potencial depende do tipo de fase
            if tipo_fase == 'mata-mata':
                # Em mata-mata, todos os times podem ser campeões no início da fase
                campeoes_potenciais = num_participantes
            elif tipo_fase in ['grupos', 'pontos-corridos']:
                # Em fases classificatórias, todos ainda podem ser campeões
                campeoes_potenciais = num_participantes
            else:
                campeoes_potenciais = num_participantes

            dc = campeoes_potenciais / num_participantes
            return min(1.0, max(0.0, dc))

        except Exception as e:
            print(f"[ERRO] Erro ao calcular DC: {e}", file=sys.stderr)
            return 0.0

    def calcular_ei(self, idfase, tipo_fase):
        """
        Calcula EI - Equilíbrio Interno.
        EI = 1 - σ(Xf) / Xf_max

        Onde:
        - Xf = vetor de desempenho da fase (pontos, vitórias, etc.)
        - σ(Xf) = desvio padrão do desempenho
        - Xf_max = máximo teórico possível
        """
        try:
            if tipo_fase in ['grupos', 'pontos-corridos']:
                # Usar pontos como métrica de desempenho
                self.cur.execute("""
                    SELECT equipe, SUM(pts_ganhos) as pontos
                    FROM estats
                    WHERE idfase = ?
                    GROUP BY equipe
                """, (idfase,))

                desempenhos = [row[1] for row in self.cur.fetchall() if row[1] is not None]

                if not desempenhos:
                    return 0.5

                if len(desempenhos) == 1:
                    return 1.0

                desvio = statistics.stdev(desempenhos)
                max_teorico = max(desempenhos) if desempenhos else 1

                if max_teorico == 0:
                    return 1.0

                ei = 1 - (desvio / max_teorico)
                return min(1.0, max(0.0, ei))

            elif tipo_fase == 'mata-mata':
                # Em mata-mata, medir equilíbrio por placares
                self.cur.execute("""
                    SELECT gol_mandante - gol_visitante as diff
                    FROM jogos
                    WHERE idfase = ? AND realizado = 1
                    AND gol_mandante IS NOT NULL AND gol_visitante IS NOT NULL
                """, (idfase,))

                diffs = [row[0] for row in self.cur.fetchall()]

                if not diffs:
                    return 0.5

                if len(diffs) == 1:
                    return 0.5

                desvio = statistics.stdev(diffs)
                max_teorico = max(abs(d) for d in diffs) if diffs else 1

                if max_teorico == 0:
                    return 1.0

                ei = 1 - (desvio / max_teorico)
                return min(1.0, max(0.0, ei))

            else:
                return 0.5

        except Exception as e:
            print(f"[ERRO] Erro ao calcular EI: {e}", file=sys.stderr)
            return 0.5

    def calcular_rp(self, idfase):
        """
        Calcula RP - Rotatividade Histórica.
        RP = |Pf(t) △ Pf(t-1)| / |Pf(t-1)|

        Onde:
        - Pf(t) = participantes atuais da fase
        - Pf(t-1) = participantes da fase anterior
        - △ = diferença simétrica
        """
        try:
            # Obter temporada da fase
            self.cur.execute("""
                SELECT idtemporada FROM fases WHERE idfase = ?
            """, (idfase,))

            result = self.cur.fetchone()
            if not result:
                return 0.0

            idtemporada = result[0]

            # Participantes atuais da fase
            participantes_atuais = set()
            self.cur.execute("""
                SELECT DISTINCT idmandante
                FROM jogos
                WHERE idfase = ?
                UNION
                SELECT DISTINCT idvisitante
                FROM jogos
                WHERE idfase = ?
            """, (idfase, idfase))

            for row in self.cur.fetchall():
                participantes_atuais.add(row[0])

            # Fase anterior na mesma temporada
            self.cur.execute("""
                SELECT idfase
                FROM fases
                WHERE idtemporada = ? AND idfase < ?
                ORDER BY idfase DESC
                LIMIT 1
            """, (idtemporada, idfase))

            result_anterior = self.cur.fetchone()
            if not result_anterior:
                return 0.0

            idfase_anterior = result_anterior[0]

            # Participantes da fase anterior
            participantes_anteriores = set()
            self.cur.execute("""
                SELECT DISTINCT idmandante
                FROM jogos
                WHERE idfase = ?
                UNION
                SELECT DISTINCT idvisitante
                FROM jogos
                WHERE idfase = ?
            """, (idfase_anterior, idfase_anterior))

            for row in self.cur.fetchall():
                participantes_anteriores.add(row[0])

            if not participantes_anteriores:
                return 0.0

            # Diferença simétrica: (A ∪ B) - (A ∩ B)
            diferenca = participantes_atuais.symmetric_difference(participantes_anteriores)
            rp = len(diferenca) / len(participantes_anteriores)

            return min(1.0, max(0.0, rp))

        except Exception as e:
            print(f"[ERRO] Erro ao calcular RP: {e}", file=sys.stderr)
            return 0.0

    def obter_num_participantes_fase(self, idfase):
        """Retorna o número de participantes únicos de uma fase."""
        try:
            self.cur.execute("""
                SELECT COUNT(DISTINCT idmandante)
                FROM jogos
                WHERE idfase = ?
                UNION
                SELECT COUNT(DISTINCT idvisitante)
                FROM jogos
                WHERE idfase = ?
            """, (idfase, idfase))

            total = sum(row[0] for row in self.cur.fetchall() if row[0])
            return total

        except Exception as e:
            print(f"[ERRO] Erro ao obter participantes: {e}", file=sys.stderr)
            return 0

    def salvar_ibn_temporada(self, idtemporada, resultado_ibn):
        """Salva o IBN da temporada no banco de dados."""
        try:
            self.cur.execute("""
                INSERT OR REPLACE INTO campeonato_ibn
                (idtemporada, valor_ibn, dc_media, ei_media, rp_media)
                VALUES (?, ?, ?, ?, ?)
            """, (
                idtemporada,
                resultado_ibn['total'],
                resultado_ibn['dc'],
                resultado_ibn['ei'],
                resultado_ibn['rp']
            ))

            self.conex.commit()
            return True

        except Exception as e:
            self.conex.rollback()
            print(f"[ERRO] Erro ao salvar IBN: {e}", file=sys.stderr)
            return False

    def fechar(self):
        """Fecha a conexão com o banco de dados."""
        if self.conex:
            self.conex.close()


def calcular_todos_ibn():
    """Calcula o IBN para todas as temporadas do banco."""
    conex = sqlite3.connect(DB_FILE)
    cur = conex.cursor()

    try:
        cur.execute("SELECT idtemporada, ano FROM temporadas ORDER BY ano DESC")
        temporadas = cur.fetchall()

        print(f"[INFO] Calculando IBN para {len(temporadas)} temporadas...")

        for idtemporada, ano in temporadas:
            calc = CalculoIBN(conex)
            resultado = calc.calcular_ibn_temporada(idtemporada)

            if resultado:
                calc.salvar_ibn_temporada(idtemporada, resultado)
                print(f"[INFO] Temporada {ano}: IBN = {resultado['total']:.4f} "
                      f"(DC: {resultado['dc']:.4f}, EI: {resultado['ei']:.4f}, RP: {resultado['rp']:.4f})")

            # Não fechar a conexão pois ela é compartilhada
            # calc.fechar()  # Removido

        print("[INFO] Cálculo do IBN concluído!")
        return True

    except Exception as e:
        print(f"[ERRO] Erro ao calcular todos os IBNs: {e}", file=sys.stderr)
        return False

    finally:
        if conex:
            conex.close()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Calcula o Índice de Competitividade (IBN)')
    parser.add_argument('--temporada', type=int, help='ID da temporada específica')
    parser.add_argument('--todos', action='store_true', help='Calcular para todas as temporadas')

    args = parser.parse_args()

    if args.todos:
        calcular_todos_ibn()
    elif args.temporada:
        calc = CalculoIBN()
        resultado = calc.calcular_ibn_temporada(args.temporada)
        if resultado:
            calc.salvar_ibn_temporada(args.temporada, resultado)
            print(f"IBN da temporada {args.temporada}: {resultado['total']:.4f}")
        calc.fechar()
    else:
        print("Use --todos ou --temporada <id>")
