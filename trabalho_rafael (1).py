import re
import mysql.connector
import tkinter as tk
from tkinter import ttk, messagebox


def tokenize(sql):
    pattern = r"<=|>=|<>|(?:SELECT|FROM|WHERE|INNER\sJOIN|ON|AND)|=|>|<|\(|\)|,|[\w.]+"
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
            raise Exception(f"Fim inesperado da entrada. Esperado: {expected if expected else 'mais tokens'}")
        if expected and token.upper() != expected.upper():
            raise Exception(f"Esperado {expected}, mas veio {token}")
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


def executar_consulta():
    query = entrada_sql.get("1.0", tk.END).strip()

    if not query:
        messagebox.showwarning("Aviso", "Digite uma consulta SQL.")
        return

    limpar_resultado()
    limpar_tabela()

    try:
        tokens = tokenize(query)
        parser = SQLParser(tokens)
        parsed_data = parser.parse()

        grafo = build_execution_graph(parsed_data)
        area_grafo.config(state="normal")
        area_grafo.delete("1.0", tk.END)
        area_grafo.insert(tk.END, grafo)
        area_grafo.config(state="disabled")

    except Exception as e:
        area_grafo.config(state="normal")
        area_grafo.delete("1.0", tk.END)
        area_grafo.insert(tk.END, f"Erro no parser: {e}")
        area_grafo.config(state="disabled")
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

        if cursor.description:
            colunas = [desc[0] for desc in cursor.description]
            tabela_resultado["columns"] = colunas
            tabela_resultado["show"] = "headings"

            for col in colunas:
                tabela_resultado.heading(col, text=col)
                tabela_resultado.column(col, width=140, anchor="center")

            resultados = cursor.fetchall()

            if resultados:
                for linha in resultados:
                    tabela_resultado.insert("", tk.END, values=linha)
            else:
                status_var.set("Consulta executada com sucesso, mas retornou 0 resultados.")
        else:
            status_var.set("Comando executado com sucesso.")

    except mysql.connector.Error as err:
        status_var.set(f"Erro MySQL: {err}")

    finally:
        if "db" in locals() and db.is_connected():
            cursor.close()
            db.close()


def limpar_resultado():
    status_var.set("")
    area_grafo.config(state="normal")
    area_grafo.delete("1.0", tk.END)
    area_grafo.config(state="disabled")


def limpar_tabela():
    for item in tabela_resultado.get_children():
        tabela_resultado.delete(item)
    tabela_resultado["columns"] = ()
    tabela_resultado["show"] = ""


def inserir_exemplo_1():
    entrada_sql.delete("1.0", tk.END)
    entrada_sql.insert(tk.END, "SELECT Nome, Email FROM Cliente WHERE idCliente > 10")


def inserir_exemplo_2():
    entrada_sql.delete("1.0", tk.END)
    entrada_sql.insert(
        tk.END,
        "SELECT Cliente.Nome, Pedido.idPedido FROM Cliente INNER JOIN Pedido ON Cliente.idCliente = Pedido.Cliente_idCliente"
    )


janela = tk.Tk()
janela.title("Processador de Consultas SQL")
janela.geometry("1000x700")
janela.configure(bg="#f4f4f4")

titulo = tk.Label(
    janela,
    text="Processador de Consultas SQL",
    font=("Arial", 18, "bold"),
    bg="#f4f4f4"
)
titulo.pack(pady=10)

frame_sql = tk.Frame(janela, bg="#f4f4f4")
frame_sql.pack(fill="x", padx=15, pady=5)

label_sql = tk.Label(
    frame_sql,
    text="Digite a consulta SQL:",
    font=("Arial", 11, "bold"),
    bg="#f4f4f4"
)
label_sql.pack(anchor="w")

entrada_sql = tk.Text(frame_sql, height=5, font=("Consolas", 11))
entrada_sql.pack(fill="x", pady=5)

frame_botoes = tk.Frame(janela, bg="#f4f4f4")
frame_botoes.pack(fill="x", padx=15, pady=5)

btn_executar = tk.Button(
    frame_botoes,
    text="Executar",
    font=("Arial", 11, "bold"),
    bg="#4CAF50",
    fg="white",
    width=12,
    command=executar_consulta
)
btn_executar.pack(side="left", padx=5)

btn_ex1 = tk.Button(
    frame_botoes,
    text="Exemplo 1",
    font=("Arial", 10),
    width=12,
    command=inserir_exemplo_1
)
btn_ex1.pack(side="left", padx=5)

btn_ex2 = tk.Button(
    frame_botoes,
    text="Exemplo 2",
    font=("Arial", 10),
    width=12,
    command=inserir_exemplo_2
)
btn_ex2.pack(side="left", padx=5)

frame_grafo = tk.Frame(janela, bg="#f4f4f4")
frame_grafo.pack(fill="x", padx=15, pady=10)

label_grafo = tk.Label(
    frame_grafo,
    text="Grafo de Execução Não Otimizado:",
    font=("Arial", 11, "bold"),
    bg="#f4f4f4"
)
label_grafo.pack(anchor="w")

area_grafo = tk.Text(frame_grafo, height=10, font=("Consolas", 11), state="disabled")
area_grafo.pack(fill="x", pady=5)

frame_tabela = tk.Frame(janela, bg="#f4f4f4")
frame_tabela.pack(fill="both", expand=True, padx=15, pady=10)

label_resultado = tk.Label(
    frame_tabela,
    text="Resultado da Consulta:",
    font=("Arial", 11, "bold"),
    bg="#f4f4f4"
)
label_resultado.pack(anchor="w")

scroll_y = tk.Scrollbar(frame_tabela, orient="vertical")
scroll_y.pack(side="right", fill="y")

scroll_x = tk.Scrollbar(frame_tabela, orient="horizontal")
scroll_x.pack(side="bottom", fill="x")

tabela_resultado = ttk.Treeview(
    frame_tabela,
    yscrollcommand=scroll_y.set,
    xscrollcommand=scroll_x.set
)
tabela_resultado.pack(fill="both", expand=True)

scroll_y.config(command=tabela_resultado.yview)
scroll_x.config(command=tabela_resultado.xview)

status_var = tk.StringVar()
label_status = tk.Label(
    janela,
    textvariable=status_var,
    font=("Arial", 10, "bold"),
    fg="blue",
    bg="#f4f4f4"
)
label_status.pack(pady=5)

janela.mainloop()