"""
Extração dos METADADOS do DataFrame já protegido. É a única informação sobre os
dados que chega ao modelo de linguagem: nomes de colunas, tipos e estatísticas
agregadas. Valores individuais nunca são enviados.

Exceção controlada: para colunas categóricas SEM dado pessoal e com poucas
categorias (ex.: "curso", "situação"), os rótulos das categorias são enviados,
porque o agente precisa deles para filtrar e agrupar. Colunas protegidas e
quase-identificadores nunca têm valores enviados.
"""
from __future__ import annotations

import re

import pandas as pd

MAX_CATEGORIAS = 30
# caracteres de um "número escrito como texto" depois de trocar cada dígito por 9
_RE_FORMATO_NUMERICO = re.compile(r"^(R\$)?[\s9.,%+\-]*9[\s9.,%+\-]*$")


def _formatos_numericos(s: pd.Series) -> tuple[list[str], float] | None:
    """Se a coluna de texto guarda números escritos como texto (ex.: "R$ 1.234,56", "10%"),
    devolve os formatos com os dígitos trocados por 9 (ex.: "R$ 9.999,99") e a fração de
    valores nesse formato. Nenhum valor real é revelado, só o formato."""
    texto = s.dropna().astype(str).str.strip()
    texto = texto[texto != ""]
    if texto.empty:
        return None
    mascaras = texto.str.replace(r"\d", "9", regex=True)
    casa = mascaras.str.fullmatch(_RE_FORMATO_NUMERICO)
    if casa.mean() < 0.6:
        return None
    formatos = mascaras[casa].value_counts().index[:3].tolist()
    if casa.all() and all(set(f) == {"9"} for f in formatos):
        return None   # só dígitos: códigos (protocolo, processo) mantidos como texto de propósito
    return formatos, float(casa.mean())


def _parece_texto_livre(rotulo: str) -> bool:
    """Rótulos longos (frases) não são enviados ao LLM: podem conter dados pessoais.
    Colunas de texto livre também são sinalizadas pelo nome na detecção."""
    return len(rotulo) > 80 or len(rotulo.split()) > 12


def _num(v):
    if v is None or pd.isna(v):
        return None
    v = float(v)
    return int(v) if v.is_integer() else round(v, 4)


def extrair_metadados(df: pd.DataFrame, colunas_sem_valores: set[str] | None = None,
                      colunas_pessoais_mantidas: set[str] | None = None) -> dict:
    """`colunas_sem_valores`: colunas das quais nenhum rótulo ou valor pode ser enviado.
    `colunas_pessoais_mantidas`: entre elas, as que têm dado pessoal mas NÃO foram transformadas
    (ex.: nomes liberados no modo de publicação)."""
    colunas_sem_valores = colunas_sem_valores or set()
    colunas_pessoais_mantidas = colunas_pessoais_mantidas or set()
    colunas = []
    for c in df.columns:
        s = df[c]
        info = {
            "nome": str(c),
            "tipo": str(s.dtype),
            "nao_nulos": int(s.notna().sum()),
            "nulos": int(s.isna().sum()),
            "valores_distintos": int(s.nunique(dropna=True)),
        }
        if str(c) in colunas_pessoais_mantidas:
            info["observacao"] = ("dado pessoal mantido sem alteração nesta planilha; os valores não são "
                                  "enviados: use apenas para contagens")
        elif str(c) in colunas_sem_valores:
            info["observacao"] = ("coluna protegida (pseudonimizada/mascarada/generalizada): "
                                  "use apenas para contagens e agrupamentos")
            # faixas etárias/CEP generalizados: rótulos não são individuais
            if s.dropna().astype(str).str.fullmatch(r"\d{1,2}-\d{2}|\d{2}\+").all() and s.notna().any():
                info["categorias"] = sorted(map(str, s.dropna().unique()))
        elif pd.api.types.is_bool_dtype(s):
            info["categorias"] = [True, False]
        elif pd.api.types.is_numeric_dtype(s):
            desc = s.describe()
            info["estatisticas"] = {k: _num(desc.get(k)) for k in ("mean", "std", "min", "50%", "max")}
        elif pd.api.types.is_datetime64_any_dtype(s):
            info["intervalo_anos"] = [_num(s.min().year) if pd.notna(s.min()) else None,
                                     _num(s.max().year) if pd.notna(s.max()) else None]
        else:
            n = info["valores_distintos"]
            # só é "categórica" se os valores se repetem (evita enviar, p.ex., nomes
            # de uma planilha pequena que escaparam da detecção)
            rotulos = sorted(map(str, s.dropna().unique()))
            categorica = 0 < n <= MAX_CATEGORIAS and n <= 0.5 * info["nao_nulos"]
            if categorica and not any(_parece_texto_livre(r) for r in rotulos):
                info["categorias"] = rotulos
            elif categorica:
                info["observacao"] = ("poucas categorias, mas com rótulos longos, que podem ser texto livre "
                                      "(valores não enviados)")
            elif (fmt := _formatos_numericos(s)) is not None:
                formatos, fracao = fmt
                info["formatos"] = formatos
                virgula = any("," in f for f in formatos)
                passos = ".str.replace('R$', '', regex=False).str.replace('%', '', regex=False)"
                if virgula:   # padrão brasileiro: ponto de milhar e vírgula decimal
                    passos += ".str.replace('.', '', regex=False).str.replace(',', '.', regex=False)"
                conversao = f"pd.to_numeric(df[{str(c)!r}].astype(str){passos}.str.strip(), errors='coerce')"
                info["observacao"] = (
                    "números guardados como TEXTO (formatos acima, dígitos trocados por 9). Antes de calcular, "
                    f"converta exatamente assim: {conversao}"
                    + ("; os valores não numéricos viram vazio" if fracao < 1 else ""))
            else:
                info["observacao"] = "texto com muitos valores distintos (valores não enviados)"
        colunas.append(info)
    return {"linhas": int(len(df)), "colunas": colunas}
