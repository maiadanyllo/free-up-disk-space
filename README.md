# free-up-disk-space

[![Testes](https://github.com/maiadanyllo/free-up-disk-space/actions/workflows/testes.yml/badge.svg)](https://github.com/maiadanyllo/free-up-disk-space/actions/workflows/testes.yml)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)](LICENSE)

Uma skill para o Claude Code que descobre o que está enchendo o seu disco, mostra tudo numa página visual e só apaga o que você confirmar. Funciona em Windows, Mac e Linux.

*[Read this in English](README.en.md)*

![Página de exemplo: blocos proporcionais ao tamanho, em cinza o que não mexer, em laranja o que depende de você e em verde o que pode apagar](docs/exemplo.png)

<sub>Exemplo com um computador inventado.</sub>

## Como usar

Depois de instalar, peça com as suas palavras:

> Meu disco está cheio. O que posso apagar?

1. O Claude mede o disco e investiga cada coisa grande. Nesta etapa ele só lê.
2. Você recebe uma página, marca o que quer e clica em **Copiar meu pedido**.
3. Cole o pedido na conversa. O Claude confere tudo de novo e pergunta antes de apagar.

## Instalar

**No Claude Code**, mande estas duas linhas, uma de cada vez:

```
/plugin marketplace add maiadanyllo/free-up-disk-space
```
```
/plugin install free-up-disk-space@maiadanyllo
```

**Sem comandos:** baixe o `free-up-disk-space.zip` em [Releases](https://github.com/maiadanyllo/free-up-disk-space/releases/latest), extraia e coloque a pasta `free-up-disk-space` aqui:

| Sistema | Pasta |
|---|---|
| Windows | `C:\Users\SEU_USUARIO\.claude\skills\` |
| Mac e Linux | `~/.claude/skills/` |

Abra uma conversa nova depois de instalar.

**Precisa de** Claude Code e Python 3.9 ou mais novo. Se faltar o Python, o Claude avisa e propõe a instalação. Nenhum outro pacote é necessário.

## O que ela faz de diferente

- **Avisa se o disco está com defeito** antes de falar em espaço. Nesse caso, a cópia de segurança e o reparo vêm primeiro.
- **Diz quando você usou cada programa e jogo pela última vez**, quando o sistema guarda essa informação.
- **Mede o espaço realmente ocupado**, sem contar duas vezes o mesmo arquivo e sem seguir atalhos.
- **Mostra o que cresceu** desde a última análise.

## Segurança

Nenhuma limpeza é livre de risco. Estas são as proteções:

- Os scripts da skill não apagam nada. Quem apaga é o Claude, depois do seu sim.
- Pastas do sistema, senhas e a sua pasta de usuário são recusadas pelo código. Conversas de IA nunca entram como "pode apagar".
- Antes de apagar, um script avisa se algo está em uso, se mudou depois da análise, se há projeto Git com trabalho não salvo ou se um atalho leva para outra pasta.
- O que saiu fica anotado em `apagados.tsv`.

**Privacidade:** os scripts não acessam a internet. Os nomes, caminhos e tamanhos que o Claude lê fazem parte da conversa com ele, como em qualquer uso do Claude Code. A skill o instrui a não abrir seus documentos, fotos e vídeos.

## Limites

- A página gerada está em português.
- Algumas áreas do sistema só o administrador vê. Elas aparecem como "O que não foi detalhado".

## Para desenvolvedores

```
python skills/free-up-disk-space/evals/testar_scripts.py
```

O autoteste cria e remove uma pasta temporária própria, e roda no GitHub em Windows, Mac e Linux a cada mudança. Veja [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença

[MIT](LICENSE)
