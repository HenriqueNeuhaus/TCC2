"""
Processo isolado que executa o código gerado pelo agente.

É iniciado por nucleo/executor.py como um programa separado
(`python sandbox.py`), recebe (código, DataFrame) pela entrada padrão e devolve
o resultado em JSON pela saída padrão. Assim, um erro, travamento ou tentativa
indevida no código gerado não afeta a aplicação principal.
"""
import builtins
import io
import json
import pickle
import sys
import traceback

RAIZES_PERMITIDAS = {"pandas", "numpy", "plotly", "math", "datetime", "statistics"}

EMBUTIDOS_PERMITIDOS = [
    "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int", "isinstance",
    "len", "list", "map", "max", "min", "print", "range", "reversed", "round", "set", "slice",
    "sorted", "str", "sum", "tuple", "zip", "True", "False", "None", "Exception", "ValueError",
    "KeyError", "TypeError", "IndexError", "ZeroDivisionError",
]


def importacao_restrita(nome, globais=None, locais=None, fromlist=(), nivel=0):
    if nivel != 0 or nome.split(".")[0] not in RAIZES_PERMITIDAS:
        raise ImportError(f"Importação não permitida: {nome}")
    return builtins.__import__(nome, globais, locais, fromlist, nivel)


def para_lista(valor):
    if valor is None:
        return None
    if hasattr(valor, "tolist"):
        valor = valor.tolist()
    if not isinstance(valor, (list, tuple)):
        return None
    saida = []
    for v in valor:
        if hasattr(v, "item"):
            v = v.item()
        if not isinstance(v, (int, float, str, bool, type(None))):
            v = str(v)
        saida.append(v)
    return saida


def extrair_tracos(fig):
    tracos = []
    for t in getattr(fig, "data", []):
        item = {"tipo": getattr(t, "type", None), "nome": getattr(t, "name", None)}
        for chave in ("x", "y", "labels", "values", "z"):
            try:
                item[chave] = para_lista(t[chave]) if chave in t else None
            except Exception:
                item[chave] = None
        tracos.append(item)
    return tracos


def main():
    codigo, df = pickle.loads(sys.stdin.buffer.read())
    saida_real = sys.stdout
    sys.stdout = io.StringIO()          # print() do código gerado não polui a resposta
    try:
        import numpy as np
        import pandas as pd
        import plotly.express as px
        import plotly.graph_objects as go

        embutidos = {n: getattr(builtins, n) for n in EMBUTIDOS_PERMITIDOS if hasattr(builtins, n)}
        embutidos["__import__"] = importacao_restrita
        ambiente = {"__builtins__": embutidos, "df": df, "pd": pd, "np": np, "px": px, "go": go}
        exec(compile(codigo, "<codigo_do_agente>", "exec"), ambiente)
        fig = ambiente.get("fig")
        if fig is None or not hasattr(fig, "to_json"):
            resultado = {"ok": False, "erro": "O código não produziu um gráfico Plotly em `fig`."}
        else:
            resultado = {"ok": True, "fig_json": fig.to_json(), "tracos": extrair_tracos(fig)}
    except BaseException as e:  # noqa: BLE001 - o erro volta ao agente para autocorreção
        resultado = {"ok": False,
                     "erro": "".join(traceback.format_exception_only(type(e), e)).strip()}
    sys.stdout = saida_real
    sys.stdout.write(json.dumps(resultado, ensure_ascii=False))


if __name__ == "__main__":
    main()
