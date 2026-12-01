<?php
// index.php - Versão JSON
$dados_dir = 'dados/';
$indice_file = $dados_dir . 'indice.json';

function formatarAnoTemporada($ano, $tipotemp) {
    if ($tipotemp === 'bienal') {
        $ano_anterior = $ano - 1;
        return substr($ano_anterior, -2) . "/" . substr($ano, -2);
    }
    return $ano;
}

try {
    if (!file_exists($indice_file)) throw new Exception("Arquivo de índice não encontrado.");
    
    $json = file_get_contents($indice_file);
    $indice = json_decode($json, true);
    
    if (json_last_error() !== JSON_ERROR_NONE) {
        throw new Exception("Erro ao ler JSON: " . json_last_error_msg());
    }
    
    $campeonatos = [];
    $current_year = date('Y');
    
    foreach ($indice['campeonatos'] as $camp) {
        $nomecurto = $camp['nomecurto'];
        
        $campeonatos[$nomecurto] = [
            'nome_completo' => $camp['nome'],
            'temporadas' => [],
            'tem_ativo' => false
        ];
        
        foreach ($camp['temporadas'] as $temp) {
            $ano = $temp['ano'];
            $bienal = $temp['bienal'];
            $arquivo = $temp['arquivo'];
            $link = "campeonato.php?slug=" . $camp['slug'] . "&ano=" . $ano;
            
            $ano_display = formatarAnoTemporada($ano, $bienal ? 'bienal' : 'anual');
            
            $is_active = false;
            if (!$arquivo) {
                if ($bienal) {
                    $is_active = ($ano == ($current_year + 1));
                } else {
                    $is_active = ($ano == $current_year);
                }
            }
            if ($is_active) {
                $campeonatos[$nomecurto]['tem_ativo'] = true;
            }
            
            $campeonatos[$nomecurto]['temporadas'][] = [
                'link' => $link,
                'class' => $is_active ? 'btn-ativo' : 'btn-arquivo',
                'label' => $ano_display
            ];
        }
    }
    
    $data_geracao = date('d/m/Y H:i');
?>
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Bola Nossa - Índice</title>
    <style>
        :root {
            --bg-primary: #f0f2f5;
            --bg-secondary: white;
            --text-primary: #1c1e21;
            --text-secondary: #444;
            --text-muted: #65676b;
            --border-color: #eee;
            --card-border: #ccc;
            --shadow-color: rgba(0,0,0,0.08);
            --hover-shadow: rgba(0,0,0,0.15);
            --footer-border: #e4e6eb;
            --footer-text: #b0b3b8;
        }
        
        .dark-mode {
            --bg-primary: #0d1117;
            --bg-secondary: #161b22;
            --text-primary: #e6edf3;
            --text-secondary: #c9d1d9;
            --text-muted: #8b949e;
            --border-color: #30363d;
            --card-border: #21262d;
            --shadow-color: rgba(0,0,0,0.3);
            --hover-shadow: rgba(0,0,0,0.5);
            --footer-border: #30363d;
            --footer-text: #8b949e;
        }
        
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            background-color: var(--bg-primary); 
            margin: 0; 
            padding: 20px; 
            color: var(--text-primary);
            transition: background-color 0.3s, color 0.3s;
        }
        .container { max-width: 1100px; margin: 0 auto; }
        
        h1 { 
            text-align: center; 
            color: var(--text-primary); 
            margin-bottom: 40px; 
            font-size: 2.5rem; 
            position: relative;
        }
        
        /* Botão de alternância de modo */
        .theme-toggle {
            position: absolute;
            top: 0;
            right: 0;
            background: transparent;
            border: 1px solid var(--border-color);
            border-radius: 50%;
            width: 40px;
            height: 40px;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            transition: all 0.3s;
            color: var(--text-primary);
        }
        
        .theme-toggle:hover {
            background-color: var(--border-color);
            transform: scale(1.1);
        }
        
        .theme-toggle .sun-icon {
            display: none;
        }
        
        .dark-mode .theme-toggle .moon-icon {
            display: none;
        }
        
        .dark-mode .theme-toggle .sun-icon {
            display: block;
        }
        
        .grid-camps { 
            display: grid; 
            grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); 
            gap: 25px; 
        }
        
        .card { 
            background: var(--bg-secondary); 
            padding: 25px; 
            border-radius: 12px; 
            box-shadow: 0 2px 8px var(--shadow-color); 
            transition: transform 0.2s, box-shadow 0.2s;
            border-left: 5px solid var(--card-border);
        }
        
        .card:hover { 
            transform: translateY(-3px); 
            box-shadow: 0 4px 12px var(--hover-shadow); 
        }

        .card.destaque-ativo { border-left-color: #28a745; }

        .card h2 { 
            margin-top: 0; 
            color: var(--text-secondary); 
            font-size: 1.3rem; 
            border-bottom: 1px solid var(--border-color); 
            padding-bottom: 15px; 
            margin-bottom: 15px;
        }
        
        .anos-lista { 
            list-style: none; 
            padding: 0; 
            display: flex; 
            flex-wrap: wrap; 
            gap: 10px; 
        }
        
        .btn-ano { 
            display: inline-block; 
            padding: 6px 14px; 
            text-decoration: none; 
            border-radius: 20px; 
            font-size: 0.9rem; 
            font-weight: 500;
            transition: all 0.2s;
        }
        
        .btn-arquivo { 
            background: var(--bg-primary); 
            color: var(--text-muted); 
            border: 1px solid var(--border-color);
        }
        .btn-arquivo:hover { 
            background: var(--border-color); 
            color: var(--text-primary); 
        }
        
        .btn-ativo { 
            background: #28a745; 
            color: white; 
            box-shadow: 0 2px 5px rgba(40, 167, 69, 0.3);
        }
        .btn-ativo:hover { background: #218838; }

        footer { 
            text-align: center; 
            margin-top: 60px; 
            color: var(--footer-text); 
            font-size: 0.85rem; 
            border-top: 1px solid var(--footer-border); 
            padding-top: 20px; 
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>
            ⚽ Bola Nossa
            <button class="theme-toggle" id="themeToggle" aria-label="Alternar modo claro/escuro">
                <span class="moon-icon">🌙</span>
                <span class="sun-icon">☀️</span>
            </button>
        </h1>
        <div class="grid-camps">
            <?php foreach ($campeonatos as $slug => $info): ?>
            <div class="card <?php echo $info['tem_ativo'] ? 'destaque-ativo' : ''; ?>">
                <h2><?php echo htmlspecialchars($info['nome_completo']); ?></h2>
                <ul class="anos-lista">
                    <?php foreach ($info['temporadas'] as $temp): ?>
                    <li>
                        <a href="<?php echo $temp['link']; ?>" class="btn-ano <?php echo $temp['class']; ?>">
                            <?php echo $temp['label']; ?>
                        </a>
                    </li>
                    <?php endforeach; ?>
                </ul>
            </div>
            <?php endforeach; ?>
        </div>
        <footer>Gerado automaticamente em <?php echo $data_geracao; ?></footer>
    </div>
    
    <script>
        // Verificar preferência salva ou preferência do sistema
        const prefersDarkScheme = window.matchMedia('(prefers-color-scheme: dark)');
        const savedTheme = localStorage.getItem('theme');
        
        // Aplicar tema baseado no localStorage ou preferência do sistema
        if (savedTheme === 'dark' || (!savedTheme && prefersDarkScheme.matches)) {
            document.body.classList.add('dark-mode');
        }
        
        // Alternar tema ao clicar no botão
        document.getElementById('themeToggle').addEventListener('click', function() {
            const isDark = document.body.classList.toggle('dark-mode');
            localStorage.setItem('theme', isDark ? 'dark' : 'light');
        });
        
        // Atualizar ícone baseado no tema
        function updateThemeIcon() {
            const isDark = document.body.classList.contains('dark-mode');
            const themeToggle = document.getElementById('themeToggle');
            themeToggle.setAttribute('aria-label', 
                isDark ? 'Alternar para modo claro' : 'Alternar para modo escuro');
        }
        
        // Observar mudanças na classe para atualizar ícone
        const observer = new MutationObserver(updateThemeIcon);
        observer.observe(document.body, { attributes: true, attributeFilter: ['class'] });
        
        // Inicializar ícone
        updateThemeIcon();
    </script>
</body>
</html>
<?php
} catch (Exception $e) {
    echo "Erro: " . $e->getMessage();
}
?>
