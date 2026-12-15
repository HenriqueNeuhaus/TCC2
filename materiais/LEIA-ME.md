# Materiais do TCC

Todos os dados deste repositório são **fictícios**.

## Planilhas (pasta `dados/`)

| Arquivo | Uso |
|---|---|
| `alunos.csv`, `servidores.csv` | Experimentos H1, H2 e H3 (Capítulo 5). 1.000 linhas cada, geradas com `experimentos/gerar_dados.py --linhas 1000 --semente 42` |
| `rotulos.json` | Categoria esperada de cada coluna dessas duas planilhas (usada no H1 e no H2) |
| `planilha_teste_servidores.xlsx` | `servidores.csv` em formato Excel. Também serve para o contexto "Agentes públicos" do modo de publicação |
| `planilha_teste_alunos.xlsx` | 300 alunos. Usada na avaliação de usabilidade e nos exemplos do texto |
| `planilha_teste_bolsistas.xlsx` | Modo de publicação, contexto "Estudantes com bolsas, auxílios ou cotas" |
| `planilha_teste_beneficiarios.xlsx` | Modo de publicação, contexto "Beneficiários de programas sociais" |
| `planilha_teste_processo_seletivo.xlsx` | Modo de publicação, contexto "Resultado de processo seletivo" |
| `planilha_teste_erros.xlsx` | Demonstração do ciclo de autocorreção do agente |

## Documentos (esta pasta)

| Arquivo | Conteúdo |
|---|---|
| `guia_de_uso.pdf` | Guia de uso ilustrado entregue aos participantes (Apêndice F) |
| `roteiro_e_ficha_de_observacao_em_branco.pdf` | Roteiro da avaliação final de usabilidade e ficha de observação em branco |

## Avaliação final de usabilidade (pasta `avaliacao_usabilidade/`)

| Arquivo | Conteúdo |
|---|---|
| `respostas_sus_avaliacao_final.csv` | Arquivo gravado pela plataforma com as respostas dos 8 participantes aos 10 itens do SUS e a pontuação de cada um (média 75,9; IC 95% de 67,7 a 84,1) |
| `comprovantes_sus/` | Comprovante em PDF gerado pela plataforma para cada resposta, identificado só por código |
| `ficha_de_observacao_avaliacao_final.xlsx` | Instalação e resultado de cada tarefa (56 de 56 concluídas sem ajuda). O tempo de cada etapa e de cada tarefa não foi registrado |

Para recalcular as estatísticas: `python experimentos/calcular_sus.py materiais/avaliacao_usabilidade/respostas_sus_avaliacao_final.csv`

## Resultados dos experimentos (pasta `experimentos/`)

Arquivos originais gerados em outubro e novembro de 2026, usados no Capítulo 5.

| Arquivo | Conteúdo |
|---|---|
| `payloads.jsonl` | As 149 requisições enviadas ao modelo de linguagem durante os testes (critério H2) |
| `resultados/deteccao_*` | Classificação de cada coluna e resumo do H1 (precisão, revocação e F1) |
| `resultados/codigo_qwen2.5-coder_3b_1tent*` | H3 com as instruções v1 e uma tentativa |
| `resultados/codigo_qwen2.5-coder_3b_3tent*` | H3 com as instruções v1 e até três tentativas |
| `resultados/codigo_qwen2.5-coder_3b_v2_3tent.*` e `..._resumo.json` | H3 com as instruções v2 |
| `resultados/codigo_qwen2.5-coder_3b_v2_3tent_tarefas_ineditas*` | H3 nas 8 tarefas inéditas |

Para refazer a verificação do H2 sobre esse registro:
`python experimentos/verificar_logs.py --log materiais/experimentos/payloads.jsonl`
(resultado esperado: 149 requisições, 11.175 valores procurados, 0 requisições com valor original)

## Pasta de distribuição (pasta `pasta_de_distribuicao/`)

Arquivos entregues aos participantes da avaliação final (Seção 4.11): os dois arquivos de comando do Windows, o LEIA-ME e o guia de uso. Na pasta original, o código da plataforma (`app.py`, `nucleo/` e `requirements.txt`, idênticos aos deste repositório) ficava numa subpasta `programa/`, ao lado das planilhas de exemplo (as mesmas de `dados/`).
