<?php
// campeonato.php - Versão JSON

$dados_dir = 'dados/';
$indice_file = $dados_dir . 'indice.json';

// --- FUNÇÕES AUXILIARES ---

function slugify($text) {
    $converted = iconv('UTF-8', 'ASCII//TRANSLIT', $text);
    if ($converted !== false && !empty($converted)) {
        return strtolower(preg_replace('/[^a-z0-9]/', '', $converted));
    }
    else {
        $replacements = [
            'á' => 'a', 'à' => 'a', 'ã' => 'a', 'â' => 'a', 'ä' => 'a',
            'é' => 'e', 'è' => 'e', 'ê' => 'e', 'ë' => 'e',
            'í' => 'i', 'ì' => 'i', 'î' => 'i', 'ï' => 'i',
            'ó' => 'o', 'ò' => 'o', 'õ' => 'o', 'ô' => 'o', 'ö' => 'o',
            'ú' => 'u', 'ù' => 'u', 'û' => 'u', 'ü' => 'u',
            'ç' => 'c', 'Á' => 'a', 'À' => 'a', 'Ã' => 'a', 'Â' => 'a', 'Ä' => 'a',
            'É' => 'e', 'È' => 'e', 'Ê' => 'e', 'Ë' => 'e',
            'Í' => 'i', 'Ì' => 'i', 'Î' => 'i', 'Ï' => 'i',
            'Ó' => 'o', 'Ò' => 'o', 'Õ' => 'o', 'Ô' => 'o', 'Ö' => 'o',
            'Ú' => 'u', 'Ù' => 'u', 'Û' => 'u', 'Ü' => 'u',
            'Ç' => 'c'
        ];
        $converted = strtr($text, $replacements);
        return strtolower(preg_replace('/[^a-z0-9]/', '', $converted));
    }
}

function formatarDataCurta($data_sql) {
    if (!$data_sql || strlen($data_sql) < 5) return "";
    try {
        $dt = new DateTime($data_sql);
        return $dt->format('d/m');
    } catch (Exception $e) {
        return "";
    }
}

function formatarDataHora($data_sql, $hora_sql) {
    if (!$data_sql) return "";
    try {
        if ($hora_sql) {
            $dt = new DateTime($data_sql . ' ' . $hora_sql);
            return $dt->format('d/m H:i');
        } else {
            $dt = new DateTime($data_sql);
            return $dt->format('d/m');
        }
    } catch (Exception $e) {
        return formatarDataCurta($data_sql) . ($hora_sql ? ' ' . $hora_sql : '');
    }
}

function formatarAnoTemporada($ano, $tipotemp) {
    if ($tipotemp === 'bienal') {
        $ano_anterior = $ano - 1;
        return substr($ano_anterior, -2) . "/" . substr($ano, -2);
    }
    return $ano;
}

// --- LÓGICA PRINCIPAL ---

$slug = $_GET['slug'] ?? '';
$ano = $_GET['ano'] ?? '';

if (!$slug || !$ano) die("Parâmetros inválidos.");

try {
    if (!file_exists($indice_file)) throw new Exception("Arquivo de índice não encontrado.");
    
    $json = file_get_contents($indice_file);
    $indice = json_decode($json, true);
    
    if (json_last_error() !== JSON_ERROR_NONE) {
        throw new Exception("Erro ao ler JSON: " . json_last_error_msg());
    }
    
                    // Encontrar campeonato e temporada
    $meta = null;
    $fases_data = [];
    
    foreach ($indice['campeonatos'] as $camp) {
        if ($camp['slug'] === $slug) {
            foreach ($camp['temporadas'] as $temp) {
                if ($temp['ano'] == $ano) {
                    $meta = [
                        'nome' => $camp['nome'],
                        'nomecurto' => $camp['nomecurto'],
                        'tipotemp' => $camp['tipotemp'] ?? 'anual',
                        'ano' => $temp['ano'],
                        'bienal' => $temp['bienal'],
                        'arquivo' => $temp['arquivo'],
                        'ibn' => $temp['ibn'] ?? null
                    ];
                    
                    // Carregar fases
                    foreach ($temp['fases'] as $fase_info) {
                        $fase_file = $dados_dir . 'campeonatos/' . $slug . '/temporadas/' . $ano . '/' . $fase_info['arquivo_json'];
                        
                        if (file_exists($fase_file)) {
                            $fase_json = file_get_contents($fase_file);
                            $fase = json_decode($fase_json, true);
                            
                            if (json_last_error() === JSON_ERROR_NONE) {
                                $fases_data[] = $fase;
                            }
                        }
                    }
                    break;
                }
            }
            break;
        }
    }
    
    if (!$meta) die("Campeonato não encontrado.");
    
    // Ajuste visual do ano (Bienal)
    $ano_display = ($meta['tipotemp'] == 'bienal') ? ($meta['ano'] - 1) . "/" . $meta['ano'] : $meta['ano'];
    $arquivada = $meta['arquivo'];
    $data_geracao = date('d/m/Y H:i');
    
} catch (Exception $e) {
    die("Erro: " . $e->getMessage());
}
?>
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title><?php echo htmlspecialchars($meta['nome']) . " " . htmlspecialchars($ano_display); ?> - Bola Nossa</title>
    <style>
        /* --- RESET E BASE --- */
        :root {
            --bg-color: #f0f2f5;
            --container-bg: #fff;
            --text-color: #1c1e21;
            --border-color: #e4e6eb;
            --header-bg: #f7f8fa;
            --table-header-bg: #f0f2f5;
            --table-header-color: #65676b;
            --link-color: #007bff;
            --link-hover: #0056b3;
            --ano-badge-bg: #1c1e21;
            --ano-badge-color: #fff;
            --zona-border: #ccc;
            --carousel-bg: #fff;
            --carousel-border: #e0e0e0;
            --legenda-bg: #f8f9fa;
            --mm-bg: #fff;
            --mm-border: #e4e6eb;
            --prob-bg: #fff;
            --footer-color: #b0b3b8;
            --card-bg: #fff;
            --card-border: #e0e0e0;
            --stat-card-bg: #f8f9fa;
            --stat-value-color: #1877f2;
        }
        
        .modo-noturno {
            --bg-color: #121212;
            --container-bg: #1e1e1e;
            --text-color: #e0e0e0;
            --border-color: #333;
            --header-bg: #2d2d2d;
            --table-header-bg: #252525;
            --table-header-color: #aaa;
            --link-color: #bb86fc;
            --link-hover: #985eff;
            --ano-badge-bg: #bb86fc;
            --ano-badge-color: #000;
            --zona-border: #444;
            --carousel-bg: #252525;
            --carousel-border: #444;
            --legenda-bg: #2d2d2d;
            --mm-bg: #252525;
            --mm-border: #333;
            --prob-bg: #252525;
            --footer-color: #8b949e;
            --card-bg: #2d2d2d;
            --card-border: #444;
            --stat-card-bg: #2d2d2d;
            --stat-value-color: #bb86fc;
        }
        
        * { box-sizing: border-box; }
        
        body {
            font-family: 'Segoe UI', system-ui, sans-serif;
            background: var(--bg-color);
            color: var(--text-color);
            margin: 0;
            padding: 20px;
            transition: background 0.3s, color 0.3s;
        }
        
        .container { max-width: 1400px; margin: 0 auto; }
        
        .header {
            background: var(--header-bg);
            padding: 20px;
            border-radius: 8px;
            margin-bottom: 20px;
            border-bottom: 2px solid var(--border-color);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .header h1 { margin: 0; font-size: 1.8rem; }
        .header .meta { font-size: 0.9rem; color: var(--text-color); opacity: 0.8; }
        
        .ano-badge {
            background: var(--ano-badge-bg);
            color: var(--ano-badge-color);
            padding: 5px 12px;
            border-radius: 20px;
            font-weight: bold;
            font-size: 0.9rem;
        }
        
        .back-link {
            text-decoration: none;
            color: var(--link-color);
            margin-right: 15px;
            font-size: 0.9rem;
        }
        
        /* TABS */
        .tabs {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
            border-bottom: 2px solid var(--border-color);
            flex-wrap: wrap;
        }
        
        .tab-btn {
            padding: 10px 20px;
            background: transparent;
            border: none;
            cursor: pointer;
            font-size: 1rem;
            color: var(--text-color);
            border-bottom: 3px solid transparent;
            margin-bottom: -2px;
            transition: all 0.2s;
        }
        
        .tab-btn:hover {
            background: var(--header-bg);
        }
        
        .tab-btn.active {
            border-bottom-color: var(--link-color);
            font-weight: bold;
        }
        
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        
        /* TABELA DE CLASSIFICAÇÃO */
        .classificacao-wrapper {
            background: var(--container-bg);
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            margin-bottom: 20px;
        }
        
        .classificacao-table {
            width: 100%;
            border-collapse: collapse;
        }
        
        .classificacao-table th {
            background: var(--table-header-bg);
            color: var(--table-header-color);
            padding: 12px 8px;
            text-align: center;
            font-size: 0.85rem;
            border-bottom: 2px solid var(--border-color);
        }
        
        .classificacao-table td {
            padding: 10px 8px;
            text-align: center;
            border-bottom: 1px solid var(--border-color);
            font-size: 0.9rem;
        }
        
        .classificacao-table td.posicao {
            font-weight: bold;
            background: var(--stat-card-bg);
        }
        
        .classificacao-table td.equipe {
            text-align: left;
            padding-left: 15px;
            font-weight: 500;
        }
        
        .classificacao-table tr:hover {
            background: var(--header-bg);
        }
        
        /* HISTÓRICO */
        .historico {
            font-size: 0.7rem;
        }
        
        .hist-v { color: #28a745; font-weight: bold; }
        .hist-e { color: #ffc107; }
        .hist-d { color: #dc3545; }
        
        .var-pos { font-size: 0.7rem; }
        .var-up { color: #28a745; }
        .var-down { color: #dc3545; }
        .var-same { color: #6c757d; }
        
        /* ZONAS */
        .zona-td {
            border-left: 3px solid var(--zona-border);
            padding-left: 10px;
        }
        
        /* CARROSSEL DE JOGOS */
        .jogos-carousel {
            background: var(--carousel-bg);
            border: 1px solid var(--carousel-border);
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 20px;
        }
        
        .carousel-controls {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
        }
        
        .carousel-title {
            font-size: 1.1rem;
            font-weight: bold;
        }
        
        .carousel-nav {
            display: flex;
            gap: 10px;
        }
        
        .carousel-btn {
            background: var(--header-bg);
            border: 1px solid var(--border-color);
            padding: 8px 15px;
            border-radius: 5px;
            cursor: pointer;
            font-size: 0.9rem;
        }
        
        .carousel-btn:hover {
            background: var(--border-color);
        }
        
        .carousel-btn.active {
            background: var(--link-color);
            color: white;
            border-color: var(--link-color);
        }
        
        .jogos-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
            gap: 15px;
        }
        
        .jogo-card {
            background: var(--header-bg);
            padding: 15px;
            border-radius: 8px;
            border: 1px solid var(--border-color);
        }
        
        .jogo-header {
            display: flex;
            justify-content: space-between;
            font-size: 0.8rem;
            color: var(--text-color);
            opacity: 0.7;
            margin-bottom: 10px;
        }
        
        .jogo-teams {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }
        
        .jogo-time {
            font-weight: 500;
            text-align: center;
            flex: 1;
        }
        
        .jogo-placar {
            font-size: 1.5rem;
            font-weight: bold;
            padding: 0 20px;
        }
        
        .jogo-placar span { display: inline-block; width: 30px; text-align: center; }
        .jogo-placar .separador { width: 10px; }
        
        .jogo-footer {
            display: flex;
            justify-content: space-between;
            font-size: 0.8rem;
        }
        
        .penaltis {
            color: var(--stat-value-color);
            font-weight: bold;
        }
        
        /* LEGENDA */
        .legenda {
            background: var(--legenda-bg);
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
            font-size: 0.85rem;
        }
        
        .legenda-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 10px;
        }
        
        .legenda-item {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        
        .legenda-color {
            width: 15px;
            height: 15px;
            border-radius: 3px;
            border: 1px solid var(--border-color);
        }

        .legenda-simbolo {
            font-weight: 800;
            min-width: 18px;
            display: inline-block;
            text-align: center;
        }

        .campeao-emoji {
            font-size: 1.1em;
            margin-left: 5px;
            vertical-align: middle;
        }

        .garantia-selo {
            font-weight: 800;
            font-size: 0.95em;
            margin-left: 5px;
            vertical-align: middle;
        }
        
        /* MATA-MATA */
        .mata-mata-wrapper {
            background: var(--mm-bg);
            border: 1px solid var(--mm-border);
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 20px;
        }
        
        .mm-header {
            font-size: 1.2rem;
            font-weight: bold;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid var(--border-color);
        }
        
        .mm-chave {
            margin-bottom: 20px;
        }
        
        .mm-jogo {
            background: var(--header-bg);
            padding: 12px;
            margin-bottom: 8px;
            border-radius: 6px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .mm-placar {
            font-size: 1.2rem;
            font-weight: bold;
        }
        
        /* PROBABILIDADES */
        .prob-wrapper {
            background: var(--prob-bg);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 20px;
        }
        
        .prob-header {
            font-size: 1.1rem;
            font-weight: bold;
            margin-bottom: 15px;
        }
        
        .prob-faixa {
            margin-bottom: 15px;
        }
        
        .prob-faixa-titulo {
            font-weight: bold;
            margin-bottom: 8px;
            font-size: 0.95rem;
        }
        
        .prob-items {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }
        
        .prob-item {
            background: var(--header-bg);
            padding: 6px 12px;
            border-radius: 15px;
            font-size: 0.85rem;
            border: 1px solid var(--border-color);
        }
        
        .prob-item span { font-weight: bold; color: var(--stat-value-color); }
        
        /* THEME TOGGLE */
        .theme-toggle {
            position: fixed;
            top: 20px;
            right: 20px;
            background: var(--container-bg);
            border: 2px solid var(--border-color);
            border-radius: 50%;
            width: 50px;
            height: 50px;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.5rem;
            z-index: 1000;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2);
            transition: all 0.3s;
        }
        
        .theme-toggle:hover { transform: scale(1.1); }
        
        .sun-icon { display: none; }
        .modo-noturno .moon-icon { display: none; }
        .modo-noturno .sun-icon { display: block; }
        
        /* FOOTER */
        .footer {
            text-align: center;
            margin-top: 40px;
            padding: 20px;
            border-top: 1px solid var(--border-color);
            color: var(--footer-color);
            font-size: 0.85rem;
        }
        
        .info-badge {
            display: inline-block;
            padding: 3px 8px;
            background: var(--stat-card-bg);
            border-radius: 10px;
            font-size: 0.75rem;
            margin-left: 5px;
        }
        
        .badge-ida-e-volta { border: 1px solid #ffc107; color: #ffc107; }
        .badge-elimina-volta { border: 1px solid #dc3545; color: #dc3545; }
        .badge-ibn { border: 1px solid var(--link-color); color: var(--link-color); }
        
        .rodada-nav {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 10px 15px;
            background: var(--header-bg);
            border-radius: 8px;
            margin-bottom: 15px;
        }
        
        .rodada-nav-btn {
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            padding: 8px 16px;
            border-radius: 5px;
            cursor: pointer;
            font-size: 0.9rem;
        }
        
        .rodada-nav-btn:hover {
            background: var(--border-color);
        }
        
        .rodada-nav-btn:disabled {
            opacity: 0.4;
            cursor: not-allowed;
        }
        
        .rodada-nav-title {
            font-size: 1.1rem;
            font-weight: bold;
        }
        
        .grupo-section {
            margin-bottom: 30px;
        }
        
        .grupo-title {
            font-size: 1.3rem;
            font-weight: bold;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid var(--border-color);
        }
        
        .tabela-cruzada {
            overflow-x: auto;
            margin-bottom: 20px;
        }
        
        .tabela-cruzada table {
            min-width: 100%;
            font-size: 0.85rem;
        }
        
        .tabela-cruzada th, .tabela-cruzada td {
            padding: 8px 6px;
            text-align: center;
            border: 1px solid var(--border-color);
        }
        
        .tabela-cruzada th {
            background: var(--table-header-bg);
            font-weight: bold;
        }
        
        .tabela-cruzada .time-nome {
            text-align: left;
            font-weight: 500;
            min-width: 120px;
        }
        
        .tabela-cruzada .resultado {
            font-weight: bold;
        min-width: 60px;
        }
        
        .tabela-cruzada .vitoria {
            background: #d4edda;
            color: #155724;
        }
        
        .tabela-cruzada .derrota {
            background: #f8d7da;
            color: #721c24;
        }
        
        .tabela-cruzada .empate {
            background: #fff3cd;
            color: #856404;
        }
        
        .confronto-card {
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 15px;
        }
        
        .confronto-title {
            font-weight: bold;
            margin-bottom: 10px;
            font-size: 0.9rem;
            color: var(--text-secondary);
        }
    </style>
</head>
<body>
    <button class="theme-toggle" id="themeToggle" aria-label="Alternar tema">
        <span class="moon-icon">🌙</span>
        <span class="sun-icon">☀️</span>
    </button>
    
    <div class="container">
        <div class="header">
            <div>
                <a href="index.php" class="back-link">← Voltar</a>
                <span class="ano-badge"><?php echo htmlspecialchars($ano_display); ?></span>
                <span class="meta">
                    <?php if ($arquivada): ?>
                        <span class="info-badge">Arquivado</span>
                    <?php endif; ?>
                    <?php if (isset($meta['ibn'])): ?>
                        <span class="info-badge badge-ibn">IBN: <?php echo htmlspecialchars($meta['ibn']); ?></span>
                    <?php endif; ?>
                    Gerado em <?php echo $data_geracao; ?>
                </span>
            </div>
            <h1><?php echo htmlspecialchars($meta['nome']); ?></h1>
        </div>

        <?php if (!empty($fases_data)): ?>
        
        <div class="tabs">
            <?php foreach ($fases_data as $idx => $fase): ?>
            <button class="tab-btn <?php echo $idx === 0 ? 'active' : ''; ?>" 
                    onclick="mostrarFase(<?php echo $idx; ?>)">
                <?php echo htmlspecialchars($fase['nome']); ?>
            </button>
            <?php endforeach; ?>
        </div>

        <?php foreach ($fases_data as $idx => $fase): ?>
        <div id="fase-<?php echo $idx; ?>" class="tab-content <?php echo $idx === 0 ? 'active' : ''; ?>">
            
            <?php 
            $tipo_fase = $fase['tipo_fase'];
            $ida_e_volta = $fase['ida_e_volta'] ?? false;
            $elimina_jogo_volta = $fase['elimina_jogo_volta'] ?? false;
            
            if ($tipo_fase === 'mata_mata' || $tipo_fase === 'mata-mata'): 
            ?>
                <!-- MATA-MATA -->
                <div class="mata-mata-wrapper">
                    <div class="mm-header">
                        <?php echo htmlspecialchars($fase['nome']); ?>
                        <?php if ($ida_e_volta): ?>
                            <span class="info-badge badge-ida-e-volta">Ida e Volta</span>
                        <?php endif; ?>
                        <?php if ($elimina_jogo_volta): ?>
                            <span class="info-badge badge-elimina-volta">Elimina Volta</span>
                        <?php endif; ?>
                    </div>

                    <?php if (empty($fase['jogos']) && empty($fase['simulador']['placeholders'])): ?>
                        <div style="padding:24px; text-align:center; opacity:.7;">
                            Confrontos ainda não definidos pelo organizador.
                        </div>
                    <?php else: ?>
                        <div data-bn-bracket data-bn-fase="<?php echo htmlspecialchars((string) $fase['idfase']); ?>"></div>
                    <?php endif; ?>
                </div>
                
            <?php else: ?>
                <!-- PONTOS CORRIDOS / GRUPOS -->
                <?php
                $classificacoes = $fase['classificacoes'] ?? [];
                $zonas = $fase['zonas'] ?? [];
                $jogos = $fase['jogos'] ?? [];
                
                // Agrupar jogos por rodada
                $jogos_por_rodada = [];
                foreach ($jogos as $jogo) {
                    $rodada = $jogo['rodada'];
                    if (!isset($jogos_por_rodada[$rodada])) {
                        $jogos_por_rodada[$rodada] = [];
                    }
                    $jogos_por_rodada[$rodada][] = $jogo;
                }
                ksort($jogos_por_rodada);
                $rodadas = array_keys($jogos_por_rodada);
                
                // Agrupar jogos por grupo (se houver grupos)
                $grupos = [];
                foreach ($jogos as $jogo) {
                    $grupo = $jogo['grupo'] ?? 'Único';
                    if (!isset($grupos[$grupo])) {
                        $grupos[$grupo] = [];
                    }
                    $grupos[$grupo][] = $jogo;
                }
                
                // Agrupar classificações por grupo
                $classificacoes_por_grupo = [];
                if ($classificacoes) {
                    foreach ($classificacoes as $time) {
                        $grupo = $time['grupo'] ?? 'Único';
                        if (!isset($classificacoes_por_grupo[$grupo])) {
                            $classificacoes_por_grupo[$grupo] = [];
                        }
                        $classificacoes_por_grupo[$grupo][] = $time;
                    }
                }
                ?>
                
                <!-- Classificação -->
                <?php if (!empty($classificacoes)): ?>
                    <?php if (!empty($classificacoes_por_grupo) && count($classificacoes_por_grupo) > 1): ?>
                        <!-- Múltiplos grupos - mostrar classificação por grupo -->
                        <?php foreach ($classificacoes_por_grupo as $nome_grupo => $times_grupo): ?>
                        <div class="classificacao-wrapper">
                            <div style="padding:15px; border-bottom:1px solid var(--border-color);">
                                <h2 style="margin:0;">Classificação - <?php echo htmlspecialchars($nome_grupo); ?></h2>
                                <?php if ($ida_e_volta): ?>
                                    <span class="info-badge badge-ida-e-volta">Ida e Volta</span>
                                <?php endif; ?>
                            </div>
                            <div class="bn-mount" data-bn-classif
                                 data-bn-fase="<?php echo htmlspecialchars((string) $fase['idfase']); ?>"
                                 data-bn-grupo="<?php echo htmlspecialchars($nome_grupo); ?>"></div>
                        </div>
                        <?php endforeach; ?>
                    <?php else: ?>
                        <!-- Único grupo - mostrar classificação única -->
                        <div class="classificacao-wrapper">
                            <div style="padding:15px; border-bottom:1px solid var(--border-color);">
                                <h2 style="margin:0;">Classificação</h2>
                                <?php if ($ida_e_volta): ?>
                                    <span class="info-badge badge-ida-e-volta">Ida e Volta</span>
                                <?php endif; ?>
                            </div>
                            <div class="bn-mount" data-bn-classif
                                 data-bn-fase="<?php echo htmlspecialchars((string) $fase['idfase']); ?>"
                                 data-bn-grupo="<?php echo htmlspecialchars($classificacoes[0]['grupo'] ?? 'Único'); ?>"></div>
                        </div>
                    <?php endif; ?>
                <?php endif; ?>

                <!-- Projeções (a faixa de título é removida quando há campeão definido) -->
                <?php if (!empty($fase['probabilidades']) || !empty($fase['campeao_definido'])): ?>
                <div class="prob-wrapper">
                    <div class="prob-header">Projeções da Inteligência Artificial</div>
                    <?php if (!empty($fase['probabilidades'])): ?>
                        <?php foreach ($fase['probabilidades'] as $nome_faixa => $lista): ?>
                        <div class="prob-faixa">
                            <div class="prob-faixa-titulo"><?php echo htmlspecialchars($nome_faixa); ?></div>
                            <div class="prob-items">
                                <?php foreach ($lista as $p): ?>
                                <div class="prob-item">
                                    <?php echo htmlspecialchars($p['apelido']); ?>
                                    <?php $pct = $p['probabilidade'] * 100; ?>
                                    <span><?php echo ($pct > 0 && $pct < 0.1) ? number_format($pct, 3) : number_format($pct, 1); ?>%</span>
                                </div>
                                <?php endforeach; ?>
                            </div>
                        </div>
                        <?php endforeach; ?>
                    <?php else: ?>
                        <div class="prob-item">As projeções de título estão consolidadas para uma única equipe.</div>
                    <?php endif; ?>
                </div>
                <?php endif; ?>
                
                <!-- Tabela Cruzada (apenas para pontos-corridos sem grupos) -->
                <?php if ($tipo_fase === 'pontos_corridos' && !empty($jogos) && count($grupos) <= 1): ?>
                <div class="grupo-section">
                    <div class="grupo-title">Tabela Cruzada</div>
                    <div class="tabela-cruzada">
                        <?php
                            // Obter lista única de times
                            $times = [];
                            foreach ($jogos as $jogo) {
                                $times[$jogo['mandante']['apelido']] = [
                                    'nome' => $jogo['mandante']['nome'],
                                    'apelido' => $jogo['mandante']['apelido']
                                ];
                                $times[$jogo['visitante']['apelido']] = [
                                    'nome' => $jogo['visitante']['nome'],
                                    'apelido' => $jogo['visitante']['apelido']
                                ];
                            }
                            ksort($times);
                            $times = array_values($times);
                            
                            // Criar matriz de resultados
                            $resultados = [];
                            foreach ($times as $time_mandante => $tm) {
                                $resultados[$time_mandante] = [];
                                foreach ($times as $time_visitante => $tv) {
                                    $resultados[$time_mandante][$time_visitante] = null;
                                }
                            }
                            
                            // Preencher com resultados dos jogos
                            foreach ($jogos as $jogo) {
                                $mandante = $jogo['mandante']['apelido'];
                                $visitante = $jogo['visitante']['apelido'];
                                
                                if ($jogo['realizado'] && $jogo['gol_mandante'] !== null && $jogo['gol_visitante'] !== null) {
                                    $gm = $jogo['gol_mandante'];
                                    $gv = $jogo['gol_visitante'];
                                    
                                    $resultado = "$gm x $gv";
                                    if ($gm > $gv) {
                                        $resultado_class = 'vitoria';
                                    } elseif ($gv > $gm) {
                                        $resultado_class = 'derrota';
                                    } else {
                                        $resultado_class = 'empate';
                                    }
                                    
                                    $resultados[$mandante][$visitante] = [
                                        'texto' => $resultado,
                                        'class' => $resultado_class,
                                        'gm' => $gm,
                                        'gv' => $gv
                                    ];
                                }
                            }
                        ?>
                        
                        <table>
                            <thead>
                                <tr>
                                    <th></th>
                                    <?php foreach ($times as $time): ?>
                                        <th class="time-nome"><?php echo htmlspecialchars($time['apelido']); ?></th>
                                    <?php endforeach; ?>
                                </tr>
                            </thead>
                            <tbody>
                                <?php foreach ($times as $idx => $time): ?>
                                    <tr>
                                        <td class="time-nome"><?php echo htmlspecialchars($time['apelido']); ?></td>
                                        <?php foreach ($times as $oponente): ?>
                                            <td class="resultado">
                                                <?php if (isset($resultados[$time['apelido']][$oponente['apelido']])): ?>
                                                    <span class="<?php echo $resultados[$time['apelido']][$oponente['apelido']]['class']; ?>">
                                                        <?php echo $resultados[$time['apelido']][$oponente['apelido']]['texto']; ?>
                                                    </span>
                                                <?php else: ?>
                                                    -
                                                <?php endif; ?>
                                            </td>
                                        <?php endforeach; ?>
                                    </tr>
                                <?php endforeach; ?>
                            </tbody>
                        </table>
                    </div>
                </div>
                <?php endif; ?>
                
                <!-- Jogos por rodada (apenas para fase sem grupos) -->
                <?php if (!empty($jogos) && count($grupos) <= 1): ?>
                <div class="jogos-carousel" data-rodada-atual="0">
                    <div class="rodada-nav">
                        <button class="rodada-nav-btn" onclick="mudarRodada(this, -1)">◀ Anterior</button>
                        <span class="rodada-nav-title">Rodada <span class="rodada-num"><?php echo $rodadas[0] ?? 1; ?></span> de <?php echo max($rodadas); ?></span>
                        <button class="rodada-nav-btn" onclick="mudarRodada(this, 1)">Próxima ▶</button>
                    </div>
                    
                    <?php foreach ($jogos_por_rodada as $idx => $jogos_rodada): ?>
                    <div id="rodada-<?php echo (int) $fase['idfase']; ?>-<?php echo $idx; ?>" class="jogos-grid"
                         data-rodada-num="<?php echo $idx; ?>"
                         style="display: <?php echo ($idx === ($rodadas[0] ?? null)) ? 'grid' : 'none'; ?>;">
                        <?php foreach ($jogos_rodada as $jogo): ?>
                        <div class="jogo-card" data-bn-jogo="<?php echo (int) $jogo['idjogo']; ?>"
                             data-bn-fase="<?php echo htmlspecialchars((string) $fase['idfase']); ?>">
                            <div class="jogo-header">
                                <span><?php echo formatarDataHora($jogo['data'], $jogo['hora']); ?></span>
                            </div>
                            <div class="jogo-teams">
                                <div class="jogo-time"><?php echo htmlspecialchars($jogo['mandante']['apelido']); ?></div>
                                <div class="jogo-placar">
                                    <?php if ($jogo['realizado']): ?>
                                        <span><?php echo $jogo['gol_mandante']; ?></span>
                                        <span class="separador">x</span>
                                        <span><?php echo $jogo['gol_visitante']; ?></span>
                                    <?php else: ?>
                                        <span class="bn-score-slot" data-bn-slot="<?php echo (int) $jogo['idjogo']; ?>"><span class="bn-sim-hint">a definir</span></span>
                                    <?php endif; ?>
                                </div>
                                <div class="jogo-time"><?php echo htmlspecialchars($jogo['visitante']['apelido']); ?></div>
                            </div>
                            <div class="jogo-footer">
                                <span><?php echo htmlspecialchars($jogo['local'] ?? ''); ?></span>
                                <?php if ($jogo['jogo_volta']): ?>
                                    <span class="info-badge">Volta</span>
                                <?php endif; ?>
                            </div>
                            <?php if (($jogo['penalti1'] ?? null) !== null || ($jogo['penalti2'] ?? null) !== null): ?>
                            <div style="margin-top:8px; font-size:0.8rem;">
                                <span class="penaltis">Pênaltis: <?php echo $jogo['penalti1']; ?> - <?php echo $jogo['penalti2']; ?></span>
                            </div>
                            <?php endif; ?>
                        </div>
                        <?php endforeach; ?>
                    </div>
                    <?php endforeach; ?>
                </div>
                <?php endif; ?>
                
                <!-- Jogos por grupo (apenas para fase com múltiplos grupos) -->
                <?php if (!empty($grupos) && count($grupos) > 1): ?>
                <?php foreach ($grupos as $nome_grupo => $jogos_grupo): ?>
                <div class="grupo-section">
                    <div class="grupo-title"><?php echo htmlspecialchars($nome_grupo); ?></div>
                    <div class="jogos-grid">
                        <?php foreach ($jogos_grupo as $jogo): ?>
                        <div class="jogo-card" data-bn-jogo="<?php echo (int) $jogo['idjogo']; ?>"
                             data-bn-fase="<?php echo htmlspecialchars((string) $fase['idfase']); ?>">
                            <div class="jogo-header">
                                <span>Rodada <?php echo $jogo['rodada']; ?></span>
                                <span><?php echo formatarDataHora($jogo['data'], $jogo['hora']); ?></span>
                            </div>
                            <div class="jogo-teams">
                                <div class="jogo-time"><?php echo htmlspecialchars($jogo['mandante']['apelido']); ?></div>
                                <div class="jogo-placar">
                                    <?php if ($jogo['realizado']): ?>
                                        <span><?php echo $jogo['gol_mandante']; ?></span>
                                        <span class="separador">x</span>
                                        <span><?php echo $jogo['gol_visitante']; ?></span>
                                    <?php else: ?>
                                        <span class="bn-score-slot" data-bn-slot="<?php echo (int) $jogo['idjogo']; ?>"><span class="bn-sim-hint">a definir</span></span>
                                    <?php endif; ?>
                                </div>
                                <div class="jogo-time"><?php echo htmlspecialchars($jogo['visitante']['apelido']); ?></div>
                            </div>
                            <div class="jogo-footer">
                                <span><?php echo htmlspecialchars($jogo['local'] ?? ''); ?></span>
                                <?php if ($jogo['jogo_volta']): ?>
                                    <span class="info-badge">Volta</span>
                                <?php endif; ?>
                            </div>
                            <?php if (($jogo['penalti1'] ?? null) !== null || ($jogo['penalti2'] ?? null) !== null): ?>
                            <div style="margin-top:8px; font-size:0.8rem;">
                                <span class="penaltis">Pênaltis: <?php echo $jogo['penalti1']; ?> - <?php echo $jogo['penalti2']; ?></span>
                            </div>
                            <?php endif; ?>
                        </div>
                        <?php endforeach; ?>
                    </div>
                </div>
                <?php endforeach; ?>
                <?php endif; ?>
                
                <!-- Zonas e legendas de garantia -->
                <?php $status = $fase['legenda_status'] ?? []; ?>
                <?php if (!empty($zonas) || !empty($status)): ?>
                <div class="legenda">
                    <h3 style="margin-top:0;">Zonas de Classificação</h3>
                    <div class="legenda-grid">
                        <?php foreach ($zonas as $zona): ?>
                        <?php
                        $cor_zona = $zona['cor'] ?? sprintf(
                            'hsl(%d, 70%%, 45%%)',
                            120 * (1 - ($zona['idzona'] % 10) / 10)
                        );
                        ?>
                        <div class="legenda-item">
                            <div class="legenda-color" style="background: <?php echo htmlspecialchars($cor_zona); ?>;"></div>
                            <span><?php echo htmlspecialchars($zona['nome']); ?> 
                                  (<?php echo $zona['pos_inicio']; ?>º - <?php echo $zona['pos_fim']; ?>º)</span>
                        </div>
                        <?php endforeach; ?>
                        <?php foreach ($status as $item): ?>
                        <div class="legenda-item">
                            <span class="legenda-simbolo" <?php if (!empty($item['cor'])): ?>style="color: <?php echo htmlspecialchars($item['cor']); ?>;"<?php endif; ?>><?php echo $item['simbolo']; ?></span>
                            <span><?php echo htmlspecialchars($item['rotulo']); ?></span>
                        </div>
                        <?php endforeach; ?>
                    </div>
                </div>
                <?php endif; ?>
                
            <?php endif; ?>
            
        </div>
        <?php endforeach; ?>
        
        <?php endif; ?>
        
        <div class="footer">
            <p>Bola Nossa - Sistema de Análise de Futebol</p>
            <p>Gerado automaticamente em <?php echo $data_geracao; ?></p>
        </div>
    </div>
    
    <script>
        function mostrarFase(idx) {
            document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
            document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
            
            document.getElementById('fase-' + idx).classList.add('active');
            document.querySelectorAll('.tab-btn')[idx].classList.add('active');
        }
        
        let rodadaAtual = 0;
        
         function mostrarRodada(carousel, idx) {
            if (!carousel) return;
            const grids = carousel.querySelectorAll('.jogos-grid');
            grids.forEach(el => el.style.display = 'none');

            const grid = grids[idx];
            if (!grid) return;

            grid.style.display = 'grid';
            carousel.dataset.rodadaAtual = idx;

            const numero = grid.getAttribute('data-rodada-num') || (idx + 1);
            const alvo = carousel.querySelector('.rodada-num');
            if (alvo) alvo.textContent = numero;
        }
        
        function mudarRodada(botao, delta) {
            const carousel = botao.closest('.jogos-carousel');
            if (!carousel) return;
            const total = carousel.querySelectorAll('.jogos-grid').length;
            let atual = parseInt(carousel.dataset.rodadaAtual || '0', 10);
            const alvo = atual + delta;
            if (alvo >= 0 && alvo < total) {
                mostrarRodada(carousel, alvo);
            }
        }
        
        document.querySelectorAll('.jogos-carousel').forEach(c => {
            if (c.querySelectorAll('.jogos-grid').length) mostrarRodada(c, 0);
        });
        
        // Theme toggle
        const themeToggle = document.getElementById('themeToggle');
        const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
        const savedTheme = localStorage.getItem('theme');
        
        if (savedTheme === 'dark' || (!savedTheme && prefersDark)) {
            document.body.classList.add('modo-noturno');
        }
        
        themeToggle.addEventListener('click', () => {
            document.body.classList.toggle('modo-noturno');
            localStorage.setItem('theme', document.body.classList.contains('modo-noturno') ? 'dark' : 'light');
        });
    </script>
    <?php
    // Payload do simulador (tabela/turno/returno/ultimos 10/jogos e chaveamento)
    $bn_fases = [];
    foreach ($fases_data as $f) {
        if (!empty($f['simulador'])) {
            $bn_fases[] = $f['simulador'];
        }
    }
    ?>
    <script>window.BN_DATA = <?php echo json_encode(['fases' => $bn_fases], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES); ?>;</script>
    <script src="web_app.js?v=2"></script>
</body>
</html>
