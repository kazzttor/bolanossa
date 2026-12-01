Publicação
==========

Site estático
-------------

.. code-block:: bash

   python -m bolanossa --publicar --ssg
   python -m bolanossa --publicar --ssg --site-dir ./bolanossa_site

Gera HTML em ``bolanossa_site/`` usando templates Jinja2.

JSON para PHP
-------------

.. code-block:: bash

   python functions/exportador_json.py --tudo

Gera:

- ``dados/indice.json``
- ``dados/campeonatos/{slug}/temporadas/{ano}/fase_{idfase}.json``

O front-end ``php_json/`` consome esses arquivos.

Read the Docs
-------------

O projeto inclui configuração Read the Docs em ``.readthedocs.yaml``.

Para build local:

.. code-block:: bash

   pip install -e ".[docs]"
   sphinx-build -b html docs docs/_build/html

PyPI
----

.. code-block:: bash

   pip install -e ".[dev]"
   python -m build
   twine check dist/*
   twine upload dist/*
