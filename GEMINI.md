# Bola Nossa - Project Documentation

## Project Overview
**Bola Nossa** is a comprehensive Python system for scraping, managing, and publishing football (soccer) championship data. It uses **SofaScore** as its primary data source and **Terra** as a fallback. The system maintains a local SQLite database, performs machine learning predictions for match outcomes, and features a Static Site Generator (SSG) to produce a web interface, as well as multimedia content like images, audio, and video.

### Main Technologies
- **Language:** Python 3.7+
- **Database:** SQLite3
- **Data Processing:** `pandas`, `numpy`, `scikit-learn` (for ML predictions)
- **Web/Scraping:** `requests`, `BeautifulSoup4`
- **Publishing/UI:** `Jinja2` (Templating), `Pillow` (Images), `gTTS` (Text-to-Speech), `MoviePy` (Video), `Tkinter` (GUI Admin)
- **Frontend:** HTML/CSS (Static Site), PHP (Dynamic components in `php_json/`)

### Project Structure
- `bolanossa.py`: Main CLI orchestrator.
- `functions/`: Core modules for scraping, database management, and publishing.
- `bolanossa.db`: The primary SQLite database.
- `bolanossa_site/`: Target directory for the generated static website.
- `templates/`: Jinja2 templates for the site generation.
- `dados/` & `export/`: Data exports in JSON and CSV formats.
- `gui_admin.py`: Graphical interface for system administration.

---

## Building and Running

### Prerequisites
Install the required dependencies (note: there is no `requirements.txt` file, install manually):
```bash
pip install pandas numpy scikit-learn requests beautifulsoup4 jinja2 pillow gTTS moviepy openpyxl
```

### Critical Commands

#### Database Management
- **Full Rebuild:** `python bolanossa.py --init-db --force` (or run `rebuild.bat` on Windows).
- **Schema Update:** `python bolanossa.py --update-db`

#### Data Sync & Updates
- **Sync All Active Championships:** `python bolanossa.py --full-update`
- **Update Specific Championship:** `python bolanossa.py --update -c [NOME_CURTO] -t [ANO]`
- **Update with ML Training:** `python bolanossa.py --update --treinar-ml`
- **Auto-archive Old Seasons:** `python bolanossa.py --auto-archive`

#### Administration & GUI
- **Launch Admin GUI:** `python functions/gui_admin.py` or run `iniciar_gui.bat`.
- **Export JSON Data:** `python functions/exportador_json.py --tudo`

#### Adding a New Championship
Example for Premier League (using SofaScore):
```bash
python bolanossa.py --incluir --nomecurto PremierLeague --nome "Premier League" --genero masculino --tipo-campeonato clube -t 2026
python bolanossa.py --update-season -c PremierLeague -t 2026 --codsofascore 1
```

---

## Development Conventions

### Coding Standards
- **Logging:** Use standard prefixes: `[INFO]`, `[AVISO]`, `[ERRO]`.
- **Errors:** Direct critical errors to `stderr`: `print("[ERRO]", msg, file=sys.stderr)`.
- **Database:** Always use parameterized queries to prevent SQL injection: `cur.execute("SELECT ... WHERE id = ?", (id,))`.
- **Paths:** Use relative paths and `os.path.join` for cross-platform compatibility.

### Data Sources Priority
1. **SofaScore** (`functions/campeonatosofascore.py`)
2. **Terra** (`functions/campeonatoterra.py`)

### Site Generation
The publishing engine (`functions/publicador.py`) uses Jinja2 templates from the `templates/` folder and outputs the static site to `bolanossa_site/`. Assets like CSS should be managed in `bolanossa_site/assets/`.
