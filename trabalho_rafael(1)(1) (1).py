import re
import tkinter as tk
from tkinter import ttk, messagebox
import mysql.connector
import json

BG_DARK = "#1e1e2e"
BG_PANEL = "#282840"
BG_EDITOR = "#1a1a2e"
BG_BUTTON = "#7c3aed"
BG_BTN_HOVER = "#6d28d9"
BG_SUCCESS = "#22c55e"
BG_ERROR = "#ef4444"
FG_TEXT = "#cdd6f4"
FG_DIM = "#6c7086"
FG_ACCENT = "#cba6f7"
FG_KEYWORD = "#f38ba8"
FG_STRING = "#a6e3a1"
FG_NUMBER = "#fab387"
FG_OPERATOR = "#89dceb"
FG_TABLE_HD = "#b4befe"
BORDER_COLOR = "#45475a"
SELECTION_BG = "#45475a"

SQL_KEYWORDS = [
    "SELECT", "FROM", "WHERE", "INNER", "JOIN", "LEFT", "RIGHT", "ON",
    "AND", "OR", "NOT", "INSERT", "INTO", "VALUES", "UPDATE", "SET",
    "DELETE", "CREATE", "TABLE", "DROP", "ALTER", "ORDER", "BY",
    "GROUP", "HAVING", "LIMIT", "AS", "DISTINCT", "COUNT", "SUM",
    "AVG", "MIN", "MAX", "LIKE", "IN", "BETWEEN", "IS", "NULL",
    "ASC", "DESC", "UNION", "ALL", "EXISTS", "CASE", "WHEN", "THEN",
    "ELSE", "END"
]

def tokenize(sql):
    pattern = r"<=|>=|<>|(?:SELECT|FROM|WHERE|INNER|JOIN|ON|AND)|=|>|<|\(|\)|,|[\w.]+"
    tokens = re.findall(pattern, sql, re.IGNORECASE)
    return [t.strip() for t in tokens]

class SQLParser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self, expected=None):
        token = self.peek()
        if not token:
            raise Exception(f"Unexpected end of input. Expected {expected if expected else 'more tokens'}")
        if expected and token.upper() != expected.upper():
            raise Exception(f"Expected {expected}, got {token}")
        self.pos += 1
        return token

    def parse(self):
        data = {}

        self.consume("SELECT")
        data["columns"] = self.parse_list()

        self.consume("FROM")
        data["table"] = self.consume()

        if self.peek() and self.peek().upper() == "INNER":
            self.consume("INNER")
            self.consume("JOIN")
            data["join_table"] = self.consume()

            if self.peek() and self.peek().upper() == "ON":
                self.consume("ON")
                data["join_on"] = self.parse_condition()

        if self.peek() and self.peek().upper() == "WHERE":
            self.consume("WHERE")
            data["where"] = self.parse_condition()

        return data

    def parse_list(self):
        items = [self.consume()]
        while self.peek() == ",":
            self.consume(",")
            items.append(self.consume())
        return items

    def parse_condition(self):
        nodes = []

        while self.pos < len(self.tokens):
            token = self.peek()

            if token == "(":
                self.consume("(")
                nodes.append(self.parse_condition())
                self.consume(")")
            elif token and token.upper() == "AND":
                nodes.append(self.consume().upper())
            elif token and token.upper() in ["SELECT", "FROM", "WHERE", "ON", ")"]:
                break
            else:
                left = self.consume()
                op = self.consume()
                right = self.consume()
                nodes.append([left, op, right])

            if self.peek() and self.peek().upper() not in ["AND", ")"]:
                break

        return nodes

def format_condition(condition):
    parts = []

    for item in condition:
        if isinstance(item, list) and len(item) == 3:
            parts.append(f"{item[0]} {item[1]} {item[2]}")
        elif isinstance(item, list):
            parts.append(f"({format_condition(item)})")
        elif item == "AND":
            parts.append("AND")

    return " ".join(parts)

def build_execution_graph(parsed_data):
    columns_text = ", ".join(parsed_data["columns"])
    lines = []

    lines.append(f"PROJECAO [{columns_text}]")
    lines.append("    |")

    if "where" in parsed_data:
        where_text = format_condition(parsed_data["where"])
        lines.append(f"SELECAO [{where_text}]")
        lines.append("    |")

    if "join_table" in parsed_data:
        join_text = format_condition(parsed_data["join_on"])
        left_table = parsed_data["table"]
        right_table = parsed_data["join_table"]

        lines.append(f"JUNCAO [{join_text}]")
        lines.append("   / \\")
        lines.append(f"TABELA [{left_table}]   TABELA [{right_table}]")
    else:
        lines.append(f"TABELA [{parsed_data['table']}]")

    return "\n".join(lines)

def build_graph_nodes(parsed_data):
    nodes = []

    columns_text = ", ".join(parsed_data["columns"])
    nodes.append(("PROJECAO", columns_text))

    if "where" in parsed_data:
        where_text = format_condition(parsed_data["where"])
        nodes.append(("SELECAO", where_text))

    if "join_table" in parsed_data:
        join_text = format_condition(parsed_data["join_on"])
        nodes.append(("JUNCAO", join_text))
        nodes.append(("TABELA_ESQ", parsed_data["table"]))
        nodes.append(("TABELA_DIR", parsed_data["join_table"]))
    else:
        nodes.append(("TABELA", parsed_data["table"]))

    return nodes

QUERY_HISTORY = []
HISTORY_POS = [-1]

class SQLApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SQL Query Studio")
        self.geometry("1100x750")
        self.configure(bg=BG_DARK)
        self.minsize(900, 600)

        self._build_styles()
        self._build_ui()
        self._bind_events()
        self.after(100, lambda: self.sql_editor.focus_set())

    def _build_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure(".", background=BG_DARK, foreground=FG_TEXT, borderwidth=0)
        style.configure("Dark.TFrame", background=BG_DARK)
        style.configure("Panel.TFrame", background=BG_PANEL)
        style.configure("Title.TLabel", background=BG_DARK, foreground=FG_ACCENT, font=("Segoe UI", 18, "bold"))
        style.configure("Subtitle.TLabel", background=BG_DARK, foreground=FG_DIM, font=("Segoe UI", 9))
        style.configure("Section.TLabel", background=BG_PANEL, foreground=FG_TABLE_HD, font=("Segoe UI", 11, "bold"))
        style.configure("Status.TLabel", background=BG_DARK, foreground=FG_DIM, font=("Segoe UI", 9))
        style.configure("Success.TLabel", background=BG_DARK, foreground=BG_SUCCESS, font=("Segoe UI", 9, "bold"))
        style.configure("Error.TLabel", background=BG_DARK, foreground=BG_ERROR, font=("Segoe UI", 9, "bold"))

        style.configure(
            "Treeview",
            background=BG_EDITOR,
            foreground=FG_TEXT,
            rowheight=28,
            fieldbackground=BG_EDITOR,
            borderwidth=0,
            font=("Cascadia Code", 10)
        )
        style.configure(
            "Treeview.Heading",
            background=BG_PANEL,
            foreground=FG_TABLE_HD,
            font=("Segoe UI", 10, "bold"),
            borderwidth=0
        )
        style.map("Treeview", background=[("selected", SELECTION_BG)], foreground=[("selected", FG_TEXT)])
        style.map("Treeview.Heading", background=[("active", BG_PANEL)])

    def _build_ui(self):
        header = ttk.Frame(self, style="Dark.TFrame")
        header.pack(fill="x", padx=20, pady=(18, 0))

        ttk.Label(header, text="SQL Query Studio", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="Parser + MySQL  |  bd_vendas", style="Subtitle.TLabel").pack(side="left", padx=(12, 0), pady=(6, 0))

        editor_frame = ttk.Frame(self, style="Dark.TFrame")
        editor_frame.pack(fill="x", padx=20, pady=(14, 0))

        ttk.Label(editor_frame, text="EDITOR SQL", style="Section.TLabel").pack(anchor="w", pady=(0, 6))

        editor_border = tk.Frame(editor_frame, bg=BORDER_COLOR, highlightthickness=0)
        editor_border.pack(fill="x")

        editor_inner = tk.Frame(editor_border, bg=BG_EDITOR, highlightthickness=0)
        editor_inner.pack(fill="both", padx=1, pady=1)

        self.line_numbers = tk.Text(
            editor_inner,
            width=4,
            bg=BG_PANEL,
            fg=FG_DIM,
            font=("Cascadia Code", 12),
            padx=8,
            pady=10,
            state="disabled",
            cursor="arrow",
            relief="flat",
            selectbackground=BG_PANEL,
            selectforeground=FG_DIM,
            highlightthickness=0,
            borderwidth=0
        )
        self.line_numbers.pack(side="left", fill="y")

        self.sql_editor = tk.Text(
            editor_inner,
            height=6,
            bg=BG_EDITOR,
            fg=FG_TEXT,
            font=("Cascadia Code", 12),
            insertbackground=FG_ACCENT,
            selectbackground=SELECTION_BG,
            selectforeground=FG_TEXT,
            padx=10,
            pady=10,
            wrap="word",
            undo=True,
            relief="flat",
            highlightthickness=0,
            borderwidth=0
        )
        self.sql_editor.pack(fill="both", expand=True)

        self._placeholder_visible = True
        self.sql_editor.insert("1.0", "SELECT * FROM tabela WHERE ...")
        self.sql_editor.tag_add("placeholder", "1.0", "end")
        self.sql_editor.tag_configure("placeholder", foreground=FG_DIM)

        btn_bar = ttk.Frame(self, style="Dark.TFrame")
        btn_bar.pack(fill="x", padx=20, pady=(10, 0))

        self.btn_exec = tk.Button(
            btn_bar,
            text="  Executar  (Ctrl+Enter)",
            bg=BG_BUTTON,
            fg="white",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            cursor="hand2",
            activebackground=BG_BTN_HOVER,
            activeforeground="white",
            padx=18,
            pady=6,
            command=self._execute
        )
        self.btn_exec.pack(side="left")

        self.btn_clear = tk.Button(
            btn_bar,
            text="  Limpar",
            bg=BORDER_COLOR,
            fg=FG_TEXT,
            font=("Segoe UI", 10),
            relief="flat",
            cursor="hand2",
            activebackground=BG_PANEL,
            activeforeground=FG_TEXT,
            padx=14,
            pady=6,
            command=self._clear
        )
        self.btn_clear.pack(side="left", padx=(8, 0))

        self.btn_parse = tk.Button(
            btn_bar,
            text="  Analisar Parser",
            bg=BORDER_COLOR,
            fg=FG_TEXT,
            font=("Segoe UI", 10),
            relief="flat",
            cursor="hand2",
            activebackground=BG_PANEL,
            activeforeground=FG_TEXT,
            padx=14,
            pady=6,
            command=self._show_parse_tree
        )
        self.btn_parse.pack(side="left", padx=(8, 0))

        self.btn_graph = tk.Button(
            btn_bar,
            text="  Grafo de Execução",
            bg=BORDER_COLOR,
            fg=FG_TEXT,
            font=("Segoe UI", 10),
            relief="flat",
            cursor="hand2",
            activebackground=BG_PANEL,
            activeforeground=FG_TEXT,
            padx=14,
            pady=6,
            command=self._show_execution_graph
        )
        self.btn_graph.pack(side="left", padx=(8, 0))

        self.status_var = tk.StringVar(value="Pronto")
        self.status_label = ttk.Label(btn_bar, textvariable=self.status_var, style="Status.TLabel")
        self.status_label.pack(side="right", pady=(4, 0))

        self.row_count_var = tk.StringVar()
        self.row_count_label = ttk.Label(btn_bar, textvariable=self.row_count_var, style="Status.TLabel")
        self.row_count_label.pack(side="right", padx=(0, 14), pady=(4, 0))

        results_frame = ttk.Frame(self, style="Dark.TFrame")
        results_frame.pack(fill="both", expand=True, padx=20, pady=(14, 18))

        ttk.Label(results_frame, text="RESULTADOS", style="Section.TLabel").pack(anchor="w", pady=(0, 6))

        tree_border = tk.Frame(results_frame, bg=BORDER_COLOR, highlightthickness=0)
        tree_border.pack(fill="both", expand=True)

        tree_inner = tk.Frame(tree_border, bg=BG_EDITOR, highlightthickness=0)
        tree_inner.pack(fill="both", expand=True, padx=1, pady=1)

        y_scroll = ttk.Scrollbar(tree_inner, orient="vertical")
        y_scroll.pack(side="right", fill="y")

        x_scroll = ttk.Scrollbar(tree_inner, orient="horizontal")
        x_scroll.pack(side="bottom", fill="x")

        self.tree = ttk.Treeview(
            tree_inner,
            show="headings",
            yscrollcommand=y_scroll.set,
            xscrollcommand=x_scroll.set
        )
        self.tree.pack(fill="both", expand=True)
        y_scroll.config(command=self.tree.yview)
        x_scroll.config(command=self.tree.xview)

        self.tree.tag_configure("odd", background="#1f1f35")
        self.tree.tag_configure("even", background=BG_EDITOR)

        self.empty_label = tk.Label(
            tree_inner,
            text="Nenhum resultado ainda.\nDigite uma query e pressione Executar.",
            bg=BG_EDITOR,
            fg=FG_DIM,
            font=("Segoe UI", 11),
            justify="center"
        )
        self.empty_label.place(relx=0.5, rely=0.5, anchor="center")

    def _bind_events(self):
        self.sql_editor.bind("<Control-Return>", lambda e: (self._execute(), "break"))
        self.sql_editor.bind("<KeyRelease>", self._on_key_release)
        self.sql_editor.bind("<FocusIn>", self._on_focus_in)
        self.sql_editor.bind("<FocusOut>", self._on_focus_out)
        self.sql_editor.bind("<Up>", self._history_prev)
        self.sql_editor.bind("<Down>", self._history_next)

        for btn, bg_normal in [
            (self.btn_exec, BG_BUTTON),
            (self.btn_clear, BORDER_COLOR),
            (self.btn_parse, BORDER_COLOR),
            (self.btn_graph, BORDER_COLOR)
        ]:
            hover = BG_BTN_HOVER if btn == self.btn_exec else BG_PANEL
            btn.bind("<Enter>", lambda e, b=btn, h=hover: b.configure(bg=h))
            btn.bind("<Leave>", lambda e, b=btn, n=bg_normal: b.configure(bg=n))

    def _on_focus_in(self, event):
        if self._placeholder_visible:
            self.sql_editor.delete("1.0", "end")
            self._placeholder_visible = False

    def _on_focus_out(self, event):
        if not self.sql_editor.get("1.0", "end").strip():
            self._placeholder_visible = True
            self.sql_editor.insert("1.0", "SELECT * FROM tabela WHERE ...")
            self.sql_editor.tag_add("placeholder", "1.0", "end")

    def _on_key_release(self, event):
        if self._placeholder_visible:
            return
        self._highlight_syntax()
        self._update_line_numbers()

    def _highlight_syntax(self):
        editor = self.sql_editor
        content = editor.get("1.0", "end-1c")

        for tag in ("keyword", "string", "number", "operator"):
            editor.tag_remove(tag, "1.0", "end")

        editor.tag_configure("keyword", foreground=FG_KEYWORD, font=("Cascadia Code", 12, "bold"))
        editor.tag_configure("string", foreground=FG_STRING)
        editor.tag_configure("number", foreground=FG_NUMBER)
        editor.tag_configure("operator", foreground=FG_OPERATOR)

        for kw in SQL_KEYWORDS:
            pattern = r"\b" + kw + r"\b"
            for m in re.finditer(pattern, content, re.IGNORECASE):
                start = f"1.0+{m.start()}c"
                end = f"1.0+{m.end()}c"
                editor.tag_add("keyword", start, end)

        for m in re.finditer(r"'[^']*'", content):
            start = f"1.0+{m.start()}c"
            end = f"1.0+{m.end()}c"
            editor.tag_add("string", start, end)

        for m in re.finditer(r"\b\d+\.?\d*\b", content):
            start = f"1.0+{m.start()}c"
            end = f"1.0+{m.end()}c"
            editor.tag_add("number", start, end)

        for m in re.finditer(r"<=|>=|<>|[=<>]", content):
            start = f"1.0+{m.start()}c"
            end = f"1.0+{m.end()}c"
            editor.tag_add("operator", start, end)

    def _update_line_numbers(self):
        self.line_numbers.config(state="normal")
        self.line_numbers.delete("1.0", "end")
        line_count = int(self.sql_editor.index("end-1c").split(".")[0])
        lines = "\n".join(str(i) for i in range(1, line_count + 1))
        self.line_numbers.insert("1.0", lines)
        self.line_numbers.config(state="disabled")

    def _history_prev(self, event):
        if not QUERY_HISTORY:
            return "break"
        if HISTORY_POS[0] < len(QUERY_HISTORY) - 1:
            HISTORY_POS[0] += 1
        self.sql_editor.delete("1.0", "end")
        self.sql_editor.insert("1.0", QUERY_HISTORY[-(HISTORY_POS[0] + 1)])
        self._placeholder_visible = False
        self._highlight_syntax()
        return "break"

    def _history_next(self, event):
        if HISTORY_POS[0] > 0:
            HISTORY_POS[0] -= 1
            self.sql_editor.delete("1.0", "end")
            self.sql_editor.insert("1.0", QUERY_HISTORY[-(HISTORY_POS[0] + 1)])
            self._highlight_syntax()
        elif HISTORY_POS[0] == 0:
            HISTORY_POS[0] = -1
            self.sql_editor.delete("1.0", "end")
        return "break"

    def _clear(self):
        self.sql_editor.delete("1.0", "end")
        self._placeholder_visible = False
        self.tree["columns"] = ()

        for item in self.tree.get_children():
            self.tree.delete(item)

        self.empty_label.place(relx=0.5, rely=0.5, anchor="center")
        self.status_var.set("Pronto")
        self.status_label.configure(style="Status.TLabel")
        self.row_count_var.set("")
        self._update_line_numbers()
        self.sql_editor.focus_set()

    def _execute(self):
        query = self.sql_editor.get("1.0", "end").strip()

        if not query or self._placeholder_visible:
            return

        for item in self.tree.get_children():
            self.tree.delete(item)

        self.tree["columns"] = ()
        self.empty_label.place_forget()

        try:
            tokens = tokenize(query)
            parser = SQLParser(tokens)
            parsed = parser.parse()
            table_name = parsed.get("table", "?")
        except Exception as e:
            self.status_var.set(f"Parser Error: {e}")
            self.status_label.configure(style="Error.TLabel")
            self.row_count_var.set("")
            return

        try:
            db = mysql.connector.connect(
                host="localhost",
                user="root",
                password="031976",
                database="bd_vendas"
            )
            cursor = db.cursor()
            cursor.execute(query)

            results = cursor.fetchall()
            col_names = [desc[0] for desc in cursor.description] if cursor.description else []

            if query not in QUERY_HISTORY:
                QUERY_HISTORY.append(query)
            HISTORY_POS[0] = -1

            if col_names:
                self.tree["columns"] = col_names
                for col in col_names:
                    self.tree.heading(col, text=col.upper(), anchor="w")
                    self.tree.column(col, anchor="w", minwidth=100, width=150)

            for i, row in enumerate(results):
                tag = "odd" if i % 2 == 0 else "even"
                self.tree.insert("", "end", values=row, tags=(tag,))

            count = len(results)
            self.row_count_var.set(f"{count} linha{'s' if count != 1 else ''}")
            self.status_var.set(f"OK  -  Tabela: {table_name}")
            self.status_label.configure(style="Success.TLabel")

            if count == 0:
                self.empty_label.config(text="Query executada com sucesso.\n0 resultados retornados.")
                self.empty_label.place(relx=0.5, rely=0.5, anchor="center")

        except mysql.connector.Error as err:
            self.status_var.set(f"MySQL Error: {err}")
            self.status_label.configure(style="Error.TLabel")
            self.row_count_var.set("")
            self.empty_label.config(text=f"Erro ao executar query.\n{err}")
            self.empty_label.place(relx=0.5, rely=0.5, anchor="center")
        finally:
            if "db" in locals() and db.is_connected():
                cursor.close()
                db.close()

    def _show_parse_tree(self):
        query = self.sql_editor.get("1.0", "end").strip()

        if not query or self._placeholder_visible:
            return

        try:
            tokens = tokenize(query)
            parser = SQLParser(tokens)
            parsed = parser.parse()
        except Exception as e:
            messagebox.showerror("Parser Error", str(e))
            return

        win = tk.Toplevel(self)
        win.title("Analise do Parser")
        win.geometry("600x500")
        win.configure(bg=BG_DARK)
        win.transient(self)

        ttk.Label(win, text="ARVORE SINTATICA", style="Title.TLabel").pack(padx=20, pady=(16, 4))
        ttk.Label(win, text=f"Tokens: {len(tokens)}", style="Subtitle.TLabel").pack(padx=20, anchor="w")

        token_frame = tk.Frame(win, bg=BG_PANEL, highlightthickness=0)
        token_frame.pack(fill="x", padx=20, pady=(10, 0))

        tk.Label(token_frame, text="Tokens", bg=BG_PANEL, fg=FG_TABLE_HD, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(8, 4))

        token_canvas = tk.Frame(token_frame, bg=BG_PANEL)
        token_canvas.pack(fill="x", padx=10, pady=(0, 10))

        col = 0
        row = 0
        for t in tokens:
            is_kw = t.upper() in SQL_KEYWORDS
            bg = FG_KEYWORD if is_kw else BORDER_COLOR
            fg = "white" if is_kw else FG_TEXT
            lbl = tk.Label(token_canvas, text=t, bg=bg, fg=fg, font=("Cascadia Code", 9), padx=6, pady=2)
            lbl.grid(row=row, column=col, padx=2, pady=2)
            col += 1
            if col > 8:
                col = 0
                row += 1

        json_frame = tk.Frame(win, bg=BG_PANEL, highlightthickness=0)
        json_frame.pack(fill="both", expand=True, padx=20, pady=(10, 18))

        tk.Label(json_frame, text="Estrutura Parseada", bg=BG_PANEL, fg=FG_TABLE_HD, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(8, 4))

        json_text = tk.Text(
            json_frame,
            bg=BG_EDITOR,
            fg=FG_STRING,
            font=("Cascadia Code", 11),
            relief="flat",
            padx=12,
            pady=10,
            wrap="word",
            highlightthickness=0
        )
        json_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        json_text.insert("1.0", json.dumps(parsed, indent=2, ensure_ascii=False))
        json_text.config(state="disabled")

    def _show_execution_graph(self):
        query = self.sql_editor.get("1.0", "end").strip()

        if not query or self._placeholder_visible:
            return

        try:
            tokens = tokenize(query)
            parser = SQLParser(tokens)
            parsed = parser.parse()
            graph_text = build_execution_graph(parsed)
            graph_nodes = build_graph_nodes(parsed)
        except Exception as e:
            messagebox.showerror("Erro no Grafo", str(e))
            return

        win = tk.Toplevel(self)
        win.title("Grafo de Execução Não Otimizado")
        win.geometry("900x650")
        win.configure(bg=BG_DARK)
        win.transient(self)

        ttk.Label(
            win,
            text="GRAFO DE EXECUÇÃO NÃO OTIMIZADO",
            style="Title.TLabel"
        ).pack(padx=20, pady=(16, 8))

        main_frame = tk.Frame(win, bg=BG_DARK)
        main_frame.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        canvas_frame = tk.Frame(main_frame, bg=BG_PANEL, highlightthickness=0)
        canvas_frame.pack(fill="both", expand=True)

        canvas = tk.Canvas(
            canvas_frame,
            bg=BG_EDITOR,
            highlightthickness=0,
            bd=0
        )
        canvas.pack(fill="both", expand=True, padx=1, pady=1)

        def draw_box(cx, cy, w, h, title, content, fill_color):
            x1 = cx - w // 2
            y1 = cy - h // 2
            x2 = cx + w // 2
            y2 = cy + h // 2

            canvas.create_rectangle(
                x1, y1, x2, y2,
                fill=fill_color,
                outline=FG_ACCENT,
                width=2
            )

            canvas.create_text(
                cx,
                cy - 18,
                text=title,
                fill="white",
                font=("Segoe UI", 11, "bold")
            )

            canvas.create_text(
                cx,
                cy + 10,
                text=content,
                fill=FG_TEXT,
                font=("Cascadia Code", 10),
                width=w - 20,
                justify="center"
            )

            return (x1, y1, x2, y2)

        def draw_arrow(x1, y1, x2, y2):
            canvas.create_line(
                x1, y1, x2, y2,
                fill=FG_OPERATOR,
                width=2,
                arrow=tk.LAST
            )

        def render_graph():
            canvas.delete("all")

            has_join = "join_table" in parsed
            has_where = "where" in parsed

            width = canvas.winfo_width()
            if width < 100:
                width = 900

            center_x = width // 2

            box_w = 260
            box_h = 80

            colors = {
                "PROJECAO": "#7c3aed",
                "SELECAO": "#2563eb",
                "JUNCAO": "#ea580c",
                "TABELA": "#059669",
                "TABELA_ESQ": "#059669",
                "TABELA_DIR": "#059669"
            }

            if has_join:
                y_proj = 80
                y_sel = 190 if has_where else None
                y_join = 300 if has_where else 190
                y_tables = 470

                proj_box = draw_box(center_x, y_proj, box_w, box_h, "PROJECAO", ", ".join(parsed["columns"]), colors["PROJECAO"])

                if has_where:
                    sel_box = draw_box(center_x, y_sel, box_w, box_h, "SELECAO", format_condition(parsed["where"]), colors["SELECAO"])
                    join_box = draw_box(center_x, y_join, box_w, box_h, "JUNCAO", format_condition(parsed["join_on"]), colors["JUNCAO"])

                    draw_arrow(center_x, proj_box[3], center_x, sel_box[1])
                    draw_arrow(center_x, sel_box[3], center_x, join_box[1])
                else:
                    join_box = draw_box(center_x, y_join, box_w, box_h, "JUNCAO", format_condition(parsed["join_on"]), colors["JUNCAO"])
                    draw_arrow(center_x, proj_box[3], center_x, join_box[1])

                left_x = center_x - 180
                right_x = center_x + 180

                left_box = draw_box(left_x, y_tables, box_w, box_h, "TABELA", parsed["table"], colors["TABELA_ESQ"])
                right_box = draw_box(right_x, y_tables, box_w, box_h, "TABELA", parsed["join_table"], colors["TABELA_DIR"])

                draw_arrow(left_x, left_box[1], center_x - 40, join_box[3])
                draw_arrow(right_x, right_box[1], center_x + 40, join_box[3])

            else:
                y_proj = 100
                y_sel = 240 if has_where else None
                y_table = 390 if has_where else 240

                proj_box = draw_box(center_x, y_proj, box_w, box_h, "PROJECAO", ", ".join(parsed["columns"]), colors["PROJECAO"])

                if has_where:
                    sel_box = draw_box(center_x, y_sel, box_w, box_h, "SELECAO", format_condition(parsed["where"]), colors["SELECAO"])
                    table_box = draw_box(center_x, y_table, box_w, box_h, "TABELA", parsed["table"], colors["TABELA"])

                    draw_arrow(center_x, proj_box[3], center_x, sel_box[1])
                    draw_arrow(center_x, sel_box[3], center_x, table_box[1])
                else:
                    table_box = draw_box(center_x, y_table, box_w, box_h, "TABELA", parsed["table"], colors["TABELA"])
                    draw_arrow(center_x, proj_box[3], center_x, table_box[1])

        canvas.bind("<Configure>", lambda e: render_graph())
        render_graph()

        bottom_frame = tk.Frame(win, bg=BG_DARK)
        bottom_frame.pack(fill="x", padx=20, pady=(0, 20))

        tk.Label(
            bottom_frame,
            text="Representação textual:",
            bg=BG_DARK,
            fg=FG_TABLE_HD,
            font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(0, 6))

        text = tk.Text(
            bottom_frame,
            height=8,
            bg=BG_EDITOR,
            fg=FG_TEXT,
            font=("Cascadia Code", 11),
            relief="flat",
            padx=12,
            pady=12,
            wrap="none",
            highlightthickness=0
        )
        text.pack(fill="x")
        text.insert("1.0", graph_text)
        text.config(state="disabled")

if __name__ == "__main__":
    app = SQLApp()
    app.mainloop()