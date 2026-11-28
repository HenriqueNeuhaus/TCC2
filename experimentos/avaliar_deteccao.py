"""
Experimento H1 — eficácia da detecção de dados pessoais.

Compara a classificação automática de cada coluna com o rótulo esperado
(dados/rotulos.json) e calcula precisão, revocação (recall) e F1 para a tarefa
binária "a coluna contém dado pessoal que precisa ser protegido?"
(identificador direto ou dado sensível = positivo). Também mede o tempo.

Uso (a partir da pasta do projeto):
    python experimentos/gerar_dados.py --linhas 1000
    python experimentos/avaliar_deteccao.py
Saída: tabela no terminal + resultados/deteccao_colunas.csv e deteccao_resumo.json
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402

from nucleo.deteccao import IDENTIFICADOR, SENSIVEL, detectar  # noqa: E402
from nucleo.leitura import ler_planilha  # noqa: E402

POSITIVAS = {IDENTIFICADOR, SENSIVEL}


def metricas(vp, fp, fn):
    precisao = vp / (vp + fp) if vp + fp else 0.0
    revocacao = vp / (vp + fn) if vp + fn else 0.0
    f1 = 2 * precisao * revocacao / (precisao + revocacao) if precisao + revocacao else 0.0
    return precisao, revocacao, f1


def main(pasta=RAIZ / "dados", saida=RAIZ / "resultados"):
    rotulos = json.loads((pasta / "rotulos.json").read_text(encoding="utf-8"))
    linhas = []
    for arquivo, esperado in rotulos.items():
        df = ler_planilha((pasta / arquivo).read_bytes(), arquivo)
        inicio = time.perf_counter()
        deteccoes = detectar(df)
        ms = (time.perf_counter() - inicio) * 1000
        for d in deteccoes:
            esp = esperado.get(d.coluna, "nenhum")
            linhas.append({"arquivo": arquivo, "coluna": d.coluna, "esperado": esp,
                           "detectado": d.categoria, "tipo": d.tipo, "origem": d.origem,
                           "acerto_categoria": esp == d.categoria,
                           "pessoal_esperado": esp in POSITIVAS, "pessoal_detectado": d.categoria in POSITIVAS})
        print(f"{arquivo}: {len(df)} linhas, {len(df.columns)} colunas, detecção em {ms:.1f} ms")
    tab = pd.DataFrame(linhas)
    vp = int((tab.pessoal_esperado & tab.pessoal_detectado).sum())
    fp = int((~tab.pessoal_esperado & tab.pessoal_detectado).sum())
    fn = int((tab.pessoal_esperado & ~tab.pessoal_detectado).sum())
    p, r, f1 = metricas(vp, fp, fn)
    resumo = {"colunas": len(tab), "VP": vp, "FP": fp, "FN": fn, "precisao": round(p, 4),
              "revocacao": round(r, 4), "f1": round(f1, 4),
              "acuracia_categoria": round(float(tab.acerto_categoria.mean()), 4),
              "meta_H1_revocacao_95": r >= 0.95}
    print("\n" + tab[["arquivo", "coluna", "esperado", "detectado", "tipo", "origem"]].to_string(index=False))
    print("\nResumo:", json.dumps(resumo, ensure_ascii=False, indent=2))
    erros = tab[~tab.acerto_categoria]
    if len(erros):
        print("\nColunas com classificação diferente da esperada:")
        print(erros[["arquivo", "coluna", "esperado", "detectado"]].to_string(index=False))
    saida.mkdir(exist_ok=True)
    tab.to_csv(saida / "deteccao_colunas.csv", index=False, encoding="utf-8-sig")
    (saida / "deteccao_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    return resumo


if __name__ == "__main__":
    main()
