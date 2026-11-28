"""
Gerador de PDF mínimo, sem bibliotecas externas (mantém a instalação simples e offline).

Suporta texto em Helvetica normal e negrito, com acentos do português
(codificação WinAnsi), quebra automática de linhas e de páginas (A4).
"""
from __future__ import annotations

import textwrap
from pathlib import Path

LARGURA, ALTURA = 595, 842          # A4 em pontos
MARGEM = 56


def _escapar(texto: str) -> bytes:
    bruto = texto.encode("cp1252", errors="replace")
    return bruto.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


class DocumentoPDF:
    def __init__(self):
        self._paginas: list[list[bytes]] = [[]]
        self._y = ALTURA - MARGEM

    # -- conteúdo ----------------------------------------------------------
    def _nova_pagina(self):
        self._paginas.append([])
        self._y = ALTURA - MARGEM

    def texto(self, texto: str, tamanho: float = 10, negrito: bool = False, recuo: float = 0):
        fonte = "F2" if negrito else "F1"
        # largura média aproximada de um caractere em Helvetica ~0,52 do tamanho
        max_chars = max(20, int((LARGURA - 2 * MARGEM - recuo) / (tamanho * 0.52)))
        linhas = []
        for paragrafo in str(texto).split("\n"):
            linhas.extend(textwrap.wrap(paragrafo, max_chars) or [""])
        altura_linha = tamanho * 1.35
        for linha in linhas:
            if self._y - altura_linha < MARGEM:
                self._nova_pagina()
            self._y -= altura_linha
            self._paginas[-1].append(
                b"BT /" + fonte.encode() + b" %.1f Tf %.1f %.1f Td (" % (tamanho, MARGEM + recuo, self._y)
                + _escapar(linha) + b") Tj ET")

    def titulo(self, texto: str):
        self.texto(texto, tamanho=15, negrito=True)
        self.espaco(4)

    def espaco(self, pontos: float = 8):
        self._y -= pontos
        if self._y < MARGEM:
            self._nova_pagina()

    def linha_horizontal(self):
        self.espaco(4)
        self._paginas[-1].append(b"0.6 w %d %.1f m %d %.1f l S" % (MARGEM, self._y, LARGURA - MARGEM, self._y))
        self.espaco(6)

    # -- arquivo -----------------------------------------------------------
    def salvar(self, caminho: str | Path) -> Path:
        objetos: list[bytes] = []

        def adicionar(conteudo: bytes) -> int:
            objetos.append(conteudo)
            return len(objetos)

        catalogo = adicionar(b"")            # preenchido depois
        paginas_id = adicionar(b"")
        f1 = adicionar(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = adicionar(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        ids_paginas = []
        total = len(self._paginas)
        for n, comandos in enumerate(self._paginas, 1):
            rodape = b"BT /F1 8 Tf %d %d Td (" % (LARGURA - MARGEM - 40, MARGEM - 28) + \
                _escapar(f"Página {n} de {total}") + b") Tj ET"
            fluxo = b"\n".join(comandos + [rodape])
            conteudo = adicionar(b"<< /Length %d >>\nstream\n" % len(fluxo) + fluxo + b"\nendstream")
            ids_paginas.append(adicionar(
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] "
                b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                % (paginas_id, LARGURA, ALTURA, f1, f2, conteudo)))
        objetos[catalogo - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % paginas_id
        objetos[paginas_id - 1] = b"<< /Type /Pages /Kids [" + \
            b" ".join(b"%d 0 R" % i for i in ids_paginas) + b"] /Count %d >>" % len(ids_paginas)

        saida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        posicoes = []
        for i, obj in enumerate(objetos, 1):
            posicoes.append(len(saida))
            saida += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
        xref = len(saida)
        saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
        for p in posicoes:
            saida += b"%010d 00000 n \n" % p
        saida += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(objetos) + 1, catalogo, xref)
        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(bytes(saida))
        return caminho
