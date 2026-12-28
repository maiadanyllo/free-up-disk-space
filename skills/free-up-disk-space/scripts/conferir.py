#!/usr/bin/env python3
"""Reconfere os itens escolhidos antes de apagar, e o resultado depois. Não apaga nada; só grava o diário do que saiu.

  conferir.py --saida PASTA ID [ID ...]            antes: existe? mudou? o que fica de fora?
  conferir.py --saida PASTA --depois ID [ID ...]   depois: saiu? as exceções continuam lá?

Antes, acusa também: pasta protegida, disco com problema, programa usando a pasta, atalho que leva para fora
e projeto Git com trabalho não salvo. Depois, anota o que saiu em PASTA/apagados.tsv.

Saída: 0 tudo certo, 1 há algo a resolver, 2 argumento inválido.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import disco
from disco import GB


# O que se refaz com um comando não conta como trabalho ignorado pelo Git.
REFAZ = re.compile(r"(^|/)(node_modules|\.?venv|__pycache__|dist|build|target|\.next|\.cache|\.gradle|\.pytest_cache|\.DS_Store)(/|$)|\.pyc$")


class Estado:
    """O que há num caminho agora, descontadas as exceções do item."""

    def __init__(self, caminho, exceto):
        self.caminho, self.chave = caminho, disco.chave(caminho)
        self.varredura, self.negadas, self.quantos = None, [], 0
        self.existe, self.ocupado, self.recente = os.path.lexists(disco.longo(os.path.expanduser(caminho))), 0, 0
        if not self.existe:
            return
        try:
            if os.path.isdir(caminho) and not disco.eh_link(os.lstat(disco.longo(caminho))):
                self.varredura = disco.Varredura(caminho)
                self.negadas = self.varredura.sem_acesso
                self.ocupado, self.quantos, self.recente, _ = self.varredura.pastas[self.varredura.raiz]
            else:
                _, self.ocupado, self.quantos, self.recente = disco.medir(caminho)
        except OSError:
            self.negadas = [caminho]
        self.exceto = [e for e in exceto if disco.dentro(disco.chave(e), self.chave)]
        for e in self.exceto:
            _, ocupado, quantos, _ = disco.medir(e)
            self.ocupado -= ocupado
            self.quantos -= quantos


def quem_usa(caminho, processos):
    k = os.path.normcase(os.path.abspath(os.path.expanduser(caminho))).replace("\\", "/").lower()
    citado = re.compile(re.escape(k) + r"(?=[/\"' ]|$)")
    return sorted({p.split("\t")[0] for p in processos if "conferir.py" not in p and citado.search(p.lower().replace("\\", "/"))})


def git(pasta, *args):
    """Saída do Git, ou None se ele falhou. Não grava no projeto nem roda o que a configuração dele manda."""
    return disco.rodar(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "safe.directory=*", "-C", pasta, *args], 20, None)


def situacao_git(repo):
    """Aviso sobre o que só existe neste projeto, ou vazio."""
    try:
        with open(os.path.join(repo, ".git", "config"), encoding="utf-8", errors="replace") as f:
            executa = re.search(r"^\s*\[(filter|include)", f.read(), re.M | re.I)
    except OSError:
        executa = None
    respostas = [None] if executa else [git(repo, "status", "--porcelain", "--ignored"), git(repo, "log", "--branches", "--not", "--remotes", "--oneline"),
                                        git(repo, "stash", "list")]
    if None in respostas:
        return f"projeto Git {repo} NÃO CONFERIDO (sem git, com erro ou com configuração que roda programas): olhe com a pessoa"
    linhas = respostas[0].splitlines()
    ignorados = [l[3:] for l in linhas if l.startswith("!!") and not REFAZ.search(l[3:])]
    contas = [(len(linhas) - sum(l.startswith("!!") for l in linhas), "alterações sem commit"), (len(respostas[1].splitlines()), "commits que só existem aqui"),
              (len(respostas[2].splitlines()), "alterações guardadas no stash"), (len(ignorados), f"arquivos fora do Git, como {', '.join(ignorados[:3])}")]
    partes = [f"{n} {texto}" for n, texto in contas if n]
    return f"projeto Git {repo}: " + "; ".join(partes) if partes else ""


def trabalho_nao_salvo(e):
    repos = [os.path.dirname(disco.curto(p)) for p in e.varredura.pastas if os.path.basename(p) == ".git"]
    if os.path.isfile(os.path.join(e.caminho, ".git")):  # cópia de trabalho ligada a outro projeto
        repos.append(e.caminho)
    avisos = [a for a in map(situacao_git, repos[:20]) if a]
    if len(repos) > 20:
        avisos.append(f"há mais {len(repos) - 20} projetos Git não conferidos")
    return avisos


def problemas(i, e, processos):
    """Tudo que segura a limpeza deste caminho até ser resolvido."""
    achados = [disco.recusa(e.caminho, i["decisao"])]
    usam = quem_usa(e.caminho, processos)
    if usam:
        achados.append("EM USO por " + ", ".join(usam[:5]))
    if e.negadas:
        achados.append(f"NÃO CONSEGUI VER TUDO: {len(e.negadas)} pastas sem acesso, como {e.negadas[0]}")
    mae = os.path.dirname(os.path.abspath(e.caminho))
    if git(mae, "ls-files", "--", os.path.basename(e.caminho)):
        achados.append("arquivos daqui fazem parte de um projeto Git (versionados)")
    if e.varredura:
        achados += trabalho_nao_salvo(e)
        fora = [d for d in e.varredura.desvios if not disco.dentro(disco.chave(os.path.realpath(d)), e.chave)]
        if fora:
            achados.append(f"{len(fora)} atalhos de pasta levam para fora; remova só o atalho: {fora[0]}")
        candidatos = list(e.varredura.pastas) + [a[0] for a in e.varredura.arquivos]
        unicos = disco.insubstituiveis(e.caminho, candidatos, i["exceto"])
        achados += [f"dentro há {nome}, que não volta: {onde}" for onde, nome in unicos[:5]]
    return [a for a in achados if a]


def antes(i, medido_em, processos):
    certo = True
    total = 0
    for c in i["caminhos"]:
        e = Estado(c, i["exceto"])
        total += e.ocupado
        if not e.existe:
            print(f"   NÃO EXISTE MAIS  {c}")
            certo = False
            continue
        mexido = e.recente > medido_em
        print(f"   {e.ocupado/GB:.2f} GB, {e.quantos} arq" + (f", MEXIDO DEPOIS DA ANÁLISE ({datetime.fromtimestamp(e.recente):%d/%m %H:%M})" if mexido else "") + f"  {c}")
        achados = problemas(i, e, processos)
        for x in achados:
            print(f"      ! {x}")
        certo &= not mexido and not achados
    if i["exceto"]:
        print("   FICA (é de outro item; não apague a pasta inteira):")
        for x in i["exceto"]:
            print(f"     {x}")
    if abs(total - i["bytes"]) > max(i["bytes"] * 0.1, GB / 10):
        print(f"   TAMANHO MUDOU: era {i['bytes']/GB:.2f} GB, agora {total/GB:.2f}")
        certo = False
    return certo


def depois(i, diario):
    certo = True
    estados = [Estado(c, i["exceto"]) for c in i["caminhos"]]
    encolheu = i["bytes"] - sum(e.ocupado for e in estados)
    reduziu = i["decisao"] == "reduzir" and encolheu >= float(i["ganho_gb"]) * GB / 2
    if i["decisao"] == "reduzir":
        print(f"   encolheu {encolheu/GB:.2f} GB (esperado {i['ganho_gb']})")
    for e in estados:
        if e.negadas:
            print(f"   NÃO SEI: há pastas sem acesso, como {e.negadas[0]}")
        elif reduziu or not e.existe or e.quantos <= 0:
            print(f"   {'reduzido' if reduziu else 'saiu, exceções mantidas' if e.existe and e.exceto else 'saiu'}  {e.caminho}")
            with open(diario, "a", encoding="utf-8", errors=disco.NOMES_RUINS) as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M')}\t{i['id']}\t{i['nome']}\t{e.caminho}\n")
            continue
        else:
            print(f"   SOBROU {e.ocupado/GB:.2f} GB, {e.quantos} arq  {e.caminho}")
        certo = False
    for x in i["exceto"]:
        ok = os.path.lexists(disco.longo(os.path.expanduser(x)))
        certo &= ok
        print(f"   {'mantido' if ok else 'EXCEÇÃO SUMIU'}  {x}")
    return certo


def main():
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--saida", required=True, type=os.path.expanduser)
    p.add_argument("--depois", action="store_true")
    p.add_argument("ids", nargs="+")
    a = p.parse_args()
    try:
        with open(os.path.join(a.saida, "calculado.json"), encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        sys.exit("Erro: falta calculado.json. Rode montar.py nesta pasta antes.")
    # Análise feita antes de existir a identidade: resta comparar o nome.
    if (d["identidade"] != disco.identidade()) if "identidade" in d else (d["maquina"] != disco.maquina()):
        sys.exit(f"Erro: a análise é de outro sistema ({d['maquina']}, {d['sistema']}). Não apague nada com ela; meça de novo aqui.")
    itens = {i["id"]: i for i in d.get("sairam", []) + d["itens"]}
    errados = [x for x in a.ids if x not in itens or not itens[x]["caminhos"]]
    if errados:
        sys.exit(f"Erro: ids que não existem nesta análise: {', '.join(errados)}")
    medido_em = datetime.strptime(d["data"], "%Y-%m-%d %H:%M").timestamp()
    certo = True
    processos = [] if a.depois else disco.programas_abertos()
    if not a.depois:
        if not processos:
            print("ATENÇÃO: não consegui listar os programas abertos; pergunte à pessoa o que está aberto")
        else:
            print("Sem 'EM USO' quer dizer só que nenhum programa aberto cita a pasta. Confirme que o dono dela está fechado.")
        for x in d["discos"]:
            problema = disco.saude(x["raiz"])
            if problema:
                print(f"DISCO COM PROBLEMA: {problema}. Backup e reparo vêm antes.")
                certo = False
    for x in a.ids:
        i = itens[x]
        print(f"[{x}] {i['nome']} | {i['decisao']}")
        if i["decisao"] == "manter":
            print("   MARCADO COMO NÃO MEXA")
            certo = False
        certo &= depois(i, os.path.join(a.saida, "apagados.tsv")) if a.depois else antes(i, medido_em, processos)
    for x in d["discos"]:
        print(f"{x['raiz']} livre agora: {disco.espaco(x['raiz'])[1]/GB:.1f} GB")
    sys.exit(0 if certo else 1)


if __name__ == "__main__":
    main()
