"""
Experimento H3 (utilidade) — correção do código gerado pelo agente.

Para cada tarefa de experimentos/tarefas.json:
  1. aplica a proteção padrão à planilha;
  2. pede o gráfico ao agente (LLM local de verdade, via Ollama);
  3. compara os DADOS efetivamente plotados com a resposta de referência,
     calculada de forma independente com pandas (sem olhar o gráfico).

Métricas: taxa de execução sem erro, taxa de correção dos dados, adequação do
tipo de gráfico, número médio de tentativas e tempo médio.

Uso:
    python experimentos/avaliar_codigo.py --modelo qwen2.5-coder:3b --repeticoes 3
Saída: resultados/codigo_<modelo>.csv e codigo_<modelo>_resumo.json
Meta H3: correção >= 70% das tarefas.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402

from nucleo.agente import AgenteAnalista  # noqa: E402
from nucleo.leitura import ler_planilha, proteger  # noqa: E402
from nucleo.llm_local import MODELO_PADRAO, ClienteOllama  # noqa: E402
from nucleo.protecao import SessaoProtecao  # noqa: E402

TOLERANCIA = 0.01  # 1% (arredondamentos)


def chave(v) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    texto = str(v).strip()
    if re.fullmatch(r"\d{4}-01-01( 00:00:00)?", texto):  # ano representado como data
        texto = texto[:4]
    return re.sub(r"\.0$", "", texto)


def referencia(df: pd.DataFrame, ref: dict) -> dict[str, float]:
    d = df
    if "filtro" in ref:
        d = d[d[ref["filtro"]["coluna"]] == ref["filtro"]["igual"]]
    grupo = d[ref["agrupar"]]
    if ref.get("por_ano"):
        grupo = pd.to_datetime(grupo, errors="coerce").dt.year
    if ref["operacao"] == "contagem":
        s = d.groupby(grupo).size()
    elif ref["operacao"] == "media":
        s = d.groupby(grupo)[ref["coluna"]].mean()
    elif ref["operacao"] == "soma":
        s = d.groupby(grupo)[ref["coluna"]].sum()
    else:
        raise ValueError(ref["operacao"])
    return {chave(k): float(v) for k, v in s.items()}


def _numerico(lista):
    try:
        return lista is not None and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in lista)
    except TypeError:
        return False


def dados_plotados(tracos: list[dict]) -> dict[str, float]:
    """Junta todos os traços em {categoria: valor}, qualquer que seja a orientação."""
    saida: dict[str, float] = {}
    for t in tracos:
        if t.get("labels") is not None:
            # px.pie(df, names=...) sem `values`: o Plotly conta as ocorrências de cada rótulo
            valores = t.get("values") if t.get("values") is not None else [1] * len(t["labels"])
            pares = zip(t["labels"], valores)
        elif t.get("x") is not None and t.get("y") is not None:
            pares = zip(t["y"], t["x"]) if _numerico(t["x"]) and not _numerico(t["y"]) else zip(t["x"], t["y"])
        elif t.get("x") is not None and t.get("tipo") == "histogram":
            pares = pd.Series(t["x"]).value_counts().items()
        else:
            continue
        for k, v in pares:
            try:
                saida[chave(k)] = saida.get(chave(k), 0.0) + float(v)
            except (TypeError, ValueError):
                continue
    return saida


def comparar(obtido: dict, esperado: dict) -> bool:
    if set(obtido) != set(esperado):
        return False
    return all(abs(obtido[k] - esperado[k]) <= max(TOLERANCIA * abs(esperado[k]), 0.011) for k in esperado)


def avaliar(tarefas, cliente, repeticoes=1, max_tentativas=3, pasta=RAIZ / "dados", versao_prompt="v2"):
    sessao = SessaoProtecao()
    cache = {}
    linhas = []
    for rep in range(1, repeticoes + 1):
        for t in tarefas:
            if t["arquivo"] not in cache:
                df = ler_planilha((pasta / t["arquivo"]).read_bytes(), t["arquivo"])
                cache[t["arquivo"]] = proteger(df, sessao)
            dados = cache[t["arquivo"]]
            esperado = referencia(dados.df, t["referencia"])
            r = AgenteAnalista(cliente, max_tentativas=max_tentativas, versao_prompt=versao_prompt).responder(dados.df, dados.metadados, t["pedido"])
            obtido = dados_plotados(r.resultado.tracos) if r.sucesso else {}
            tipos = sorted({tr.get("tipo") for tr in (r.resultado.tracos if r.sucesso else [])} - {None})
            linha = {"repeticao": rep, "tarefa": t["id"], "executou": r.sucesso,
                     "dados_corretos": r.sucesso and comparar(obtido, esperado),
                     "tipo_adequado": r.sucesso and bool(tipos) and all(x in t["tipos_aceitos"] for x in tipos),
                     "tipos_gerados": ",".join(tipos), "tentativas": len(r.tentativas),
                     "bloqueios": sum(1 for x in r.tentativas if x.problemas),
                     "ajustes": sum(len(x.ajustes) for x in r.tentativas),
                     "segundos": round(r.segundos, 2), "codigo_final": r.codigo_final}
            linhas.append(linha)
            print(f"[{rep}] {t['id']}: executou={linha['executou']} corretos={linha['dados_corretos']} "
                  f"tipo={linha['tipos_gerados'] or '-'} tentativas={linha['tentativas']} {linha['segundos']}s")
    return pd.DataFrame(linhas)


def resumir(tab: pd.DataFrame, modelo: str) -> dict:
    return {"modelo": modelo, "execucoes": len(tab),
            "taxa_execucao_sem_erro": round(float(tab.executou.mean()), 4),
            "taxa_dados_corretos": round(float(tab.dados_corretos.mean()), 4),
            "taxa_tipo_adequado": round(float(tab.tipo_adequado.mean()), 4),
            "media_tentativas": round(float(tab.tentativas.mean()), 2),
            "codigos_bloqueados": int(tab.bloqueios.sum()),
            "tempo_medio_s": round(float(tab.segundos.mean()), 2),
            "meta_H3_correcao_70": bool(tab.dados_corretos.mean() >= 0.70)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=MODELO_PADRAO)
    ap.add_argument("--repeticoes", type=int, default=1)
    ap.add_argument("--tentativas", type=int, default=3)
    ap.add_argument("--prompt", default="v2", choices=["v1", "v2"], help="versão das instruções do agente")
    ap.add_argument("--tarefas", default=str(Path(__file__).with_name("tarefas.json")))
    a = ap.parse_args()
    tarefas = json.loads(Path(a.tarefas).read_text(encoding="utf-8"))
    cliente = ClienteOllama(a.modelo, origem_log="experimento_H3")
    tab = avaliar(tarefas, cliente, a.repeticoes, a.tentativas, versao_prompt=a.prompt)
    resumo = resumir(tab, a.modelo)
    resumo.update({"prompt": a.prompt, "max_tentativas": a.tentativas, "repeticoes": a.repeticoes})
    print("\nResumo:", json.dumps(resumo, ensure_ascii=False, indent=2))
    saida = RAIZ / "resultados"
    saida.mkdir(exist_ok=True)
    nome = re.sub(r"[^\w.-]", "_", a.modelo) + f"_{a.prompt}_{a.tentativas}tent"
    if Path(a.tarefas).stem != "tarefas":
        nome += "_" + Path(a.tarefas).stem
    tab.to_csv(saida / f"codigo_{nome}.csv", index=False, encoding="utf-8-sig")
    (saida / f"codigo_{nome}_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
