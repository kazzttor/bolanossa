<?php
// campeonato.php - Versão Completa com Todas as Melhorias
$db_file = 'bolanossa.db';

// --- FUNÇÕES AUXILIARES ---

function conectarDB($db_file) {
    if (!file_exists($db_file)) throw new Exception("DB não encontrado.");
    return new SQLite3($db_file);
}

function slugify($text) {
    $converted = iconv('UTF-8', 'ASCII//TRANSLIT', $text);
    if ($converted !== false && !empty($converted)) {
        return strtolower(preg_replace('/[^a-z0-9]/', '', $converted));
    }
    else {
        // failsafe para caso a conversão falhar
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

// --- SELOS DE CERTEZA (🏆 / C / R) ---
// Uma faixa é considerada definida quando a probabilidade é 100%.
function ehFaixaTituloPHP($nome) {
    $alvo = slugify($nome);
    foreach (array('titulo', 'campeao', 'champion', 'winner') as $chave) {
        if (strpos($alvo, $chave) !== false) return true;
    }
    return false;
}

function ehFaixaRebaixamentoPHP($nome) {
    $alvo = slugify($nome);
    foreach (array('rebaix', 'releg', 'descenso', 'zonadebaixo') as $chave) {
        if (strpos($alvo, $chave) !== false) return true;
    }
    return false;
}

function aplicarGarantias100(&$fase_obj, $db, $idfase, $rodada) {
    $fase_obj['campeao_definido'] = false;
    $fase_obj['legenda_status'] = array();

    $stmt = $db->prepare("
        SELECT p.equipe, e.apelido, p.nome_faixa, p.probabilidade
        FROM projecoes_faixa p
        JOIN equipes e ON e.idequipe = p.equipe
        WHERE p.idfase = :idfase AND p.rodada = :rodada AND p.probabilidade >= 1.0
        ORDER BY p.nome_faixa, e.apelido
    ");
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada', $rodada, SQLITE3_INTEGER);
    $res = $stmt->execute();

    $titulo_por_equipe = array();
    $candidatos = array();
    while ($row = $res->fetchArray(SQLITE3_ASSOC)) {
        $id = intval($row['equipe']);
        $faixa = $row['nome_faixa'];
        if (ehFaixaTituloPHP($faixa)) {
            $titulo_por_equipe[$id] = $row['apelido'];
            continue;
        }
        if (!isset($candidatos[$id])) $candidatos[$id] = array();
        $candidatos[$id][] = array(
            'slug' => slugify($faixa),
            'faixa' => $faixa,
            'apelido' => $row['apelido']
        );
    }

    $campeao_id = null;
    $campeao_apelido = null;
    if (count($titulo_por_equipe) === 1) {
        reset($titulo_por_equipe);
        $campeao_id = key($titulo_por_equipe);
        $campeao_apelido = $titulo_por_equipe[$campeao_id];
        $fase_obj['campeao_definido'] = true;
    }

    $cor_por_faixa = array();
    $ordem_faixa = array();
    foreach ($fase_obj['zonas_css'] as $i => $zona) {
        $slug_zona = slugify($zona['nome_zona']);
        $cor_por_faixa[$slug_zona] = $zona['cor'];
        $ordem_faixa[$slug_zona] = $i;
    }

    $zonas_por_equipe = array();
    foreach ($fase_obj['grupos'] as $grupo) {
        foreach ($grupo['classificacao_geral'] as $time) {
            if (!empty($time['nome_zona'])) {
                $zonas_por_equipe[intval($time['id'])] = $time['nome_zona'];
            }
        }
    }

    $garantias = array();
    foreach ($candidatos as $id => $opcoes) {
        $zona_atual = slugify($zonas_por_equipe[$id] ?? '');
        usort($opcoes, function($a, $b) use ($zona_atual, $ordem_faixa) {
            $casa_a = ($a['slug'] === $zona_atual) ? 0 : 1;
            $casa_b = ($b['slug'] === $zona_atual) ? 0 : 1;
            if ($casa_a !== $casa_b) return $casa_a - $casa_b;
            $ord_a = $ordem_faixa[$a['slug']] ?? 9999;
            $ord_b = $ordem_faixa[$b['slug']] ?? 9999;
            return $ord_a - $ord_b;
        });
        $faixa = $opcoes[0]['faixa'];
        $slug_faixa = $opcoes[0]['slug'];
        $rebaixado = ehFaixaRebaixamentoPHP($faixa);
        $cor = $cor_por_faixa[$slug_faixa] ?? ($cor_por_faixa[$zona_atual] ?? '#666666');
        $garantias[$id] = array(
            'letra' => $rebaixado ? 'R' : 'C',
            'cor' => $cor,
            'faixa' => $faixa,
            'titulo' => ($rebaixado ? 'Rebaixado' : 'Classificado') . ' com 100% - ' . $faixa
        );
    }

    if ($campeao_id !== null) {
        foreach ($fase_obj['grupos'] as &$grupo) {
            $grupo['campeao'] = array('equipe' => $campeao_apelido, 'probabilidade' => 100);
            foreach ($grupo['classificacao_geral'] as &$time) {
                $time['campeao'] = intval($time['id']) === $campeao_id;
            }
            unset($time);
        }
        unset($grupo);
        foreach ($fase_obj['probabilidades'] as $faixa => $_lista) {
            if (ehFaixaTituloPHP($faixa)) unset($fase_obj['probabilidades'][$faixa]);
        }
    }

    foreach ($fase_obj['grupos'] as &$grupo) {
        foreach ($grupo['classificacao_geral'] as &$time) {
            $g = $garantias[intval($time['id'])] ?? null;
            $time['selo'] = $g['letra'] ?? '';
            $time['selo_cor'] = $g['cor'] ?? '';
            $time['selo_titulo'] = $g['titulo'] ?? '';
            if (!isset($time['campeao'])) $time['campeao'] = false;
        }
        unset($time);
    }
    unset($grupo);

    if ($campeao_id !== null) {
        $fase_obj['legenda_status'][] = array(
            'simbolo' => '🏆',
            'cor' => '',
            'rotulo' => 'Campeão (título definido com 100%)'
        );
    }
    // Só explica C/R quando há zonas ou garantias reais.
    if (!empty($fase_obj['zonas_css']) || !empty($garantias)) {
        $cor_c = '#2e7d32';
        $cor_r = '#c62828';
        foreach ($fase_obj['zonas_css'] as $zona) {
            if (ehFaixaRebaixamentoPHP($zona['nome_zona'])) $cor_r = $zona['cor'];
            elseif (!ehFaixaTituloPHP($zona['nome_zona'])) $cor_c = $zona['cor'];
        }
        $fase_obj['legenda_status'][] = array(
            'simbolo' => 'C', 'cor' => $cor_c,
            'rotulo' => 'Classificado matematicamente (100%)'
        );
        $fase_obj['legenda_status'][] = array(
            'simbolo' => 'R', 'cor' => $cor_r,
            'rotulo' => 'Rebaixado matematicamente (100%)'
        );
    }
}

// Formata YYYY-MM-DD para dd/mm
function formatarDataCurta($data_sql) {
    if (!$data_sql || strlen($data_sql) < 5) return "";
    try {
        $dt = new DateTime($data_sql);
        return $dt->format('d/m');
    } catch (Exception $e) {
        return "";
    }
}

// Formata data e hora para exibição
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

// Função para calcular estatísticas das últimas N rodadas
function calcularEstatisticasUltimasRodadas($db, $idfase, $equipe_id, $rodada_atual, $num_rodadas = 10) {
    $rodada_inicio = max(1, $rodada_atual - $num_rodadas + 1);
    
    $sql_jogos = "
        SELECT 
            CASE 
                WHEN j.idmandante = :equipe_id THEN j.gol_mandante
                WHEN j.idvisitante = :equipe_id THEN j.gol_visitante
                ELSE 0
            END as gols_pro,
            CASE 
                WHEN j.idmandante = :equipe_id THEN j.gol_visitante
                WHEN j.idvisitante = :equipe_id THEN j.gol_mandante
                ELSE 0
            END as gols_contra,
            CASE 
                WHEN j.idmandante = :equipe_id AND j.gol_mandante > j.gol_visitante THEN 'V'
                WHEN j.idvisitante = :equipe_id AND j.gol_visitante > j.gol_mandante THEN 'V'
                WHEN j.gol_mandante = j.gol_visitante THEN 'E'
                ELSE 'D'
            END as resultado
        FROM jogos j
        WHERE j.idfase = :idfase 
          AND j.rodada BETWEEN :rodada_inicio AND :rodada_atual
          AND (j.idmandante = :equipe_id OR j.idvisitante = :equipe_id)
          AND j.realizado = 1
    ";
    
    $stmt = $db->prepare($sql_jogos);
    $stmt->bindValue(':equipe_id', $equipe_id, SQLITE3_INTEGER);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada_inicio', $rodada_inicio, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada_atual', $rodada_atual, SQLITE3_INTEGER);
    $result = $stmt->execute();
    
    $estatisticas = [
        'jogos' => 0,
        'vitorias' => 0,
        'empates' => 0,
        'derrotas' => 0,
        'gols_pro' => 0,
        'gols_contra' => 0,
        'pts_ganhos' => 0,
        'saldo_gols' => 0
    ];
    
    while ($jogo = $result->fetchArray(SQLITE3_ASSOC)) {
        $estatisticas['jogos']++;
        $estatisticas['gols_pro'] += intval($jogo['gols_pro']);
        $estatisticas['gols_contra'] += intval($jogo['gols_contra']);
        
        switch ($jogo['resultado']) {
            case 'V':
                $estatisticas['vitorias']++;
                $estatisticas['pts_ganhos'] += 3;
                break;
            case 'E':
                $estatisticas['empates']++;
                $estatisticas['pts_ganhos'] += 1;
                break;
            case 'D':
                $estatisticas['derrotas']++;
                break;
        }
    }
    
    $estatisticas['saldo_gols'] = $estatisticas['gols_pro'] - $estatisticas['gols_contra'];
    $estatisticas['aprov_total'] = $estatisticas['jogos'] > 0 ? 
        round(($estatisticas['pts_ganhos'] / ($estatisticas['jogos'] * 3)) * 100, 1) : 0;
    
    return $estatisticas;
}

// Função para calcular estatísticas por período (turno/returno)
function calcularEstatisticasPeriodo($db, $idfase, $equipe_id, $rodada_inicio, $rodada_fim) {
    $sql_jogos = "
        SELECT 
            CASE 
                WHEN j.idmandante = :equipe_id THEN j.gol_mandante
                WHEN j.idvisitante = :equipe_id THEN j.gol_visitante
                ELSE 0
            END as gols_pro,
            CASE 
                WHEN j.idmandante = :equipe_id THEN j.gol_visitante
                WHEN j.idvisitante = :equipe_id THEN j.gol_mandante
                ELSE 0
            END as gols_contra,
            CASE 
                WHEN j.idmandante = :equipe_id AND j.gol_mandante > j.gol_visitante THEN 'V'
                WHEN j.idvisitante = :equipe_id AND j.gol_visitante > j.gol_mandante THEN 'V'
                WHEN j.gol_mandante = j.gol_visitante THEN 'E'
                ELSE 'D'
            END as resultado
        FROM jogos j
        WHERE j.idfase = :idfase 
          AND j.rodada BETWEEN :rodada_inicio AND :rodada_fim
          AND (j.idmandante = :equipe_id OR j.idvisitante = :equipe_id)
          AND j.realizado = 1
    ";
    
    $stmt = $db->prepare($sql_jogos);
    $stmt->bindValue(':equipe_id', $equipe_id, SQLITE3_INTEGER);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada_inicio', $rodada_inicio, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada_fim', $rodada_fim, SQLITE3_INTEGER);
    $result = $stmt->execute();
    
    $estatisticas = [
        'jogos' => 0,
        'vitorias' => 0,
        'empates' => 0,
        'derrotas' => 0,
        'gols_pro' => 0,
        'gols_contra' => 0,
        'pts_ganhos' => 0,
        'saldo_gols' => 0
    ];
    
    while ($jogo = $result->fetchArray(SQLITE3_ASSOC)) {
        $estatisticas['jogos']++;
        $estatisticas['gols_pro'] += intval($jogo['gols_pro']);
        $estatisticas['gols_contra'] += intval($jogo['gols_contra']);
        
        switch ($jogo['resultado']) {
            case 'V':
                $estatisticas['vitorias']++;
                $estatisticas['pts_ganhos'] += 3;
                break;
            case 'E':
                $estatisticas['empates']++;
                $estatisticas['pts_ganhos'] += 1;
                break;
            case 'D':
                $estatisticas['derrotas']++;
                break;
        }
    }
    
    $estatisticas['saldo_gols'] = $estatisticas['gols_pro'] - $estatisticas['gols_contra'];
    $estatisticas['aprov_total'] = $estatisticas['jogos'] > 0 ? 
        round(($estatisticas['pts_ganhos'] / ($estatisticas['jogos'] * 3)) * 100, 1) : 0;
    
    return $estatisticas;
}

// Função para calcular estatísticas como mandante
function calcularEstatisticasMandante($db, $idfase, $equipe_id, $rodada_atual) {
    $sql_jogos = "
        SELECT 
            j.gol_mandante as gols_pro,
            j.gol_visitante as gols_contra,
            CASE 
                WHEN j.gol_mandante > j.gol_visitante THEN 'V'
                WHEN j.gol_mandante = j.gol_visitante THEN 'E'
                ELSE 'D'
            END as resultado
        FROM jogos j
        WHERE j.idfase = :idfase 
          AND j.idmandante = :equipe_id
          AND j.rodada <= :rodada_atual
          AND j.realizado = 1
    ";
    
    $stmt = $db->prepare($sql_jogos);
    $stmt->bindValue(':equipe_id', $equipe_id, SQLITE3_INTEGER);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada_atual', $rodada_atual, SQLITE3_INTEGER);
    $result = $stmt->execute();
    
    $estatisticas = [
        'jogos' => 0,
        'vitorias' => 0,
        'empates' => 0,
        'derrotas' => 0,
        'gols_pro' => 0,
        'gols_contra' => 0,
        'pts_ganhos' => 0,
        'saldo_gols' => 0
    ];
    
    while ($jogo = $result->fetchArray(SQLITE3_ASSOC)) {
        $estatisticas['jogos']++;
        $estatisticas['gols_pro'] += intval($jogo['gols_pro']);
        $estatisticas['gols_contra'] += intval($jogo['gols_contra']);
        
        switch ($jogo['resultado']) {
            case 'V':
                $estatisticas['vitorias']++;
                $estatisticas['pts_ganhos'] += 3;
                break;
            case 'E':
                $estatisticas['empates']++;
                $estatisticas['pts_ganhos'] += 1;
                break;
            case 'D':
                $estatisticas['derrotas']++;
                break;
        }
    }
    
    $estatisticas['saldo_gols'] = $estatisticas['gols_pro'] - $estatisticas['gols_contra'];
    $estatisticas['aprov_total'] = $estatisticas['jogos'] > 0 ? 
        round(($estatisticas['pts_ganhos'] / ($estatisticas['jogos'] * 3)) * 100, 1) : 0;
    
    return $estatisticas;
}

// Função para calcular estatísticas como visitante
function calcularEstatisticasVisitante($db, $idfase, $equipe_id, $rodada_atual) {
    $sql_jogos = "
        SELECT 
            j.gol_visitante as gols_pro,
            j.gol_mandante as gols_contra,
            CASE 
                WHEN j.gol_visitante > j.gol_mandante THEN 'V'
                WHEN j.gol_visitante = j.gol_mandante THEN 'E'
                ELSE 'D'
            END as resultado
        FROM jogos j
        WHERE j.idfase = :idfase 
          AND j.idvisitante = :equipe_id
          AND j.rodada <= :rodada_atual
          AND j.realizado = 1
    ";
    
    $stmt = $db->prepare($sql_jogos);
    $stmt->bindValue(':equipe_id', $equipe_id, SQLITE3_INTEGER);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada_atual', $rodada_atual, SQLITE3_INTEGER);
    $result = $stmt->execute();
    
    $estatisticas = [
        'jogos' => 0,
        'vitorias' => 0,
        'empates' => 0,
        'derrotas' => 0,
        'gols_pro' => 0,
        'gols_contra' => 0,
        'pts_ganhos' => 0,
        'saldo_gols' => 0
    ];
    
    while ($jogo = $result->fetchArray(SQLITE3_ASSOC)) {
        $estatisticas['jogos']++;
        $estatisticas['gols_pro'] += intval($jogo['gols_pro']);
        $estatisticas['gols_contra'] += intval($jogo['gols_contra']);
        
        switch ($jogo['resultado']) {
            case 'V':
                $estatisticas['vitorias']++;
                $estatisticas['pts_ganhos'] += 3;
                break;
            case 'E':
                $estatisticas['empates']++;
                $estatisticas['pts_ganhos'] += 1;
                break;
            case 'D':
                $estatisticas['derrotas']++;
                break;
        }
    }
    
    $estatisticas['saldo_gols'] = $estatisticas['gols_pro'] - $estatisticas['gols_contra'];
    $estatisticas['aprov_total'] = $estatisticas['jogos'] > 0 ? 
        round(($estatisticas['pts_ganhos'] / ($estatisticas['jogos'] * 3)) * 100, 1) : 0;
    
    return $estatisticas;
}

// NOVA FUNÇÃO: Calcular estatísticas numéricas da fase/grupo
function calcularEstatisticasNumeros($db, $idfase, $grupo_nome, $max_rod_calc, $rodadas_totais, $tipo_fase) {
    $estatisticas = [
        'media_gols' => 0,
        'partidas_disputadas' => 0,
        'partidas_restantes' => 0,
        'placar_elastico' => ['placar' => '0-0', 'total_gols' => 0],
        'placar_frequente' => ['placar' => 'N/A', 'frequencia' => 0],
        'melhor_ataque' => ['equipe' => 'N/A', 'gols' => 0],
        'pior_ataque' => ['equipe' => 'N/A', 'gols' => 9999],
        'melhor_defesa' => ['equipe' => 'N/A', 'gols' => 9999],
        'pior_defesa' => ['equipe' => 'N/A', 'gols' => 0],
        'melhor_mandante' => ['equipe' => 'N/A', 'pontos' => 0],
        'melhor_visitante' => ['equipe' => 'N/A', 'pontos' => 0],
        'fase_concluida' => false
    ];
    
    // Verificar se a fase está concluída
    $sql_concluida = "SELECT COUNT(*) as pendentes FROM jogos 
                      WHERE idfase = :idfase AND realizado = 0";
    $stmt = $db->prepare($sql_concluida);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $result = $stmt->execute();
    $row = $result->fetchArray(SQLITE3_ASSOC);
    $pendentes = $row['pendentes'] ?? 0;
    
    // Verificar se está arquivada
    $sql_arquivo = "SELECT arquivo FROM temporadas t 
                    JOIN fases f ON t.idtemporada = f.idtemporada 
                    WHERE f.idfase = :idfase";
    $stmt = $db->prepare($sql_arquivo);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $result = $stmt->execute();
    $row = $result->fetchArray(SQLITE3_ASSOC);
    $arquivada = $row['arquivo'] ?? 0;
    
    $estatisticas['fase_concluida'] = ($pendentes == 0) || ($arquivada == 1);
    
    // Calcular partidas disputadas e restantes
    $sql_total_jogos = "SELECT COUNT(*) as total_jogos FROM jogos 
                        WHERE idfase = :idfase" . 
                       ($grupo_nome != 'Único' ? " AND (grupo = :grupo OR grupo IS NULL)" : "");
    
    $stmt = $db->prepare($sql_total_jogos);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    if ($grupo_nome != 'Único') {
        $stmt->bindValue(':grupo', $grupo_nome);
    }
    $result = $stmt->execute();
    $row = $result->fetchArray(SQLITE3_ASSOC);
    $total_jogos = $row['total_jogos'] ?? 0;
    
    $sql_realizados = "SELECT COUNT(*) as realizados FROM jogos 
                       WHERE idfase = :idfase AND realizado = 1" . 
                      ($grupo_nome != 'Único' ? " AND (grupo = :grupo OR grupo IS NULL)" : "");
    
    $stmt = $db->prepare($sql_realizados);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    if ($grupo_nome != 'Único') {
        $stmt->bindValue(':grupo', $grupo_nome);
    }
    $result = $stmt->execute();
    $row = $result->fetchArray(SQLITE3_ASSOC);
    $realizados = $row['realizados'] ?? 0;
    
    $estatisticas['partidas_disputadas'] = $realizados;
    $estatisticas['partidas_restantes'] = $total_jogos - $realizados;
    
    // Calcular média de gols por partida
    $sql_gols = "SELECT SUM(gol_mandante + gol_visitante) as total_gols 
                 FROM jogos 
                 WHERE idfase = :idfase AND realizado = 1" . 
                ($grupo_nome != 'Único' ? " AND (grupo = :grupo OR grupo IS NULL)" : "");
    
    $stmt = $db->prepare($sql_gols);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    if ($grupo_nome != 'Único') {
        $stmt->bindValue(':grupo', $grupo_nome);
    }
    $result = $stmt->execute();
    $row = $result->fetchArray(SQLITE3_ASSOC);
    $total_gols = $row['total_gols'] ?? 0;
    
    $estatisticas['media_gols'] = $realizados > 0 ? round($total_gols / $realizados, 2) : 0;
    
    // Encontrar placar mais elástico e mais frequente
    $sql_placares = "SELECT gol_mandante, gol_visitante, 
                     COUNT(*) as frequencia
                     FROM jogos 
                     WHERE idfase = :idfase AND realizado = 1" . 
                    ($grupo_nome != 'Único' ? " AND (grupo = :grupo OR grupo IS NULL)" : "") .
                    " GROUP BY gol_mandante, gol_visitante";
    
    $stmt = $db->prepare($sql_placares);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    if ($grupo_nome != 'Único') {
        $stmt->bindValue(':grupo', $grupo_nome);
    }
    $result = $stmt->execute();
    
    $placares = [];
    while ($row = $result->fetchArray(SQLITE3_ASSOC)) {
        $gols_m = intval($row['gol_mandante']);
        $gols_v = intval($row['gol_visitante']);
        $total_gols_jogo = $gols_m + $gols_v;
        $placar_str = $gols_m . '-' . $gols_v;
        
        $placares[$placar_str] = [
            'frequencia' => intval($row['frequencia']),
            'total_gols' => $total_gols_jogo
        ];
        
        // Atualizar placar mais elástico
        if ($total_gols_jogo > $estatisticas['placar_elastico']['total_gols']) {
            $estatisticas['placar_elastico'] = [
                'placar' => $placar_str,
                'total_gols' => $total_gols_jogo
            ];
        }
        
        // Atualizar placar mais frequente
        if ($row['frequencia'] > $estatisticas['placar_frequente']['frequencia']) {
            $estatisticas['placar_frequente'] = [
                'placar' => $placar_str,
                'frequencia' => intval($row['frequencia'])
            ];
        }
    }
    
    // Estatísticas das equipes (melhor/pior ataque/defesa)
    $sql_estat_equipes = "
        SELECT e.apelido, 
               s.gols_pro, 
               s.gols_contra,
               m.pts_ganhos as pts_mandante,
               v.pts_ganhos as pts_visitante
        FROM estats s
        JOIN equipes e ON s.equipe = e.idequipe
        LEFT JOIN (
            SELECT equipe, SUM(CASE 
                WHEN resultado = 'V' THEN 3
                WHEN resultado = 'E' THEN 1
                ELSE 0
            END) as pts_ganhos
            FROM (
                SELECT idmandante as equipe,
                       CASE 
                           WHEN gol_mandante > gol_visitante THEN 'V'
                           WHEN gol_mandante = gol_visitante THEN 'E'
                           ELSE 'D'
                       END as resultado
                FROM jogos
                WHERE idfase = :idfase AND realizado = 1
                " . ($grupo_nome != 'Único' ? " AND (grupo = :grupo OR grupo IS NULL)" : "") . "
            )
            GROUP BY equipe
        ) m ON s.equipe = m.equipe
        LEFT JOIN (
            SELECT equipe, SUM(CASE 
                WHEN resultado = 'V' THEN 3
                WHEN resultado = 'E' THEN 1
                ELSE 0
            END) as pts_ganhos
            FROM (
                SELECT idvisitante as equipe,
                       CASE 
                           WHEN gol_visitante > gol_mandante THEN 'V'
                           WHEN gol_visitante = gol_mandante THEN 'E'
                           ELSE 'D'
                       END as resultado
                FROM jogos
                WHERE idfase = :idfase AND realizado = 1
                " . ($grupo_nome != 'Único' ? " AND (grupo = :grupo OR grupo IS NULL)" : "") . "
            )
            GROUP BY equipe
        ) v ON s.equipe = v.equipe
        WHERE s.idfase = :idfase AND s.rodada = :rodada
        " . ($grupo_nome != 'Único' ? " AND (s.grupo = :grupo OR s.grupo IS NULL)" : "") . "
    ";
    
    $stmt = $db->prepare($sql_estat_equipes);
    $stmt->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
    $stmt->bindValue(':rodada', $max_rod_calc, SQLITE3_INTEGER);
    if ($grupo_nome != 'Único') {
        $stmt->bindValue(':grupo', $grupo_nome);
    }
    $result = $stmt->execute();
    
    while ($row = $result->fetchArray(SQLITE3_ASSOC)) {
        $gols_pro = intval($row['gols_pro'] ?? 0);
        $gols_contra = intval($row['gols_contra'] ?? 0);
        $pts_mandante = intval($row['pts_mandante'] ?? 0);
        $pts_visitante = intval($row['pts_visitante'] ?? 0);
        
        // Melhor ataque
        if ($gols_pro > $estatisticas['melhor_ataque']['gols']) {
            $estatisticas['melhor_ataque'] = [
                'equipe' => $row['apelido'],
                'gols' => $gols_pro
            ];
        }
        
        // Pior ataque (considerando times com pelo menos 1 jogo)
        if ($gols_pro < $estatisticas['pior_ataque']['gols'] && $gols_pro >= 0) {
            $estatisticas['pior_ataque'] = [
                'equipe' => $row['apelido'],
                'gols' => $gols_pro
            ];
        }
        
        // Melhor defesa
        if ($gols_contra < $estatisticas['melhor_defesa']['gols']) {
            $estatisticas['melhor_defesa'] = [
                'equipe' => $row['apelido'],
                'gols' => $gols_contra
            ];
        }
        
        // Pior defesa
        if ($gols_contra > $estatisticas['pior_defesa']['gols']) {
            $estatisticas['pior_defesa'] = [
                'equipe' => $row['apelido'],
                'gols' => $gols_contra
            ];
        }
        
        // Melhor mandante
        if ($pts_mandante > $estatisticas['melhor_mandante']['pontos']) {
            $estatisticas['melhor_mandante'] = [
                'equipe' => $row['apelido'],
                'pontos' => $pts_mandante
            ];
        }
        
        // Melhor visitante
        if ($pts_visitante > $estatisticas['melhor_visitante']['pontos']) {
            $estatisticas['melhor_visitante'] = [
                'equipe' => $row['apelido'],
                'pontos' => $pts_visitante
            ];
        }
    }
    
    // Resetar pior ataque se não encontrou ninguém
    if ($estatisticas['pior_ataque']['gols'] == 9999) {
        $estatisticas['pior_ataque']['gols'] = 0;
    }
    
    // Resetar melhor defesa se não encontrou ninguém
    if ($estatisticas['melhor_defesa']['gols'] == 9999) {
        $estatisticas['melhor_defesa']['gols'] = 0;
    }
    
    return $estatisticas;
}

// --- LÓGICA PRINCIPAL ---

$nomecurto = $_GET['nomecurto'] ?? '';
$ano = $_GET['ano'] ?? '';

if (!$nomecurto || !$ano) die("Parâmetros inválidos.");

try {
    $db = conectarDB($db_file);

    // 1. Busca Metadados da Temporada
    $sql_meta = "
        SELECT t.idtemporada, t.ano, t.arquivo, c.nome, c.tipotemp, c.nomecurto
        FROM temporadas t
        JOIN campeonatos c ON t.idcampeonato = c.idcampeonato
        WHERE c.nomecurto = :nc AND t.ano = :ano
    ";
    $stmt = $db->prepare($sql_meta);
    $stmt->bindValue(':nc', $nomecurto);
    $stmt->bindValue(':ano', $ano);
    $res_meta = $stmt->execute();
    $meta = $res_meta->fetchArray(SQLITE3_ASSOC);
    
    if (!$meta) die("Campeonato não encontrado.");

    // Ajuste visual do ano (Bienal)
    $ano_display = ($meta['tipotemp'] == 'bienal') ? ($meta['ano'] - 1) . "/" . $meta['ano'] : $meta['ano'];
    $idtemporada = $meta['idtemporada'];
    $arquivada = $meta['arquivo'];
    $data_geracao = date('d/m/Y H:i');

    // 2. Busca Fases
    $sql_fases = "SELECT * FROM fases WHERE idtemporada = :idtemp ORDER BY idfase DESC";
    $stmt_f = $db->prepare($sql_fases);
    $stmt_f->bindValue(':idtemp', $idtemporada);
    $res_fases = $stmt_f->execute();

    $fases_data = [];

    while ($fase = $res_fases->fetchArray(SQLITE3_ASSOC)) {
        $idfase = $fase['idfase'];
        $tipo_fase = $fase['tipo_fase'];
        $rodadas_totais = intval($fase['rodadas']) ?: 38;
        
        $fase_obj = [
            'idfase' => $idfase,
            'nome' => $fase['nomefase'],
            'tipo' => $tipo_fase,
            'rodadas_totais' => $rodadas_totais,
            'grupos' => [],
            'mata_mata' => [],
            'probabilidades' => [],
            'cruzada' => null,
            'exibir_cruzada' => false,
            'zonas_css' => []
        ];

        // Buscar zonas de classificação para CSS
        $sql_zonas = "SELECT * FROM fase_zonas WHERE idfase = $idfase";
        $res_zonas = $db->query($sql_zonas);
        $zonas_raw = [];
        while ($zona = $res_zonas->fetchArray(SQLITE3_ASSOC)) {
            $zonas_raw[] = $zona;
        }
        
        usort($zonas_raw, function($a, $b) {
            return $a['pos_fim'] - $b['pos_fim'];
        });
        
        $num_zonas = count($zonas_raw);
        foreach ($zonas_raw as $i => $zona) {
            $ratio = $num_zonas > 1 ? $i / ($num_zonas - 1) : 0;
            $hue = 120 * (1 - $ratio);
            $saturation = 70;
            $lightness = $ratio < 0.5 ? 45 : 50;
            
            $cor = "hsl($hue, {$saturation}%, {$lightness}%)";
            
            $fase_obj['zonas_css'][] = [
                'slug' => slugify($zona['nome_zona']),
                'cor' => $cor,
                'nome_zona' => $zona['nome_zona'],
                'pos_fim' => $zona['pos_fim']
            ];
        }

        // === A. LÓGICA DE PONTOS CORRIDOS / GRUPOS ===
        if (in_array($tipo_fase, ['pontos_corridos', 'grupos'])) {
            
            $res_g = $db->query("SELECT DISTINCT grupo FROM estats WHERE idfase = $idfase ORDER BY grupo ASC");
            $grupos_lista = [];
            while ($row_g = $res_g->fetchArray(SQLITE3_ASSOC)) {
                $grupos_lista[] = $row_g['grupo'] ?: 'Único';
            }
            if (empty($grupos_lista)) $grupos_lista = ['Único'];

            $max_rod_calc = $db->querySingle("SELECT MAX(rodada) FROM estats WHERE idfase=$idfase");
            if (!$max_rod_calc) $max_rod_calc = 1;

            foreach ($grupos_lista as $nome_grupo) {
                // 1. Classificação Geral
                $sql_class = "
                    SELECT e.apelido, s.*, 
                           COALESCE(pia.pt_fin_proj_ia, 0) as pt_fin_proj_ia,
                           z.nome_zona
                    FROM estats s
                    JOIN equipes e ON s.equipe = e.idequipe
                    LEFT JOIN fase_zonas z ON (s.pos_camp BETWEEN z.pos_inicio AND z.pos_fim AND z.idfase = s.idfase)
                    LEFT JOIN projecoes_ia pia ON (s.idfase = pia.idfase AND s.rodada = pia.rodada AND s.equipe = pia.equipe)
                    WHERE s.idfase = $idfase AND s.rodada = $max_rod_calc AND (s.grupo = '$nome_grupo' OR s.grupo IS NULL)
                    ORDER BY s.pos_camp ASC
                ";
                
                $res_class = $db->query($sql_class);
                $classificacao_geral = [];
                $times_grupo_ids = [];
                $times_info = [];
                
                while ($time = $res_class->fetchArray(SQLITE3_ASSOC)) {
                    $jogos = intval($time['jogos']);
                    $pts_ganhos = intval($time['pts_ganhos']);
                    
                    $time_info = [
                        'id' => $time['equipe'],
                        'apelido' => $time['apelido'],
                        'pos_camp' => $time['pos_camp'],
                        'var_pos' => intval($time['var_pos'] ?? 0),
                        'pts' => $pts_ganhos,
                        'j' => $jogos,
                        'v' => intval($time['vitorias']),
                        'e' => intval($time['empates']),
                        'd' => intval($time['derrotas']),
                        'gp' => intval($time['gols_pro'] ?? 0),
                        'gc' => intval($time['gols_contra'] ?? 0),
                        'sg' => intval($time['saldo_gols']),
                        'aprov' => round($time['aprov_total'] ?? 0, 0),
                        'pt_max' => $pts_ganhos + (($rodadas_totais - $jogos) * 3),
                        'proj' => intval($time['pt_fin_proj_ia'] ?? 0), // INTEIRO
                        'seq' => intval($time['seq_jogos'] ?? 0),
                        'hist' => isset($time['hist_jogos']) ? str_split($time['hist_jogos']) : [],
                        'zona' => slugify($time['nome_zona'] ?? ''),
                        'nome_zona' => $time['nome_zona'] ?? ''
                    ];
                    
                    $classificacao_geral[] = $time_info;
                    $times_grupo_ids[$time['equipe']] = $time['apelido'];
                    $times_info[$time['equipe']] = $time_info;
                }

                // 2. Classificação Últimas 10 Rodadas
                $classificacao_ultimas10 = [];
                $mostrar_ultimas10 = ($max_rod_calc > 15);
                
                if ($mostrar_ultimas10) {
                    foreach ($times_info as $equipe_id => $time_info) {
                        $estat_ultimas10 = calcularEstatisticasUltimasRodadas($db, $idfase, $equipe_id, $max_rod_calc, 10);
                        
                        $classificacao_ultimas10[] = [
                            'id' => $equipe_id,
                            'apelido' => $time_info['apelido'],
                            'pos_camp' => 0,
                            'var_pos' => 0,
                            'pts' => $estat_ultimas10['pts_ganhos'],
                            'j' => $estat_ultimas10['jogos'],
                            'v' => $estat_ultimas10['vitorias'],
                            'e' => $estat_ultimas10['empates'],
                            'd' => $estat_ultimas10['derrotas'],
                            'gp' => $estat_ultimas10['gols_pro'],
                            'gc' => $estat_ultimas10['gols_contra'],
                            'sg' => $estat_ultimas10['saldo_gols'],
                            'aprov' => $estat_ultimas10['aprov_total'],
                            'pt_max' => 0,
                            'proj' => 0,
                            'seq' => 0,
                            'hist' => [],
                            'zona' => ''
                        ];
                    }
                    
                    usort($classificacao_ultimas10, function($a, $b) {
                        if ($b['pts'] != $a['pts']) return $b['pts'] - $a['pts'];
                        if ($b['v'] != $a['v']) return $b['v'] - $a['v'];
                        if ($b['sg'] != $a['sg']) return $b['sg'] - $a['sg'];
                        if ($b['gp'] != $a['gp']) return $b['gp'] - $a['gp'];
                        return 0;
                    });
                    
                    foreach ($classificacao_ultimas10 as $i => &$time) {
                        $time['pos_camp'] = $i + 1;
                    }
                }

                // 3. Classificação Turno e Returno
                $classificacao_turno = [];
                $classificacao_returno = [];
                $mostrar_turno_returno = false;
                
                $num_times = count($classificacao_geral);
                $rodadas_turno_returno = ($num_times - 1) * 2;
                
                if ($rodadas_totais == $rodadas_turno_returno && $max_rod_calc > ($rodadas_totais / 2 + 1)) {
                    $mostrar_turno_returno = true;
                    $rodada_meio = intval($rodadas_totais / 2);
                    
                    foreach ($times_info as $equipe_id => $time_info) {
                        $estat_turno = calcularEstatisticasPeriodo($db, $idfase, $equipe_id, 1, $rodada_meio);
                        
                        $classificacao_turno[] = [
                            'id' => $equipe_id,
                            'apelido' => $time_info['apelido'],
                            'pos_camp' => 0,
                            'var_pos' => 0,
                            'pts' => $estat_turno['pts_ganhos'],
                            'j' => $estat_turno['jogos'],
                            'v' => $estat_turno['vitorias'],
                            'e' => $estat_turno['empates'],
                            'd' => $estat_turno['derrotas'],
                            'gp' => $estat_turno['gols_pro'],
                            'gc' => $estat_turno['gols_contra'],
                            'sg' => $estat_turno['saldo_gols'],
                            'aprov' => $estat_turno['aprov_total'],
                            'pt_max' => 0,
                            'proj' => 0,
                            'seq' => 0,
                            'hist' => [],
                            'zona' => ''
                        ];
                        
                        $estat_returno = calcularEstatisticasPeriodo($db, $idfase, $equipe_id, $rodada_meio + 1, $max_rod_calc);
                        
                        $classificacao_returno[] = [
                            'id' => $equipe_id,
                            'apelido' => $time_info['apelido'],
                            'pos_camp' => 0,
                            'var_pos' => 0,
                            'pts' => $estat_returno['pts_ganhos'],
                            'j' => $estat_returno['jogos'],
                            'v' => $estat_returno['vitorias'],
                            'e' => $estat_returno['empates'],
                            'd' => $estat_returno['derrotas'],
                            'gp' => $estat_returno['gols_pro'],
                            'gc' => $estat_returno['gols_contra'],
                            'sg' => $estat_returno['saldo_gols'],
                            'aprov' => $estat_returno['aprov_total'],
                            'pt_max' => 0,
                            'proj' => 0,
                            'seq' => 0,
                            'hist' => [],
                            'zona' => ''
                        ];
                    }
                    
                    usort($classificacao_turno, function($a, $b) {
                        if ($b['pts'] != $a['pts']) return $b['pts'] - $a['pts'];
                        if ($b['v'] != $a['v']) return $b['v'] - $a['v'];
                        if ($b['sg'] != $a['sg']) return $b['sg'] - $a['sg'];
                        if ($b['gp'] != $a['gp']) return $b['gp'] - $a['gp'];
                        return 0;
                    });
                    
                    usort($classificacao_returno, function($a, $b) {
                        if ($b['pts'] != $a['pts']) return $b['pts'] - $a['pts'];
                        if ($b['v'] != $a['v']) return $b['v'] - $a['v'];
                        if ($b['sg'] != $a['sg']) return $b['sg'] - $a['sg'];
                        if ($b['gp'] != $a['gp']) return $b['gp'] - $a['gp'];
                        return 0;
                    });
                    
                    foreach ($classificacao_turno as $i => &$time) {
                        $time['pos_camp'] = $i + 1;
                    }
                    foreach ($classificacao_returno as $i => &$time) {
                        $time['pos_camp'] = $i + 1;
                    }
                }

                // 4. Classificação Mandante
                $classificacao_mandante = [];
                foreach ($times_info as $equipe_id => $time_info) {
                    $estat_mandante = calcularEstatisticasMandante($db, $idfase, $equipe_id, $max_rod_calc);
                    
                    $classificacao_mandante[] = [
                        'id' => $equipe_id,
                        'apelido' => $time_info['apelido'],
                        'pos_camp' => 0,
                        'var_pos' => 0,
                        'pts' => $estat_mandante['pts_ganhos'],
                        'j' => $estat_mandante['jogos'],
                        'v' => $estat_mandante['vitorias'],
                        'e' => $estat_mandante['empates'],
                        'd' => $estat_mandante['derrotas'],
                        'gp' => $estat_mandante['gols_pro'],
                        'gc' => $estat_mandante['gols_contra'],
                        'sg' => $estat_mandante['saldo_gols'],
                        'aprov' => $estat_mandante['aprov_total'],
                        'pt_max' => 0,
                        'proj' => 0,
                        'seq' => 0,
                        'hist' => [],
                        'zona' => ''
                    ];
                }
                
                usort($classificacao_mandante, function($a, $b) {
                    if ($b['pts'] != $a['pts']) return $b['pts'] - $a['pts'];
                    if ($b['v'] != $a['v']) return $b['v'] - $a['v'];
                    if ($b['sg'] != $a['sg']) return $b['sg'] - $a['sg'];
                    if ($b['gp'] != $a['gp']) return $b['gp'] - $a['gp'];
                    return 0;
                });
                
                foreach ($classificacao_mandante as $i => &$time) {
                    $time['pos_camp'] = $i + 1;
                }

                // 5. Classificação Visitante
                $classificacao_visitante = [];
                foreach ($times_info as $equipe_id => $time_info) {
                    $estat_visitante = calcularEstatisticasVisitante($db, $idfase, $equipe_id, $max_rod_calc);
                    
                    $classificacao_visitante[] = [
                        'id' => $equipe_id,
                        'apelido' => $time_info['apelido'],
                        'pos_camp' => 0,
                        'var_pos' => 0,
                        'pts' => $estat_visitante['pts_ganhos'],
                        'j' => $estat_visitante['jogos'],
                        'v' => $estat_visitante['vitorias'],
                        'e' => $estat_visitante['empates'],
                        'd' => $estat_visitante['derrotas'],
                        'gp' => $estat_visitante['gols_pro'],
                        'gc' => $estat_visitante['gols_contra'],
                        'sg' => $estat_visitante['saldo_gols'],
                        'aprov' => $estat_visitante['aprov_total'],
                        'pt_max' => 0,
                        'proj' => 0,
                        'seq' => 0,
                        'hist' => [],
                        'zona' => ''
                    ];
                }
                
                usort($classificacao_visitante, function($a, $b) {
                    if ($b['pts'] != $a['pts']) return $b['pts'] - $a['pts'];
                    if ($b['v'] != $a['v']) return $b['v'] - $a['v'];
                    if ($b['sg'] != $a['sg']) return $b['sg'] - $a['sg'];
                    if ($b['gp'] != $a['gp']) return $b['gp'] - $a['gp'];
                    return 0;
                });
                
                foreach ($classificacao_visitante as $i => &$time) {
                    $time['pos_camp'] = $i + 1;
                }
                
                // 6. Estatísticas Numéricas
                $estatisticas_numeros = calcularEstatisticasNumeros($db, $idfase, $nome_grupo, $max_rod_calc, $rodadas_totais, $tipo_fase);
                
                // 7. Verificar se há campeão
                $campeao_info = null;
                if ($tipo_fase == 'pontos_corridos' && count($grupos_lista) == 1 && !empty($classificacao_geral)) {
                    // Verificar se a fase está concluída ou arquivada
                    $fase_concluida = $estatisticas_numeros['fase_concluida'];
                    
                    // Buscar equipes com probabilidade para a faixa "Título"
                    $sql_prob_titulo = "
                        SELECT e.apelido, p.probabilidade
                        FROM projecoes_faixa p
                        JOIN equipes e ON p.equipe = e.idequipe
                        WHERE p.idfase = :idfase 
                          AND p.rodada = :rodada
                          AND p.nome_faixa = 'Título'
                          AND p.probabilidade > 0
                        ORDER BY p.probabilidade DESC
                    ";
                    $stmt_prob = $db->prepare($sql_prob_titulo);
                    $stmt_prob->bindValue(':idfase', $idfase, SQLITE3_INTEGER);
                    $stmt_prob->bindValue(':rodada', $max_rod_calc, SQLITE3_INTEGER);
                    $result_prob = $stmt_prob->execute();
                    
                    $equipes_titulo = [];
                    while ($row = $result_prob->fetchArray(SQLITE3_ASSOC)) {
                        $equipes_titulo[] = [
                            'apelido' => $row['apelido'],
                            'probabilidade' => floatval($row['probabilidade'])
                        ];
                    }
                    
                    // Se a fase está concluída ou arquivada, o campeão é o primeiro da classificação
                    if ($fase_concluida) {
                        $campeao_info = [
                            'equipe' => $classificacao_geral[0]['apelido'],
                            'probabilidade' => 100
                        ];
                    } 
                    // Se não, verificar se há apenas uma equipe na faixa "Título"
                    elseif (count($equipes_titulo) == 1 && floatval($equipes_titulo[0]['probabilidade']) >= 1.0) {
                        $campeao_info = [
                            'equipe' => $equipes_titulo[0]['apelido'],
                            'probabilidade' => floatval($equipes_titulo[0]['probabilidade']) * 100
                        ];
                    }
                }

                // 8. Jogos - Carrossel
                $sql_jogos = "
                    SELECT j.*, em.apelido as mandante, ev.apelido as visitante 
                    FROM jogos j
                    JOIN equipes em ON j.idmandante = em.idequipe
                    JOIN equipes ev ON j.idvisitante = ev.idequipe
                    WHERE j.idfase=$idfase AND (j.grupo='$nome_grupo' OR j.grupo IS NULL)
                    ORDER BY j.rodada, j.data, j.hora
                ";
                $res_jogos = $db->query($sql_jogos);
                $jogos_por_rodada = [];
                
                while($jogo = $res_jogos->fetchArray(SQLITE3_ASSOC)) {
                    $rodada = $jogo['rodada'];
                    if (!isset($jogos_por_rodada[$rodada])) {
                        $jogos_por_rodada[$rodada] = [];
                    }
                    $jogos_por_rodada[$rodada][] = [
                        'mandante' => $jogo['mandante'],
                        'visitante' => $jogo['visitante'],
                        'gols_m' => $jogo['gol_mandante'],
                        'gols_v' => $jogo['gol_visitante'],
                        'data_hora' => formatarDataHora($jogo['data'], $jogo['hora']),
                        'jogorealizado' => boolval($jogo['realizado']),
                        'rodada' => $rodada
                    ];
                }

                // 9. Tabela Cruzada com cores para turno/returno
                $qtd_times = count($classificacao_geral);
                $qtd_rodadas_fase = $rodadas_totais;
                $eh_formato_suico = ($tipo_fase == 'pontos_corridos' && $qtd_rodadas_fase < ($qtd_times - 1));
                
                if (!$eh_formato_suico && $tipo_fase == 'pontos_corridos' && count($grupos_lista) == 1) {
                    $fase_obj['exibir_cruzada'] = true;
                    
                    $sql_all_j = "SELECT j.idmandante, j.idvisitante, j.gol_mandante, j.gol_visitante, j.data, j.realizado, j.rodada
                                 FROM jogos j WHERE idfase=$idfase";
                    $res_all = $db->query($sql_all_j);
                    
                    $matriz = [];
                    foreach($times_grupo_ids as $id1 => $n1) {
                        foreach($times_grupo_ids as $id2 => $n2) {
                            $matriz[$n1][$n2] = ['texto' => '', 'class' => '', 'rodada' => 0];
                            if($id1 == $id2) $matriz[$n1][$n2] = ['texto' => '', 'class' => 'tc-diag', 'rodada' => 0];
                        }
                    }
                    
                    while($j = $res_all->fetchArray(SQLITE3_ASSOC)) {
                        $m_id = $j['idmandante'];
                        $v_id = $j['idvisitante'];
                        if (isset($times_grupo_ids[$m_id]) && isset($times_grupo_ids[$v_id])) {
                            $m_nome = $times_grupo_ids[$m_id];
                            $v_nome = $times_grupo_ids[$v_id];
                            
                            $rodada_jogo = intval($j['rodada']);
                            $rodada_meio = intval($rodadas_totais / 2);
                            $eh_turno = ($rodada_jogo <= $rodada_meio);
                            
                            $classe_turno_returno = $eh_turno ? 'tc-turno' : 'tc-returno';
                            
                            if ($j['realizado']) {
                                $matriz[$m_nome][$v_nome] = [
                                    'texto' => intval($j['gol_mandante']) . "-" . intval($j['gol_visitante']),
                                    'class' => 'tc-placar ' . $classe_turno_returno,
                                    'rodada' => $rodada_jogo
                                ];
                            } else {
                                $dt_curta = formatarDataCurta($j['data']);
                                $matriz[$m_nome][$v_nome] = [
                                    'texto' => $dt_curta ?: "A def.",
                                    'class' => ($dt_curta ? 'tc-data' : 'tc-adef') . ' ' . $classe_turno_returno,
                                    'rodada' => $rodada_jogo
                                ];
                            }
                        }
                    }
                    $fase_obj['cruzada'] = [
                        'times' => array_values($times_grupo_ids),
                        'dados' => $matriz,
                        'rodada_meio' => isset($rodada_meio) ? $rodada_meio : 0
                    ];
                }

                $fase_obj['grupos'][] = [
                    'nome' => $nome_grupo,
                    'classificacao_geral' => $classificacao_geral,
                    'classificacao_ultimas10' => $classificacao_ultimas10,
                    'classificacao_turno' => $classificacao_turno,
                    'classificacao_returno' => $classificacao_returno,
                    'classificacao_mandante' => $classificacao_mandante,
                    'classificacao_visitante' => $classificacao_visitante,
                    'estatisticas_numeros' => $estatisticas_numeros,
                    'campeao' => $campeao_info,
                    'mostrar_ultimas10' => $mostrar_ultimas10,
                    'mostrar_turno_returno' => $mostrar_turno_returno,
                    'jogos' => $jogos_por_rodada,
                    'max_rod_calc' => $max_rod_calc,
                    'rodadas_totais' => $rodadas_totais,
                    'tipo_fase' => $tipo_fase
                ];
            }
        } 
        // === B. LÓGICA DE MATA-MATA ===
        elseif ($tipo_fase == 'mata_mata') {
            $sql_mm = "
                SELECT j.grupo as chave, j.data, j.hora, j.gol_mandante, j.gol_visitante, j.penalti1, j.penalti2,
                       em.apelido as mandante, ev.apelido as visitante
                FROM jogos j
                JOIN equipes em ON j.idmandante = em.idequipe
                JOIN equipes ev ON j.idvisitante = ev.idequipe
                WHERE j.idfase = $idfase
                ORDER BY j.grupo, j.data
            ";
            $res_mm = $db->query($sql_mm);
            $chaves = [];
            
            while($mm = $res_mm->fetchArray(SQLITE3_ASSOC)) {
                $chave = $mm['chave'] ?: 'Jogos';
                if (!isset($chaves[$chave])) $chaves[$chave] = [];
                
                $chaves[$chave][] = [
                    'mandante' => $mm['mandante'],
                    'visitante' => $mm['visitante'],
                    'gol_mandante' => $mm['gol_mandante'],
                    'gol_visitante' => $mm['gol_visitante'],
                    'penalti1' => $mm['penalti1'],
                    'penalti2' => $mm['penalti2'],
                    'data_hora' => formatarDataHora($mm['data'], $mm['hora']),
                    'jogorealizado' => $mm['gol_mandante'] !== null
                ];
            }
            $fase_obj['mata_mata'] = $chaves;
        }

        // === C. PROBABILIDADES ===
        $sql_max_prob = "SELECT MAX(rodada) FROM projecoes_faixa WHERE idfase = $idfase";
        $ultima_rodada_prob = $db->querySingle($sql_max_prob);

        if ($ultima_rodada_prob) {
            $sql_prob = "
                SELECT e.apelido, p.probabilidade, p.nome_faixa
                FROM projecoes_faixa p
                JOIN equipes e ON p.equipe = e.idequipe
                WHERE p.idfase = $idfase AND p.rodada = $ultima_rodada_prob AND p.probabilidade > 0
                ORDER BY p.nome_faixa, p.probabilidade DESC
            ";
            $res_prob = $db->query($sql_prob);
            $probabilidades = [];
            while($p = $res_prob->fetchArray(SQLITE3_ASSOC)) {
                $faixa = $p['nome_faixa'];
                if (!isset($probabilidades[$faixa])) {
                    $probabilidades[$faixa] = [];
                }
                $probabilidades[$faixa][] = [
                    'apelido' => $p['apelido'],
                    'probabilidade' => floatval($p['probabilidade'])
                ];
            }
            $fase_obj['probabilidades'] = $probabilidades;
        }

        // Aplica 🏆 / C / R quando a probabilidade chega a 100%.
        aplicarGarantias100($fase_obj, $db, $idfase, $ultima_rodada_prob ?: 1);

        $fases_data[] = $fase_obj;
    }

    $db->close();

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
            --mm-border: #444;
            --prob-bg: #252525;
            --footer-color: #888;
            --card-bg: #252525;
            --card-border: #444;
            --stat-card-bg: #2d2d2d;
            --stat-value-color: #bb86fc;
        }
        
        body { 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            background-color: var(--bg-color); 
            margin: 0; 
            padding: 20px; 
            color: var(--text-color);
            transition: background-color 0.3s, color 0.3s;
        }
        a { text-decoration: none; color: var(--link-color); transition: 0.2s; }
        a:hover { text-decoration: underline; color: var(--link-hover); }
        
        .container { 
            max-width: 1280px; 
            margin: 0 auto; 
            background: var(--container-bg); 
            padding: 30px; 
            box-shadow: 0 2px 12px rgba(0,0,0,0.08); 
            border-radius: 12px;
            transition: background-color 0.3s;
        }

        /* --- CONTROLES DO MODO --- */
        .nav-topo { 
            margin-bottom: 20px; 
            font-size: 0.9rem; 
            font-weight: 600; 
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .modo-toggle {
            background: var(--table-header-bg);
            border: 1px solid var(--border-color);
            color: var(--text-color);
            padding: 5px 10px;
            border-radius: 20px;
            cursor: pointer;
            font-size: 0.8rem;
            display: flex;
            align-items: center;
            gap: 5px;
            transition: all 0.3s;
        }
        
        .modo-toggle:hover {
            background: var(--header-bg);
        }

        /* --- CABEÇALHO --- */
        header { text-align: center; margin-bottom: 40px; border-bottom: 1px solid var(--border-color); padding-bottom: 20px; }
        h1 { margin: 0; color: var(--text-color); font-size: 2.2rem; letter-spacing: -0.5px; }
        .sub-titulo { color: var(--table-header-color); font-size: 1rem; margin-top: 5px; }
        .ano-badge { 
            background-color: var(--ano-badge-bg); 
            color: var(--ano-badge-color); 
            padding: 2px 8px; 
            border-radius: 6px; 
            font-size: 0.6em; 
            vertical-align: middle; 
            position: relative; 
            top: -4px; 
        }

        /* --- FASES --- */
        section.fase-wrapper { margin-bottom: 60px; }
        h2.fase-titulo { 
            background: var(--header-bg); 
            padding: 15px 20px; 
            border-radius: 8px; 
            font-size: 1.5rem; 
            color: var(--text-color); 
            border-left: 6px solid #1877f2; 
            margin-bottom: 25px; 
        }

        /* --- GRUPOS --- */
        .grupo-container { margin-bottom: 40px; border: 1px solid var(--border-color); border-radius: 10px; overflow: hidden; }
        .grupo-header { background: #333; color: #fff; padding: 10px 20px; font-size: 1.1rem; font-weight: bold; }
        .grupo-body { padding: 20px; overflow-x: auto; }

        /* --- ABAS DE CLASSIFICAÇÃO --- */
        .abas-classificacao { display: flex; border-bottom: 1px solid var(--border-color); margin-bottom: 20px; flex-wrap: wrap; }
        .aba-classificacao { 
            padding: 10px 20px; 
            background: var(--header-bg); 
            border: 1px solid var(--border-color); 
            border-bottom: none; 
            cursor: pointer; 
            margin-right: 5px; 
            margin-bottom: 5px;
            border-radius: 8px 8px 0 0; 
            transition: all 0.3s; 
        }
        .aba-classificacao:hover { background: var(--table-header-bg); }
        .aba-classificacao.ativa { background: #007bff; color: white; border-color: #007bff; }
        .conteudo-classificacao { display: none; }
        .conteudo-classificacao.ativa { display: block; }

        /* --- TABELA DE CLASSIFICAÇÃO --- */
        table.tabela-classificacao { width: 100%; border-collapse: collapse; font-size: 0.9rem; min-width: 900px; margin-bottom: 30px; }
        table.tabela-classificacao th, table.tabela-classificacao td { padding: 10px 8px; text-align: center; border-bottom: 1px solid var(--border-color); }
        table.tabela-classificacao th { background-color: var(--table-header-bg); color: var(--table-header-color); font-weight: 700; text-transform: uppercase; font-size: 0.75rem; }
        
        /* Colunas Específicas */
        .col-pos { font-weight: bold; font-size: 1rem; width: 50px; position: relative; }
        .col-time { text-align: left !important; font-weight: 600; min-width: 180px; color: var(--text-color); }
        .col-pts { background-color: rgba(24, 119, 242, 0.1); font-weight: bold; color: #1877f2; font-size: 1.05rem; }
        .col-destaque { font-weight: bold; }
        .col-proj { background-color: rgba(176, 141, 85, 0.1); color: #b08d55; font-style: italic; border-left: 2px solid #fceccf; }
        .col-seq { font-weight: bold; font-size: 0.85rem; }

        /* Variação de Posição */
        .var-pos { font-size: 0.7rem; display: block; margin-top: 2px; }
        .var-up { color: #2e7d32; } 
        .var-down { color: #c62828; } 
        .var-eq { color: #b0b3b8; }

        /* Histórico (Bolinhas) */
        .hist-flex { display: flex; gap: 2px; justify-content: center; }
        .bolinha { width: 18px; height: 18px; border-radius: 50%; color: #fff; font-size: 10px; line-height: 18px; font-weight: bold; text-align: center; }
        .b-V { background-color: #2e7d32; } /* Verde */
        .b-E { background-color: #aab; }    /* Cinza/Azulado */
        .b-D { background-color: #c62828; } /* Vermelho */

        /* Emoji de Campeão */
        .campeao-emoji { 
            font-size: 1.2em; 
            margin-left: 5px; 
            animation: pulse 2s infinite;
            vertical-align: middle;
        }
        .garantia-selo {
            font-weight: 800;
            font-size: 0.95em;
            margin-left: 5px;
            vertical-align: middle;
        }
        .legenda-simbolo {
            font-weight: 800;
            min-width: 18px;
            display: inline-block;
            text-align: center;
        }
        
        @keyframes pulse {
            0% { transform: scale(1); }
            50% { transform: scale(1.2); }
            100% { transform: scale(1); }
        }

        /* --- ESTATÍSTICAS NUMÉRICAS (NOVA ABA) --- */
        .estatisticas-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        
        .estatistica-card {
            background: var(--stat-card-bg);
            border: 1px solid var(--card-border);
            border-radius: 10px;
            padding: 20px;
            transition: transform 0.3s, box-shadow 0.3s;
        }
        
        .estatistica-card:hover {
            transform: translateY(-5px);
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }
        
        .estatistica-titulo {
            font-size: 0.9rem;
            color: var(--table-header-color);
            margin-bottom: 10px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        
        .estatistica-valor {
            font-size: 1.8rem;
            font-weight: bold;
            color: var(--stat-value-color);
            margin-bottom: 5px;
        }
        
        .estatistica-detalhe {
            font-size: 0.9rem;
            color: var(--text-color);
        }
        
        .estatistica-equipe {
            font-weight: 600;
            color: var(--text-color);
        }
        
        .estatistica-gols {
            font-weight: bold;
            color: var(--stat-value-color);
        }
        
        .estatistica-pontos {
            font-weight: bold;
            color: #2e7d32;
        }
        
        .estatistica-status {
            display: inline-block;
            padding: 3px 8px;
            border-radius: 12px;
            font-size: 0.8rem;
            font-weight: 600;
            margin-left: 10px;
        }
        
        .status-concluido {
            background-color: #d4edda;
            color: #155724;
        }
        
        .status-andamento {
            background-color: #fff3cd;
            color: #856404;
        }
        
        .modo-noturno .status-concluido {
            background-color: #1e4620;
            color: #a5d6a7;
        }
        
        .modo-noturno .status-andamento {
            background-color: #5d4037;
            color: #ffcc80;
        }

        /* --- JOGOS (CARROSSEL) --- */
        .carousel-container {
            background: var(--carousel-bg);
            border: 1px solid var(--carousel-border);
            border-radius: 8px;
            overflow: hidden;
            margin-bottom: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }

        .carousel-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            background-color: var(--header-bg);
            padding: 10px 15px;
            border-bottom: 1px solid var(--border-color);
        }

        .carousel-title {
            font-weight: bold;
            color: var(--text-color);
            font-size: 1rem;
            text-transform: uppercase;
        }

        .carousel-btn {
            background: none;
            border: none;
            color: var(--link-color);
            font-size: 1.2rem;
            cursor: pointer;
            padding: 0 10px;
            transition: color 0.2s;
            user-select: none;
        }
        .carousel-btn:hover { color: var(--link-hover); }
        .carousel-btn:disabled { color: #ccc; cursor: default; }

        .rodada-slide {
            display: none;
            animation: fadeIn 0.3s ease-in-out;
        }

        .rodada-slide.active {
            display: block;
        }

        .lista-jogos {
            list-style: none;
            padding: 0;
            margin: 0;
        }

        .item-jogo {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 12px 15px;
            border-bottom: 1px solid var(--border-color);
            font-size: 0.9rem;
        }
        .item-jogo:last-child { border-bottom: none; }

        .info-data {
            font-size: 0.75rem;
            color: var(--table-header-color);
            width: 45px;
        }

        .time-nome { 
            width: 35%; 
            white-space: nowrap; 
            overflow: hidden; 
            text-overflow: ellipsis; 
            font-weight: 600;
        }
        .time-mandante { text-align: right; }
        .time-visitante { text-align: left; }

        .placar-central {
            font-weight: bold;
            background: var(--header-bg);
            padding: 5px 10px;
            border-radius: 6px;
            min-width: 60px;
            text-align: center;
            font-size: 1rem;
            border: 1px solid var(--border-color);
            margin: 0 15px;
            white-space: nowrap;
        }

        @keyframes fadeIn {
            from { opacity: 0.5; }
            to { opacity: 1; }
        }

        /* --- TABELA CRUZADA COM TURNO/RETORNO --- */
        .cruzada-wrapper { 
            margin-top: 40px; 
            overflow-x: auto; 
            border: 1px solid var(--border-color); 
            border-radius: 10px; 
            padding: 20px; 
        }
        table.tabela-cruzada { border-collapse: collapse; font-size: 0.8rem; margin: 0 auto; }
        table.tabela-cruzada th, table.tabela-cruzada td { border: 1px solid var(--border-color); padding: 6px; text-align: center; min-width: 35px; }
        table.tabela-cruzada th { background: var(--table-header-bg); font-weight: bold; color: var(--table-header-color); }
        .tc-fixo { text-align: left; font-weight: bold; background: var(--header-bg); position: sticky; left: 0; }
        .tc-diag { background-color: var(--header-bg); }
        .tc-placar { 
            font-weight: 800 !important;
        }
        .tc-data { 
            color: var(--table-header-color); 
            font-style: italic; 
            font-size: 0.75rem;
        }
        .tc-adef { 
            color: #adb5bd; 
            font-style: italic; 
            font-size: 0.75rem;
        }
        /* Cores para turno e returno na tabela cruzada */
        .tc-turno { background-color: rgba(46, 125, 50, 0.1); } /* Verde claro para turno */
        .tc-returno { background-color: rgba(255, 152, 0, 0.1); } /* Laranja claro para returno */
        .tc-placar.tc-turno { color: #2e7d32; }
        .tc-placar.tc-returno { color: #ff9800; }
        
        /* Legenda da tabela cruzada - AGORA ABAIXO DA TABELA */
        .legenda-cruzada { 
            margin-top: 15px; 
            font-size: 0.8rem; 
            color: var(--table-header-color); 
            display: flex; 
            gap: 15px; 
            justify-content: center;
            padding-top: 10px;
            border-top: 1px dashed var(--border-color);
        }
        .legenda-item-cruzada { display: flex; align-items: center; gap: 5px; }
        .cor-turno { display: inline-block; width: 12px; height: 12px; background-color: rgba(46, 125, 50, 0.1); border: 1px solid #2e7d32; }
        .cor-returno { display: inline-block; width: 12px; height: 12px; background-color: rgba(255, 152, 0, 0.1); border: 1px solid #ff9800; }

        /* --- LEGENDA DE ZONAS --- */
        .legenda-container { 
            margin-top: 20px; 
            margin-bottom: 30px; 
            padding: 15px; 
            background: var(--legenda-bg); 
            border-radius: 8px; 
            border: 1px solid var(--border-color); 
        }
        .legenda-container h4 { margin: 0 0 15px 0; color: var(--text-color); font-size: 1rem; }
        .legenda-grid { display: flex; flex-wrap: wrap; gap: 20px; }
        .legenda-item { display: flex; align-items: center; gap: 8px; font-size: 0.9rem; color: var(--table-header-color); }
        .dot-zona { display: inline-block; width: 16px; height: 16px; border-radius: 4px; border: 1px solid var(--border-color); flex-shrink: 0; }

        /* --- MATA-MATA --- */
        .mm-grid { display: flex; flex-wrap: wrap; gap: 20px; justify-content: center; }
        .mm-chave { background: var(--mm-bg); border: 1px solid var(--mm-border); border-radius: 8px; width: 100%; max-width: 350px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        .mm-header { background: var(--header-bg); padding: 10px; font-weight: bold; text-align: center; border-bottom: 1px solid var(--mm-border); color: var(--table-header-color); }
        .mm-jogo { padding: 12px; border-bottom: 1px dashed var(--border-color); display: flex; justify-content: space-between; align-items: center; font-size: 0.9rem; }
        .mm-jogo:last-child { border-bottom: none; }
        .mm-placar { background: #1877f2; color: #fff; padding: 2px 8px; border-radius: 4px; font-size: 0.9em; margin: 0 8px; }
        .mm-vs { color: #999; font-size: 0.8em; margin: 0 5px; }

        /* --- PROBABILIDADES --- */
        .prob-grid { display: flex; gap: 20px; flex-wrap: wrap; justify-content: center; }
        .prob-card { flex: 1; min-width: 250px; max-width: 400px; background: var(--prob-bg); border: 1px solid var(--border-color); padding: 15px; border-radius: 6px; }
        .prob-card h4 { margin: 0 0 10px 0; color: #1877f2; border-bottom: 2px solid var(--border-color); padding-bottom: 5px; }
        .prob-card ul { list-style: none; padding: 0; margin: 0; font-size: 0.9rem; }
        .prob-card li { display: flex; justify-content: space-between; padding: 4px 0; border-bottom: 1px dashed var(--border-color); }

        /* Mensagem quando não há probabilidades para exibir */
        .prob-mensagem {
            text-align: center;
            width: 100%;
            padding: 30px 20px;
            color: var(--table-header-color);
            font-style: italic;
        }

        /* Rodapé */
        footer { margin-top: 60px; text-align: center; color: var(--footer-color); font-size: 0.8rem; border-top: 1px solid var(--border-color); padding-top: 20px; }

        /* CORES DINÂMICAS DAS ZONAS */
        <?php foreach ($fases_data as $fase): ?>
            <?php foreach ($fase['zonas_css'] as $zona): ?>
            .zona-<?php echo $zona['slug']; ?> { border-left: 5px solid <?php echo $zona['cor']; ?>; }
            <?php endforeach; ?>
        <?php endforeach; ?>
    </style>
</head>
<body>
    <div class="container">
        <div class="nav-topo">
            <a href="index.php">← Voltar ao Índice</a>
            <button class="modo-toggle" id="modo-toggle">
                <span id="modo-icone">🌙</span>
                <span id="modo-texto">Modo Noturno</span>
            </button>
        </div>

        <header>
            <h1><?php echo htmlspecialchars($meta['nome']); ?> <span class="ano-badge"><?php echo htmlspecialchars($ano_display); ?></span></h1>
            <div class="sub-titulo"><?php echo htmlspecialchars($meta['nomecurto']); ?></div>
        </header>

        <?php foreach ($fases_data as $fase): ?>
        <section class="fase-wrapper">
            <h2 class="fase-titulo"><?php echo htmlspecialchars($fase['nome']); ?></h2>

            <?php if ($fase['grupos']): ?>
                <?php foreach ($fase['grupos'] as $grupo): ?>
                <div class="grupo-container">
                    <?php if ($grupo['nome'] != 'Único'): ?>
                    <div class="grupo-header"><?php echo htmlspecialchars($grupo['nome']); ?></div>
                    <?php endif; ?>
                    
                    <div class="grupo-body">
                        <!-- Abas de Classificação -->
                        <div class="abas-classificacao" id="abas-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>">
                            <div class="aba-classificacao ativa" data-tab="geral" onclick="mostrarClassificacao('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 'geral')">
                                Geral
                            </div>
                            <div class="aba-classificacao" data-tab="numeros" onclick="mostrarClassificacao('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 'numeros')">
                                Números
                            </div>
                            <?php if ($grupo['mostrar_ultimas10']): ?>
                            <div class="aba-classificacao" data-tab="ultimas10" onclick="mostrarClassificacao('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 'ultimas10')">
                                Últimas 10
                            </div>
                            <?php endif; ?>
                            <?php if ($grupo['mostrar_turno_returno']): ?>
                            <div class="aba-classificacao" data-tab="turno" onclick="mostrarClassificacao('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 'turno')">
                                Turno
                            </div>
                            <div class="aba-classificacao" data-tab="returno" onclick="mostrarClassificacao('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 'returno')">
                                Returno
                            </div>
                            <?php endif; ?>
                            <div class="aba-classificacao" data-tab="mandante" onclick="mostrarClassificacao('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 'mandante')">
                                Mandante
                            </div>
                            <div class="aba-classificacao" data-tab="visitante" onclick="mostrarClassificacao('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 'visitante')">
                                Visitante
                            </div>
                        </div>

                        <!-- Conteúdo das Abas -->
                        <!-- Classificação Geral -->
                        <div id="classificacao-geral-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>" class="conteudo-classificacao ativa">
                            <?php echo renderizarTabelaClassificacao($grupo['classificacao_geral'], 'geral', $grupo); ?>
                        </div>

                        <!-- Estatísticas Numéricas -->
                        <div id="classificacao-numeros-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>" class="conteudo-classificacao">
                            <?php echo renderizarEstatisticasNumeros($grupo['estatisticas_numeros'], $grupo); ?>
                        </div>

                        <!-- Classificação Últimas 10 -->
                        <?php if ($grupo['mostrar_ultimas10']): ?>
                        <div id="classificacao-ultimas10-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>" class="conteudo-classificacao">
                            <?php echo renderizarTabelaClassificacao($grupo['classificacao_ultimas10'], 'ultimas10', $grupo); ?>
                        </div>
                        <?php endif; ?>

                        <!-- Classificação Turno -->
                        <?php if ($grupo['mostrar_turno_returno']): ?>
                        <div id="classificacao-turno-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>" class="conteudo-classificacao">
                            <?php echo renderizarTabelaClassificacao($grupo['classificacao_turno'], 'turno', $grupo); ?>
                        </div>
                        <?php endif; ?>

                        <!-- Classificação Returno -->
                        <?php if ($grupo['mostrar_turno_returno']): ?>
                        <div id="classificacao-returno-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>" class="conteudo-classificacao">
                            <?php echo renderizarTabelaClassificacao($grupo['classificacao_returno'], 'returno', $grupo); ?>
                        </div>
                        <?php endif; ?>

                        <!-- Classificação Mandante -->
                        <div id="classificacao-mandante-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>" class="conteudo-classificacao">
                            <?php echo renderizarTabelaClassificacao($grupo['classificacao_mandante'], 'mandante', $grupo); ?>
                        </div>

                        <!-- Classificação Visitante -->
                        <div id="classificacao-visitante-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>" class="conteudo-classificacao">
                            <?php echo renderizarTabelaClassificacao($grupo['classificacao_visitante'], 'visitante', $grupo); ?>
                        </div>

                        <?php if (!empty($fase['zonas_css']) || !empty($fase['legenda_status'])): ?>
                        <div class="legenda-container">
                            <h4>Legenda das Zonas (Classificação Geral)</h4>
                            <div class="legenda-grid">
                                <?php foreach ($fase['zonas_css'] as $zona): ?>
                                <div class="legenda-item">
                                    <span class="dot-zona" style="background-color: <?php echo htmlspecialchars($zona['cor']); ?>;"></span>
                                    <?php echo htmlspecialchars($zona['nome_zona']); ?>
                                </div>
                                <?php endforeach; ?>
                                <?php foreach ($fase['legenda_status'] as $item): ?>
                                <div class="legenda-item">
                                    <span class="legenda-simbolo" <?php if (!empty($item['cor'])): ?>style="color: <?php echo htmlspecialchars($item['cor']); ?>;"<?php endif; ?>><?php echo $item['simbolo']; ?></span>
                                    <?php echo htmlspecialchars($item['rotulo']); ?>
                                </div>
                                <?php endforeach; ?>
                            </div>
                        </div>
                        <?php endif; ?>
                        
                        <?php if (!empty($grupo['jogos'])): ?>
                        <div class="carousel-container" id="carousel-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>">
                            <div class="carousel-header">
                                <button class="carousel-btn" onclick="mudarRodada('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', -1)">❮</button>
                                <span class="carousel-title" id="titulo-<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>">Rodada --</span>
                                <button class="carousel-btn" onclick="mudarRodada('<?php echo $fase['idfase']; ?>-<?php echo md5($grupo['nome']); ?>', 1)">❯</button>
                            </div>

                            <div class="carousel-content">
                                <?php 
                                ksort($grupo['jogos']);
                                foreach ($grupo['jogos'] as $rodada_num => $lista_jogos): 
                                ?>
                                <div class="rodada-slide" data-rodada="<?php echo htmlspecialchars($rodada_num); ?>">
                                    <ul class="lista-jogos">
                                        <?php foreach ($lista_jogos as $jogo): ?>
                                        <li class="item-jogo">
                                            <div class="info-data">
                                                <?php echo htmlspecialchars($jogo['data_hora']); ?>
                                            </div>
                                            
                                            <div class="time-nome time-mandante" title="<?php echo htmlspecialchars($jogo['mandante']); ?>">
                                                <?php echo htmlspecialchars($jogo['mandante']); ?>
                                            </div>
                                            
                                            <div class="placar-central">
                                                <?php if ($jogo['jogorealizado']): ?>
                                                    <?php echo intval($jogo['gols_m']); ?><span style="color:#ccc"> x </span><?php echo intval($jogo['gols_v']); ?>
                                                <?php else: ?>
                                                    <span style="color:#ccc"> x </span>
                                                <?php endif; ?>
                                            </div>
                                            <div class="time-nome time-visitante" title="<?php echo htmlspecialchars($jogo['visitante']); ?>">
                                                <?php echo htmlspecialchars($jogo['visitante']); ?>
                                            </div>
                                        </li>
                                        <?php endforeach; ?>
                                    </ul>
                                </div>
                                <?php endforeach; ?>
                            </div>
                        </div>
                        <?php endif; ?>
                    </div>
                </div>
                <?php endforeach; ?>

                <?php if ($fase['exibir_cruzada'] && $fase['cruzada']): ?>
                <div class="cruzada-wrapper">
                    <h3 style="margin-top:0; color:var(--text-color);">Confrontos Diretos (Mandante x Visitante)</h3>
                    <table class="tabela-cruzada">
                        <thead>
                            <tr>
                                <th>Casa \ Fora</th>
                                <?php foreach ($fase['cruzada']['times'] as $t): ?>
                                <th><?php echo htmlspecialchars(substr($t, 0, 3)); ?></th>
                                <?php endforeach; ?>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($fase['cruzada']['times'] as $mandante): ?>
                            <tr>
                                <td class="tc-fixo"><?php echo htmlspecialchars($mandante); ?></td>
                                <?php foreach ($fase['cruzada']['times'] as $visitante): ?>
                                    <?php if ($mandante == $visitante): ?>
                                        <td class="tc-diag">—</td>
                                    <?php else: ?>
                                        <?php $celula = $fase['cruzada']['dados'][$mandante][$visitante]; ?>
                                        <td class="<?php echo htmlspecialchars($celula['class']); ?>" title="Rodada <?php echo htmlspecialchars($celula['rodada']); ?>">
                                            <?php echo htmlspecialchars($celula['texto']); ?>
                                        </td>
                                    <?php endif; ?>
                                <?php endforeach; ?>
                            </tr>
                            <?php endforeach; ?>
                        </tbody>
                    </table>
                    <!-- LEGENDA MOVIDA PARA ABAIXO DA TABELA -->
                    <div class="legenda-cruzada">
                        <div class="legenda-item-cruzada">
                            <span class="cor-turno"></span> Turno
                        </div>
                        <div class="legenda-item-cruzada">
                            <span class="cor-returno"></span> Returno
                        </div>
                    </div>
                </div>
                <?php endif; ?>
            <?php endif; ?>

            <?php if ($fase['mata_mata']): ?>
                <div class="mm-grid">
                    <?php foreach ($fase['mata_mata'] as $chave => $jogos): ?>
                    <div class="mm-chave">
                        <div class="mm-header"><?php echo htmlspecialchars($chave); ?></div>
                        <?php foreach ($jogos as $j): ?>
                        <div class="mm-jogo">
                            <div style="text-align:right; flex:1; font-weight:600;">
                                <?php echo htmlspecialchars($j['mandante']); ?>
                            </div>
                            <?php if ($j['jogorealizado']): ?>
                                <?php if ($j['penalti1'] !== null && $j['penalti2'] !== null && $j['gol_mandante'] == $j['gol_visitante']): ?>
                                    <span class="mm-placar">
                                        (<i><?php echo htmlspecialchars($j['penalti1']); ?></i>) 
                                        <?php echo htmlspecialchars($j['gol_mandante']); ?>
                                        <span class="mm-vs"> x </span>
                                        <?php echo htmlspecialchars($j['gol_visitante']); ?>
                                        (<i><?php echo htmlspecialchars($j['penalti2']); ?></i>)
                                    </span>
                                <?php else: ?>
                                    <span class="mm-placar">
                                        <?php echo htmlspecialchars($j['gol_mandante']); ?>
                                        <span class="mm-vs"> x </span>
                                        <?php echo htmlspecialchars($j['gol_visitante']); ?>
                                    </span>
                                <?php endif; ?>
                            <?php else: ?>
                                <span class="mm-vs"> x </span>
                            <?php endif; ?>
                            <div style="text-align:left; flex:1; font-weight:600;">
                                <?php echo htmlspecialchars($j['visitante']); ?>
                            </div>
                        </div>
                        <div style="text-align:center; font-size:0.7rem; color:#999; padding-bottom:5px;">
                            <?php echo htmlspecialchars($j['data_hora']); ?>
                        </div>
                        <?php endforeach; ?>
                    </div>
                    <?php endforeach; ?>
                </div>
            <?php endif; ?>

            <?php if (!empty($fase['probabilidades']) || !empty($fase['campeao_definido'])): ?>
            <div style="margin-top: 50px; background:var(--legenda-bg); padding:20px; border-radius:8px;">
                <h3 style="text-align:center; margin-top:0; color:var(--text-color);">Projeções da Inteligência Artificial</h3>
                <div class="prob-grid">
                    <?php if (!empty($fase['probabilidades'])): ?>
                        <?php foreach ($fase['probabilidades'] as $nome_faixa => $lista): ?>
                        <div class="prob-card">
                            <h4><?php echo htmlspecialchars($nome_faixa); ?></h4>
                            <ul>
                                <?php foreach ($lista as $p): ?>
                                <li>
                                    <span><?php echo htmlspecialchars($p['apelido']); ?></span>
                                    <strong><?php echo number_format($p['probabilidade'] * 100, 1); ?>%</strong>
                                </li>
                                <?php endforeach; ?>
                            </ul>
                        </div>
                        <?php endforeach; ?>
                    <?php else: ?>
                        <div class="prob-mensagem">
                            <p>As projeções de título estão consolidadas para uma única equipe.</p>
                            <p style="font-size:0.9rem; margin-top:5px;">Consulte a aba "Números" para mais estatísticas.</p>
                        </div>
                    <?php endif; ?>
                </div>
            </div>
            <?php endif; ?>
        </section>
        <?php endforeach; ?>
        
        <footer>
            Gerado automaticamente pelo Bola Nossa em <?php echo htmlspecialchars($data_geracao); ?>
        </footer>
    </div>

    <script>
        // Modo Noturno
        const modoToggle = document.getElementById('modo-toggle');
        const modoIcone = document.getElementById('modo-icone');
        const modoTexto = document.getElementById('modo-texto');
        
        // Verificar preferência salva
        if (localStorage.getItem('modo-noturno') === 'true') {
            document.body.classList.add('modo-noturno');
            modoIcone.textContent = '☀️';
            modoTexto.textContent = 'Modo Claro';
        }
        
        modoToggle.addEventListener('click', () => {
            document.body.classList.toggle('modo-noturno');
            const isNoturno = document.body.classList.contains('modo-noturno');
            localStorage.setItem('modo-noturno', isNoturno);
            
            if (isNoturno) {
                modoIcone.textContent = '☀️';
                modoTexto.textContent = 'Modo Claro';
            } else {
                modoIcone.textContent = '🌙';
                modoTexto.textContent = 'Modo Noturno';
            }
        });

        // Funções para as abas de classificação
        function mostrarClassificacao(idSuffix, tab) {
            const abas = document.querySelectorAll(`#abas-${idSuffix} .aba-classificacao`);
            abas.forEach(aba => aba.classList.remove('ativa'));
            
            const abaAtiva = document.querySelector(`#abas-${idSuffix} .aba-classificacao[data-tab="${tab}"]`);
            if (abaAtiva) {
                abaAtiva.classList.add('ativa');
            }
            
            const conteudos = document.querySelectorAll(`
                #classificacao-geral-${idSuffix}, 
                #classificacao-numeros-${idSuffix},
                #classificacao-ultimas10-${idSuffix}, 
                #classificacao-turno-${idSuffix}, 
                #classificacao-returno-${idSuffix},
                #classificacao-mandante-${idSuffix},
                #classificacao-visitante-${idSuffix}
            `);
            conteudos.forEach(conteudo => {
                if (conteudo) conteudo.classList.remove('ativa');
            });
            
            const conteudoAtivo = document.getElementById(`classificacao-${tab}-${idSuffix}`);
            if (conteudoAtivo) {
                conteudoAtivo.classList.add('ativa');
            }
        }

        // Funções para o carrossel de rodadas
        function initCarousels() {
            const carousels = document.querySelectorAll('.carousel-container');
            carousels.forEach(container => {
                const slides = container.querySelectorAll('.rodada-slide');
                if (slides.length === 0) return;
                
                let activeIndex = slides.length - 1;
                mostrarSlide(container, activeIndex);
            });
        }

        function mostrarSlide(container, index) {
            const slides = container.querySelectorAll('.rodada-slide');
            const titulo = container.querySelector('.carousel-title');
            
            if (index >= slides.length) index = 0;
            if (index < 0) index = slides.length - 1;

            slides.forEach(s => s.classList.remove('active'));
            
            const currentSlide = slides[index];
            currentSlide.classList.add('active');
            
            const numRodada = currentSlide.getAttribute('data-rodada');
            titulo.textContent = "Rodada " + numRodada;
            
            container.dataset.currentIndex = index;
        }

        function mudarRodada(idSuffix, direction) {
            const container = document.getElementById('carousel-' + idSuffix);
            if (!container) return;
            
            let currentIndex = parseInt(container.dataset.currentIndex || 0);
            mostrarSlide(container, currentIndex + direction);
        }

        // Inicializar quando a página carregar
        document.addEventListener('DOMContentLoaded', initCarousels);
    </script>
</body>
</html>

<?php
// Função auxiliar para renderizar tabelas de classificação
function renderizarTabelaClassificacao($classificacao, $tipo, $grupo) {
    ob_start();
    ?>
    <table class="tabela-classificacao">
        <thead>
            <tr>
                <th colspan="2" title="Posição">#</th>
                <th class="col-time">Equipe</th>
                <th title="Pontos Ganhos">PTS</th>
                <th title="Jogos">J</th>
                <th title="Vitórias">V</th>
                <th title="Empates">E</th>
                <th title="Derrotas">D</th>
                <th title="Gols Pró">GP</th>
                <th title="Gols Contra">GC</th>
                <th title="Saldo de Gols">SG</th>
                <th title="Aproveitamento">%</th>
                <?php if ($tipo == 'geral'): ?>
                <th title="Pontuação Máxima">Max</th>
                <th class="col-proj" title="Projeção (IA)">Proj</th>
                <th title="Sequência (Invicto/Jejum)">Seq</th>
                <th title="Últimos 5 Jogos">Forma</th>
                <?php else: ?>
                <th colspan="3"></th>
                <?php endif; ?>
            </tr>
        </thead>
        <tbody>
            <?php foreach ($classificacao as $time): ?>
            <tr class="<?php echo $tipo == 'geral' ? 'zona-' . htmlspecialchars($time['zona']) : ''; ?>">
                <td class="col-pos"><?php echo htmlspecialchars($time['pos_camp']); ?></td>
                <td>
                    <?php if ($tipo == 'geral'): ?>
                    <span class="var-pos <?php echo ($time['var_pos'] > 0) ? 'var-up' : (($time['var_pos'] < 0) ? 'var-down' : 'var-eq'); ?>">
                        <?php if ($time['var_pos'] > 0): ?>▲<?php echo abs($time['var_pos']); ?>
                        <?php elseif ($time['var_pos'] < 0): ?>▼<?php echo abs($time['var_pos']); ?>
                        <?php else: ?>−<?php endif; ?>
                    </span>
                    <?php else: ?>
                    <span class="var-pos var-eq">−</span>
                    <?php endif; ?>
                </td>

                <td class="col-time">
                    <?php echo htmlspecialchars($time['apelido']); ?>
                    <?php if ($tipo == 'geral' && !empty($time['campeao'])): ?>
                    <span class="campeao-emoji" title="Campeão (100%)">🏆</span>
                    <?php endif; ?>
                    <?php if ($tipo == 'geral' && !empty($time['selo'])): ?>
                    <span class="garantia-selo" style="color: <?php echo htmlspecialchars($time['selo_cor']); ?>;" title="<?php echo htmlspecialchars($time['selo_titulo']); ?>"><?php echo htmlspecialchars($time['selo']); ?></span>
                    <?php endif; ?>
                </td>
                
                <td class="col-pts"><?php echo htmlspecialchars($time['pts']); ?></td>
                <td><?php echo htmlspecialchars($time['j']); ?></td>
                <td class="col-destaque"><?php echo htmlspecialchars($time['v']); ?></td>
                <td><?php echo htmlspecialchars($time['e']); ?></td>
                <td><?php echo htmlspecialchars($time['d']); ?></td>
                <td><?php echo htmlspecialchars($time['gp']); ?></td>
                <td><?php echo htmlspecialchars($time['gc']); ?></td>
                <td class="col-destaque"><?php echo htmlspecialchars($time['sg']); ?></td>
                
                <td><?php echo htmlspecialchars($time['aprov']); ?>%</td>
                
                <?php if ($tipo == 'geral'): ?>
                <td style="color:var(--table-header-color);"><?php echo htmlspecialchars($time['pt_max']); ?></td>
                <td class="col-proj"><?php echo intval($time['proj']); ?></td> <!-- INTEIRO -->
                
                <td class="col-seq" style="color: <?php echo ($time['seq'] > 0) ? '#2e7d32' : (($time['seq'] < 0) ? '#c62828' : '#999'); ?>;">
                    <?php if ($time['seq'] > 0): ?>+<?php echo htmlspecialchars($time['seq']); ?>
                    <?php else: ?><?php echo htmlspecialchars($time['seq']); ?><?php endif; ?>
                </td>

                <td>
                    <div class="hist-flex">
                        <?php foreach ($time['hist'] as $char): ?>
                        <span class="bolinha b-<?php echo htmlspecialchars($char); ?>"><?php echo htmlspecialchars($char); ?></span>
                        <?php endforeach; ?>
                    </div>
                </td>
                <?php else: ?>
                <td colspan="3"></td>
                <?php endif; ?>
            </tr>
            <?php endforeach; ?>
        </tbody>
    </table>
    <?php
    return ob_get_clean();
}

// Função auxiliar para renderizar estatísticas numéricas
function renderizarEstatisticasNumeros($estatisticas, $grupo) {
    ob_start();
    ?>
    <div class="estatisticas-grid">
        <!-- Média de Gols -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Média de Gols por Partida</div>
            <div class="estatistica-valor"><?php echo number_format($estatisticas['media_gols'], 2); ?></div>
            <div class="estatistica-detalhe">Total de gols marcados</div>
        </div>
        
        <!-- Partidas -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Partidas</div>
            <div class="estatistica-valor"><?php echo $estatisticas['partidas_disputadas']; ?>/<?php echo $estatisticas['partidas_disputadas'] + $estatisticas['partidas_restantes']; ?></div>
            <div class="estatistica-detalhe">
                <?php echo $estatisticas['partidas_disputadas']; ?> disputadas
                <?php if ($estatisticas['partidas_restantes'] > 0): ?>
                <br><?php echo $estatisticas['partidas_restantes']; ?> restantes
                <?php endif; ?>
            </div>
        </div>
        
        <!-- Placar Mais Elástico -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Placar Mais Elástico</div>
            <div class="estatistica-valor"><?php echo htmlspecialchars($estatisticas['placar_elastico']['placar']); ?></div>
            <div class="estatistica-detalhe">
                Total de <?php echo $estatisticas['placar_elastico']['total_gols']; ?> gols
            </div>
        </div>
        
        <!-- Placar Mais Frequente -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Placar Mais Frequente</div>
            <div class="estatistica-valor"><?php echo htmlspecialchars($estatisticas['placar_frequente']['placar']); ?></div>
            <div class="estatistica-detalhe">
                <?php echo $estatisticas['placar_frequente']['frequencia']; ?> ocorrência(s)
            </div>
        </div>
        
        <!-- Melhor Ataque -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Melhor Ataque</div>
            <div class="estatistica-valor estatistica-equipe"><?php echo htmlspecialchars($estatisticas['melhor_ataque']['equipe']); ?></div>
            <div class="estatistica-detalhe">
                <span class="estatistica-gols"><?php echo $estatisticas['melhor_ataque']['gols']; ?> gols</span> marcados
            </div>
        </div>
        
        <!-- Pior Ataque -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Pior Ataque</div>
            <div class="estatistica-valor estatistica-equipe"><?php echo htmlspecialchars($estatisticas['pior_ataque']['equipe']); ?></div>
            <div class="estatistica-detalhe">
                Apenas <span class="estatistica-gols"><?php echo $estatisticas['pior_ataque']['gols']; ?> gols</span> marcados
            </div>
        </div>
        
        <!-- Melhor Defesa -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Melhor Defesa</div>
            <div class="estatistica-valor estatistica-equipe"><?php echo htmlspecialchars($estatisticas['melhor_defesa']['equipe']); ?></div>
            <div class="estatistica-detalhe">
                Apenas <span class="estatistica-gols"><?php echo $estatisticas['melhor_defesa']['gols']; ?> gols</span> sofridos
            </div>
        </div>
        
        <!-- Pior Defesa -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Pior Defesa</div>
            <div class="estatistica-valor estatistica-equipe"><?php echo htmlspecialchars($estatisticas['pior_defesa']['equipe']); ?></div>
            <div class="estatistica-detalhe">
                <span class="estatistica-gols"><?php echo $estatisticas['pior_defesa']['gols']; ?> gols</span> sofridos
            </div>
        </div>
        
        <!-- Melhor Mandante -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Melhor Mandante</div>
            <div class="estatistica-valor estatistica-equipe"><?php echo htmlspecialchars($estatisticas['melhor_mandante']['equipe']); ?></div>
            <div class="estatistica-detalhe">
                <span class="estatistica-pontos"><?php echo $estatisticas['melhor_mandante']['pontos']; ?> pontos</span> em casa
            </div>
        </div>
        
        <!-- Melhor Visitante -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Melhor Visitante</div>
            <div class="estatistica-valor estatistica-equipe"><?php echo htmlspecialchars($estatisticas['melhor_visitante']['equipe']); ?></div>
            <div class="estatistica-detalhe">
                <span class="estatistica-pontos"><?php echo $estatisticas['melhor_visitante']['pontos']; ?> pontos</span> fora
            </div>
        </div>
        
        <!-- Status da Fase -->
        <div class="estatistica-card">
            <div class="estatistica-titulo">Status da Fase</div>
            <div class="estatistica-valor">
                <?php if ($estatisticas['fase_concluida']): ?>
                Concluída
                <span class="estatistica-status status-concluido">✓</span>
                <?php else: ?>
                Em Andamento
                <span class="estatistica-status status-andamento">▶</span>
                <?php endif; ?>
            </div>
            <div class="estatistica-detalhe">
                <?php echo $estatisticas['partidas_disputadas']; ?> jogos realizados
                <?php if (!$estatisticas['fase_concluida'] && $estatisticas['partidas_restantes'] > 0): ?>
                <br><?php echo $estatisticas['partidas_restantes']; ?> jogos pendentes
                <?php endif; ?>
            </div>
        </div>
    </div>
    <?php
    return ob_get_clean();
}
?>