#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Manipulador de Jogos de Mata-Mata
Versão: 1.0.0

Gerencia validações e regras para jogos de mata-mata:
- Identificação de jogos de ida e volta
- Eliminação do jogo da volta (quando a equipe já classificou)
- Validação de dados de pênaltis (somente no jogo da volta)
"""

import sqlite3
import sys

from .config import DB_FILE


class MataMataHandler:
    """Classe para gerenciar jogos de mata-mata."""

    def __init__(self, conex=None):
        """Inicializa o manipulador de mata-mata."""
        self.conex = conex if conex else sqlite3.connect(DB_FILE)
        self.cur = self.conex.cursor()

    def identificar_jogo_volta(self, idfase, idmandante, idvisitante):
        """
        Identifica se existe um jogo de volta e retorna sua ID.

        Para um jogo de mata-mata ida-e-volta, o jogo de volta é aquele
        onde o mandante atual foi visitante no jogo de ida.

        Retorna: idjogo da volta ou None
        """
        try:
            self.cur.execute("""
                SELECT j.idjogo
                FROM jogos j
                WHERE j.idfase = ?
                  AND j.idmandante = ?
                  AND j.idvisitante = ?
                  AND j.idjogo != ?
                LIMIT 1
            """, (idfase, idvisitante, idmandante, None))

            result = self.cur.fetchone()
            return result[0] if result else None

        except Exception as e:
            print(f"[ERRO] Erro ao identificar jogo de volta: {e}", file=sys.stderr)
            return None

    def marcar_jogos_ida_volta(self, idfase):
        """
        Marca os jogos de volta em uma fase de mata-mata ida-e-volta.

        Identifica os jogos e marca aqueles que são a volta da disputa.
        """
        try:
            self.cur.execute("""
                SELECT idjogo, idmandante, idvisitante
                FROM jogos
                WHERE idfase = ?
                ORDER BY data, rodada
            """, (idfase,))

            jogos = self.cur.fetchall()

            for idjogo, idmandante, idvisitante in jogos:
                # Verificar se este é um jogo de volta
                # (ou seja, existe um jogo anterior com times invertidos)
                self.cur.execute("""
                    SELECT j.idjogo
                    FROM jogos j
                    WHERE j.idfase = ?
                      AND j.idmandante = ?
                      AND j.idvisitante = ?
                      AND j.idjogo < ?
                    LIMIT 1
                """, (idfase, idvisitante, idmandante, idjogo))

                result = self.cur.fetchone()
                if result:
                    # Este é um jogo de volta
                    self.cur.execute("""
                        UPDATE jogos
                        SET jogo_volta = 1
                        WHERE idjogo = ?
                    """, (idjogo,))

            self.conex.commit()
            print(f"[INFO] Jogos de volta marcados para fase {idfase}")
            return True

        except Exception as e:
            self.conex.rollback()
            print(f"[ERRO] Erro ao marcar jogos de volta: {e}", file=sys.stderr)
            return False

    def verificar_pode_eliminar_volta(self, idjogo_ida):
        """
        Verifica se o jogo da volta pode ser eliminado.

        O jogo da volta pode ser eliminado quando:
        - A equipe mandante no jogo de ida venceu por diferença > placar do jogo de volta
        - O resultado da ida torna impossível a classificação do visitante

        Retorna: True se pode eliminar, False caso contrário
        """
        try:
            # Obter dados do jogo de ida
            self.cur.execute("""
                SELECT f.ida_e_volta, f.elimina_jogo_volta, f.tipo_fase,
                       j.idmandante, j.idvisitante, j.gol_mandante, j.gol_visitante,
                       j.realizado
                FROM jogos j
                JOIN fases f ON j.idfase = f.idfase
                WHERE j.idjogo = ?
            """, (idjogo_ida,))

            result = self.cur.fetchone()
            if not result:
                return False

            ida_e_volta, elimina_jogo_volta, tipo_fase, idmandante, idvisitante, gol_mandante, gol_visitante, realizado = result

            # Verificar se a fase permite eliminação
            if not ida_e_volta or not elimina_jogo_volta:
                return False

            # Verificar se o jogo de ida foi realizado
            if not realizado:
                return False

            # Verificar se já existe um jogo de volta
            idjogo_volta = self.identificar_jogo_volta(
                self.obter_idfase_jogo(idjogo_ida), idmandante, idvisitante
            )

            if not idjogo_volta:
                return False

            # Verificar placar do jogo de ida
            # Pode eliminar se a diferença de gols torna impossível a virada
            if gol_mandante is None or gol_visitante is None:
                return False

            diferenca = abs(gol_mandante - gol_visitante)
            max_gols_volta = 10  # Assumindo que é improvável marcar mais que isso

            if diferenca > max_gols_volta:
                return True

            return False

        except Exception as e:
            print(f"[ERRO] Erro ao verificar eliminação: {e}", file=sys.stderr)
            return False

    def validar_penaltis_jogo_volta(self, idjogo):
        """
        Valida se os dados de pênaltis podem ser registrados no jogo.

        Em mata-mata ida-e-volta, pênaltis devem ser registrados SOMENTE:
        - No jogo de volta
- Quando o placar agregado está empatado

        Retorna: (pode_registrar, mensagem)
        """
        try:
            # Obter dados do jogo
            self.cur.execute("""
                SELECT j.idfase, j.jogo_volta, j.gol_mandante, j.gol_visitante,
                       j.realizado, f.ida_e_volta, f.tipo_fase
                FROM jogos j
                JOIN fases f ON j.idfase = f.idfase
                WHERE j.idjogo = ?
            """, (idjogo,))

            result = self.cur.fetchone()
            if not result:
                return False, "Jogo não encontrado"

            idfase, jogo_volta, gol_mandante, gol_visitante, realizado, ida_e_volta, tipo_fase = result

            # Não é fase de mata-mata
            if tipo_fase != 'mata-mata':
                return True, "Fase não é mata-mata, pênaltis podem ser registrados"

            # Não é ida-e-volta
            if not ida_e_volta:
                return True, "Fase não é ida-e-volta, pênaltis podem ser registrados"

            # Não é jogo de volta
            if not jogo_volta:
                return False, "Pênaltis só podem ser registrados no jogo de volta"

            # Jogo não foi realizado
            if not realizado or gol_mandante is None or gol_visitante is None:
                return False, "Jogo não foi realizado"

            # Encontrar jogo de ida correspondente
            self.cur.execute("""
                SELECT j.idjogo, j.gol_mandante, j.gol_visitante, j.realizado,
                       e1.nome as mandante_nome, e2.nome as visitante_nome
                FROM jogos j
                JOIN equipes e1 ON j.idmandante = e1.idequipe
                JOIN equipes e2 ON j.idvisitante = e2.idequipe
                WHERE j.idfase = ?
                  AND j.idmandante = (SELECT idvisitante FROM jogos WHERE idjogo = ?)
                  AND j.idvisitante = (SELECT idmandante FROM jogos WHERE idjogo = ?)
                  AND j.jogo_volta = 0
                LIMIT 1
            """, (idfase, idjogo, idjogo))

            result_ida = self.cur.fetchone()
            if not result_ida:
                return False, "Jogo de ida não encontrado"

            idjogo_ida, gol_mandante_ida, gol_visitante_ida, realizado_ida, mandante_nome, visitante_nome = result_ida

            # Verificar se o jogo de ida foi realizado
            if not realizado_ida or gol_mandante_ida is None or gol_visitante_ida is None:
                return False, "Jogo de ida não foi realizado"

            # Calcular placar agregado
            # Na ida: time A (mandante) x time B (visitante)
            # Na volta: time B (mandante) x time A (visitante)
            
            # Obter times do jogo atual (volta)
            self.cur.execute("""
                SELECT e1.nome, e2.nome
                FROM jogos j
                JOIN equipes e1 ON j.idmandante = e1.idequipe
                JOIN equipes e2 ON j.idvisitante = e2.idequipe
                WHERE j.idjogo = ?
            """, (idjogo,))

            mandante_volta, visitante_volta = self.cur.fetchone()

            # Placar agregado
            # time A (visitante na volta) = gol_mandante_ida + gol_visitante
            # time B (mandante na volta) = gol_visitante_ida + gol_mandante

            placar_time_a = gol_mandante_ida + gol_visitante
            placar_time_b = gol_visitante_ida + gol_mandante

            # Verificar se está empatado
            if placar_time_a != placar_time_b:
                return False, f"Placar agregado não está empatado ({placar_time_a} x {placar_time_b})"

            return True, "Pênaltis podem ser registrados"

        except Exception as e:
            print(f"[ERRO] Erro ao validar pênaltis: {e}", file=sys.stderr)
            return False, f"Erro ao validar: {e}"

    def obter_idfase_jogo(self, idjogo):
        """Obtém o ID da fase de um jogo."""
        try:
            self.cur.execute("SELECT idfase FROM jogos WHERE idjogo = ?", (idjogo,))
            result = self.cur.fetchone()
            return result[0] if result else None

        except Exception as e:
            print(f"[ERRO] Erro ao obter fase do jogo: {e}", file=sys.stderr)
            return None

    def atualizar_fase_mata_mata(self, idfase, ida_e_volta=True, elimina_jogo_volta=False):
        """
        Atualiza as configurações de uma fase de mata-mata.

        Args:
            idfase: ID da fase
            ida_e_volta: Se a fase é de ida e volta
            elimina_jogo_volta: Se permite eliminar jogos de volta
        """
        try:
            self.cur.execute("""
                UPDATE fases
                SET ida_e_volta = ?, elimina_jogo_volta = ?
                WHERE idfase = ?
            """, (ida_e_volta, elimina_jogo_volta, idfase))

            self.conex.commit()

            if ida_e_volta:
                # Marcar jogos de volta
                self.marcar_jogos_ida_volta(idfase)

            print(f"[INFO] Fase {idfase} atualizada: ida_e_volta={ida_e_volta}, elimina_jogo_volta={elimina_jogo_volta}")
            return True

        except Exception as e:
            self.conex.rollback()
            print(f"[ERRO] Erro ao atualizar fase: {e}", file=sys.stderr)
            return False

    def fechar(self):
        """Fecha a conexão com o banco de dados."""
        if self.conex:
            self.conex.close()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Gerencia jogos de mata-mata')
    parser.add_argument('--atualizar-fase', type=int, help='ID da fase para atualizar')
    parser.add_argument('--ida-e-volta', action='store_true', help='Marcar fase como ida e volta')
    parser.add_argument('--elimina-volta', action='store_true', help='Permitir eliminação de jogos de volta')
    parser.add_argument('--marcar-voltas', type=int, help='Marcar jogos de volta na fase')
    parser.add_argument('--validar-penaltis', type=int, help='Validar se pênaltis podem ser registrados no jogo')

    args = parser.parse_args()

    handler = MataMataHandler()

    if args.atualizar_fase:
        handler.atualizar_fase_mata_mata(
            args.atualizar_fase,
            args.ida_e_volta,
            args.elimina_volta
        )
    elif args.marcar_voltas:
        handler.marcar_jogos_ida_volta(args.marcar_voltas)
    elif args.validar_penaltis:
        pode, msg = handler.validar_penaltis_jogo_volta(args.validar_penaltis)
        print(f"[RESULTADO] {msg}")
    else:
        print("Use uma das opções: --atualizar-fase, --marcar-voltas ou --validar-penaltis")

    handler.fechar()
