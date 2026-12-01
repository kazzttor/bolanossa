Arquitetura
===========

Pipeline
--------

O Bola Nossa opera em quatro estágios:

1. **Extract** — ``campeonatosofascore.py`` (primário) ou ``campeonatoterra.py`` (fallback).
2. **Persist** — ``sincronizar_temporada`` / ``sincronizar_fase`` em ``cli.py``; upsert em
   ``equipes``, ``fases``, ``jogos``, ``fase_zonas``. Linhas com ``manual='S'`` são protegidas.
3. **Enrich** — ``enriquecimento.enriquecer_fase_completa``: mata-mata, ``estats``,
   Monte Carlo, ML. Escrita final em ``projecoes_ia`` é híbrida (ML para rodadas passadas,
   MC para a rodada atual).
4. **Publish** — ``publicador.py`` (HTML/Jinja2/Pillow) e ``exportador_json.py`` (JSON).

Contrato de extrator
--------------------

Um extrator deve expor:

- ``get_fases_disponiveis() -> {cod_fase: {'nome': ...}}``
- ``processar_dados(cod_fase) -> bool`` (popula ``equipes``, ``zonas``, ``tipo_fase``)
- ``get_jogos(cod_fase) -> list[Jogo]``

Os namedtuples ``Equipe``, ``Jogo``, ``RodadaInfo``, ``ZonaInfo`` usam nomes legados
``coduol*`` como identificadores específicos da fonte.

Banco de dados
--------------

Schema declarado em ``bolanossa/criar_schema.py`` (``SCHEMA_VERSION``).
Migração é aditiva (apenas cria tabelas/colunas faltantes).

Tabelas centrais: ``campeonatos``, ``temporadas``, ``fases``, ``jogos``, ``equipes``,
``estats``, ``fase_zonas``, ``projecoes_mc``, ``projecoes_ia``, ``projecoes_faixa``.

Layout do pacote
----------------

- ``bolanossa/`` — pacote instalável (PyPI).
- ``functions/`` — shims de compatibilidade para scripts legados.
- ``templates/`` — templates Jinja2 usados pelo publicador.
- ``docs/`` — documentação Sphinx/Read the Docs.
