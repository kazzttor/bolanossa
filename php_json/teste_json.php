<?php
// teste_json.php - Script de teste para verificar se os dados JSON estão corretos

$dados_dir = 'dados/';
$indice_file = $dados_dir . 'indice.json';

echo "<html><head><meta charset='UTF-8'><title>Teste JSON</title></head><body>";
echo "<h1>Teste de Leitura JSON</h1>";

// Teste 1: Ler índice
if (file_exists($indice_file)) {
    $json = file_get_contents($indice_file);
    $indice = json_decode($json, true);
    
    if (json_last_error() === JSON_ERROR_NONE) {
        echo "<h2>✅ Índice lido com sucesso</h2>";
        echo "<p>Versão: " . htmlspecialchars($indice['versao']) . "</p>";
        echo "<p>Gerado em: " . htmlspecialchars($indice['gerado_em']) . "</p>";
        echo "<p>Campeonatos: " . count($indice['campeonatos']) . "</p>";
        
        // Teste 2: Listar campeonatos
        echo "<h3>Campeonatos:</h3><ul>";
        foreach ($indice['campeonatos'] as $camp) {
            echo "<li><strong>" . htmlspecialchars($camp['nome']) . "</strong> (" . htmlspecialchars($camp['slug']) . ")</li>";
            
            // Teste 3: Ler uma fase
            if (!empty($camp['temporadas'])) {
                $temp = $camp['temporadas'][0];
                $ano = $temp['ano'];
                if (!empty($temp['fases'])) {
                    $fase_info = $temp['fases'][0];
                    $fase_file = $dados_dir . 'campeonatos/' . $camp['slug'] . '/temporadas/' . $ano . '/' . $fase_info['arquivo_json'];
                    
                    if (file_exists($fase_file)) {
                        $fase_json = file_get_contents($fase_file);
                        $fase = json_decode($fase_json, true);
                        
                        if (json_last_error() === JSON_ERROR_NONE) {
                            echo "<ul>";
                            echo "<li>✅ Fase lida: " . htmlspecialchars($fase['nome']) . "</li>";
                            echo "<li>Tipo: " . htmlspecialchars($fase['tipo_fase']) . "</li>";
                            echo "<li>Jogos: " . count($fase['jogos']) . "</li>";
                            if (isset($fase['classificacoes'])) {
                                echo "<li>Classificações: " . count($fase['classificacoes']) . "</li>";
                            }
                            echo "</ul>";
                        } else {
                            echo "<ul><li>❌ Erro ao ler fase: " . json_last_error_msg() . "</li></ul>";
                        }
                    } else {
                        echo "<ul><li>⚠️ Arquivo de fase não encontrado: " . htmlspecialchars($fase_file) . "</li></ul>";
                    }
                }
            }
        }
        echo "</ul>";
        
        echo "<h2>✅ Todos os testes concluídos!</h2>";
        echo "<p><a href='index.php'>Ir para o site</a></p>";
        
    } else {
        echo "<h2>❌ Erro ao ler JSON do índice</h2>";
        echo "<p>Erro: " . json_last_error_msg() . "</p>";
    }
} else {
    echo "<h2>❌ Arquivo de índice não encontrado</h2>";
    echo "<p>Caminho: " . htmlspecialchars($indice_file) . "</p>";
}

echo "</body></html>";
?>
