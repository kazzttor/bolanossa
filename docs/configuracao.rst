Configuração
============

O Bola Nossa usa caminhos relativos ao diretório de execução por padrão
(comportamento histórico). A configuração pode ser sobrescrita por variáveis
de ambiente ou por um arquivo ``bolanossa.toml``.

Arquivo TOML
------------

Copie ``config.example.toml`` para ``bolanossa.toml``:

.. code-block:: toml

   [database]
   file = "bolanossa.db"

   [paths]
   templates = "./templates"
   site_output = "./bolanossa_site"
   data_output = "./dados"
   assets = "./assets"
   fonts = "./fontes"

   [sofascore]
   enabled = true

   [terra]
   enabled = true

Variáveis de ambiente
---------------------

.. list-table::
   :header-rows: 1

   * - Variável
     - Padrão
     - Descrição
   * - ``BOLANOSSA_CONFIG``
     - ``bolanossa.toml``
     - Caminho do arquivo TOML
   * - ``BOLANOSSA_DATABASE_FILE``
     - ``bolanossa.db``
     - Banco SQLite
   * - ``BOLANOSSA_PATHS_TEMPLATES``
     - ``./templates``
     - Templates Jinja2
   * - ``BOLANOSSA_PATHS_SITE_OUTPUT``
     - ``./bolanossa_site``
     - Saída do site estático
   * - ``BOLANOSSA_PATHS_DATA_OUTPUT``
     - ``./dados``
     - Saída JSON
   * - ``BOLANOSSA_SOFASCORE_ENABLED``
     - ``true``
     - Habilita fonte SofaScore
   * - ``BOLANOSSA_TERRA_ENABLED``
     - ``true``
     - Habilita fallback Terra

Dois usos de TOML
-----------------

- **Runtime**: ``bolanossa.toml`` configura caminhos e fontes. É lido a partir do
  diretório de execução (ou ``BOLANOSSA_CONFIG``). Não commitar.
- **Dados de campeonato**: ``*.campeonato.toml`` exporta/importa campeonato,
  temporadas, fases, zonas e jogos. Veja :doc:`uso`.

Arquivos sensíveis
------------------

``bolanossa.toml``, ``.env`` e arquivos ``secrets.*`` estão no ``.gitignore``.
Não commite credenciais, tokens ou bancos com dados privados.
