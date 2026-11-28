"""
Cálculo da pontuação SUS (System Usability Scale) — critério H3 (usabilidade).

Entrada: CSV com uma linha por participante e as colunas
    participante,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10
com respostas de 1 (discordo totalmente) a 5 (concordo totalmente).
Um modelo vazio está em experimentos/modelo_respostas_sus.csv.

Uso:
    python experimentos/calcular_sus.py respostas_sus.csv
    python experimentos/calcular_sus.py arquivo1.csv arquivo2.csv ...
    python experimentos/calcular_sus.py pasta_com_os_csv     (junta todos os .csv da pasta)
Repetições exatas da mesma resposta (mesmo participante e data) são descartadas.
Saída: pontuação por participante, média, desvio padrão, IC de 95% (t de Student)
e se a meta (média >= 68) foi atingida; salva resultados/sus_resumo.json.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
META = 68

# t de Student bicaudal 95% (0,975) para gl = 1..30
T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160,
        2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056,
        2.052, 2.048, 2.045, 2.042]


def pontuacao(respostas: list[int]) -> float:
    if len(respostas) != 10 or any(r not in (1, 2, 3, 4, 5) for r in respostas):
        raise ValueError(f"Respostas inválidas: {respostas} (esperado 10 valores de 1 a 5)")
    impares = sum(respostas[i] - 1 for i in range(0, 10, 2))   # itens 1,3,5,7,9
    pares = sum(5 - respostas[i] for i in range(1, 10, 2))     # itens 2,4,6,8,10
    return (impares + pares) * 2.5


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    arquivos: list[Path] = []
    for arg in sys.argv[1:]:
        caminho = Path(arg)
        arquivos += sorted(caminho.rglob("*.csv")) if caminho.is_dir() else [caminho]
    tabelas = []
    for arq in arquivos:
        t = pd.read_csv(arq, sep=None, engine="python", encoding="utf-8-sig")
        t.columns = [str(c).strip().lower() for c in t.columns]
        if "q1" in t.columns:
            tabelas.append(t)
    if not tabelas:
        print("Nenhum arquivo de respostas encontrado.")
        return
    df = pd.concat(tabelas, ignore_index=True)
    chave = [c for c in ("participante", "data_hora") if c in df.columns]
    df = df.drop_duplicates(subset=chave + [f"q{i}" for i in range(1, 11)]).reset_index(drop=True)
    print(f"{len(arquivos)} arquivo(s), {len(df)} resposta(s).")
    colunas = [f"q{i}" for i in range(1, 11)]
    incompletos = df[df[colunas].isna().any(axis=1)]
    if len(incompletos):
        print(f"Ignorando {len(incompletos)} linha(s) sem todas as respostas: "
              + ", ".join(map(str, incompletos["participante"])))
        df = df.drop(incompletos.index)
    if df.empty:
        print("Nenhuma resposta completa no arquivo.")
        return
    df["sus"] = [pontuacao([int(l[c]) for c in colunas]) for _, l in df.iterrows()]
    n = len(df)
    media = statistics.mean(df["sus"])
    dp = statistics.stdev(df["sus"]) if n > 1 else 0.0
    t = T975[min(n - 1, 30) - 1] if n > 1 else float("nan")
    margem = t * dp / n ** 0.5 if n > 1 else float("nan")
    print(df[["participante", "sus"]].to_string(index=False))
    resumo = {"participantes": n, "media": round(media, 1), "desvio_padrao": round(dp, 1),
              "ic95": [round(media - margem, 1), round(media + margem, 1)] if n > 1 else None,
              "meta": META, "meta_atingida": media >= META}
    print("\nResumo:", json.dumps(resumo, ensure_ascii=False, indent=2))
    (RAIZ / "resultados").mkdir(exist_ok=True)
    (RAIZ / "resultados" / "sus_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    df.to_csv(RAIZ / "resultados" / "sus_participantes.csv", index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
