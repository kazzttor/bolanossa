#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
CampeonatoSofascore v4.1.1 - Extrator Definitivo (Merge Seguro)
(IDs Puros do Sofascore + Mapeamento Dinâmico de Fases + Zonas Preservadas)
"""

import asyncio
from collections import namedtuple
from datetime import datetime

from sofascore_wrapper.api import SofascoreAPI
from sofascore_wrapper.search import Search
from curl_cffi.requests import AsyncSession

# Tuplas compatíveis com o sistema principal
Equipe = namedtuple('Equipe', [
    'coduol', 'nome_completo', 'nome_comum', 'nome_slug', 'brasao', 'tipo_equipe'
])
Jogo = namedtuple('Jogo', [
    'coduol_jogo', 'data', 'horario', 'estadio', 'cidade',
    'time1_coduol', 'time2_coduol',
    'placar1', 'placar2', 'penalti1', 'penalti2',
    'rodada', 'njogo',
    'grupo',
    'realizado'
])
RodadaInfo = namedtuple('RodadaInfo', ['total', 'atual'])
ZonaInfo = namedtuple('ZonaInfo', ['nome', 'pos_ini', 'pos_fim', 'cor'])

class CampeonatoSofascore:
    def __init__(self, tournament_id, season):
        self.tournament_id = str(tournament_id)
        self.season = str(season)
        self.season_id = None
        
        self.nome_completo = None
        self.nome_comum = None
        
        self.all_games_fetched = False
        self.fases_disponiveis = {}
        self.jogos_por_fase = {}
        self.equipes = {}
        
        self.rodada_info = RodadaInfo(total=0, atual=0)
        self.tipo_fase = "pontos_corridos"
        self.zonas = [] # Preservado da sua versão original

    def get_fases_disponiveis(self):
        if not self.all_games_fetched:
            asyncio.run(self._prefetch_all_events())
        if not self.fases_disponiveis:
            self.fases_disponiveis = {'1': {'nome': 'Fase Única'}}
        return self.fases_disponiveis

    def get_league_info(self):
        return asyncio.run(self._async_processar_dados('1'))

    def get_jogos(self, cod_fase='1'):
        if not self.all_games_fetched:
            asyncio.run(self._prefetch_all_events())
        return self.jogos_por_fase.get(cod_fase, [])

    def processar_dados(self, cod_fase='1'):
        return asyncio.run(self._async_processar_dados(cod_fase))

    def close(self):
        pass

    async def _fetch_json(self, session, endpoint):
        try:
            url = f"https://api.sofascore.com/api/v1/{endpoint}"
            response = await session.get(url)
            if response.status_code == 200:
                return response.json()
        except Exception:
            pass
        return None

    async def _load_league_and_season(self, session):
        if not self.nome_completo:
            data = await self._fetch_json(session, f"unique-tournament/{self.tournament_id}")
            if data and 'uniqueTournament' in data:
                self.nome_completo = data['uniqueTournament'].get('name', 'Unknown')
                self.nome_comum = data['uniqueTournament'].get('name', 'Unknown')
                
        if not self.season_id:
            data = await self._fetch_json(session, f"unique-tournament/{self.tournament_id}/seasons")
            if data and 'seasons' in data:
                ano_curto = self.season[-2:]
                for s in data['seasons']:
                    year_str = str(s.get('year', ''))
                    if self.season == year_str:
                        self.season_id = s.get('id')
                        break
                    if '/' in year_str:
                        partes = year_str.split('/')
                        if len(partes) > 1 and ano_curto == partes[1]:
                            self.season_id = s.get('id')
                            break
                if not self.season_id and data['seasons']:
                    self.season_id = data['seasons'][0].get('id')

    async def _prefetch_all_events(self):
        if self.all_games_fetched: return
        
        jogos_raw = []
        async with AsyncSession(impersonate="chrome") as session:
            await self._load_league_and_season(session)
            if not self.season_id: return
                
            tasks = []
            
            rounds_data = await self._fetch_json(session, f"unique-tournament/{self.tournament_id}/season/{self.season_id}/rounds")
            if rounds_data and 'rounds' in rounds_data:
                for r in rounds_data['rounds']:
                    tasks.append(self._fetch_json(session, f"unique-tournament/{self.tournament_id}/season/{self.season_id}/events/round/{r.get('round')}"))
            
            for page in range(20):
                tasks.append(self._fetch_json(session, f"unique-tournament/{self.tournament_id}/season/{self.season_id}/events/last/{page}"))
                tasks.append(self._fetch_json(session, f"unique-tournament/{self.tournament_id}/season/{self.season_id}/events/next/{page}"))
                
            resultados = await asyncio.gather(*tasks)
            for data in resultados:
                if data and 'events' in data:
                    jogos_raw.extend(data['events'])

        fases_temp = {}
        jogos_unicos_globais = set()
        
        for event in jogos_raw:
            event_id = str(event.get('id', ''))
            
            if event_id in jogos_unicos_globais: continue
            jogos_unicos_globais.add(event_id)
            
            nome_fase_oficial = str(event.get('tournament', {}).get('name', 'Fase Única'))
            
            if nome_fase_oficial not in fases_temp:
                fases_temp[nome_fase_oficial] = []
                
            jogo_processado = self._parse_single_event(event)
            if jogo_processado:
                fases_temp[nome_fase_oficial].append(jogo_processado)

        idx = 1
        for nome_fase, lista_jogos in fases_temp.items():
            str_idx = str(idx)
            self.fases_disponiveis[str_idx] = {'nome': nome_fase}
            
            unique_jogos = {}
            for j in lista_jogos:
                is_placeholder = (not j.time1_coduol) or (not j.time2_coduol) or (j.time1_coduol == j.time2_coduol)
                if is_placeholder:
                    chave_confronto = j.coduol_jogo
                else:
                    chave_confronto = f"{j.time1_coduol}_x_{j.time2_coduol}"
                
                if chave_confronto in unique_jogos:
                    jogo_existente = unique_jogos[chave_confronto]
                    if j.realizado and not jogo_existente.realizado:
                        unique_jogos[chave_confronto] = j
                    elif j.realizado == jogo_existente.realizado:
                        if str(j.coduol_jogo).isdigit() and str(jogo_existente.coduol_jogo).isdigit():
                            if int(j.coduol_jogo) > int(jogo_existente.coduol_jogo):
                                unique_jogos[chave_confronto] = j
                else:
                    unique_jogos[chave_confronto] = j
            
            jogos_finais = list(unique_jogos.values())
            jogos_finais.sort(key=lambda x: (x.data or '', x.horario or ''))
            self.jogos_por_fase[str_idx] = jogos_finais
            idx += 1
            
        self.all_games_fetched = True

    def _parse_single_event(self, event):
        event_id = event.get('id', '')
        
        timestamp = event.get('startTimestamp')
        if timestamp:
            dt = datetime.fromtimestamp(timestamp)
            data_jogo = dt.strftime('%Y-%m-%d')
            hora_jogo = dt.strftime('%H:%M')
        else:
            data_jogo = ''
            hora_jogo = '00:00'
        
        home_team = event.get('homeTeam', {})
        away_team = event.get('awayTeam', {})
        
        # IDs Oficiais Puros (Sem prefixos)
        home_id = str(home_team.get('id', ''))
        away_id = str(away_team.get('id', ''))
        
        if not home_id or not away_id:
            return None
        
        home_score = event.get('homeScore', {}).get('current')
        away_score = event.get('awayScore', {}).get('current')
        status_code = event.get('status', {}).get('code', '')
        realizado = status_code in ['finished', '2nd_half', 'finished_after_extra_time', 100]
        
        round_info = event.get('roundInfo', {})
        round_num = round_info.get('round')
        round_name = str(round_info.get('name', ''))
        
        if round_num is None:
            round_obj = event.get('round', {})
            round_num = round_obj.get('round', round_obj.get('roundNumber', 1))
            
        venue_obj = event.get('venue', {})
        estadio = venue_obj.get('name', '')
        cidade = venue_obj.get('city', {}).get('name', '')
        
        # Lógica Robusta de Grupos (Blinda contra idiomas e formatos da API)
        grupo_nome = 'Único'
        tourn_name = str(event.get('tournament', {}).get('name', ''))
        
        if 'Group ' in round_name or 'Grupo ' in round_name or 'Gr. ' in round_name:
            grupo_nome = round_name.replace('Group', 'Grupo').strip()
        elif 'Gr.' in tourn_name or 'Group' in tourn_name or 'Grupo' in tourn_name:
            partes = tourn_name.split(',')
            if len(partes) > 1:
                grupo_nome = partes[-1].replace('Group', 'Grupo').strip()
            else:
                grupo_nome = tourn_name.replace('Group', 'Grupo').strip()
        
        jogo = Jogo(
            coduol_jogo=str(event_id), data=data_jogo, horario=hora_jogo, estadio=estadio,
            cidade=cidade, time1_coduol=home_id, time2_coduol=away_id,
            placar1=int(home_score) if home_score is not None else None,
            placar2=int(away_score) if away_score is not None else None,
            penalti1=None, penalti2=None,
            rodada=int(round_num) if round_num else 1, njogo=str(event_id),
            grupo=grupo_nome, realizado=realizado
        )
        
        self.equipes[home_id] = Equipe(
            coduol=home_id, nome_completo=home_team.get('name', ''),
            nome_comum=home_team.get('name', ''), nome_slug=home_team.get('slug', ''),
            brasao=home_team.get('imageUrl', ''), tipo_equipe='clube'
        )
        self.equipes[away_id] = Equipe(
            coduol=away_id, nome_completo=away_team.get('name', ''),
            nome_comum=away_team.get('name', ''), nome_slug=away_team.get('slug', ''),
            brasao=away_team.get('imageUrl', ''), tipo_equipe='clube'
        )
        return jogo

    async def _async_processar_dados(self, cod_fase):
        if not self.all_games_fetched:
            await self._prefetch_all_events()
            
        fase_nome = self.fases_disponiveis.get(cod_fase, {}).get('nome', '').lower()
        
        # Bloqueia a criação de estatísticas de pontos corridos em mata-matas
        if 'knockout' in fase_nome or 'qualification' in fase_nome or 'copa do brasil' in fase_nome or 'libertadores' in fase_nome:
            self.tipo_fase = 'mata_mata'
        else:
            self.tipo_fase = 'pontos_corridos'
            
        jogos = self.jogos_por_fase.get(cod_fase, [])
        rodadas = set(j.rodada for j in jogos if j.rodada)
        self.rodada_info = RodadaInfo(
            total=max(rodadas) if rodadas else 0,
            atual=max(rodadas) if rodadas else 0
        )
        return True


def search_tournaments(query):
    return asyncio.run(_async_search_tournaments(query))

async def _async_search_tournaments(query):
    api = SofascoreAPI()
    try:
        search = Search(api, search_string=query)
        data = await search.search_all()
        results = []
        if isinstance(data, list):
            for res in data:
                if res.get('type') == 'uniqueTournament':
                    entity = res.get('entity', {})
                    results.append({
                        'id': entity.get('id'),
                        'name': entity.get('name'),
                        'slug': entity.get('slug', ''),
                    })
        return results
    except Exception as e:
        print(f"[ERRO] Falha ao buscar torneios: {e}")
        return []
    finally:
        await api.close()