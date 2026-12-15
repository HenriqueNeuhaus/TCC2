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
| `respostas_sus_avaliacao_final.csv` | Respostas dos 8 participantes aos 10 itens do SUS e a pontuação de cada um (média 75,9; IC 95% de 67,7 a 84,1) |
| `comprovantes_sus/` | Comprovante em PDF gerado pela plataforma para cada resposta, identificado só por código |
| `ficha_de_observacao_avaliacao_final.xlsx` | Instalação e resultado de cada tarefa (56 de 56 concluídas sem ajuda). O tempo de cada etapa e de cada tarefa não foi registrado |

Para recalcular as estatísticas: `python experimentos/calcular_sus.py materiais/avaliacao_usabilidade/respostas_sus_avaliacao_final.csv`
