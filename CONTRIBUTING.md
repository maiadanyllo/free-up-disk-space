# Como contribuir

Achou um erro? Abra uma [issue](https://github.com/maiadanyllo/free-up-disk-space/issues/new/choose) com o sistema, a versão do Python e a mensagem. **Tire nomes de pastas e arquivos pessoais antes de colar.**

## Onde fica cada coisa

| Pasta | Conteúdo |
|---|---|
| `skills/free-up-disk-space/SKILL.md` | O roteiro que o Claude segue |
| `.../references/` | O que muda em cada sistema |
| `.../scripts/` | Medir, listar programas, montar a página e conferir |
| `.../assets/conhecidos.json` | Pastas conhecidas e se elas voltam sozinhas |
| `.../assets/modelo.html` | A página |
| `.../evals/` | Autoteste e cenário com armadilhas |

## Regras

- Os scripts só leem o disco e gravam na pasta da análise. Nenhum deles apaga.
- Python 3.9 ou mais novo, sem pacotes externos.
- Na dúvida, uma pasta do catálogo é `nao` ou `manter`, nunca `sozinho`.
- Rode o autoteste antes de enviar. Correção de erro vem com um teste que falhava antes.
- Mudou a página? Gere o exemplo com `python docs/gerar_exemplo.py exemplo.html` e atualize `docs/exemplo.png`.
