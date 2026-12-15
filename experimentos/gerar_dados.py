"""
Gera conjuntos de dados SINTÉTICOS e ROTULADOS que imitam planilhas típicas de
setores administrativos (secretaria acadêmica e gestão de pessoas).

Nenhuma pessoa real: nomes são combinações aleatórias, CPFs são gerados com
dígitos verificadores válidos, mas aleatórios.

Inclui "armadilhas" para testar o motor de detecção:
  - CPFs com e sem pontuação, com espaços e alguns vazios;
  - códigos internos de 11 dígitos que NÃO são CPF (devem ser ignorados);
  - números de processo e valores numéricos comuns.

Uso:
    python experimentos/gerar_dados.py --linhas 1000 --semente 42
Saída (pasta dados/):
    alunos.csv, servidores.csv e rotulos.json (categoria esperada de cada coluna)
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

PASTA = Path(__file__).resolve().parent.parent / "dados"

NOMES = ["Ana", "Bruno", "Carla", "Daniel", "Eduarda", "Felipe", "Gabriela", "Henrique", "Isabela",
         "João", "Karen", "Lucas", "Mariana", "Nicolas", "Olívia", "Pedro", "Rafaela", "Samuel",
         "Tatiane", "Vinícius", "Larissa", "Matheus", "Júlia", "Gustavo", "Beatriz", "Thiago"]
SOBRENOMES = ["Silva", "Santos", "Oliveira", "Souza", "Rodrigues", "Ferreira", "Alves", "Pereira",
              "Lima", "Gomes", "Costa", "Ribeiro", "Martins", "Carvalho", "Almeida", "Lopes",
              "Soares", "Fernandes", "Vieira", "Barbosa", "Rocha", "Dias", "Moreira", "Neuhaus"]
CURSOS = ["Ciência da Computação", "Medicina", "Direito", "Agronomia", "Psicologia",
          "Engenharia Florestal", "Letras", "Pedagogia", "Biomedicina", "Geografia"]
SITUACOES = ["Ativo", "Trancado", "Formado", "Desligado"]
CARGOS = ["Professor do Magistério Superior", "Técnico em Assuntos Educacionais",
          "Assistente em Administração", "Técnico de Laboratório", "Auxiliar em Administração",
          "Analista de Tecnologia da Informação"]
LOTACOES = ["ICET", "ICS", "ICBS", "Reitoria", "PROGRAD", "PROPEG", "SIBI", "Secretaria Acadêmica"]
CIDADES = ["Jataí", "Rio Verde", "Mineiros", "Goiânia", "Caiapônia", "Serranópolis"]
DOMINIOS = ["discente.ufj.edu.br", "gmail.com", "hotmail.com", "ufj.edu.br", "outlook.com"]


def gerar_cpf(rnd: random.Random, formatado: bool = True) -> str:
    n = [rnd.randint(0, 9) for _ in range(9)]
    for k in (10, 11):
        s = sum(v * (k - i) for i, v in enumerate(n))
        n.append((s * 10) % 11 % 10)
    d = "".join(map(str, n))
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if formatado else d


def gerar_cpf_variado(rnd: random.Random) -> str | None:
    r = rnd.random()
    if r < 0.03:
        return None                     # vazio
    if r < 0.30:
        return gerar_cpf(rnd, False)    # sem pontuação
    if r < 0.33:
        return " " + gerar_cpf(rnd) + " "  # com espaços
    return gerar_cpf(rnd)


def codigo_nao_cpf(rnd: random.Random) -> str:
    """11 dígitos com dígito verificador INVÁLIDO (ex.: código de protocolo)."""
    while True:
        d = "".join(str(rnd.randint(0, 9)) for _ in range(11))
        from nucleo.deteccao import cpf_valido  # import tardio para o script rodar da raiz
        if not cpf_valido(d):
            return d


def nome(rnd):
    return f"{rnd.choice(NOMES)} {rnd.choice(SOBRENOMES)} {rnd.choice(SOBRENOMES)}"


def email(rnd, n):
    base = n.split()[0].lower().translate(str.maketrans("áéíóúãõçâêô", "aeiouaocaeo"))
    return f"{base}.{rnd.randint(10, 9999)}@{rnd.choice(DOMINIOS)}"


def telefone(rnd):
    return f"(64) 9{rnd.randint(8000, 9999)}-{rnd.randint(1000, 9999)}"


def cep(rnd):
    return f"75{rnd.randint(800, 809)}-{rnd.randint(0, 999):03d}"


def data_nasc(rnd, ini=1960, fim=2006):
    d = date(ini, 1, 1) + timedelta(days=rnd.randint(0, (date(fim, 12, 31) - date(ini, 1, 1)).days))
    return d.strftime("%d/%m/%Y")


def gerar_alunos(n, rnd):
    linhas = []
    for _ in range(n):
        nm = nome(rnd)
        linhas.append({
            "Nome do Aluno": nm,
            "CPF": gerar_cpf_variado(rnd),
            "Matrícula": str(rnd.randint(20180000, 20269999)),
            "E-mail": email(rnd, nm),
            "Telefone": telefone(rnd),
            "Data de Nascimento": data_nasc(rnd, 1975, 2007),
            "CEP": cep(rnd),
            "Curso": rnd.choice(CURSOS),
            "Situação": rnd.choices(SITUACOES, weights=[70, 8, 15, 7])[0],
            "Ano de Ingresso": str(rnd.randint(2018, 2026)),
            "Coeficiente": f"{rnd.uniform(4, 10):.2f}".replace(".", ","),
            "Cidade": rnd.choice(CIDADES),
            "Protocolo": codigo_nao_cpf(rnd),
        })
    rotulos = {"Nome do Aluno": "identificador_direto", "CPF": "identificador_direto",
               "Matrícula": "identificador_direto", "E-mail": "identificador_direto",
               "Telefone": "identificador_direto", "Data de Nascimento": "quase_identificador",
               "CEP": "quase_identificador", "Curso": "nenhum", "Situação": "nenhum",
               "Ano de Ingresso": "quase_identificador", "Coeficiente": "nenhum", "Cidade": "nenhum",
               "Protocolo": "nenhum"}
    return pd.DataFrame(linhas), rotulos


def gerar_servidores(n, rnd):
    linhas = []
    for _ in range(n):
        nm = nome(rnd)
        linhas.append({
            "Servidor": nm,
            "CPF do Servidor": gerar_cpf_variado(rnd),
            "SIAPE": str(rnd.randint(1000000, 3999999)),
            "Email institucional": email(rnd, nm).split("@")[0] + "@ufj.edu.br",
            "Cargo": rnd.choice(CARGOS),
            "Lotação": rnd.choice(LOTACOES),
            "Sexo": rnd.choice(["F", "M"]),
            "Data de Admissão": data_nasc(rnd, 1995, 2025),
            "Salário": f"{rnd.uniform(3000, 22000):.2f}",
            "Possui Deficiência": rnd.choices(["Não", "Sim"], weights=[93, 7])[0],
            "Carga Horária": rnd.choice(["20", "30", "40"]),
            "Nº Processo": f"23070.{rnd.randint(100000, 999999)}/{rnd.randint(2015, 2026)}-{rnd.randint(10, 99)}",
        })
    rotulos = {"Servidor": "identificador_direto", "CPF do Servidor": "identificador_direto",
               "SIAPE": "identificador_direto", "Email institucional": "identificador_direto",
               "Cargo": "quase_identificador", "Lotação": "quase_identificador",
               "Sexo": "quase_identificador", "Data de Admissão": "quase_identificador",
               "Salário": "nenhum", "Possui Deficiência": "dado_sensivel", "Carga Horária": "nenhum",
               "Nº Processo": "nenhum"}
    return pd.DataFrame(linhas), rotulos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--linhas", type=int, default=1000)
    ap.add_argument("--semente", type=int, default=42)
    ap.add_argument("--pasta", default=str(PASTA))
    a = ap.parse_args()
    rnd = random.Random(a.semente)
    pasta = Path(a.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    rotulos = {}
    for nome_arq, gerador in (("alunos.csv", gerar_alunos), ("servidores.csv", gerar_servidores)):
        df, rot = gerador(a.linhas, rnd)
        df.to_csv(pasta / nome_arq, index=False, sep=";", encoding="utf-8-sig")
        rotulos[nome_arq] = rot
        print(f"Gerado {pasta / nome_arq} ({len(df)} linhas, {len(df.columns)} colunas)")
    (pasta / "rotulos.json").write_text(json.dumps(rotulos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rótulos em {pasta / 'rotulos.json'}")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    main()
