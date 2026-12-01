Instalação
==========

Requisitos
----------

- Python 3.10+
- SQLite3 (incluído no Python)
- Dependências Python listadas em ``pyproject.toml``

Instalação a partir do código-fonte
-----------------------------------

.. code-block:: bash

   git clone https://github.com/kazzttor/bolanossa.git
   cd bolanossa
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # Linux/macOS: source .venv/bin/activate
   pip install -e .

Extras opcionais
----------------

.. code-block:: bash

   pip install -e ".[sofascore]"  # sofascore_wrapper + curl_cffi
   pip install -e ".[media]"      # gTTS + moviepy
   pip install -e ".[excel]"      # openpyxl
   pip install -e ".[docs]"       # Sphinx + furo + myst-parser
   pip install -e ".[dev]"        # pytest, ruff, build, twine

Banco de dados
--------------

O banco padrão é ``bolanossa.db`` no diretório de execução.

.. code-block:: bash

   python -m bolanossa --init-db      # cria schema em BD novo
   python -m bolanossa --update-db    # migra BD existente (add tables/cols)
