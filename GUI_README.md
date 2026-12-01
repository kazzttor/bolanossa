# Bola Nossa - Interface Gráfica de Administração (GUI)

## Sobre

Interface gráfica para administração do sistema Bola Nossa, facilitando o gerenciamento de campeonatos, importação/exportação de dados e manutenção do banco de dados.

## Funcionalidades

### 1. Campeonatos
- **Listar**: Visualizar todos os campeonatos cadastrados
- **Filtrar**: Busca por nome ou nome curto
- **Incluir**: Adicionar novos campeonatos ao sistema
- **Atualizar**: Sincronizar dados com UOL/Terra
- **Detalhes**: Ver temporadas e informações adicionais

### 2. Importar/Exportar
- **Exportar CSV**: Exportar jogos de um campeonato/ano para arquivo CSV
- **Importar CSV**: Importar jogos de CSV e recalcular estatísticas automaticamente
- **Excel**: Suporte para arquivos .xlsx (requer `pip install openpyxl`)

### 3. Administração BD
- **Status**: Visualizar informações do banco de dados
- **Atualizar Schema**: Migrar para versão mais recente do schema
- **Limpar Equipes**: Remover equipes órfãs (sem jogos vinculados)
- **Arquivar Temporadas**: Arquivar temporadas antigas automaticamente

## Instalação e Execução

### Pré-requisitos
- Python 3.7 ou superior
- SQLite3 (já incluído no Python)
- Módulos do sistema Bola Nossa (já presentes)

### Opcional: Suporte a Excel
```bash
pip install openpyxl
```

### Executar

**Windows:**
```bash
iniciar_gui.bat
```

**Linux/Mac:**
```bash
python gui_admin.py
```

## Uso

### Incluir Novo Campeonato
1. Abra a aba "Campeonatos"
2. Clique em "Incluir Novo Campeonato"
3. Preencha os campos:
   - Nome Completo (ex: "Campeonato Brasileiro Série A")
   - Nome Curto (ex: "Brasileirão")
   - Código UOL (ex: "30")
   - Tipo: clube ou seleção
   - Gênero: masculino ou feminino
   - Tipo de Temporada: anual ou bienal
4. Clique em "Salvar"

### Atualizar Campeonato
1. Selecione um campeonato na lista
2. Clique em "Atualizar Selecionado"
3. Informe o ano e opcionalmente o código da fase
4. Selecione "Atualização completa" se desejar
5. Clique em "Iniciar Atualização"

### Exportar Jogos
1. Abra a aba "Importar/Exportar"
2. Selecione a aba "Exportar"
3. Escolha o campeonato e o ano
4. Clique em "Exportar CSV"
5. O arquivo será salvo no diretório atual

### Importar Jogos
1. Abra a aba "Importar/Exportar"
2. Selecione a aba "Importar"
3. Clique em "Selecionar Arquivo" e escolha o CSV
4. Informe o campeonato e o ano (opcional, mas recomendado)
5. Clique em "Importar e Recalcular"
6. As estatísticas serão recalculadas automaticamente

### Formato dos Arquivos CSV

#### Exportado pelo Sistema
```csv
idjogo;data;hora;idmandante;idvisitante;placar1;placar2;realizado;...
```

#### Colunas Importantes para Importação
- `idjogo`: Identificador único do jogo (obrigatório)
- `data`: Data do jogo (formato: DD/MM/YYYY)
- `hora`: Horário (formato: HH:MM)
- `placar1`: Placar do mandante
- `placar2`: Placar do visitante
- `realizado`: 0 (pendente) ou 1 (realizado)

Colunas iniciadas com `_REF_` são apenas para referência e não são importadas.

## Log de Operações

Todas as operações são registradas na área de log na parte inferior da janela:
- **INFO**: Informações gerais
- **ERROR**: Erros que ocorreram durante operações
- **WARNING**: Avisos importantes

## Troubleshooting

### Erro: "Módulo não encontrado"
Certifique-se de que todos os arquivos do Bola Nossa estão no mesmo diretório.

### Atualização não funciona
- Verifique a conexão com a internet
- O código UOL pode estar incorreto ou o campeonato pode não existir

### Importação falha
- Verifique se o CSV possui a coluna `idjogo`
- Certifique-se de que o arquivo está salvo com codificação UTF-8
- Use separador `;` (ponto e vírgula)

## Comandos de Linha de Comando

A GUI utiliza os comandos de linha de comando existentes:

### Atualizar campeonato
```bash
python bolanossa2.py --update -c BRASILEIRAO -t 2024
```

### Exportar lote
```bash
python modolote.py --gerar-lote -c BRASILEIRAO -t 2024
```

### Importar lote
```bash
python modolote.py --carregar-lote -c BRASILEIRAO -t 2024 -f arquivo.csv
```

## Atualizações

### Versão 1.0.0 (2025)
- Interface gráfica inicial
- Gerenciamento de campeonatos
- Importação/Exportação CSV
- Administração do banco de dados
- Suporte a threading para operações longas

## Desenvolvimento

### Adicionar Novas Funcionalidades

1. **Nova Aba**: Adicione método `show_nova_aba()` e chame no `create_sidebar()`
2. **Novo Comando**: Use `subprocess.Popen()` para chamar scripts Python existentes
3. **Threading**: Operações longas devem rodar em threads separadas usando `threading.Thread()`

### Estrutura de Código
```python
class BolaNossaGUI:
    def __init__(self, root):
        # Inicialização
        pass
    
    def show_campeonatos(self):
        # Mostrar aba de campeonatos
        pass
    
    def show_import_export(self):
        # Mostrar aba de importar/exportar
        pass
    
    def log(self, message, level="INFO"):
        # Registrar mensagem no log
        pass
```

## Licença

Este software é parte do projeto Bola Nossa e segue a mesma licença.
