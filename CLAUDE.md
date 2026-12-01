# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

"Bola Nossa" — a Python CLI system that scrapes football (soccer) championship data, stores it in SQLite (`bolanossa.db`, ~63 MB, committed in the working dir), enriches it with statistics + Monte Carlo + ML projections, and publishes it as a static site, social media images/audio/video, and JSON consumed by a PHP front-end.

Code, identifiers, docstrings and CLI output are in **Portuguese**. Match that when editing (`campeonato`, `temporada`, `fase`, `jogo`, `equipe`, `rodada`, `estats`).

Not a git repository. No tests, no `requirements.txt`, no packaging — everything runs as scripts from the repo root.

## Commands

All commands must be run **from the repo root** — `DB_FILE = 'bolanossa.db'` and the `templates/`, `dados/`, `bolanossa_site/` paths are all relative.

```bash
# Schema
python bolanossa.py --update-db              # add missing tables/columns (safe migration)
python bolanossa.py --init-db                # create tables in a fresh DB

# Sync (extract -> persist -> enrich). Enrichment always runs; ML training does not unless asked.
python bolanossa.py --update                       # all seasons with arquivo=0
python bolanossa.py --update -c Brasileirão -t 2026 # one season (-f to limit to one fase)
python bolanossa.py --update --treinar-ml          # sync + retrain ML per fase
python bolanossa.py --update -c X -t Y --manual     # interactive prompt for pending scores
python bolanossa.py --full-update                  # every season, including archived

# Recompute without re-scraping
python bolanossa.py --calcular-ia -c X -t Y -f COD_FASE   # one fase
python bolanossa.py --treinar-ml                          # retrain all fases
python bolanossa.py --recalculate-all                     # whole history (very slow)

# Configure a season's data source (see "Data sources" below)
python bolanossa.py --update-season -c Brasileirão -t 2026 --codsofascore 325
python bolanossa.py --probe-sofascore --search premier      # discover tournament IDs

# Publish
python bolanossa.py --publicar --ssg                        # static site -> ./bolanossa_site
python bolanossa.py --publicar -c X -t Y --formatos imagem texto   # media for current rodada
python functions/exportador_json.py --tudo                  # JSON -> dados/ (feeds php_json/)

# CSV round-trip for manual score editing
python functions/modolote.py --gerar-lote -c X -t 2026 -f export/x.csv
python functions/modolote.py --carregar-lote -f export/x.csv -c X -t 2026

# Team maintenance
python bolanossa.py --atualizar-equipe Flamengo --estado SP
python bolanossa.py --merge-equipe "Nome Ruim" --para "Nome Bom"
python bolanossa.py --cleanup-equipes        # drop orphan teams
python bolanossa.py --auto-archive           # archive seasons older than current year

rebuild.bat                                   # init-db + full-update + auto-archive + treinar-ml
```

`-c` matches `campeonatos.nomecurto` **or** `nome`; the stored `nomecurto` values carry accents (`Brasileirão`, `Alemão`, `Liga dos Campeões`). `-f` is a *source* fase code (`coduol_fase`), not the internal `idfase`.

Dependencies are installed ad hoc: `pandas numpy scikit-learn requests beautifulsoup4 jinja2 pillow gtts moviepy openpyxl`. Optional imports degrade gracefully with an `AVISO` and disable the corresponding feature.

## Architecture

`bolanossa.py` (~1.9k lines) is a single-file orchestrator: argparse groups → a big if/elif router in `main()` → helper functions. Everything else lives in `functions/`, imported flat via `sys.path.insert` (so `import enriquecimento`, never `from functions import ...`).

The pipeline is a chain of four stages, each writing to its own tables:

1. **Extract** — `functions/campeonatosofascore.py` (primary) or `functions/campeonatoterra.py` (fallback).
2. **Persist** — `sincronizar_temporada` → `sincronizar_fase` in `bolanossa.py`; upserts `equipes`, `fases`, `jogos`, `fase_zonas`. Updates are non-destructive: rows flagged `manual='S'` are protected from being overwritten by scraped values.
3. **Enrich** — `functions/enriquecimento.py::enriquecer_fase_completa`, called at the end of every `sincronizar_fase`. Order: mata-mata organization → `estats` per grupo/rodada → Monte Carlo (`ia_preditor.gerar_alvos_monte_carlo` → `projecoes_mc`) → ML (`ia_preditor.treinar_e_prever_fase`). The final write to `projecoes_ia` is **hybrid**: ML output for past rodadas, Monte Carlo (or the mathematical projection as fallback) for the current rodada.
4. **Publish** — `functions/publicador.py` (~1.9k lines) for HTML/SSG via Jinja2 (`templates/`) and images via Pillow; `functions/exportador_json.py` for the JSON tree under `dados/`.

### Extractor contract

Any new data source must expose the same duck-typed interface, because `sincronizar_fase` is written against it:

- `get_fases_disponiveis()` → `{cod_fase: {'nome': ...}}`
- `processar_dados(cod_fase)` → bool, and populates `self.equipes`, `self.zonas`, `self.tipo_fase`, `self.rodada_info`
- `get_jogos(cod_fase)` → list of `Jogo` namedtuples

`Equipe`, `Jogo`, `RodadaInfo`, `ZonaInfo` namedtuples are redefined identically in each extractor module. Their fields keep legacy `coduol*` names (`coduol_jogo`, `time1_coduol`) even though UOL support was removed — treat them as "source-specific ID", whatever the source.

### Data sources

Per-season, resolved in `sincronizar_temporada`: `temporadas.codsofascore` → SofaScore, else `temporadas.codterra` → Terra, else the season is skipped. UOL and TheSportsDB are fully removed from code and `criar_schema.py` (existing DBs keep the old columns since migration only adds).

### Database

Schema is declared as a dict in `functions/criar_schema.py` (`SCHEMA_VERSION = "7.4.0"`); migration only ever *adds* missing tables and columns. Core tables: `campeonatos` → `temporadas` → `fases` → `jogos`/`estats`, plus `equipes`, `de_para_equipes` (team alias remapping), `fase_zonas` (promotion/relegation cut lines), and the projection tables `projecoes_mc`, `projecoes_ia`, `projecoes_faixa`.

`estats` is per (fase, rodada, equipe, jogo) — ~340k rows for ~62k games; queries against it should always filter on `idfase` and `rodada` (indexed).

### Publishing targets

- `bolanossa_site/` — generated static site, one directory per championship slug (`brasileirao/2026/index.html`).
- `dados/indice.json` + `dados/campeonatos/{slug}/temporadas/{ano}/fase_{idfase}.json` — output of `exportador_json.py`.
- `php_json/` — PHP front-end that reads those JSON files (deployable target). `php/` is the older variant that queried SQLite directly.

## Known drift — verify before trusting

The repo has accumulated inconsistencies from repeated refactors. Confirm against the code rather than the docs:

- **`--incluir` requires `--nomecurto`.** UOL/TheSportsDB support was removed, so the old `--coduol-camp`/`--codthesportsdb` arguments don't exist. The router guard now checks `args.nomecurto`.
- **UOL/TheSportsDB modules are removed.** `campeonatouol.py` and `campeonatothesportsdb.py` are deleted; `--probe-uol`, `--set-coduol`, the dead probe functions, and the `campeonatos.coduol`/`codthesportsdb`/`temporadas.codthesportsdb` schema columns were dropped. The `coduol*` namedtuple/column names on live tables (`equipes.coduol`, `jogos.coduol_jogo`, `fases.coduol_fase`) and `--fase-coduol` survive as legacy identifiers.
- **The live DB is ahead of `criar_schema.py`.** `campeonatos.slug`, `fases.ida_e_volta`, `fases.elimina_jogo_volta`, `jogos.jogo_volta` and the whole `campeonato_ibn` table exist in `bolanossa.db` and are read by `mata_mata.py`, `calculo_ibn.py`, `exportador_json.py` and `php_json/campeonato.php`, but are absent from `SCHEMA`. A DB built from scratch will be missing them. Add them to `SCHEMA` if you touch that file.
- **`--init-db --force` does not recreate anything** despite its help text — `criar_schema` has no DROP/delete path, so it only creates missing tables and stamps the version. `rebuild.bat`'s "reconstruir a base" step is a no-op on an existing DB.
- **`SCHEMA['temporadas']`** declares the column as `idcmponato` while its own FK/UNIQUE constraints reference `idcampeonato` (the live DB has the correct name).
- **The SofaScore availability gate is wrong.** `bolanossa.py` sets `PYSOFASCORE_DISPONIVEL` by importing `sofascore_api`, but `campeonatosofascore.py` actually needs `sofascore_wrapper` + `curl_cffi`. Neither `sofascore_api` nor `sofascore_wrapper` is currently installed, so all SofaScore syncing is disabled in this environment and every season falls through to Terra (and is skipped, since no `codterra` is set).
- **GUI launchers are broken.** `iniciar_gui.bat`/`.sh` run `python gui_admin.py` from the root, but the file is at `functions/gui_admin.py`; inside it, subprocesses call `bolanossa2.py` and `modolote.py` at the root — neither path exists. `GUI_README.md`/`GUI_RESUMO.md` describe that pre-move layout.

## Conventions

- Output prefixes `[INFO]`, `[AVISO]`, `[ERRO]`; errors to `stderr`. Long-running loops print progress rather than logging.
- Always parameterized SQL (`cur.execute(sql, (a, b))`).
- Per-fase work is wrapped in try/except with `conex.rollback()` so one bad fase doesn't abort a batch run; commits happen per fase/season, not per row.
- Dates are stored ISO (`YYYY-MM-DD`) and converted from `DD/MM/YYYY` at every boundary (`converter_data_iso` is duplicated in `bolanossa.py` and `modolote.py`); CSVs use `;` and UTF-8.
- `bkp/` holds superseded copies of modules (`enriquecimento2.py`, `criar_schema2.py`, …). Read them for history if needed, never import from them.

## Gemini CLI config detected

There is a `GEMINI.md` in this repo. If you want its instructions (plus any MCP servers, commands, subagents or skills from a Gemini CLI setup) imported into Claude Code, reply `/import` to scan and list what's importable, then `/import --yes=<digest>` (the scan output names the digest) to apply the user-level items. If `/import` isn't available on this surface, run `claude import` from a terminal instead.
