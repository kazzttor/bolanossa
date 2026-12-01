Uso
===

CLI
---

O ponto de entrada é o módulo ``bolanossa``:

.. code-block:: bash

   python -m bolanossa --help
   bolanossa --help              # se instalado via pip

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
