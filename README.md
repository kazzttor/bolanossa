# Bola Nossa

Bola Nossa é uma ferramenta em Python para coletar, armazenar, enriquecer e publicar dados de campeonatos de futebol.

O pipeline principal:

1. **Extrai** jogos/classificação (SofaScore primário, Terra fallback).
2. **Persiste** em SQLite (`bolanossa.db`).
3. **Enriquece** com estatísticas, Monte Carlo e projeções ML.
4. **Publica** site estático, JSON para front-end PHP e artefatos de mídia.

> **Idioma:** código, identificadores e saída CLI estão em português.

## Instalação

### A partir do código-fonte

```bash
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate
pip install -e .
```

Dependências opcionais:

```bash
pip install -e ".[sofascore]"  # SofaScore (sofascore_wrapper + curl_cffi)
pip install -e ".[media]"      # gTTS + moviepy
pip install -e ".[excel]"      # openpyxl
pip install -e ".[docs]"       # Sphinx/readthedocs
```

## Uso rápido

```bash
# Schema
python -m bolanossa --init-db
python -m bolanossa --update-db

# Adicionar campeonato/temporada
python -m bolanossa --incluir --nomecurto MeuCamp --nome "Meu Campeonato" -t 2026 --genero masculino --tipo-campeonato clube

# Inserção manual / lote
python -m bolanossa --update -c MeuCamp -t 2026 --manual
python -m bolanossa --batchupdate -c MeuCamp -t 2026                    # gera CSV
python -m bolanossa --batchupdate -c MeuCamp -t 2026 --batchfile lote.csv

# Importar/exportar configuração e dados
python -m bolanossa --exportar-campeonato meu-camp.toml -c MeuCamp -t 2026 --incluir-jogos
python -m bolanossa --importar-campeonato meu-camp.toml
python -m bolanossa --exportar-jogos jogos.csv -c MeuCamp -t 2026
python -m bolanossa --importar-jogos jogos.xlsx -c MeuCamp -t 2026

# Sincronizar temporada (scraping)
python -m bolanossa --update -c Brasileirão -t 2026

# Recalcular IA sem re-scraping
python -m bolanossa --calcular-ia -c Brasileirão -t 2026 -f fase_unica

# Publicar
python -m bolanossa --publicar --ssg
python functions/exportador_json.py --tudo

# Uso como biblioteca
python -c "import bolanossa; print(bolanossa.__version__)"
```

Compatibilidade legada: `python bolanossa.py ...` continua funcionando via wrapper.

## Configuração

Copie `config.example.toml` para `bolanossa.toml` (ignorado pelo git) ou use variáveis de ambiente:

| Variável | Padrão | Descrição |
|---|---:|---|
| `BOLANOSSA_DATABASE_FILE` | `bolanossa.db` | Caminho do SQLite |
| `BOLANOSSA_PATHS_TEMPLATES` | `./templates` | Templates Jinja2 |
| `BOLANOSSA_PATHS_SITE_OUTPUT` | `./bolanossa_site` | Saída do site estático |
| `BOLANOSSA_PATHS_DATA_OUTPUT` | `./dados` | Saída JSON |
| `BOLANOSSA_SOFASCORE_ENABLED` | `true` | Habilita SofaScore |
| `BOLANOSSA_TERRA_ENABLED` | `true` | Habilita fallback Terra |
| `BOLANOSSA_CONFIG` | `bolanossa.toml` | Arquivo de config TOML |

Veja também `config.example.toml`.

### Dois usos de TOML

- **`bolanossa.toml`**: configuração de runtime (paths, fontes). Não commitar.
- **`*.campeonato.toml`**: pacote de dados de campeonato (campeonato/temporadas/fases/zonas/jogos) para importar/exportar.

## Estrutura

```text
bolanossa/                 # pacote Python (publicável no PyPI)
  cli.py                   # orquestrador / argparse
  config.py                # configuração central
  enriquecimento.py        # estats + MC + ML
  publicador.py            # HTML/SSG/imagens
  exportador_json.py       # JSON para php_json/
  ...
functions/                 # shims de compatibilidade (legado)
templates/                 # templates Jinja2
docs/                      # documentação Read the Docs (Sphinx)
php_json/                  # front-end PHP que consome dados/
```

## Documentação

A documentação completa está em `docs/` e pode ser publicada no Read the Docs:

```bash
pip install -e ".[docs]"
cd docs
make html   # ou: sphinx-build -b html . _build/html
```

## Aviso legal / Disclaimer (Terra)

Este projeto pode coletar dados publicamente acessíveis de páginas/feeds do portal **Terra** para fins de organização, análise estatística e visualização pessoal/educacional.

- O Bola Nossa **não é afiliado, endossado ou mantido** pelo Terra ou por seus parceiros.
- Marcas, nomes de campeonatos, escudos e conteúdos originais pertencem aos seus respectivos donos.
- Os dados obtidos podem estar sujeitos a termos de uso, direitos autorais e políticas do provedor. **Você é responsável** por garantir que seu uso esteja em conformidade com as leis aplicáveis e com os termos do provedor.
- Não utilize este projeto para redistribuição comercial não autorizada de conteúdos de terceiros.
- Os autores não fornecem garantia sobre disponibilidade, exatidão ou continuidade das fontes externas.

## Licença

[MIT](LICENSE) © 2026 André Arruda.
