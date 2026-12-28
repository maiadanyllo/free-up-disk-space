#!/usr/bin/env python3
"""Mede o que ocupa espaço no disco. Só leitura: grava apenas na pasta de saída.

Exemplos:
  varrer.py medir --saida PASTA                   todos os discos internos
  varrer.py medir --saida PASTA --raiz ~/Videos   só uma pasta (pode repetir --raiz)
  varrer.py panorama --saida PASTA                comece por aqui: desce sozinho até o que explica o espaço
  varrer.py abrir --saida PASTA CAMINHO [...]     o que há dentro de pastas já medidas
  varrer.py cresceu --saida PASTA --antes OUTRA   pastas que mais mudaram entre duas medições

Grava em PASTA: medicao.json (discos e totais), pastas.tsv, arquivos.tsv, sem-acesso.txt.
Saída: 0 certo, 1 algo não pôde ser lido, 2 argumento inválido.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import disco
from disco import GB

PASTA_MIN = 2**20  # pastas menores que 1 MB só inflariam o arquivo


def data(t):
    try:
        return datetime.fromtimestamp(t).strftime("%Y-%m-%d") if t > 0 else "-"
    except (OSError, OverflowError, ValueError):
        return "-"


def ler_tsv(caminho):
    """{chave: (caminho, ocupado, quantos ou aparente, data)}"""
    saida = {}
    with open(caminho, encoding="utf-8", errors=disco.NOMES_RUINS, newline="\n") as f:
        for linha in f:
            ocupado, extra, quando, onde = linha.rstrip("\n").split("\t", 3)
            saida[disco.chave(onde)] = (onde, int(ocupado), int(extra), quando)
    return saida


def gravar_tsv(caminho, linhas):
    with open(caminho, "w", encoding="utf-8", errors=disco.NOMES_RUINS, newline="\n") as f:
        for ocupado, extra, quando, onde in sorted(linhas, reverse=True):
            onde = onde.translate({9: " ", 10: " ", 13: " "})
            f.write(f"{ocupado}\t{extra}\t{quando}\t{onde}\n")


def medir(a):
    raizes = a.raiz or disco.discos_internos()
    for r in raizes:
        if not os.path.isdir(os.path.expanduser(r)):
            sys.exit(f"Erro: a raiz não existe ou não é uma pasta: {r}")
    os.makedirs(a.saida, exist_ok=True)
    pastas, arquivos, negadas, discos = [], [], [], []
    for r in raizes:
        r = os.path.abspath(os.path.expanduser(r))
        inicio = time.time()
        print(f"medindo {r} ...", file=sys.stderr, flush=True)
        try:
            v = disco.Varredura(r)
            total, livre, usado = disco.espaco(r)
        except OSError as e:  # disco bloqueado ou sem formato não pode derrubar a medição dos outros
            if a.raiz:
                sys.exit(f"Erro: não consegui ler {r}: {e}")
            print(f"PULADO {r}: {e}")
            continue
        usado = max(usado, v.total)  # ZFS e btrfs informam menos que o conjunto todo
        d = {"raiz": r, "total": total, "livre": livre, "usado": usado, "medido": v.total, "saude": disco.saude(r),
             "arquivos": v.pastas[v.raiz][1], "disco_inteiro": os.path.ismount(r)}
        discos.append(d)
        pastas += [(o, n, data(m), disco.curto(c)) for c, (o, n, m, _) in v.pastas.items() if o >= PASTA_MIN]
        arquivos += [(o, ap, data(m), c) for c, o, ap, m in v.arquivos]
        negadas += v.sem_acesso
        print(f"{r}  total {total/GB:.1f} GB | livre {livre/GB:.1f} | usado {usado/GB:.1f} | medido {v.total/GB:.1f}"
              f" | {d['arquivos']} arquivos | {len(v.sem_acesso)} pastas sem acesso | {time.time()-inicio:.0f} s")
        if d["saude"]:
            print(f"  DISCO COM PROBLEMA: {d['saude']}. Backup e reparo vêm antes de qualquer limpeza.")
        if d["disco_inteiro"] and usado - v.total > usado * 0.02:
            print(f"  faltam {(usado-v.total)/GB:.1f} GB: áreas de administrador, snapshots ou espaço reservado")
    if not discos:
        sys.exit("Erro: nenhum disco pôde ser lido.")
    gravar_tsv(os.path.join(a.saida, "pastas.tsv"), pastas)
    gravar_tsv(os.path.join(a.saida, "arquivos.tsv"), arquivos)
    with open(os.path.join(a.saida, "sem-acesso.txt"), "w", encoding="utf-8", errors=disco.NOMES_RUINS) as f:
        f.write("\n".join(sorted(negadas)))
    with open(os.path.join(a.saida, "medicao.json"), "w", encoding="utf-8") as f:
        json.dump({"maquina": disco.maquina(), "identidade": disco.identidade(), "sistema": disco.platform.platform(), "gb": GB,
                   "data": datetime.now().strftime("%Y-%m-%d %H:%M"), "discos": discos}, f, ensure_ascii=False, indent=1)


def arvore(saida, minimo):
    """(pastas, {mãe: [(ocupado, quantos, data, caminho, é pasta)]}) com os filhos a partir do mínimo."""
    pastas = ler_tsv(os.path.join(saida, "pastas.tsv"))
    filhos = {}
    for origem, eh_pasta in ((pastas, True), (ler_tsv(os.path.join(saida, "arquivos.tsv")), False)):
        for k, (onde, ocupado, extra, quando) in origem.items():
            if ocupado >= minimo and os.path.dirname(k) != k:
                filhos.setdefault(os.path.dirname(k), []).append((ocupado, extra if eh_pasta else 1, quando, onde, eh_pasta))
    return pastas, filhos


def panorama(a):
    """Lista única do que ocupa espaço: desce enquanto os filhos explicam a pasta e para no que é reconhecível."""
    with open(os.path.join(a.saida, "medicao.json"), encoding="utf-8") as f:
        discos = json.load(f)["discos"]
    for d in discos:
        minimo = a.min_mb * 2**20 if a.min_mb else max(d["medido"] * 0.002, 50 * 2**20)
        pastas, filhos = arvore(a.saida, minimo)
        linhas = []

        def descer(ocupado, quantos, quando, onde, eh_pasta):
            k = disco.chave(onde)
            sabido = disco.conhecido(onde)
            netos = filhos.get(k, []) if eh_pasta and not sabido else []
            explicado = sum(n[0] for n in netos)
            grandes = [n for n in netos if n[4]]
            # Muitos arquivos parecidos numa pasta são uma coisa só; pastas diferentes são decisões diferentes.
            if not netos or (not grandes and len(netos) > 3) or explicado < ocupado * 0.5:
                linhas.append((ocupado, quantos, quando, onde, sabido))
                return
            for n in netos:
                descer(*n)
            if ocupado - explicado >= minimo:
                linhas.append((ocupado - explicado, 0, quando, onde + os.sep + "(o resto, miúdo)", None))

        for n in filhos.get(disco.chave(d["raiz"]), []):
            descer(*n)
        linhas.sort(key=lambda x: -x[0])
        soma = sum(x[0] for x in linhas)
        print(f"{d['raiz']}  {len(linhas)} linhas explicam {soma/GB:.1f} de {d['medido']/GB:.1f} GB (a partir de {minimo/GB:.2f} GB)")
        for ocupado, quantos, quando, onde, sabido in linhas[:a.linhas]:
            pista = f"  = {sabido[0]}; volta: {sabido[1]}" + (f"; {sabido[2]}" if sabido[2] else "") if sabido else "  ? investigar"
            print(f"{ocupado/GB:9.2f} GB  {quando}  {onde}{pista}")
        if len(linhas) > a.linhas:
            print(f"... mais {len(linhas) - a.linhas}; aumente --linhas ou --min-mb")


def abrir(a):
    for n, c in enumerate(a.caminho):
        if n:
            print()
        abrir_um(a, c)


def abrir_um(a, caminho):
    pastas, filhos = arvore(a.saida, a.min_mb * 2**20)
    alvo = disco.chave(caminho)
    linhas = []
    if alvo not in pastas:
        print(f"Erro: {caminho} não está na medição (menor que 1 MB, sem acesso ou caminho errado).")
        a.falhou = True
        return

    def descer(pai, nivel):
        for ocupado, quantos, quando, onde, eh_pasta in sorted(filhos.get(pai, []), reverse=True):
            nome = onde if nivel == 0 else os.path.basename(onde)
            # Corredor de pastas com um só filho vira uma linha: a/b/c.
            while eh_pasta:
                netos = filhos.get(disco.chave(onde), [])
                if len(netos) != 1 or not netos[0][4] or netos[0][0] < ocupado * 0.98:
                    break
                ocupado, quantos, quando, onde, eh_pasta = netos[0]
                nome += os.sep + os.path.basename(onde)
            linhas.append(f"{ocupado/GB:9.2f} GB  {quando}  {quantos:>8} arq  {'  ' * nivel}{nome}")
            if eh_pasta and nivel + 1 < a.niveis:
                descer(disco.chave(onde), nivel + 1)

    descer(alvo, 0)
    print(f"{pastas[alvo][1]/GB:9.2f} GB  total de {pastas[alvo][0]}")
    print("\n".join(linhas[:a.linhas]) or f"nada com {a.min_mb} MB ou mais; tente --min-mb menor")
    if len(linhas) > a.linhas:
        print(f"... mais {len(linhas) - a.linhas}; aumente --min-mb ou --linhas")


def cresceu(a):
    agora, antes = (ler_tsv(os.path.join(p, "pastas.tsv")) for p in (a.saida, a.antes))
    difs = {k: agora.get(k, (0, 0))[1] - antes.get(k, (0, 0))[1] for k in agora.keys() | antes.keys()}
    # Mostra a pasta mais funda que explica a mudança, não cada mãe dela.
    explicadas = {}
    for k, d in difs.items():
        mae = os.path.dirname(k)
        if abs(d) >= a.min_mb * 2**20 and mae != k:
            if mae in difs and abs(d) > abs(difs[mae]) * 0.8 and d * difs[mae] > 0:
                explicadas[mae] = True
    lista = [(d, k) for k, d in difs.items() if abs(d) >= a.min_mb * 2**20 and k not in explicadas]
    for d, k in sorted(lista, key=lambda x: -abs(x[0]))[:a.linhas]:
        print(f"{d/GB:+9.2f} GB  {(agora.get(k) or antes.get(k))[0]}")


def main():
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="acao", required=True)
    for nome, func in (("medir", medir), ("panorama", panorama), ("abrir", abrir), ("cresceu", cresceu)):
        c = s.add_parser(nome)
        c.set_defaults(func=func)
        c.add_argument("--saida", required=True, type=os.path.expanduser, help="pasta da análise")
        if nome == "medir":
            c.add_argument("--raiz", action="append", help="pasta ou disco; padrão: discos internos")
            continue
        c.add_argument("--min-mb", type=int, default=0 if nome == "panorama" else 500)
        c.add_argument("--linhas", type=int, default=90)
        if nome == "abrir":
            c.add_argument("caminho", nargs="+")
            c.add_argument("--niveis", type=int, default=2)
        elif nome == "cresceu":
            c.add_argument("--antes", required=True, type=os.path.expanduser, help="pasta de uma análise anterior")
    a = p.parse_args()
    a.func(a)
    sys.exit(1 if getattr(a, "falhou", False) else 0)


if __name__ == "__main__":
    main()
