"""
Validação estática do código gerado pelo agente (OE4 — segurança).

Analisa a árvore sintática (AST) ANTES da execução e bloqueia:
  - importações fora da lista permitida;
  - funções perigosas (eval, exec, open, __import__, getattr...);
  - acesso a atributos "privados" (iniciados por "_"), usado para escapar de sandboxes;
  - leitura/escrita de arquivos pelo pandas/plotly (read_*, to_csv, write_html...);
  - laços infinitos óbvios (while True).
Também exige que o código defina a variável `fig`.
"""
from __future__ import annotations

import ast

MODULOS_PERMITIDOS = {"pandas", "numpy", "plotly", "plotly.express", "plotly.graph_objects",
                      "math", "datetime", "statistics"}

NOMES_PROIBIDOS = {
    "eval", "exec", "compile", "open", "__import__", "globals", "locals", "vars", "getattr",
    "setattr", "delattr", "input", "breakpoint", "help", "exit", "quit", "memoryview",
    "os", "sys", "subprocess", "shutil", "socket", "pathlib", "builtins", "importlib",
    "pickle", "requests", "urllib", "http", "ctypes", "threading", "multiprocessing",
}

ATRIBUTOS_PROIBIDOS = {
    "to_csv", "to_excel", "to_pickle", "to_parquet", "to_sql", "to_clipboard", "to_hdf",
    "to_feather", "to_stata", "to_json", "to_html", "to_latex", "to_xml", "to_markdown",
    "write_html", "write_image", "write_json", "show", "eval", "query", "system", "popen",
    "read_csv", "read_excel", "read_json", "read_html", "read_sql", "read_pickle",
    "read_parquet", "read_clipboard", "read_table", "read_fwf", "read_xml", "read_hdf",
    "read_feather", "read_stata", "read_sas", "read_spss", "read_orc",
}


def sanear_codigo(codigo: str) -> tuple[str, list[str]]:
    """Remove chamadas inofensivas, mas indesejadas, antes da validação.

    Hoje: instruções `fig.show()` (ou `<qualquer>.show()`) isoladas, que abririam o
    navegador em vez de devolver o gráfico. Foram observadas nos experimentos (tarefa S4):
    o modelo as mantinha mesmo após o bloqueio. Retorna (código, lista de ajustes)."""
    try:
        arvore = ast.parse(codigo)
    except SyntaxError:
        return codigo, []
    ajustes = []

    class _Remove(ast.NodeTransformer):
        def visit_Expr(self, no):
            chamada = no.value
            if (isinstance(chamada, ast.Call) and isinstance(chamada.func, ast.Attribute)
                    and chamada.func.attr == "show" and not chamada.args):
                ajustes.append("chamada .show() removida")
                return None
            return no

    nova = _Remove().visit(arvore)
    if not ajustes:
        return codigo, []
    return ast.unparse(ast.fix_missing_locations(nova)), ajustes


def validar_codigo(codigo: str) -> list[str]:
    """Retorna a lista de problemas encontrados (vazia = código aprovado)."""
    try:
        arvore = ast.parse(codigo)
    except SyntaxError as e:
        return [f"Erro de sintaxe na linha {e.lineno}: {e.msg}"]

    problemas: list[str] = []
    define_fig = False
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for a in no.names:
                if a.name not in MODULOS_PERMITIDOS:
                    problemas.append(f"Importação não permitida: {a.name}")
        elif isinstance(no, ast.ImportFrom):
            if (no.module or "") not in MODULOS_PERMITIDOS:
                problemas.append(f"Importação não permitida: {no.module}")
        elif isinstance(no, ast.Name):
            if no.id in NOMES_PROIBIDOS:
                problemas.append(f"Uso não permitido: {no.id}")
            if isinstance(no.ctx, ast.Store) and no.id == "fig":
                define_fig = True
        elif isinstance(no, ast.Attribute):
            if no.attr.startswith("_"):
                problemas.append(f"Acesso a atributo interno não permitido: .{no.attr}")
            if no.attr in ATRIBUTOS_PROIBIDOS:
                problemas.append(f"Operação não permitida: .{no.attr}()")
        elif isinstance(no, (ast.Global, ast.Nonlocal)):
            problemas.append("Uso de global/nonlocal não permitido")
        elif isinstance(no, ast.While):
            if isinstance(no.test, ast.Constant) and no.test.value:
                problemas.append("Laço infinito (while True) não permitido")
        elif isinstance(no, ast.Constant) and isinstance(no.value, str) and "__" in no.value:
            problemas.append("Texto com '__' não permitido (possível acesso interno)")
    if not define_fig:
        problemas.append("O código precisa atribuir o gráfico final à variável `fig`.")
    # remove duplicados mantendo a ordem
    return list(dict.fromkeys(problemas))
