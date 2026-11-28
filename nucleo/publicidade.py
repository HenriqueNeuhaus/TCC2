"""
Modo "publicação / transparência" (LAI + LGPD).

Regras gerais do capítulo 5 ("Entendimentos sobre a publicidade de dados pessoais") do
Guia de Transparência e Proteção de Dados Pessoais da ANPD e da CGU (2026). Para
algumas situações, o guia entende que certos dados pessoais PODEM (ou devem) ser
divulgados, por exemplo:

  - agentes públicos: nome, cargo, lotação, matrícula, remuneração e e-mail funcional;
  - estudantes com bolsas, auxílios ou cotas: nome, matrícula, programa e valor recebido;
  - beneficiários de programas sociais: nome, NIS, município, programa e valor;
  - processos seletivos: aprovados, notas e classificação;

sempre com o CPF descaracterizado (***.999.999-**) e protegendo endereço, contatos
pessoais, dados de saúde e a situação socioeconômica detalhada.

As regras são a REGRA GERAL do guia. O próprio guia exige avaliar o caso concreto
(ex.: risco à segurança do titular, programas de proteção a vítimas, crianças e
adolescentes), por isso a plataforma apenas sugere a ação e o usuário revisa.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from . import deteccao as D

INTERNO = "interno"
AGENTES = "agentes"
ESTUDANTES = "estudantes"
BENEFICIARIOS = "beneficiarios"
SELETIVO = "seletivo"

CONTEXTOS = {
    AGENTES: "Agentes públicos (servidores, folha de pagamento)",
    ESTUDANTES: "Estudantes com bolsas, auxílios ou cotas",
    BENEFICIARIOS: "Beneficiários de programas sociais",
    SELETIVO: "Resultado de processo seletivo",
}

FONTE = "Guia ANPD/CGU, cap. 5"
DOMINIOS_INSTITUCIONAIS = (".edu.br", ".gov.br", ".jus.br", ".leg.br", ".mil.br", ".mp.br")

AVISOS_GERAIS = [
    "As sugestões seguem a **regra geral** do capítulo 5 do Guia de Transparência e Proteção de "
    "Dados Pessoais (ANPD/CGU). O guia pede que se avalie o **caso concreto**: se a divulgação "
    "trouxer risco significativo ao titular (por exemplo, em programas de proteção a vítimas e "
    "testemunhas ou risco à segurança de um servidor), os nomes devem ser omitidos ou anonimizados.",
    "Divulgue apenas as colunas necessárias para a finalidade. Quando a transparência puder ser "
    "atendida com **dados agregados** (totais por curso, por programa etc.), prefira-os.",
]


def _email_institucional(serie: pd.Series) -> bool:
    valores = serie.dropna().astype(str).str.strip().str.lower()
    valores = valores[valores.str.contains("@")]
    return len(valores) > 0 and valores.str.endswith(DOMINIOS_INSTITUCIONAIS).mean() >= 0.9


def sugerir(det: D.DeteccaoColuna, serie: pd.Series, contexto: str) -> tuple[str, str]:
    """Devolve (ação, justificativa) para a coluna no contexto de publicação."""
    t = det.tipo
    if det.categoria == D.NENHUM:
        return D.MANTER, "Sem dado pessoal detectado"
    if t == "CPF":
        return D.MASCARAR, f"CPF descaracterizado (***.999.999-**) ({FONTE})"
    if t == "Nome":
        if contexto == ESTUDANTES:
            return D.MANTER, f"Nome pode ser divulgado; não divulgar se o estudante for menor de idade ({FONTE})"
        return D.MANTER, f"Nome completo pode ser divulgado ({FONTE})"
    if t == "Matrícula":
        if contexto == BENEFICIARIOS:
            return D.REMOVER, "Não prevista para beneficiários (use o NIS)"
        return D.MANTER, f"Matrícula pode ser divulgada ({FONTE})"
    if t == "Inscrição":
        if contexto == SELETIVO:
            return D.MANTER, f"Número de inscrição pode identificar o candidato na lista ({FONTE})"
        return D.REMOVER, "Não previsto para este tipo de publicação"
    if t == "NIS":
        if contexto == BENEFICIARIOS:
            return D.MANTER, f"NIS pode ser divulgado ({FONTE})"
        return D.REMOVER, "Documento não previsto para divulgação"
    if t == "E-mail":
        if contexto == AGENTES and _email_institucional(serie):
            return D.MANTER, f"E-mail funcional pode ser divulgado ({FONTE})"
        return D.REMOVER, f"Contato pessoal não deve ser divulgado ({FONTE})"
    if t in ("Telefone", "Endereço", "CEP", "Bairro"):
        return D.REMOVER, f"Endereço e contatos pessoais não devem ser divulgados ({FONTE})"
    if t == "Documento":
        return D.REMOVER, "Documento pessoal não previsto para divulgação"
    if t in ("Data de nascimento", "Idade"):
        return D.REMOVER, "Não previsto para divulgação (mínimo necessário)"
    if t == "Dado socioeconômico":
        return D.REMOVER, f"Situação socioeconômica detalhada não deve ser divulgada: risco de estigmatização ({FONTE})"
    if t == "Dado sensível":
        if contexto in (ESTUDANTES, SELETIVO):
            return D.REMOVER, (f"Dado sensível: divulgar só se for critério de ação afirmativa, no mínimo "
                               f"necessário; saúde nunca ({FONTE})")
        return D.REMOVER, f"Dados sensíveis (saúde, deficiência etc.) não devem ser divulgados ({FONTE})"
    if t == "Ação afirmativa":
        if contexto in (ESTUDANTES, SELETIVO):
            return D.MANTER, (f"Modalidade de cota pode ser divulgada se necessária; prefira dados "
                              f"agregados ({FONTE})")
        return D.REMOVER, "Não previsto para este tipo de publicação"
    if t == "Cargo/lotação":
        return D.MANTER, f"Cargo, lotação e unidade podem ser divulgados ({FONTE})"
    if t == "Data de ingresso":
        return D.MANTER, "Informação funcional/acadêmica"
    if t == "Sexo/gênero":
        return D.REMOVER, "Não previsto para divulgação (mínimo necessário)"
    if t == "Texto livre":
        return D.REMOVER, "Texto livre pode conter dados pessoais de terceiros"
    return D.REMOVER, "Não previsto no guia para divulgação (mínimo necessário)"


def _idades(serie: pd.Series, referencia: date) -> pd.Series:
    numeros = pd.to_numeric(serie, errors="coerce")
    if numeros.notna().sum() >= 0.6 * max(1, serie.notna().sum()) and numeros.dropna().between(0, 130).all():
        return numeros
    texto = serie.dropna().astype(str)
    iso = texto.str.match(r"\d{4}-\d{2}-\d{2}").mean() >= 0.6 if len(texto) else False
    datas = pd.to_datetime(serie, errors="coerce", dayfirst=not iso, format="ISO8601" if iso else None)
    return datas.map(lambda d: None if pd.isna(d) else
                     referencia.year - d.year - ((referencia.month, referencia.day) < (d.month, d.day)))


def avisos(df: pd.DataFrame, deteccoes: list[D.DeteccaoColuna], contexto: str,
           referencia: date | None = None) -> list[str]:
    """Avisos específicos do caso concreto (ex.: menores de idade)."""
    referencia = referencia or date.today()
    saida = []
    for d in deteccoes:
        if d.tipo in ("Data de nascimento", "Idade"):
            idades = pd.to_numeric(_idades(df[d.coluna], referencia), errors="coerce")
            menores = int((idades < 18).sum())
            if menores:
                saida.append(f"**{menores} registro(s) de menores de 18 anos** (coluna {d.coluna}). Para "
                             "crianças e adolescentes, o guia recomenda não divulgar o nome (informar o do "
                             "responsável) e preferir dados agregados.")
    if contexto in (ESTUDANTES, SELETIVO) and any(d.tipo == "Ação afirmativa" for d in deteccoes):
        saida.append("A modalidade de cota pode revelar dados sensíveis (raça, deficiência). Segundo o guia, a "
                     "divulgação individualizada pode ser legítima se necessária, mas, quando totais por "
                     "modalidade bastarem, prefira publicar os dados agregados.")
    return saida
