<?php
// teste_tabela_cruzada.php - Teste de tabela cruzada para pontos-corridos

$dados_dir = 'dados/';
$indice_file = $dados_dir . 'indice.json';

// Funções auxiliares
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
            'ó' => 'o', 'ò' => 'o', 'õ' => 'o', 'ô' => 'o',
            'ú' => 'u', 'ù' => 'u', 'û' => 'u', 'ü' => 'u',
            'ç' => 'c', 'Á' => 'a', 'À' => 'a', 'Ã' => 'a', 'Â' => 'a', 'Ä' => 'a',
            'É' => 'e', 'È' => 'e', 'Ê' => 'e', 'Ë' => 'e',
            'Í' => 'i', 'Ì' => 'i', 'Î' => 'i', 'Ï' => 'i',
            'Ó' => 'o', 'Ò' => 'o', 'Õ' => 'o', 'Ô' => 'o',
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
        return "";
    }
}

// Parâmetros de teste (simulando dados de pontos-corridos)
$slug = $_GET['slug'] ?? 'serieb';
$ano = $_GET['ano'] ?? '2025';

try {
    if (!file_exists($indice_file)) throw new Exception("Arquivo de índice não encontrado.");
    
    $json = file_get_contents($indice_file);
    $indice = json_decode($json, true);
    
    if (json_last_error() !== JSON_ERROR_NONE) {
        throw new Exception("Erro ao ler JSON: " . json_last_error_msg());
    }
    
    // Encontrar campeonato e temporada
    $fases_data = [];
    foreach ($indice['campeonatos'] as $camp) {
        if ($camp['slug'] === $slug) {
            foreach ($camp['temporadas'] as $temp) {
                if ($temp['ano'] == $ano) {
                    foreach ($temp['fases'] as $fase_info) {
                        $fase_file = $dados_dir . 'campeonatos/' . $camp['slug'] . '/temporadas/' . $ano . '/' . $fase_info['arquivo_json'];
                        
                        if (file_exists($fase_file)) {
                            $fase_json = file_get_contents($fase_file);
                            $fase = json_decode($fase_json, true);
                            
                            if (json_last_error() === JSON_ERROR_NONE && 
                                ($fase['tipo_fase'] ?? 'pontos_corridos') === 'pontos_corridos') {
                                echo "<h2>" . htmlspecialchars($fase['nome']) . "</h2>";
                                echo "<p>Tipo: " . htmlspecialchars($fase['tipo_fase']) . "</p>";
                                
                                $jogos = $fase['jogos'] ?? [];
                                
                                // Obter lista única de times
                                $times = [];
                                foreach ($jogos as $jogo) {
                                    $apelido = $jogo['mandante']['apelido'];
                                    if (!isset($times[$apelido])) {
                                        $times[$apelido] = [
                                            'nome' => $jogo['mandante']['nome'],
                                            'apelido' => $jogo['mandante']['apelido']
                                        ];
                                    }
                                    $apelido = $jogo['visitante']['apelido'];
                                    if (!isset($times[$apelido])) {
                                        $times[$apelido] = [
                                            'nome' => $jogo['visitante']['nome'],
                                            'apelido' => $jogo['visitante']['apelido']
                                        ];
                                    }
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
                                
                                echo "<h3>Tabela Cruzada</h3>";
                                echo "<div class='tabela-cruzada'>";
                                echo "<table>";
                                
                                echo "<thead><tr>";
                                echo "<th></th>";
                                foreach ($times as $time) {
                                    echo "<th class='time-nome'>" . htmlspecialchars($time['apelido']) . "</th>";
                                }
                                echo "</tr></thead>";
                                
                                echo "<tbody>";
                                foreach ($times as $idx => $time): ?>
                                <tr>
                                    <th class='time-nome'><?php echo htmlspecialchars($time['apelido']); ?></th>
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
                                </tbody>";
                                echo "</table>";
                                echo "</div>";
                                break;
                            }
                        }
                    }
                    break;
                }
            }
            break;
        }
    }
    
    if (empty($fases_data)) {
        echo "Campeonato/Temporada não encontrado para os parâmetros especificados.";
    }
    
} catch (Exception $e) {
    echo "Erro: " . $e->getMessage();
}

?>
<style>
    body { font-family: 'Segoe UI', system-ui, sans-serif; padding: 20px; background: #f5f5f5; }
    .tabela-cruzada {
        background: white;
        border-collapse: collapse;
        margin: 20px 0;
    }
    .tabela-cruzada th, .tabela-cruzada td {
        padding: 8px 12px;
        text-align: center;
        border: 1px solid #ddd;
    }
    .tabela-cruzada th {
        background: #f0f0f0;
        font-weight: bold;
    }
    .tabela-cruzada .time-nome {
        text-align: left;
        font-weight: 500;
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
</style>
