import os

# Define o caminho da pasta de templates
path_templates = 'templates'

# Cria a pasta se não existir
if not os.path.exists(path_templates):
    os.makedirs(path_templates)
    print(f"Pasta '{path_templates}' criada.")

# --- 1. template_base.html (Estrutura comum a todas as páginas) ---
conteudo_base = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}Bola Nossa{% endblock %}</title>
    <link rel="stylesheet" href="{{ rel_path_to_root }}style.css">
    <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;700&display=swap" rel="stylesheet">
</head>
<body>
    <header>
        <div class="container">
            <h1><a href="{{ rel_path_to_root }}index.html">Bola Nossa ⚽</a></h1>
        </div>
    </header>

    <main class="container">
        {% block content %}{% endblock %}
    </main>

    <footer>
        <div class="container">
            <p>Gerado por Bola Nossa v6.0 (IA + Monte Carlo)</p>
        </div>
    </footer>
</body>
</html>
"""

# --- 2. template_index.html (Página Inicial com lista de campeonatos) ---
conteudo_index = """
{% extends "template_base.html" %}

{% block title %}Bola Nossa - Campeonatos{% endblock %}

{% block content %}
<section class="hero">
    <h2>Resumo dos Campeonatos</h2>
    <p>Acompanhe as projeções e estatísticas atualizadas.</p>
</section>

<div class="grid-campeonatos">
    {% for nome_camp, dados in campeonatos.items() %}
    <div class="card-camp">
        <h3>{{ nome_camp }}</h3>
        <ul class="lista-temporadas">
            {% for temp in dados.temporadas %}
            <li>
                <a href="campeonatos/{{ temp.id }}/index.html" class="btn-temporada {% if temp.arquivo %}arquivado{% endif %}">
                    {{ temp.ano }} {% if temp.arquivo %}(Arq){% endif %}
                </a>
            </li>
            {% endfor %}
        </ul>
    </div>
    {% endfor %}
</div>
{% endblock %}
"""

# --- 3. template_campeonato.html (Página detalhada do campeonato) ---
conteudo_campeonato = """
{% extends "template_base.html" %}

{% block title %}{{ nome_campeonato }} {{ temporada }} - Bola Nossa{% endblock %}

{% block content %}
<div class="breadcrumb">
    <a href="../../index.html">← Voltar ao Índice</a>
</div>

<header class="header-camp">
    <h2>{{ nome_campeonato }} <span class="badge-ano">{{ temporada }}</span></h2>
</header>

<div class="dashboard-completo">
    
    {% if imagens_geradas %}
    <section class="galeria-imagens">
        <h3>📸 Visão Geral (Imagens)</h3>
        <div class="grid-imagens">
            {% for img in imagens_geradas %}
                <div class="card-imagem">
                    <h4>{{ img.titulo }}</h4>
                    
                    {% if img.img_class %}
                        <div class="img-box">
                            <span>Classificação</span>
                            <img src="{{ img.img_class }}" alt="Classificação">
                        </div>
                    {% endif %}
                    
                    {% if img.img_jogos %}
                        <div class="img-box">
                            <span>Jogos</span>
                            <img src="{{ img.img_jogos }}" alt="Jogos">
                        </div>
                    {% endif %}

                    {% if img.img_batalha %}
                        <div class="img-box">
                            <span>Chaveamento (Batalha)</span>
                            <img src="{{ img.img_batalha }}" alt="Mata-Mata">
                        </div>
                    {% endif %}
                </div>
            {% endfor %}
        </div>
    </section>
    <hr>
    {% endif %}

    <section class="detalhes-texto">
        <h3>📂 Detalhes das Fases</h3>
        {% for fase in fases %}
            <details open>
                <summary class="fase-titulo">{{ fase.nome }} ({{ fase.tipo }})</summary>
                
                <div class="fase-content">
                    {% for g in fase.grupos_dados %}
                        <div class="grupo-container">
                            <h4>{{ g.nome_grupo }}</h4>
                            <table class="table-classificacao">
                                <thead><tr><th>#</th><th>Time</th><th>P</th><th>J</th><th>V</th></tr></thead>
                                <tbody>
                                {% for row in g.classificacao %}
                                    <tr>
                                        <td>{{ row.pos_camp }}</td>
                                        <td>{{ row.equipe_nome }}</td>
                                        <td><strong>{{ row.pts_ganhos }}</strong></td>
                                        <td>{{ row.jogos }}</td>
                                        <td>{{ row.vitorias }}</td>
                                    </tr>
                                {% endfor %}
                                </tbody>
                            </table>
                        </div>
                    {% endfor %}
                    
                    {% if fase.mata_mata_dados %}
                        <ul class="lista-jogos-mm">
                        {% for j in fase.mata_mata_dados %}
                            <li>{{ j.data }} | {{ j.mandante }} {{ j.placar_mandante }}x{{ j.placar_visitante }} {{ j.visitante }} ({{ j.chave }})</li>
                        {% endfor %}
                        </ul>
                    {% endif %}
                </div>
            </details>
        {% endfor %}
    </section>

</div>
{% endblock %}
"""



# Salvar os arquivos
arquivos = {
    'template_base.html': conteudo_base,
    'template_index.html': conteudo_index,
    'template_campeonato.html': conteudo_campeonato
}

for nome, conteudo in arquivos.items():
    caminho_completo = os.path.join(path_templates, nome)
    with open(caminho_completo, 'w', encoding='utf-8') as f:
        f.write(conteudo.strip())
    print(f"Arquivo criado: {caminho_completo}")

print("\n[SUCESSO] Templates criados. Agora pode rodar o comando --publicar --ssg novamente.")