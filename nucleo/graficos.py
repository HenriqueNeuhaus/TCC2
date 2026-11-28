"""Formatação dos gráficos no padrão brasileiro (ponto no milhar, vírgula nos decimais)."""
from __future__ import annotations

import base64
import re

import numpy as np

# d3-format: "," = separador de milhar, ".2~f" = até 2 casas decimais, sem zeros sobrando
FORMATO_NUMERO = ",.2~f"


def _eixo_de_valores(valores) -> bool:
    """True se o eixo mostra quantidades (números que não são anos).
    Datas, categorias e anos (ex.: 2019, 2020) ficam com o formato padrão."""
    if valores is None:
        return False
    try:
        if isinstance(valores, dict) and "bdata" in valores:   # matriz codificada do Plotly 6
            arr = np.frombuffer(base64.b64decode(valores["bdata"]), dtype=np.dtype(valores["dtype"]))
        else:
            arr = np.asarray(valores)
    except Exception:  # noqa: BLE001
        return False
    if arr.size == 0 or not np.issubdtype(arr.dtype, np.number):
        return False
    finitos = arr[np.isfinite(arr)]
    parecem_anos = finitos.size > 0 and np.all(finitos == np.round(finitos)) and \
        np.all((finitos >= 1900) & (finitos <= 2100))
    return not parecem_anos


def formatar_padrao_brasileiro(fig):
    """Nunca impede a exibição: se algo der errado, devolve o gráfico sem a formatação."""
    try:
        return _formatar(fig)
    except Exception:  # noqa: BLE001
        return fig


def _formatar(fig):
    """Aplica separadores brasileiros e no máximo 2 casas decimais aos eixos de valores,
    às dicas (hover) e aos rótulos. Ex.: 5359.346 -> 5.359,35; 22 -> 22; 0.5 -> 0,5."""
    fig.update_layout(separators=",.")   # 1º caractere: decimal; 2º: milhar
    for traco in fig.data:
        if traco.type == "pie":
            traco.update(hovertemplate="%{label}<br>%{value:" + FORMATO_NUMERO + "} (%{percent})<extra></extra>",
                         texttemplate="%{percent:.1%}")
            continue
        for eixo in ("x", "y"):
            if _eixo_de_valores(getattr(traco, eixo, None)):
                nome = (getattr(traco, f"{eixo}axis", None) or eixo).replace(eixo, f"{eixo}axis", 1)
                fig.layout[nome].update(tickformat=FORMATO_NUMERO, hoverformat=FORMATO_NUMERO)
                # O Plotly Express escreve a dica como "...=%{y}", que ignora o formato do eixo:
                # o formato precisa ir dentro da própria dica.
                if getattr(traco, "hovertemplate", None):
                    traco.hovertemplate = re.sub(r"%\{" + eixo + r"\}", "%{" + eixo + ":" + FORMATO_NUMERO + "}",
                                                 traco.hovertemplate)
        if getattr(traco, "text", None) is not None and getattr(traco, "texttemplate", None) is None \
                and _eixo_de_valores(traco.text):
            traco.update(texttemplate="%{text:" + FORMATO_NUMERO + "}")
    return fig
