#!/usr/bin/env python3
"""Gera a página de exemplo do README, com um computador inventado.

  gerar_exemplo.py ARQUIVO.html
"""
import json
import os
import sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "free-up-disk-space")
GB = 2**30


def item(id, nome, tipo, decisao, gb, resumo, **x):
    return dict({"id": id, "nome": nome, "tipo": tipo, "decisao": decisao, "disco": 0, "bytes": int(gb * GB), "resumo": resumo,
                 "caminhos": [f"C:/Exemplo/{id}"], "exceto": []}, **x)


def apagar(id, nome, tipo, gb, resumo, volta, **x):
    return item(id, nome, tipo, "apagar", gb, resumo, sai="Só o conteúdo desta pasta.", perde="Nada que você use.", volta=volta,
                prova="Nenhum programa ou projeto aponta para cá.", **x)


def decidir(id, nome, tipo, gb, resumo, duvida, recomendacao, **x):
    return item(id, nome, tipo, "decidir", gb, resumo, sai="A pasta inteira.", perde="O que está nela.", volta="Só se você tiver outra cópia.",
                duvida=duvida, recomendacao=recomendacao, **x)


ITENS = [
    apagar("cache-videos", "Cache do editor de vídeo", "Caches e temporários", 21.4, "Pedaços de prévia de projetos que já foram exportados.",
           "Sozinho, ao abrir um projeto.", curto="Cache do editor"),
    apagar("instaladores", "Instaladores antigos", "Instaladores e downloads", 9.2, "Programas que já estão instalados.", "Baixando de novo.", curto="Instaladores"),
    apagar("cache-musica", "Cache de música", "Caches e temporários", 6.8, "Músicas guardadas para tocar mais rápido.", "Sozinho, conforme você ouve."),
    decidir("jogo-parado", "Jogo de corrida", "Jogos", 88.6, "Aberto pela última vez há 14 meses.", "Você ainda pretende jogar?",
            "Apagar: o progresso fica salvo na nuvem.", voto="apagar"),
    decidir("gravacoes", "Gravações de tela", "Vídeos e gravações", 47.3, "212 vídeos, o mais novo de março.", "Alguma ainda vai ser usada?",
            "Escolher as que ficam e mover para um HD externo.", voto="manter"),
    decidir("modelos-ia", "Modelos de IA", "Ferramentas de IA", 31.5, "Três modelos baixados e sem uso desde julho.", "Ainda usa a ferramenta?",
            "Apagar: dá para baixar de novo.", voto="apagar"),
    decidir("maquina-virtual", "Máquina virtual de testes", "Máquinas virtuais", 24.0, "Um Linux parado há 9 meses.", "Há algo seu lá dentro?",
            "Manter até conferir.", voto="manter"),
    item("jogo-atual", "Jogo de aventura", "Jogos", "manter", 72.1, "Você jogou ontem."),
    item("fotos", "Fotos da família", "Fotos e documentos", "manter", 58.4, "Não achei outra cópia."),
    item("windows", "Windows", "Sistema", "manter", 41.7, "O sistema do computador."),
    item("programas", "Programas em uso", "Programas", "manter", 29.9, "Navegador, escritório e editores."),
    item("projetos", "Projetos de trabalho", "Projetos", "manter", 17.6, "Mexidos nesta semana."),
    item("_resto0", "O que não foi detalhado", "Sistema", "manter", 8.2, "Áreas do administrador e pastas pequenas.", caminhos=[]),
]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    usado, total = sum(i["bytes"] for i in ITENS), int(476.9 * GB)
    dados = {
        "avisos": [{"titulo": "As fotos da família só existem aqui", "texto": "Antes de qualquer limpeza, copie para um HD externo ou para a nuvem."}],
        "itens": ITENS, "anterior": None, "maquina": "Notebook de exemplo", "sistema": "Windows 11", "data": "2026-12-28 10:00", "gb": GB,
        "discos": [{"raiz": "C:\\", "total": total, "livre": total - usado, "usado": usado, "medido": usado - ITENS[-1]["bytes"], "saude": "",
                    "arquivos": 640000, "disco_inteiro": True}],
        "pasta": "C:/Users/exemplo/Mapa do disco/2026-12-28",
        "tipos": ["Jogos", "Vídeos e gravações", "Fotos e documentos", "Programas", "Projetos", "Ferramentas de IA", "Caches e temporários",
                  "Instaladores e downloads", "Máquinas virtuais", "Sistema"],
    }
    with open(os.path.join(RAIZ, "assets", "modelo.html"), encoding="utf-8") as f:
        html = f.read()
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(html.replace("/*DADOS*/null", json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c")))


if __name__ == "__main__":
    main()
