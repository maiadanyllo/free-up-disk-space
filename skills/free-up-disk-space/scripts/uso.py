#!/usr/bin/env python3
"""Lista programas e jogos instalados com a data real do último uso. Só leitura.

  uso.py [--saida PASTA]      com PASTA (a da análise), mostra também o tamanho medido

Fontes. Windows: registro de instalados e UserAssist (o que a pessoa abriu pelo menu ou atalho), Epic e GOG.
Mac: Spotlight. Linux: Flatpak. Nos três: Steam.
"-" em último uso quer dizer que o sistema não sabe, não que nunca foi usado. Programa que abre sozinho
ou por outro programa pode mostrar data antiga: confirme antes de dizer que está parado.
"""
import argparse
import codecs
import glob
import json
import os
import re
import struct
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import disco
from disco import GB


def dia(segundos):
    try:
        return datetime.fromtimestamp(segundos).strftime("%Y-%m-%d") if segundos and segundos > 0 else "-"
    except (OSError, OverflowError, ValueError):
        return "-"


def ler(caminho):
    with open(caminho, encoding="utf-8", errors="replace") as f:
        return f.read()


def vdf(texto):
    """Formato de configuração da Steam em dicionário, com as chaves em minúsculas."""
    raiz = {}
    pilha, nome = [raiz], None
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([{}])', texto):
        if m[2] == "{":
            novo = {}
            pilha[-1][nome] = novo
            pilha.append(novo)
            nome = None
        elif m[2] == "}":
            if len(pilha) > 1:
                pilha.pop()
        elif nome is None:
            nome = m[1].lower()
        else:
            pilha[-1][nome] = m[1].replace("\\\\", "\\")
            nome = None
    return raiz


def descer(d, *nomes):
    for n in nomes:
        d = d.get(n, {}) if isinstance(d, dict) else {}
    return d


def pastas_steam():
    if disco.WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                return [winreg.QueryValueEx(k, "SteamPath")[0]]
        except OSError:
            return []
    lugares = ["~/Library/Application Support/Steam", "~/.local/share/Steam", "~/.steam/steam",
               "~/.var/app/com.valvesoftware.Steam/.local/share/Steam", "~/snap/steam/common/.local/share/Steam"]
    return list({os.path.realpath(p) for p in map(os.path.expanduser, lugares) if os.path.isdir(p)})


def steam():
    itens = []
    for base in pastas_steam():
        jogado = {}
        for f in glob.glob(os.path.join(glob.escape(base), "userdata", "*", "config", "localconfig.vdf")):
            for app, d in descer(vdf(ler(f)), "userlocalconfigstore", "software", "valve", "steam", "apps").items():
                if isinstance(d, dict):
                    quando, minutos = (int(d.get(c) or 0) for c in ("lastplayed", "playtime"))
                    velho = jogado.get(app, (0, 0))
                    jogado[app] = (max(velho[0], quando), max(velho[1], minutos))
        bibliotecas = {base}
        for f in glob.glob(os.path.join(glob.escape(base), "steamapps", "libraryfolders.vdf")):
            bibliotecas |= {b["path"] for b in descer(vdf(ler(f)), "libraryfolders").values() if isinstance(b, dict) and b.get("path")}
        vistos = set()
        for b in bibliotecas:
            for f in glob.glob(os.path.join(glob.escape(b), "steamapps", "appmanifest_*.acf")):
                a = descer(vdf(ler(f)), "appstate")
                if not a.get("installdir") or a.get("appid") in vistos:
                    continue
                vistos.add(a.get("appid"))
                quando, minutos = jogado.get(a.get("appid"), (0, 0))
                itens.append((a.get("name", "?"), os.path.join(b, "steamapps", "common", a["installdir"]), quando,
                              f"Steam, {minutos // 60} h jogadas"))
    return itens


def abertos_no_windows():
    """{executável ou atalho em minúsculas: quando}, do UserAssist."""
    import winreg
    pastas = {"{6D809377-6AF0-444B-8957-A3773F02200E}": os.environ.get("ProgramW6432", ""),
              "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": os.environ.get("ProgramFiles(x86)", "")}
    usos = {}
    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
    try:
        raiz = winreg.OpenKey(winreg.HKEY_CURRENT_USER, base)
    except OSError:
        return usos
    for n in range(winreg.QueryInfoKey(raiz)[0]):
        try:
            k = winreg.OpenKey(raiz, winreg.EnumKey(raiz, n) + r"\Count")
        except OSError:
            continue
        for v in range(winreg.QueryInfoKey(k)[1]):
            nome, dado, _ = winreg.EnumValue(k, v)
            if not isinstance(dado, bytes) or len(dado) < 68:
                continue
            quando = struct.unpack_from("<Q", dado, 60)[0] / 1e7 - 11644473600
            nome = codecs.decode(nome, "rot13")
            for g, p in pastas.items():
                nome = nome.replace(g, p)
            if quando > 0:
                usos[nome.lower()] = max(quando, usos.get(nome.lower(), 0))
    return usos


def windows():
    import winreg
    usos, itens, vistos = abertos_no_windows(), [], set()
    ramo = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    for chave_raiz, caminho in ((winreg.HKEY_LOCAL_MACHINE, ramo), (winreg.HKEY_LOCAL_MACHINE, ramo.replace("Software", r"Software\WOW6432Node")),
                                (winreg.HKEY_CURRENT_USER, ramo)):
        try:
            raiz = winreg.OpenKey(chave_raiz, caminho)
        except OSError:
            continue
        for n in range(winreg.QueryInfoKey(raiz)[0]):
            with winreg.OpenKey(raiz, winreg.EnumKey(raiz, n)) as k:
                def valor(c):
                    try:
                        return winreg.QueryValueEx(k, c)[0]
                    except OSError:
                        return ""
                nome, pasta = str(valor("DisplayName")), str(valor("InstallLocation")).strip('" ').rstrip("\\/")
                if not nome or valor("SystemComponent") == 1 or valor("ParentKeyName") or nome in vistos or "steam app" in winreg.EnumKey(raiz, n).lower():
                    continue
                vistos.add(nome)
                declarado = valor("EstimatedSize")
                dentro = pasta.lower() + "\\" if len(pasta) > 3 else None
                quando = max([q for u, q in usos.items() if (dentro and u.startswith(dentro)) or u.endswith("\\" + nome.lower() + ".lnk")] or [0])
                itens.append((nome, pasta, quando, f"declara {declarado * 1024 / GB:.1f} GB" if isinstance(declarado, int) and declarado else ""))
    dados = os.environ.get("ProgramData", "C:/ProgramData")
    for f in glob.glob(os.path.join(dados, "Epic", "EpicGamesLauncher", "Data", "Manifests", "*.item")):
        try:
            j = json.loads(ler(f))
        except ValueError:
            continue
        pasta = str(j.get("InstallLocation", ""))
        quando = max([q for u, q in usos.items() if pasta and u.startswith(pasta.lower().replace("/", "\\") + "\\")] or [0])
        itens.append((j.get("DisplayName", "?"), pasta, quando, "Epic"))
    return itens


def mac():
    itens = []
    for app in glob.glob("/Applications/*.app") + glob.glob("/Applications/*/*.app") + glob.glob(os.path.expanduser("~/Applications/*.app")):
        bruto = disco.rodar(["mdls", "-name", "kMDItemLastUsedDate", "-raw", app], 10)
        try:
            quando = datetime.strptime(bruto, "%Y-%m-%d %H:%M:%S %z").timestamp()
        except ValueError:
            quando = 0
        itens.append((os.path.basename(app)[:-4], app, quando, ""))
    return itens


def linux():
    linhas = disco.rodar(["flatpak", "list", "--app", "--columns=name,application,size"]).splitlines()
    return [(p[0], os.path.expanduser("~/.var/app/" + p[1]), 0, f"Flatpak, {p[2]}") for p in (l.split("\t") for l in linhas) if len(p) == 3]


def main():
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--saida", type=os.path.expanduser)
    p.add_argument("--linhas", type=int, default=50)
    a = p.parse_args()
    tamanhos = {}
    if a.saida:
        from varrer import ler_tsv
        tamanhos = {k: v[1] for k, v in ler_tsv(os.path.join(a.saida, "pastas.tsv")).items()}
    itens = []
    for fonte in (steam, windows if disco.WINDOWS else mac if disco.MAC else linux):
        try:
            itens += fonte()
        except Exception as e:  # uma fonte quebrada não esconde as outras
            print(f"ATENÇÃO: {fonte.__name__} falhou: {e!r}")
    linhas = []
    for nome, pasta, quando, nota in itens:
        pasta = os.path.normpath(pasta) if pasta else ""
        tam = tamanhos.get(disco.chave(pasta), 0) if pasta else 0
        if pasta and not os.path.exists(pasta):
            nota = "; ".join(x for x in (nota, "A PASTA NÃO EXISTE MAIS: só sobrou o registro") if x)
        linhas.append((tam, nome, pasta, dia(quando), nota))
    linhas.sort(key=lambda x: (-x[0], x[1].lower()))
    print(f"{len(linhas)} programas e jogos. Tamanho medido | último uso | nome | pasta")
    for tam, nome, pasta, quando, nota in linhas[:a.linhas]:
        print(f"{tam/GB:8.2f} GB  {quando:10}  {nome}  {pasta or '(sem pasta declarada)'}" + (f"  [{nota}]" if nota else ""))
    if len(linhas) > a.linhas:
        print(f"... mais {len(linhas) - a.linhas}; use --linhas")


if __name__ == "__main__":
    main()
