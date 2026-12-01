#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
CampeonatoTerra v3.0 - Extrator de Dados (API HTML do Terra/Musa)
Versão: 3.0

Mudanças vs v2.1 (estrutura da API mudou):
- A API ms-standings-games-light agora retorna <ul class="rounds"> com
  <li class="match"> por partida (sem <table>/main-header/team-home).
- O bloco <script> sportFeedStandings expõe o array "periods": cada fase tem
  hash (código de fase), type (PC/L/G), title e URLs próprias (standings e rounds).
  Fase única de pontos corridos tem hash 'fase-' (código indefinido) -> mapeado
  para 'fase_unica' no coduol_fase.
- Jogos não têm código estável garantido: o id numérico só aparece no href
  /ao-vivo/.../{id} para partidas realizadas. Portanto coduol_jogo é derivado
  de (rodada, mandante, visitante, data) de forma estável, e o matching no
  bolanossa.py usa fallback por fingerprint (data + mandante + visitante).
- As zonas de qualificação são lidas do feed ms-standings-light (<ul class="zones">
  + <tr class="zone-N">) e convertidas em ZonaInfo para fase_zonas.
- Equipes: coduol = slug da página do clube (ex: 'flamengo', 'atletico-mg').
"""

import requests
from bs4 import BeautifulSoup
import sys
import re
import unicodedata
from collections import namedtuple

# --- Estruturas de Dados ---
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

URL_TERRA_API = "https://p1.trrsf.com/api/musa-soccer/ms-standings-games-light?idChampionship={}&idPhase=&language=pt-BR&country=BR&nav=N&timezone=BR"
URL_TERRA_STANDINGS = "https://p1.trrsf.com/api/musa-soccer/ms-standings-light?idChampionship={}&idPhase={}&language=pt-BR&country=BR&nav=N&timezone=BR"

MAPA_TIPO_TERRA = {
    'PC': 'pontos_corridos',
    'G':  'grupos',
    'L':  'mata_mata',
}

def _slug_musico(texto):
    if not texto:
        return ''
    texto = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode('utf-8')
    return re.sub(r'[^a-z0-9]', '', texto.lower().strip())


def _extrair_periodos(html):
    """Extrai o array 'periods' do script sportFeedStandings (JS com aspas simples)."""
    periodos = []
    for m in re.finditer(r'\{\s*hash:\s*\'([^\']*)\'[^}]*?\}', html, re.S):
        bloco = m.group(0)

        def campo(chave):
            mm = re.search(r"%s:\s*'([^']*)'" % chave, bloco)
            return mm.group(1) if mm else ''

        periodos.append({
            'hash': campo('hash'),
            'type': campo('type'),
            'active': campo('active'),
            'title': campo('title'),
            'url': campo('url'),
            'urlRounds': campo('urlRounds'),
        })
    return periodos


def _extrair_fase_id(url_rounds):
    """De urlRounds extrai o idPhase (ex: '6826'), ou '' se não houver."""
    m = re.search(r'idPhase=([^&]*)', url_rounds)
    return m.group(1) if m else ''


def _cod_fase(hash_fase):
    """Código canônico de fase. PC com fase única tem hash 'fase-' (código indefinido)."""
    if not hash_fase or hash_fase in ('fase-', 'fase'):
        return 'fase_unica'
    return hash_fase


class CampeonatoTerra:
    def __init__(self, codterra_id, ano):
        self.codterra = codterra_id
        self.ano = str(ano)
        self.url = URL_TERRA_API.format(self.codterra)
        
        self._soup = None
        self._soup_stand = None
        self._http_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
        }
        self._periodos = []
        
        self.nome_completo = "Campeonato Terra"
        self.equipes = {}
        self.jogos = {}
        self.rodada_info = RodadaInfo(total=0, atual=0)
        self.tipo_fase = "pontos_corridos" 
        self.zonas = []

    # ------------------------------------------------------------------ #
    # HTTP e parsing base
    # ------------------------------------------------------------------ #
    def _fetch_html(self):
        if self._soup: return True
        try:
            print(f"[Terra] Consultando API: {self.url}")
            response = requests.get(self.url, headers=self._http_headers, timeout=15)
            response.raise_for_status()
            self._soup = BeautifulSoup(response.content, 'html.parser')
            return True
        except Exception as e:
            print(f"[Terra] ERRO: Falha na API. {e}", file=sys.stderr)
            return False

    def _fetch_standings(self, cod_fase='fase_unica'):
        """Busca o feed de classificação (ms-standings-light) da fase."""
        id_phase = _extrair_fase_id(self._url_rounds_para(cod_fase))
        url = URL_TERRA_STANDINGS.format(self.codterra, id_phase or '')
        try:
            print(f"[Terra] Consultando classificação: {url}")
            response = requests.get(url, headers=self._http_headers, timeout=15)
            response.raise_for_status()
            self._soup_stand = BeautifulSoup(response.content, 'html.parser')
            return True
        except Exception as e:
            print(f"[Terra] ERRO: Falha na classificação. {e}", file=sys.stderr)
            self._soup_stand = None
            return False

    def _url_rounds_para(self, cod_fase):
        """Retorna a URL de rodadas de um período específico (pelo cod_fase canônico)."""
        for p in self._periodos:
            if _cod_fase(p['hash']) == cod_fase:
                return p['urlRounds']
        return None

    def _mapa_grupos(self, cod_fase):
        """Mapeia slug da equipe -> nome do grupo a partir da classificação.

        O feed da classificação de fases de grupos vem em blocos
        ``<li class="group"><h3>Grupo A</h3>...<table>...``. O feed de jogos não
        informa o grupo, então o vínculo é feito pelo nome/slug da equipe.
        """
        mapa = {}
        if not self._fetch_standings(cod_fase):
            return mapa
        try:
            for bloco in self._soup_stand.select('li.group'):
                titulo = bloco.find('h3')
                nome_grupo = titulo.get_text(' ', strip=True) if titulo else ''
                if not nome_grupo:
                    continue
                for tr in bloco.find_all('tr', attrs={'data-idteam': True}):
                    td = tr.find('td', class_=re.compile(r'(?:^|\s)team-name(?:\s|$)'))
                    if not td:
                        continue
                    link = td.find('a')
                    nome = (link.get('title') if link and link.get('title')
                            else td.get_text(' ', strip=True))
                    nome = re.sub(r'\s*>>.*$', '', nome).strip()
                    slug = _slug_musico(nome)
                    if slug:
                        mapa[slug] = nome_grupo
        except Exception as e:
            print(f"[Terra] AVISO: não foi possível ler os grupos da classificação: {e}",
                  file=sys.stderr)
        return mapa

    # ------------------------------------------------------------------ #
    # Contrato do extrator
    # ------------------------------------------------------------------ #
    def get_nome_campeonato(self):
        return f"Campeonato Terra (ID {self.codterra})"

    def get_nome_comum(self):
        return "Camp. Terra"

    def get_fases_disponiveis(self):
        if not self._fetch_html(): return {}
        self._periodos = _extrair_periodos(str(self._soup))
        fases = {}
        for p in self._periodos:
            cod = _cod_fase(p['hash'])
            nome = p['title'].strip() or 'Principal'
            fases[cod] = {
                'nome': nome,
                'tipo': MAPA_TIPO_TERRA.get(p['type'], 'pontos_corridos'),
                'idfase_terra': _extrair_fase_id(p['urlRounds']),
            }
        if not fases:
            fases['fase_unica'] = {'nome': 'Principal', 'tipo': 'pontos_corridos', 'idfase_terra': ''}
        return fases

    def processar_dados(self, cod_fase_ficticio):
        if not self._fetch_html(): return False

        # Garante periodos carregados
        if not self._periodos:
            self._periodos = _extrair_periodos(str(self._soup))

        # Determina tipo de fase (PC/G/L)
        tipo = 'pontos_corridos'
        for p in self._periodos:
            if _cod_fase(p['hash']) == cod_fase_ficticio:
                tipo = MAPA_TIPO_TERRA.get(p['type'], 'pontos_corridos')
                self._url_rounds_atual = p['urlRounds']
                break
        else:
            self._url_rounds_atual = None
        self.tipo_fase = tipo

        # Fases de grupos: o feed de jogos não traz o grupo, então descobre
        # o vínculo equipe -> grupo a partir da classificação (Grupo A, B, ...).
        self._grupos_times = self._mapa_grupos(cod_fase_ficticio) if tipo == 'grupos' else {}

        # Reseta estado da fase
        self.equipes = {}
        self.jogos = {}
        self.zonas = []
        self.rodada_info = RodadaInfo(total=0, atual=0)

        # Usa URL específica da fase (se houver código) — para PC fase única mantem a URL base
        if self._url_rounds_atual and 'fase_unica' != cod_fase_ficticio:
            try:
                print(f"[Terra] Consultando API fase: {self._url_rounds_atual}")
                response = requests.get(self._url_rounds_atual, headers=self._http_headers, timeout=15)
                response.raise_for_status()
                self._soup = BeautifulSoup(response.content, 'html.parser')
            except Exception as e:
                print(f"[Terra] ERRO: Falha na API da fase {cod_fase_ficticio}. {e}", file=sys.stderr)
                return False

        self._processar_rodadas()
        self._processar_zonas(cod_fase_ficticio)
        print(f"[Terra] Processado: {len(self.jogos)} jogos, {len(self.equipes)} equipes, {len(self.zonas)} zonas.")
        return True

    # ------------------------------------------------------------------ #
    # Jogos
    # ------------------------------------------------------------------ #
    def get_jogos(self, cod_fase='fase_unica'):
        return list(self.jogos.values())

    def _processar_rodadas(self):
        rodada_max = 0
        rodada_atual = 0
        rounds = self._soup.find_all('li', id=re.compile(r'^round-\d+$'))
        if not rounds:
            # Feed pode não ter dividido em rounds (mata-mata). Tenta pegar direto.
            rounds = [self._soup]

        for bloco_rodada in rounds:
            m_id = re.search(r'round-(\d+)', bloco_rodada.get('id', ''))
            rodada = int(m_id.group(1)) if m_id else 1
            rodada_max = max(rodada_max, rodada)

            brs = bloco_rodada.find_all('br', class_='date-round')
            datas_faltantes = {br.get('data-date', '')[:10] for br in brs if br.get('data-date')}

            for li in bloco_rodada.find_all('li', class_=re.compile(r'(?:^|\s)match(?:\s|$)')):
                jogo = self._montar_jogo(li, rodada, datas_faltantes)
                if jogo is None:
                    continue
                self.jogos[jogo.coduol_jogo] = jogo
                if jogo.realizado:
                    rodada_atual = max(rodada_atual, rodada)

        self.rodada_info = RodadaInfo(total=rodada_max, atual=rodada_atual)

    def _montar_jogo(self, li, rodada, datas_faltantes):
        # --- Times ---
        home_a = li.find('a', class_=re.compile(r'shield\s+home(?:\s|$)'))
        away_a = li.find('a', class_=re.compile(r'shield\s+away(?:\s|$)'))
        if home_a is None:
            home_a = li.find('span', class_=re.compile(r'shield\s+home(?:\s|$)'))
        if away_a is None:
            away_a = li.find('span', class_=re.compile(r'shield\s+away(?:\s|$)'))
        if home_a is None or away_a is None:
            return None

        nome_h = (home_a.get('title') or (home_a.find('span', class_='acronym') or {}).get_text(strip=True) or '').strip()
        nome_a = (away_a.get('title') or (away_a.find('span', class_='acronym') or {}).get_text(strip=True) or '').strip()
        slug_h = _slug_musico(nome_h)
        slug_a = _slug_musico(nome_a)
        if not slug_h or not slug_a:
            return None

        # --- Brasões ---
        brasao_h = home_a.find('img').get('src') if home_a.find('img') else None
        brasao_a = away_a.find('img').get('src') if away_a.find('img') else None

        # --- Data e horário ---
        meta_data = li.find('meta', itemprop='startDate')
        data = meta_data.get('content') if meta_data else None
        if not data and datas_faltantes:
            data = max(datas_faltantes)
        data = (data or '')[:10]

        horario = '00:00'
        time_tag = li.find('strong', class_=re.compile(r'sports-date-gmt'))
        if time_tag:
            txt = time_tag.get_text(" ", strip=True)
            m_h = re.search(r'(\d{2})h(\d{2})', txt) or re.search(r'(\d{2}):(\d{2})', txt)
            if m_h:
                horario = f"{m_h.group(1)}:{m_h.group(2)}"

        estadio = None
        stad = li.find('span', class_='stadium')
        if stad:
            estadio = stad.get_text(strip=True)

        # --- Cidade (meta itemprop=location/address) ---
        cidade = None
        place = li.find('place', itemprop='location') or li.find('div', itemprop='location')
        if place:
            addr = place.find('meta', itemprop='address')
            if addr and addr.get('content'):
                cidade = addr.get('content').strip()

        # --- Placar ---
        g_h = li.find('strong', class_=re.compile(r'goals\s+home(?:\s|$)'))
        g_a = li.find('strong', class_=re.compile(r'goals\s+away(?:\s|$)'))
        placar1 = placar2 = None
        realizado = False
        if g_h and g_a:
            t_h = g_h.get_text(strip=True)
            t_a = g_a.get_text(strip=True)
            if t_h.isdigit() and t_a.isdigit():
                placar1, placar2 = int(t_h), int(t_a)
                realizado = True

        # --- ID de partida (apenas realizado tem href /ao-vivo/.../{id}) ---
        href = li.find('a', href=re.compile(r'/ao-vivo/.*/(\d+)'))
        if href:
            m_id = re.search(r'/(\d+)$', href.get('href'))
            jogo_id = m_id.group(1) if m_id else None
        else:
            jogo_id = None

        # coduol_jogo estável: id da partida se existir, senão derivado das chaves reais.
        # (VARCHAR(20) no banco — usar id numérico ou forma compacta)
        if jogo_id and len(jogo_id) <= 20:
            coduol_jogo = jogo_id
        else:
            from hashlib import md5 as _md5
            base_stavel = f"{rodada}|{data}|{slug_h}|{slug_a}".encode()
            sufixo = _md5(base_stavel).hexdigest()[:6]
            coduol_jogo = f"terra_r{rodada}_{sufixo}"

        # Cadastra equipes
        for slug, nome, brasao in ((slug_h, nome_h, brasao_h), (slug_a, nome_a, brasao_a)):
            if slug not in self.equipes:
                self.equipes[slug] = Equipe(slug, nome, nome, slug, brasao, 'clube')

        grupos = getattr(self, '_grupos_times', {}) or {}
        grupo = grupos.get(slug_h) or grupos.get(slug_a) or 'Único'

        return Jogo(
            coduol_jogo=coduol_jogo,
            data=data,
            horario=horario,
            estadio=estadio,
            cidade=cidade,
            time1_coduol=slug_h,
            time2_coduol=slug_a,
            placar1=placar1,
            placar2=placar2,
            penalti1=None, penalti2=None,
            rodada=rodada, njogo=0, grupo=grupo, realizado=realizado
        )

    # ------------------------------------------------------------------ #
    # Zonas de qualificação (classificação via classes CSS)
    # ------------------------------------------------------------------ #
    def _processar_zonas(self, cod_fase):
        if not self._fetch_standings(cod_fase):
            return

        labels = {}
        if self._soup_stand:
            for li in self._soup_stand.select('ul.zones li[class*="zone-"]'):
                cls = [c for c in (li.get('class') or []) if c.startswith('zone-')]
                if not cls:
                    continue
                zcls = [c for c in cls if re.match(r'^zone-\d+$', c)]
                if not zcls:
                    continue
                zona_cls = zcls[0]
                span = li.find('span')
                if span:
                    labels[zona_cls] = span.get_text(strip=True)

            # Linhas da tabela → posições por zona
            ocupadas = {}   # zona_cls -> lista de posições
            for tr in self._soup_stand.find_all('tr', attrs={'data-idteam': True}):
                cls = tr.get('class') or []
                zona_cls = next((c for c in cls if re.match(r'^zone-\d+$', c)), None)
                pos_td = tr.find('td', class_=re.compile(r'(?:^|\s)position(?:\s|$)'))
                if not zona_cls or not pos_td:
                    continue
                try:
                    pos = int(pos_td.get_text(strip=True))
                except ValueError:
                    continue
                ocupadas.setdefault(zona_cls, []).append(pos)

            for zona_cls, posicoes in sorted(ocupadas.items()):
                pos_ini = min(posicoes)
                pos_fim = max(posicoes)
                nome = labels.get(zona_cls, zona_cls)
                self.zonas.append(ZonaInfo(nome, pos_ini, pos_fim, ''))


def get(codterra_id, temporada):
    return CampeonatoTerra(codterra_id, temporada)