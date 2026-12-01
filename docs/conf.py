# Configuration file for the Sphinx documentation builder.
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.abspath('..'))

project = 'Bola Nossa'
copyright = f'{datetime.now().year}, André Arruda'
author = 'André Arruda'
release = '7.5.0'

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.napoleon',
    'sphinx.ext.viewcode',
    'sphinx.ext.autosectionlabel',
    'myst_parser',
]

templates_path = ['_templates']
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']
language = 'pt_BR'

html_theme = 'alabaster'
try:
    import furo  # noqa: F401
    html_theme = 'furo'
except Exception:
    pass
html_static_path = ['_static']

autodoc_member_order = 'bysource'
autodoc_typehints = 'description'
autosectionlabel_prefix_document = True

source_suffix = {
    '.rst': 'restructuredtext',
    '.md': 'markdown',
}
