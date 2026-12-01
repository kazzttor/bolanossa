#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Bola Nossa - Interface Gráfica de Administração (GUI)
Versão: 1.0.0

Funcionalidades:
- Gerenciamento de campeonatos (incluir, atualizar, listar)
- Exportação/Importação de jogos via CSV/Excel
- Visualização de logs e progresso
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import sqlite3
import subprocess
import threading
import os
import sys
from datetime import datetime

# Configurações
from .config import DB_FILE
VERSION = "1.0.0"

class BolaNossaGUI:
    def __init__(self, root):
        self.root = root
        self.root.title(f"Bola Nossa - Administração v{VERSION}")
        self.root.geometry("1200x700")
        
        # Configuração de estilo
        self.setup_styles()
        
        # Container principal
        self.main_container = ttk.Frame(self.root)
        self.main_container.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Sidebar
        self.create_sidebar()
        
        # Área de conteúdo
        self.content_area = ttk.Frame(self.main_container)
        self.content_area.pack(side='right', fill='both', expand=True)
        
        # Log area (na parte inferior)
        self.create_log_area()
        
        # Carregar lista inicial de campeonatos
        self.carregar_campeonatos()

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure('Title.TLabel', font=('Helvetica', 14, 'bold'))
        style.configure('Header.TLabel', font=('Helvetica', 11, 'bold'))
        style.configure('Sidebar.TButton', padding=10, font=('Helvetica', 10))
        style.configure('Action.TButton', padding=8, font=('Helvetica', 9))
        style.configure('Treeview', rowheight=25)
        style.configure('Treeview.Heading', font=('Helvetica', 10, 'bold'))

    def create_sidebar(self):
        sidebar = ttk.Frame(self.main_container, width=200)
        sidebar.pack(side='left', fill='y', padx=(0, 10))
        
        ttk.Label(sidebar, text="Menu Principal", style='Title.TLabel').pack(pady=(0, 20))
        
        btn_campeonatos = ttk.Button(sidebar, text="Campeonatos", style='Sidebar.TButton',
                                     command=self.show_campeonatos)
        btn_campeonatos.pack(fill='x', pady=5)
        
        btn_import_export = ttk.Button(sidebar, text="Importar/Exportar", style='Sidebar.TButton',
                                       command=self.show_import_export)
        btn_import_export.pack(fill='x', pady=5)
        
        btn_admin = ttk.Button(sidebar, text="Administração BD", style='Sidebar.TButton',
                               command=self.show_admin_db)
        btn_admin.pack(fill='x', pady=5)
        
        ttk.Separator(sidebar, orient='horizontal').pack(fill='x', pady=20)
        
        btn_atualizar = ttk.Button(sidebar, text="Atualizar Lista", style='Sidebar.TButton',
                                   command=self.atualizar_tudo)
        btn_atualizar.pack(fill='x', pady=5)

    def create_log_area(self):
        log_frame = ttk.LabelFrame(self.main_container, text="Log de Operações")
        log_frame.pack(side='bottom', fill='x', pady=(10, 0), ipady=5)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=6, state='disabled')
        self.log_text.pack(fill='both', expand=True, padx=5, pady=5)

    def log(self, message, level="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_msg = f"[{timestamp}] [{level}] {message}\n"
        
        self.log_text.config(state='normal')
        self.log_text.insert('end', formatted_msg)
        self.log_text.see('end')
        self.log_text.config(state='disabled')
        self.root.update()

    # ==================== CAMPEONATOS ====================
    
    def show_campeonatos(self):
        self.clear_content()
        
        frame = ttk.Frame(self.content_area)
        frame.pack(fill='both', expand=True)
        
        ttk.Label(frame, text="Gerenciamento de Campeonatos", style='Title.TLabel').pack(pady=(0, 10))
        
        # Frame de filtros
        filter_frame = ttk.Frame(frame)
        filter_frame.pack(fill='x', pady=10)
        
        ttk.Label(filter_frame, text="Filtro:").pack(side='left', padx=5)
        self.search_var = tk.StringVar()
        self.search_var.trace('w', self.filtrar_campeonatos)
        search_entry = ttk.Entry(filter_frame, textvariable=self.search_var)
        search_entry.pack(side='left', fill='x', expand=True, padx=5)
        
        # Treeview
        columns = ('ID', 'Nome', 'Nome Curto', 'Tipo', 'Gênero', 'Temporadas')
        self.tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse')
        
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=100)
        
        self.tree.column('Nome', width=300)
        self.tree.pack(fill='both', expand=True, pady=10)
        
        self.tree.bind('<<TreeviewSelect>>', self.on_campeonato_select)
        
        # Frame de ações
        action_frame = ttk.Frame(frame)
        action_frame.pack(fill='x', pady=10)
        
        ttk.Button(action_frame, text="Incluir Novo Campeonato", style='Action.TButton',
                   command=self.incluir_campeonato).pack(side='left', padx=5)
        ttk.Button(action_frame, text="Atualizar Selecionado", style='Action.TButton',
                   command=self.atualizar_campeonato).pack(side='left', padx=5)
        ttk.Button(action_frame, text="Ver Detalhes", style='Action.TButton',
                   command=self.ver_detalhes).pack(side='left', padx=5)
        
        # Progress bar
        self.progress = ttk.Progressbar(frame, mode='indeterminate')
        self.progress.pack(fill='x', pady=5)
        
        # Carregar dados
        self.carregar_campeonatos()

    def carregar_campeonatos(self):
        try:
            conn = sqlite3.connect(DB_FILE)
            cur = conn.cursor()
            
            cur.execute("""
                SELECT c.idcampeonato, c.nome, c.nomecurto, c.tipo_campeonato, c.genero,
                       COUNT(t.idtemporada)
                FROM campeonatos c
                LEFT JOIN temporadas t ON c.idcampeonato = t.idcampeonato
                GROUP BY c.idcampeonato
                ORDER BY c.nome
            """)
            
            self.campeonatos_data = cur.fetchall()
            conn.close()
            
            self.preencher_treeview()
            
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao carregar campeonatos: {e}")

    def preencher_treeview(self):
        if not hasattr(self, 'tree') or not self.tree.winfo_exists():
            return
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        filtro = self.search_var.get().lower()
        
        for row in self.campeonatos_data:
            if filtro in str(row[1]).lower() or filtro in str(row[2]).lower():
                self.tree.insert('', 'end', values=row)

    def filtrar_campeonatos(self, *args):
        self.preencher_treeview()

    def on_campeonato_select(self, event):
        if not hasattr(self, 'tree') or not self.tree.winfo_exists():
            return
        selection = self.tree.selection()
        if selection:
            item = self.tree.item(selection[0])
            self.campeonato_atual = item['values']
            self.log(f"Selecionado: {self.campeonato_atual[1]}")

    def incluir_campeonato(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Incluir Novo Campeonato")
        dialog.geometry("500x400")
        
        # Formulário
        ttk.Label(dialog, text="Nome Completo:").pack(pady=5)
        nome_entry = ttk.Entry(dialog, width=50)
        nome_entry.pack(pady=5)
        
        ttk.Label(dialog, text="Nome Curto (único):").pack(pady=5)
        nomecurto_entry = ttk.Entry(dialog, width=50)
        nomecurto_entry.pack(pady=5)
        
        ttk.Label(dialog, text="Tipo:").pack(pady=5)
        tipo_combo = ttk.Combobox(dialog, values=['clube', 'selecao'], state='readonly')
        tipo_combo.set('clube')
        tipo_combo.pack(pady=5)
        
        ttk.Label(dialog, text="Gênero:").pack(pady=5)
        genero_combo = ttk.Combobox(dialog, values=['masculino', 'feminino'], state='readonly')
        genero_combo.set('masculino')
        genero_combo.pack(pady=5)
        
        ttk.Label(dialog, text="Tipo de Temporada:").pack(pady=5)
        tipotemp_combo = ttk.Combobox(dialog, values=['anual', 'bienal'], state='readonly')
        tipotemp_combo.set('anual')
        tipotemp_combo.pack(pady=5)
        
        def salvar():
            nome = nome_entry.get()
            nomecurto = nomecurto_entry.get()
            
            if not nome or not nomecurto:
                messagebox.showerror("Erro", "Nome e Nome Curto são obrigatórios")
                return
            
            try:
                conn = sqlite3.connect(DB_FILE)
                cur = conn.cursor()
                
                cur.execute("""
                    INSERT INTO campeonatos (nome, nomecurto, tipo_campeonato, genero, tipotemp)
                    VALUES (?, ?, ?, ?, ?)
                """, (nome, nomecurto, tipo_combo.get(), genero_combo.get(), tipotemp_combo.get()))
                
                conn.commit()
                conn.close()
                
                self.log(f"Campeonato '{nome}' incluído com sucesso")
                dialog.destroy()
                self.carregar_campeonatos()
                
            except sqlite3.IntegrityError:
                messagebox.showerror("Erro", "Nome Curto já existe")
            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao incluir: {e}")

        ttk.Button(dialog, text="Salvar", command=salvar).pack(pady=20)
        ttk.Button(dialog, text="Cancelar", command=dialog.destroy).pack(pady=5)

    def atualizar_campeonato(self):
        if not hasattr(self, 'campeonato_atual'):
            messagebox.showwarning("Aviso", "Selecione um campeonato primeiro")
            return
        
        nomecurto = self.campeonato_atual[2]
        ano = datetime.now().year
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Atualizar Campeonato")
        dialog.geometry("400x300")
        
        ttk.Label(dialog, text=f"Atualizar: {self.campeonato_atual[1]}").pack(pady=10)
        
        ttk.Label(dialog, text="Ano:").pack(pady=5)
        ano_entry = ttk.Entry(dialog)
        ano_entry.insert(0, str(ano))
        ano_entry.pack(pady=5)
        
        ttk.Label(dialog, text="Código da Fase (opcional):").pack(pady=5)
        fase_entry = ttk.Entry(dialog)
        fase_entry.pack(pady=5)
        
        completo_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(dialog, text="Atualização completa", variable=completo_var).pack(pady=10)
        
        def iniciar_atualizacao():
            try:
                ano_val = int(ano_entry.get())
                fase_cod = fase_entry.get()
                
                dialog.destroy()
                self.executar_atualizacao(nomecurto, ano_val, fase_cod, completo_var.get())
                
            except ValueError:
                messagebox.showerror("Erro", "Ano deve ser um número")

        ttk.Button(dialog, text="Iniciar Atualização", command=iniciar_atualizacao).pack(pady=10)

    def executar_atualizacao(self, nomecurto, ano, fase_cod, completo):
        def run():
            try:
                self.progress.start()
                self.log(f"Iniciando atualização de {nomecurto} {ano}")
                
                cmd = [sys.executable, '-m', 'bolanossa', '--update', '-c', nomecurto, '-t', str(ano)]
                if fase_cod:
                    cmd.extend(['-f', fase_cod])
                if completo:
                    cmd.append('--full-update')
                
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='replace')
                
                for line in process.stdout:
                    self.log(line.strip())
                
                process.wait()
                
                if process.returncode == 0:
                    self.log(f"Atualização de {nomecurto} concluída com sucesso", "INFO")
                else:
                    self.log(f"Atualização falhou com código {process.returncode}", "ERROR")
                
            except Exception as e:
                self.log(f"Erro na atualização: {e}", "ERROR")
            finally:
                if hasattr(self, 'progress') and self.progress.winfo_exists():
                    self.progress.stop()
        
        threading.Thread(target=run, daemon=True).start()

    def ver_detalhes(self):
        if not hasattr(self, 'campeonato_atual'):
            messagebox.showwarning("Aviso", "Selecione um campeonato primeiro")
            return
        
        idcamp = self.campeonato_atual[0]
        
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Detalhes: {self.campeonato_atual[1]}")
        dialog.geometry("800x600")
        
        try:
            conn = sqlite3.connect(DB_FILE)
            cur = conn.cursor()
            
            # Temporadas
            cur.execute("""
                SELECT ano, bienal, codterra, arquivo
                FROM temporadas
                WHERE idcampeonato = ?
                ORDER BY ano DESC
            """, (idcamp,))
            
            temporadas = cur.fetchall()
            
            ttk.Label(dialog, text="Temporadas", style='Header.TLabel').pack(pady=10)
            
            columns = ('Ano', 'Bienal', 'CodTerra', 'Arquivo')
            tree = ttk.Treeview(dialog, columns=columns, show='headings')
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=100)
            
            for temp in temporadas:
                tree.insert('', 'end', values=temp)
            
            tree.pack(fill='both', expand=True, pady=10)
            
            conn.close()
            
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao carregar detalhes: {e}")

    # ==================== IMPORTAR/EXPORTAR ====================
    
    def show_import_export(self):
        self.clear_content()
        
        frame = ttk.Frame(self.content_area)
        frame.pack(fill='both', expand=True)
        
        ttk.Label(frame, text="Importar / Exportar Jogos", style='Title.TLabel').pack(pady=(0, 20))
        
        # Notebook com abas
        notebook = ttk.Notebook(frame)
        notebook.pack(fill='both', expand=True)
        
        # Aba Exportar
        export_frame = ttk.Frame(notebook)
        notebook.add(export_frame, text="Exportar")
        
        ttk.Label(export_frame, text="Exportar jogos para CSV").pack(pady=10)
        
        ttk.Label(export_frame, text="Campeonato:").pack(pady=5)
        self.export_camp_combo = ttk.Combobox(export_frame)
        self.export_camp_combo.pack(pady=5, fill='x')
        
        ttk.Label(export_frame, text="Ano:").pack(pady=5)
        self.export_ano_entry = ttk.Entry(export_frame)
        self.export_ano_entry.insert(0, str(datetime.now().year))
        self.export_ano_entry.pack(pady=5, fill='x')
        
        ttk.Label(export_frame, text="Arquivo de saída (opcional):").pack(pady=5)
        self.export_file_entry = ttk.Entry(export_frame)
        self.export_file_entry.pack(pady=5, fill='x')
        ttk.Button(export_frame, text="Selecionar Pasta", 
                   command=self.selecionar_pasta_export).pack(pady=2, fill='x')
        
        ttk.Button(export_frame, text="Exportar CSV", 
                   command=self.exportar_csv).pack(pady=10, fill='x')
        
        # Aba Importar
        import_frame = ttk.Frame(notebook)
        notebook.add(import_frame, text="Importar")
        
        ttk.Label(import_frame, text="Importar jogos de CSV").pack(pady=10)
        
        ttk.Label(import_frame, text="Arquivo:").pack(pady=5)
        self.import_file_entry = ttk.Entry(import_frame)
        self.import_file_entry.pack(pady=5, fill='x')
        
        ttk.Button(import_frame, text="Selecionar Arquivo", 
                   command=self.selecionar_arquivo_import).pack(pady=5)
        
        ttk.Label(import_frame, text="Campeonato (opcional):").pack(pady=5)
        self.import_camp_combo = ttk.Combobox(import_frame)
        self.import_camp_combo.pack(pady=5, fill='x')
        
        ttk.Label(import_frame, text="Ano (opcional):").pack(pady=5)
        self.import_ano_entry = ttk.Entry(import_frame)
        self.import_ano_entry.insert(0, str(datetime.now().year))
        self.import_ano_entry.pack(pady=5, fill='x')
        
        ttk.Label(import_frame, text="Sem campeonato/ano, as estatísticas não serão recalculadas").pack(pady=5)
        
        ttk.Button(import_frame, text="Importar e Recalcular", 
                   command=self.importar_arquivo).pack(pady=10, fill='x')
        
        # Progress bar
        self.ie_progress = ttk.Progressbar(frame, mode='indeterminate')
        self.ie_progress.pack(fill='x', pady=10)
        
        # Preencher combos
        self.preencher_combos()

    def preencher_combos(self):
        try:
            conn = sqlite3.connect(DB_FILE)
            cur = conn.cursor()
            
            cur.execute("SELECT nomecurto FROM campeonatos ORDER BY nome")
            campeonatos = [row[0] for row in cur.fetchall()]
            
            self.export_camp_combo['values'] = campeonatos
            self.import_camp_combo['values'] = campeonatos
            
            if campeonatos:
                self.export_camp_combo.set(campeonatos[0])
                self.import_camp_combo.set(campeonatos[0])
            
            conn.close()
            
        except Exception as e:
            self.log(f"Erro ao preencher combos: {e}", "ERROR")

    def exportar_csv(self):
        campeonato = self.export_camp_combo.get()
        ano_str = self.export_ano_entry.get()
        arquivo = self.export_file_entry.get()
        
        if not campeonato or not ano_str:
            messagebox.showerror("Erro", "Preencha campeonato e ano")
            return
        
        try:
            ano = int(ano_str)
        except ValueError:
            messagebox.showerror("Erro", "Ano deve ser um número")
            return
        
        def run():
            try:
                self.ie_progress.start()
                self.log(f"Exportando jogos de {campeonato} {ano}")
                
                cmd = [sys.executable, '-m', 'bolanossa.modolote', '--gerar-lote', '-c', campeonato, '-t', str(ano)]
                if arquivo:
                    cmd.extend(['-f', arquivo])
                
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='replace')
                
                for line in process.stdout:
                    self.log(line.strip())
                
                process.wait()
                
                if process.returncode == 0:
                    self.log(f"Exportação concluída com sucesso", "INFO")
                    self.root.after(0, lambda: messagebox.showinfo("Sucesso", "Arquivo CSV gerado com sucesso!"))
                else:
                    self.log(f"Exportação falhou", "ERROR")
                
            except Exception as e:
                self.log(f"Erro na exportação: {e}", "ERROR")
                self.root.after(0, lambda: messagebox.showerror("Erro", f"Erro na exportação: {e}"))
            finally:
                if hasattr(self, 'ie_progress') and self.ie_progress.winfo_exists():
                    self.ie_progress.stop()
        
        threading.Thread(target=run, daemon=True).start()

    def selecionar_arquivo_import(self):
        arquivo = filedialog.askopenfilename(
            title="Selecionar Arquivo",
            filetypes=[
                ("Arquivos CSV", "*.csv"),
                ("Arquivos Excel", "*.xlsx"),
                ("Todos os arquivos", "*.*")
            ]
        )
        if arquivo:
            self.import_file_entry.delete(0, tk.END)
            self.import_file_entry.insert(0, arquivo)

    def selecionar_pasta_export(self):
        pasta = filedialog.asksaveasfilename(
            title="Salvar Arquivo CSV",
            defaultextension=".csv",
            filetypes=[
                ("Arquivos CSV", "*.csv"),
                ("Todos os arquivos", "*.*")
            ]
        )
        if pasta:
            self.export_file_entry.delete(0, tk.END)
            self.export_file_entry.insert(0, pasta)

    def importar_arquivo(self):
        arquivo = self.import_file_entry.get()
        campeonato = self.import_camp_combo.get()
        ano_str = self.import_ano_entry.get()
        
        if not arquivo:
            messagebox.showerror("Erro", "Selecione um arquivo")
            return
        
        if not os.path.exists(arquivo):
            messagebox.showerror("Erro", "Arquivo não encontrado")
            return
        
        try:
            ano = int(ano_str) if ano_str else None
        except ValueError:
            messagebox.showerror("Erro", "Ano deve ser um número")
            return
        
        def run():
            try:
                self.ie_progress.start()
                self.log(f"Importando arquivo: {arquivo}")
                
                cmd = [sys.executable, '-m', 'bolanossa.modolote', '--carregar-lote', '-f', arquivo]
                if campeonato:
                    cmd.extend(['-c', campeonato])
                if ano:
                    cmd.extend(['-t', str(ano)])
                
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='replace')
                
                for line in process.stdout:
                    self.log(line.strip())
                
                process.wait()
                
                if process.returncode == 0:
                    self.log(f"Importação concluída com sucesso", "INFO")
                    messagebox.showinfo("Sucesso", "Arquivo importado e estatísticas recalculadas!")
                else:
                    self.log(f"Importação falhou", "ERROR")
                
            except Exception as e:
                self.log(f"Erro na importação: {e}", "ERROR")
                messagebox.showerror("Erro", f"Erro na importação: {e}")
            finally:
                if hasattr(self, 'ie_progress') and self.ie_progress.winfo_exists():
                    self.ie_progress.stop()
        
        threading.Thread(target=run, daemon=True).start()

    # ==================== ADMINISTRAÇÃO BD ====================
    
    def show_admin_db(self):
        self.clear_content()
        
        frame = ttk.Frame(self.content_area)
        frame.pack(fill='both', expand=True)
        
        ttk.Label(frame, text="Administração do Banco de Dados", style='Title.TLabel').pack(pady=(0, 20))
        
        # Status
        status_frame = ttk.LabelFrame(frame, text="Status do Banco de Dados")
        status_frame.pack(fill='x', pady=10)
        
        try:
            conn = sqlite3.connect(DB_FILE)
            cur = conn.cursor()
            
            # Schema version
            cur.execute("SELECT versao FROM schema_versao")
            schema_ver = cur.fetchone()[0] if cur.fetchone() else "Desconhecido"
            
            # Contagens
            cur.execute("SELECT COUNT(*) FROM campeonatos")
            num_camp = cur.fetchone()[0]
            
            cur.execute("SELECT COUNT(*) FROM temporadas")
            num_temp = cur.fetchone()[0]
            
            cur.execute("SELECT COUNT(*) FROM equipes")
            num_equipes = cur.fetchone()[0]
            
            cur.execute("SELECT COUNT(*) FROM jogos")
            num_jogos = cur.fetchone()[0]
            
            conn.close()
            
            info = f"""
Schema: {schema_ver}
Campeonatos: {num_camp}
Temporadas: {num_temp}
Equipes: {num_equipes}
Jogos: {num_jogos}
            """
            
            ttk.Label(status_frame, text=info.strip()).pack(pady=10, padx=10)
            
        except Exception as e:
            ttk.Label(status_frame, text=f"Erro ao carregar status: {e}").pack(pady=10, padx=10)
        
        # Ações
        actions_frame = ttk.LabelFrame(frame, text="Ações de Manutenção")
        actions_frame.pack(fill='x', pady=10)
        
        ttk.Button(actions_frame, text="Atualizar Schema", 
                   command=self.atualizar_schema).pack(pady=5, fill='x')
        ttk.Button(actions_frame, text="Limpar Equipes Órfãs", 
                   command=self.cleanup_equipes).pack(pady=5, fill='x')
        ttk.Button(actions_frame, text="Arquivar Temporadas Antigas", 
                   command=self.arquivar_temporadas).pack(pady=5, fill='x')
        
        # Progress
        self.admin_progress = ttk.Progressbar(frame, mode='indeterminate')
        self.admin_progress.pack(fill='x', pady=10)

    def atualizar_schema(self):
        if not messagebox.askyesno("Confirmação", "Deseja atualizar o schema do banco de dados?"):
            return
        
        def run():
            try:
                self.admin_progress.start()
                self.log("Atualizando schema do banco de dados")
                
                cmd = [sys.executable, '-m', 'bolanossa', '--update-db']
                
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='replace')
                
                for line in process.stdout:
                    self.log(line.strip())
                
                process.wait()
                
                if process.returncode == 0:
                    self.log("Schema atualizado com sucesso", "INFO")
                    messagebox.showinfo("Sucesso", "Schema atualizado com sucesso!")
                    self.show_admin_db()
                else:
                    self.log("Atualização do schema falhou", "ERROR")
                
            except Exception as e:
                self.log(f"Erro na atualização: {e}", "ERROR")
                messagebox.showerror("Erro", f"Erro na atualização: {e}")
            finally:
                if hasattr(self, 'admin_progress') and self.admin_progress.winfo_exists():
                    self.admin_progress.stop()
        
        threading.Thread(target=run, daemon=True).start()

    def cleanup_equipes(self):
        if not messagebox.askyesno("Confirmação", "Deseja remover equipes órfãs?"):
            return
        
        def run():
            try:
                self.admin_progress.start()
                self.log("Removendo equipes órfãs")
                
                cmd = [sys.executable, '-m', 'bolanossa', '--cleanup-equipes']
                
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='replace')
                
                for line in process.stdout:
                    self.log(line.strip())
                
                process.wait()
                
                if process.returncode == 0:
                    self.log("Limpeza concluída", "INFO")
                    messagebox.showinfo("Sucesso", "Equipes órfãs removidas com sucesso!")
                else:
                    self.log("Limpeza falhou", "ERROR")
                
            except Exception as e:
                self.log(f"Erro na limpeza: {e}", "ERROR")
                messagebox.showerror("Erro", f"Erro na limpeza: {e}")
            finally:
                if hasattr(self, 'admin_progress') and self.admin_progress.winfo_exists():
                    self.admin_progress.stop()
        
        threading.Thread(target=run, daemon=True).start()

    def arquivar_temporadas(self):
        if not messagebox.askyesno("Confirmação", "Deseja arquivar temporadas antigas?"):
            return
        
        def run():
            try:
                self.admin_progress.start()
                self.log("Arquivando temporadas antigas")
                
                cmd = [sys.executable, '-m', 'bolanossa', '--auto-archive']
                
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, encoding='utf-8', errors='replace')
                
                for line in process.stdout:
                    self.log(line.strip())
                
                process.wait()
                
                if process.returncode == 0:
                    self.log("Arquivamento concluído", "INFO")
                    messagebox.showinfo("Sucesso", "Temporadas antigas arquivadas com sucesso!")
                else:
                    self.log("Arquivamento falhou", "ERROR")
                
            except Exception as e:
                self.log(f"Erro no arquivamento: {e}", "ERROR")
                messagebox.showerror("Erro", f"Erro no arquivamento: {e}")
            finally:
                if hasattr(self, 'admin_progress') and self.admin_progress.winfo_exists():
                    self.admin_progress.stop()
        
        threading.Thread(target=run, daemon=True).start()

    # ==================== UTILITÁRIOS ====================
    
    def clear_content(self):
        for widget in self.content_area.winfo_children():
            widget.destroy()

    def atualizar_tudo(self):
        self.log("Atualizando lista de campeonatos")
        self.carregar_campeonatos()

def main():
    root = tk.Tk()
    app = BolaNossaGUI(root)
    root.mainloop()

if __name__ == '__main__':
    main()
