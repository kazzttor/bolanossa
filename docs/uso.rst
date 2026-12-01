Uso
===

CLI
---

O ponto de entrada é o módulo ``bolanossa``:

.. code-block:: bash

   python -m bolanossa --help
   bolanossa --help              # se instalado via pip

Adicionar campeonato / temporada
--------------------------------

.. code-block:: bash

   # Criar campeonato + temporada
   python -m bolanossa --incluir --nomecurto MeuCamp --nome "Meu Campeonato" -t 2026 --genero masculino --tipo-campeonato clube

   # Incluir intervalo de temporadas
   python -m bolanossa --incluir --nomecurto MeuCamp --ano-inicio 2020 --ano-fim 2026

   # Atualizar metadados
   python -m bolanossa --update-championship -c MeuCamp --nome "Nome Completo"
   python -m bolanossa --update-season -c MeuCamp -t 2026 --codsofascore 325
   python -m bolanossa --update-season -c MeuCamp -t 2026 --set-codterra 1456

Inserção manual
---------------

.. code-block:: bash

   # Modo interativo: lista jogos pendentes/manuais e permite digitar placar
   python -m bolanossa --update -c MeuCamp -t 2026 --manual

   # Exportar jogos para CSV, editar e reimportar (batchupdate legado)
   python -m bolanossa --batchupdate -c MeuCamp -t 2026
   python -m bolanossa --batchupdate -c MeuCamp -t 2026 --batchfile lote_MeuCamp_2026.csv

No modo manual, jogos com ``manual='S'`` ficam protegidos contra sobrescrita pelo scraper.
Ao importar CSV/TOML, use ``manual=S``/``manual=true`` para marcar um jogo como manual.

Importação / exportação (TOML, CSV, Excel)
------------------------------------------

O TOML de configuração do runtime é ``bolanossa.toml`` (veja :doc:`configuracao`).
Para trocar dados de campeonato, use ``*.campeonato.toml``.

.. code-block:: bash

   # Exportar configuração do campeonato (add --incluir-jogos para incluir jogos)
   python -m bolanossa --exportar-campeonato meu-camp.toml -c MeuCamp -t 2026 --incluir-jogos

   # Importar campeonato/temporadas/fases/zonas/jogos
   python -m bolanossa --importar-campeonato meu-camp.toml

   # Exportar/importar jogos em CSV ou Excel (.xlsx)
   python -m bolanossa --exportar-jogos jogos.csv -c MeuCamp -t 2026
   python -m bolanossa --importar-jogos jogos.csv -c MeuCamp -t 2026
   python -m bolanossa --importar-jogos jogos.xlsx -c MeuCamp -t 2026

Formato TOML de campeonato (v1):

.. code-block:: toml

   [bolanossa]
   formato = "campeonato"
   versao = 1

   [campeonato]
   nome = "Meu Campeonato"
   nomecurto = "MeuCamp"
   tipo_campeonato = "clube"
   genero = "masculino"

   [[temporadas]]
   ano = 2026
   codterra = "1456"

     [[temporadas.fases]]
     coduol_fase = "fase_unica"
     nomefase = "Fase Única"
     tipo_fase = "pontos_corridos"
     rodadas = 38

       [[temporadas.fases.zonas]]
       nome_zona = "Libertadores"
       pos_inicio = 1
       pos_fim = 4

       [[temporadas.fases.jogos]]
       rodada = 1
       data = "2026-03-01"
       hora = "16:00"
       mandante = "Time A"
       visitante = "Time B"
       gol_mandante = 2
       gol_visitante = 1
       realizado = true
       manual = "S"

Sincronização
-------------

.. code-block:: bash

   # Todas as temporadas ativas (arquivo=0)
   python -m bolanossa --update

   # Uma temporada
   python -m bolanossa --update -c Brasileirão -t 2026

   # Uma fase (coduol_fase, não idfase interno)
   python -m bolanossa --update -c Brasileirão -t 2026 -f fase_unica

   # Com retreino de ML
   python -m bolanossa --update -c Brasileirão -t 2026 --treinar-ml

Recalcular IA / estatísticas
----------------------------

.. code-block:: bash

   python -m bolanossa --calcular-ia -c Brasileirão -t 2026 -f fase_unica
   python -m bolanossa --treinar-ml
   python -m bolanossa --recalculate-all   # lento

Publicação
----------

.. code-block:: bash

   python -m bolanossa --publicar --ssg
   python -m bolanossa --publicar -c Brasileirão -t 2026 --formatos imagem texto
   python functions/exportador_json.py --tudo

Uso como biblioteca
-------------------

.. code-block:: python

   import bolanossa
   print(bolanossa.__version__)

   # CLI programática
   from bolanossa import main

   # Módulos internos
   from bolanossa import criar_schema, exportador_json

Compatibilidade legada
----------------------

.. code-block:: bash

   python bolanossa.py --update -c Brasileirão -t 2026
   python functions/exportador_json.py --tudo
