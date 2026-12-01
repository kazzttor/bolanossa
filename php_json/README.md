# Sistema PHP JSON - Bola Nossa

Este é o novo sistema PHP que utiliza arquivos JSON como fonte de dados, em vez de acessar diretamente o banco de dados SQLite.

## Estrutura

```
php_json/
├── index.php          # Página principal - lista todos os campeonatos
├── campeonato.php     # Página detalhada - exibe jogos e classificações
└── .htaccess          # Configuração do Apache

../dados/
├── indice.json                    # Índice de campeonatos e temporadas
└── campeonatos/
    └── {slug}/
        └── temporadas/
            └── {ano}/
                └── fase_{idfase}.json
```

## Funcionalidades

### index.php
- Lista todos os campeonatos disponíveis
- Mostra temporadas com destaque para temporadas ativas
- Design responsivo com modo claro/escuro

### campeonato.php
- Exibe dados completos de uma temporada
- Suporta múltiplas fases (grupos, pontos-corridos, mata-mata)
- Tabela de classificação para fases de grupos/pontos-corridos
- Lista de jogos por rodada
- Indicadores para jogos de ida e volta
- Exibição de pênaltis (apenas em jogos de volta quando apropriado)
- Zonas de classificação com cores
- Design responsivo com modo claro/escuro

## Dados JSON

### indice.json
```json
{
  "versao": "1.0.0",
  "gerado_em": "2026-01-21T00:52:29.593220",
  "campeonatos": [
    {
      "idcampeonato": 6,
      "nome": "Campeonato Alemão",
      "nomecurto": "Alemão",
      "slug": "campeonato-alem-o",
      "tipo": "clube",
      "genero": "masculino",
      "temporadas": [...]
    }
  ]
}
```

### fase_{idfase}.json
```json
{
  "idfase": 13,
  "nome": "Fase Única",
  "tipo_fase": "pontos_corridos",
  "rodadas": 34,
  "ida_e_volta": false,
  "elimina_jogo_volta": false,
  "jogos": [...],
  "classificacoes": [...],
  "zonas": [...]
}
```

## Geração dos Dados JSON

Use o script Python para exportar os dados:

```bash
# Exportar tudo
python exportador_json.py --tudo

# Exportar apenas o índice
python exportador_json.py --indice

# Exportar fase específica
python exportador_json.py --fase 13 --slug "campeonato-alem-o" --ano 2026
```

## Diferenças para o Sistema Original (SQLite)

### Vantagens:
1. **Performance**: Arquivos JSON são mais rápidos para leitura em servidores web
2. **Cache**: Mais fácil de implementar cache de arquivos estáticos
3. **Separação**: Dados expostos apenas o necessário, sem acesso direto ao BD
4. **Escalabilidade**: Facilita CDN e distribuição de conteúdo estático
5. **Segurança**: Não expõe credenciais do banco de dados

### Limitações:
1. **Apenas leitura**: O sistema PHP é apenas para visualização
2. **Estatísticas em tempo real**: Algumas estatísticas complexas não estão disponíveis
3. **Projeções ML**: Projeções de IA não são recalculadas em tempo real

## Instalação

1. Certifique-se de que o PHP está instalado no servidor
2. Copie a pasta `php_json` para o diretório web do servidor
3. Execute `python exportador_json.py --tudo` para gerar os dados JSON
4. Acesse via navegador: `http://servidor/php_json/`

## Requisitos

- PHP 7.4 ou superior
- Extensão `json` habilitada
- Permissão de leitura na pasta `../dados/`

## URL Parameters

### campeonato.php
- `slug`: Slug do campeonato (ex: "campeonato-alem-o")
- `ano`: Ano da temporada (ex: 2026)

Exemplo: `campeonato.php?slug=campeonato-alem-o&ano=2026`

## Tema

O sistema suporta modo claro e escuro, com preferência salva em localStorage.
A preferência do sistema (`prefers-color-scheme`) também é respeitada.

## Desenvolvimento

Para modificar o design ou adicionar funcionalidades:

1. Edite `index.php` para mudanças na página principal
2. Edite `campeonato.php` para mudanças na página de campeonatos
3. Use as classes CSS para customizar o visual

## Notas Técnicas

- O sistema usa JSON como fonte de dados única
- Todos os dados são carregados na inicialização da página
- Não há requisições AJAX adicionais
- JavaScript é usado apenas para alternar abas/temas
- O design é responsivo e funciona em dispositivos móveis
