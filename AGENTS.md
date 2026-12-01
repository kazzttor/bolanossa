# AGENTS.md

## What this is

Python CLI system that scrapes football championship data, stores it in SQLite (`bolanossa.db`), enriches with stats/Monte Carlo/ML projections, and publishes as a static site, media files, and JSON for a PHP front-end.

Not a git repo. No tests, no `requirements.txt`, no packaging. Everything runs as scripts from the repo root.

Code, identifiers, and CLI output are in **Portuguese**. Match when editing: `campeonato`, `temporada`, `fase`, `jogo`, `equipe`, `rodada`, `estats`.

## Critical Commands

All commands from repo root. `DB_FILE = 'bolanossa.db'` and all paths are relative.

```bash
# Schema
python bolanossa.py --update-db              # safe migration (add missing tables/columns)
python bolanossa.py --init-db                # create tables in fresh DB

# Sync (extract -> persist -> enrich). Enrichment always runs; ML only with --treinar-ml.
python bolanossa.py --update                       # all seasons with arquivo=0
python bolanossa.py --update -c Brasileirão -t 2026 # one season
python bolanossa.py --update -c X -t Y -f COD_FASE  # one fase (-f = coduol_fase, not idfase)
python bolanossa.py --update --treinar-ml          # sync + retrain ML
python bolanossa.py --update -c X -t Y --manual    # interactive prompt for pending scores
python bolanossa.py --full-update                  # every season, including archived

# Recompute without re-scraping
python bolanossa.py --calcular-ia -c X -t Y -f COD_FASE
python bolanossa.py --treinar-ml
python bolanossa.py --recalculate-all              # very slow

# Data source config
python bolanossa.py --update-season -c X -t Y --codsofascore 325
python bolanossa.py --probe-sofascore --search premier
python bolanossa.py --probe-terra --search brasileir        # by name (crawls Terra hub pages)
python bolanossa.py --probe-terra --url https://www.terra.com.br/esportes/futebol/copa-do-brasil/  # direct page
python bolanossa.py --probe-terra                          # AUTO: resolves codterra for ALL DB championships (latest season)

# Publish
python bolanossa.py --publicar --ssg                        # static site -> bolanossa_site/
python bolanossa.py --publicar -c X -t Y --formatos imagem texto
python functions/exportador_json.py --tudo                  # JSON -> dados/ (feeds php_json/)

# CSV round-trip for manual score editing
python functions/modolote.py --gerar-lote -c X -t 2026 -f export/x.csv
python functions/modolote.py --carregar-lote -f export/x.csv -c X -t 2026

# Team maintenance
python bolanossa.py --atualizar-equipe Flamengo --estado SP
python bolanossa.py --merge-equipe "Nome Ruim" --para "Nome Bom"
python bolanossa.py --cleanup-equipes
python bolanossa.py --auto-archive

# Tiebreakers (per campeonato ou por fase; v7.5.0)
python bolanossa.py --listar-desempate                         # todos os campeonatos
python bolanossa.py --listar-desempate -c Brasileirão -t 2026 -f fase_unica
python bolanossa.py --set-desempate -c Brasileirão --criterios "vitorias,saldo_gols,gols_pro,confronto_direto"
python bolanossa.py --set-desempate -c Inglês -t 2027 -f fase_unica --criterios herdar  # remove override da fase
python bolanossa.py --calcular-ia -c Brasileirão -t 2026 -f fase_unica  # aplica ao MC

rebuild.bat   # init-db + full-update + auto-archive + treinar-ml
```

`-c` matches `campeonatos.nomecurto` or `nome` — stored values carry accents (`Brasileirão`, `Alemão`).

## Dependencies

Installed ad hoc (no requirements.txt): `pandas numpy scikit-learn requests beautifulsoup4 jinja2 pillow gtts moviepy openpyxl`. Optional imports degrade gracefully with `[AVISO]`.

## Architecture

`bolanossa.py` (~1.9k lines) — single-file orchestrator: argparse → `main()` if/elif router. Everything else in `functions/`, imported flat via `sys.path.insert` (so `import enriquecimento`, never `from functions import ...`).

Pipeline (four stages, each writing its own tables):
1. **Extract** — `campeonatosofascore.py` (primary) or `campeonatoterra.py` (fallback)
2. **Persist** — `sincronizar_temporada` → `sincronizar_fase` in `bolanossa.py`; upserts `equipes`, `fases`, `jogos`, `fase_zonas`. Rows with `manual='S'` are protected from overwrite.
3. **Enrich** — `enriquecimento.py::enriquecer_fase_completa` at end of every `sincronizar_fase`. Order: mata-mata → `estats` → Monte Carlo → ML. Final write to `projecoes_ia` is hybrid: ML for past rodadas, Monte Carlo for current.
4. **Publish** — `publicador.py` (~1.9k lines) for HTML/Jinja2/Pillow; `exportador_json.py` for JSON tree under `dados/`.

### Extractor contract

Any data source must expose: `get_fases_disponiveis()`, `processar_dados(cod_fase)`, `get_jogos(cod_fase)`. Returns `Equipe`, `Jogo`, `RodadaInfo`, `ZonaInfo` namedtuples with legacy `coduol*` field names (treat as "source-specific ID").

**Terra (`campeonatoterra.py`)** — feeds `ms-standings-games-light` (jogos) and `ms-standings-light` (tabela) from `p1.trrsf.com`. Fase única de pontos corridos tem `hash` vazio → `coduol_fase = 'fase_unica'`; fases com código usam `fase-XXXX`. Jogos só têm ID numérico quando realizados (link `/ao-vivo/`); futuros recebem `terra_r{rodada}_{md5[:6]}`. Sem vínculo de código nos jogos → `sincronizar_fase` usa fingerprint: (1) `coduol_jogo`, (2) `data+mandante+visitante`, (3) `rodada+mandante+visitante` (rodada atualizada até 38 mesmo com data divergente). Zonas saem das classes `zone-N` da tabela. `_reconciliar_zonas` (`bolanossa.py`) remove após cada sync zonas órfãs com `rodada_fim_vigencia=0` cujo nome não veio do extrator (evita acúmulo quando o feed renomeia/subdivide zonas); zonas com vigência fixa (`rodada_fim_vigencia>0`) são preservadas.

### Database

Schema in `functions/criar_schema.py` (`SCHEMA_VERSION = "7.5.0"`). Core tables: `campeonatos` → `temporadas` → `fases` → `jogos`/`estats`, plus `equipes`, `de_para_equipes`, `fase_zonas`, `projecoes_mc`, `projecoes_ia`, `projecoes_faixa`.

`estats` is per (fase, rodada, equipe, jogo) — ~340k rows. Always filter on `idfase` and `rodada` (indexed).

## Conventions

- Output: `[INFO]`, `[AVISO]`, `[ERRO]`; errors to `stderr`
- Parameterized SQL always: `cur.execute(sql, (a, b))`
- Per-fase try/except with `conex.rollback()` — one bad fase doesn't abort batch
- Commits per fase/season, not per row
- Dates stored ISO (`YYYY-MM-DD`), converted from `DD/MM/YYYY` at boundary
- CSVs: `;` delimiter, UTF-8
- `bkp/` = superseded module copies — read for history, never import

## Known Drift — Verify Before Trusting

- **`--incluir` now requires `--nomecurto`** (UOL/TheSportsDB removed; the old `--coduol-camp`/`--codthesportsdb` args don't exist). Example: `python bolanossa.py --incluir --nomecurto PremierLeague --nome "Premier League" -t 2026 --genero masculino --tipo-campeonato clube`.
- **UOL/TheSportsDB are fully removed.** Modules, `--probe-uol`, `--set-coduol`, `campeonatos.coduol`/`codthesportsdb`, and `temporadas.codthesportsdb` are gone from code and `SCHEMA`. Existing DBs keep the columns (migration only adds). Legacy `coduol*` field names (`coduol_fase`, `coduol_jogo`, `equipes.coduol`) remain as source-specific IDs.
- **`--probe-terra` is restricted to the latest item.** The Terra site has no searchable API (its Buscador is client-side Google CSE). The probe crawls Terra hub pages (`HUB_TERRA`) to build a league catalog, resolves the page URL, and reads `idChampionship` from the page's `/tabela/` HTML (`data-idchampionship` / `idChampionship=`). It returns only the current/most-recent season ID. `--url` accepts a championship page URL directly. **Auto mode** (`--probe-terra` with no `--search`/`--url`) iterates DB championships: `MAPA_ESPECIAL_TERRA` is authoritative (nomecurto → URL, `None` = no Terra page, e.g. Copa do Mundo/Série C), hub crawl is only a fallback; it writes `codterra` on the latest season and clears it on blocked championships.

- **`codterra` is PER-SEASON, not per-league — and Terra freezes pages.** A given `idChampionship` serves data for the season it was captured with; when a league page isn't updated by Terra for the new season, the same id keeps (or reverts to) an old season. Verified 2026/27: Inglês (1462), Espanhol (1463), UCL (1465) served current data; Alemão (1268) → 2016/17, Francês (1401) → 2023/24, Italiano (1266) → 2016/17 (pages frozen, standings show extinct clubs). Always validate dates of the fetched feed (`min/max j.data`) before trusting `--update`. When Terra has no new-season id yet, keep the temporada with an empty `fase_unica` phase (publisher renders it fine) and re-run `--update` later — it will match by `coduol_fase='fase_unica'` and fill it in. `--probe-terra` sets `codterra` on the latest DB season only, so rolling into a new year must re-probe rather than copy the old id.

- **`--init-db --force` doesn't recreate** — `criar_schema` has no DROP path; it only creates missing tables and stamps version. `rebuild.bat` is a no-op on existing DB.
- **Live DB vs `criar_schema.py`.** As of v7.5.0 the schema includes `campeonatos.slug`, `campeonatos.criterios_desempate`, `fases.ida_e_volta`, `fases.elimina_jogo_volta`, `fases.criterios_desempate` and `jogos.jogo_volta`. The legacy `campeonato_ibn` table still exists only in the live DB (not in `SCHEMA`); a fresh build misses it, but no active code uses it.
- **SofaScore availability gate is wrong.** `bolanossa.py` imports `sofascore_api`, but `campeonatosofascore.py` needs `sofascore_wrapper` + `curl_cffi`. If neither is installed, SofaScore is disabled and seasons fall through to Terra.
- **Terra team matching is by NAME, not `coduol`.** `_get_ou_criar_equipe` (in `bolanossa.py`) gets `idfase` from the caller; when `equipes.coduol` isn't found it falls back to name matching against the teams already used in that `idfase`, boosted so that favoritas (teams in the phase) accept partial token matches (Jaccard ≥ 25) while non-favoritas need ≥ 60; exact normalized-name matches score highest and `_uol` legacy rows are penalized so canonical entries win (e.g. `Atlético-MG`/`Bragantino` resolve to canonical rows, not the `_uol` clones). Migrates `coduol` when found (length-safe).
- **GUI launchers broken.** `iniciar_gui.bat` runs `python gui_admin.py` from root, but it's at `functions/gui_admin.py`. Inside, subprocesses reference `bolanossa2.py` and `modolote.py` at root — neither exists.
- **Tiebreakers are configurable (v7.5.0).** `functions/criterios_desempate.py` resolves `fases.criterios_desempate` → `campeonatos.criterios_desempate` → `PRESETS_POR_SLUG` → país. The MC comparator (`ia_preditor._posicoes_finais_mc`) applies that list; `pontos` is always first and `ordem_tabela` is the deterministic fallback for the sort. Cards/cartões are not in the DB, so those criteria are ignored with a warning. Changing config requires `--calcular-ia` (or `--update`) to take effect; previously stored `projecoes_*` keep the old criteria until recalculated. The old typo `idcmponato` in `SCHEMA['temporadas']` was fixed to `idcampeonato`; existing DBs keep a harmless extra column.

## Publishing Targets

- `bolanossa_site/` — static site, one dir per championship slug
- `dados/indice.json` + `dados/campeonatos/{slug}/temporadas/{ano}/fase_{idfase}.json`
- `php_json/` — PHP front-end consuming the JSON files
- `php/` — older variant that queried SQLite directly (legacy)
