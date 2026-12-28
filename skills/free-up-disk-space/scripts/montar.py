#!/usr/bin/env python3
"""Valida itens.json, calcula os tamanhos pela medição e gera a página.

  montar.py --saida PASTA [--antes PASTA_ANTERIOR]

Lê PASTA/itens.json (formato em references/itens.md) e a medição de varrer.py.
Grava PASTA/mapa.html e PASTA/calculado.json (tamanhos e caminhos usados por conferir.py).

Caminho dentro de outro: o tamanho vai para o item mais específico e sai do mais geral.
Saída: 0 página gerada, 1 itens.json com erros (lista todos), 2 argumento inválido.

Depois de uma limpeza, relê o que conferir.py --depois anotou: o que saiu deixa a página e o espaço livre é medido de novo.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import disco
from varrer import ler_tsv

DECISOES = {"apagar", "reduzir", "decidir", "manter"}
TIPOS = ["Jogos", "Vídeos e gravações", "Fotos e documentos", "Programas", "Projetos", "Ferramentas de IA",
         "Caches e temporários", "Instaladores e downloads", "Máquinas virtuais", "Sistema"]
OBRIGATORIOS = {
    "apagar": ["sai", "perde", "volta", "prova"],
    "reduzir": ["sai", "perde", "volta", "prova", "ganho_gb"],
    "decidir": ["sai", "perde", "volta", "duvida", "recomendacao"],
    "manter": [],
}
RESTO = "_resto"


def validar(dados, medicao):
    erros, vistos, donos = [], set(), {}
    raizes = [disco.chave(d["raiz"]) for d in medicao["discos"]]
    for n, i in enumerate(dados.get("itens", []), 1):
        quem = f"item {n} ({i.get('id') or i.get('nome') or 'sem id'})"
        falta = [c for c in ("id", "nome", "tipo", "decisao", "resumo", "caminhos") if not i.get(c)]
        if falta:
            erros.append(f"{quem}: falta {', '.join(falta)}")
            continue
        if i["id"] in vistos:
            erros.append(f"{quem}: id repetido")
        vistos.add(i["id"])
        if i["decisao"] not in DECISOES:
            erros.append(f"{quem}: decisao '{i['decisao']}' inválida; use {', '.join(sorted(DECISOES))}")
            continue
        if i["tipo"] not in TIPOS:
            erros.append(f"{quem}: tipo '{i['tipo']}' inválido; use {', '.join(TIPOS)}")
        vazios = [c for c in OBRIGATORIOS[i["decisao"]] if not i.get(c)]
        if vazios:
            erros.append(f"{quem}: '{i['decisao']}' exige {', '.join(vazios)}")
        if i.get("voto") not in (None, "apagar", "manter"):
            erros.append(f"{quem}: voto deve ser 'apagar', 'manter' ou ausente")
        for c in i["caminhos"]:
            k = disco.chave(c)
            if k in donos:
                erros.append(f"{quem}: {c} já pertence a {donos[k]}")
            donos[k] = i["id"]
            motivo = disco.recusa(c, i["decisao"])
            if motivo:
                erros.append(f"{quem}: {c} {motivo}; inteira, só pode ser 'manter'")
            sabido = disco.regra_vigente(c)
            if sabido and sabido[1] in disco.NAO_VOLTA and i["decisao"] == "apagar":
                erros.append(f"{quem}: {c} é ou está em {sabido[0]}, que não volta sozinho; use 'decidir' ou 'manter'")
            if not any(k == r or disco.dentro(k, r) for r in raizes):
                erros.append(f"{quem}: {c} está fora do que foi medido")
    if not dados.get("itens"):
        erros.append("itens.json não tem itens")
    return erros, donos


def ja_sairam(pasta):
    """Chaves dos caminhos que conferir.py --depois confirmou."""
    try:
        with open(os.path.join(pasta, "apagados.tsv"), encoding="utf-8", errors=disco.NOMES_RUINS) as f:
            return {disco.chave(l.rstrip("\n").split("\t")[3]) for l in f if l.count("\t") >= 3}
    except FileNotFoundError:
        return set()


def calcular(dados, medicao, donos, pasta, sairam):
    """Soma cada item pela medição e devolve também o que ninguém reivindicou."""
    pastas = ler_tsv(os.path.join(pasta, "pastas.tsv"))
    arquivos = ler_tsv(os.path.join(pasta, "arquivos.tsv"))
    raizes = sorted(((disco.chave(d["raiz"]), n) for n, d in enumerate(medicao["discos"])), key=lambda x: -len(x[0]))
    bruto, erros = {}, []  # bruto: o que a medição viu
    for i in dados["itens"]:
        if i["decisao"] != "apagar":
            continue
        outros = [c for o in dados["itens"] if o is not i for c in o["caminhos"]]
        for c in i["caminhos"]:
            k = disco.chave(c)
            de_dentro = [v[0] for t in (pastas, arquivos) for f, v in t.items() if disco.dentro(f, k)]
            for onde, nome in disco.insubstituiveis(c, de_dentro, outros)[:5]:
                erros.append(f"{i['id']}: dentro de {c} há {nome}, que não volta: {onde}. Ponha num item próprio ou use 'decidir'")
    originais = {disco.chave(c): c for i in dados["itens"] for c in i["caminhos"]}
    for k, c in originais.items():
        achado = pastas.get(k) or arquivos.get(k)
        if achado:
            bruto[k] = achado[1]
            continue
        existe, ocupado, _, _ = disco.medir(c)  # pequeno demais para estar no arquivo da medição
        if not existe and k not in sairam:
            erros.append(f"{donos[k]}: {c} não existe")
        bruto[k] = ocupado

    def pai_reivindicado(k):
        mae = os.path.dirname(k)
        while mae != k:
            if mae in bruto:
                return mae
            k, mae = mae, os.path.dirname(mae)
        return None

    agora = {k: disco.medir(originais[k])[1] if k in sairam else v for k, v in bruto.items()}
    liquido = dict(agora)
    contidos, topo = {}, []
    for k in bruto:
        p = pai_reivindicado(k)
        if p is None:
            topo.append(k)
        else:
            liquido[p] -= (agora if p in sairam else bruto)[k]
            if donos[p] != donos[k]:
                contidos.setdefault(donos[p], []).append(originais[k])
    por_id = {i["id"]: i for i in dados["itens"]}
    somas = {}
    for k, v in liquido.items():
        d = next(n for r, n in raizes if k == r or disco.dentro(k, r))
        i = por_id[donos[k]]
        if i.setdefault("disco", d) != d:
            erros.append(f"{i['id']}: tem caminhos em discos diferentes; separe em um item por disco")
        somas[i["id"]] = somas.get(i["id"], 0) + max(0, v)
    for i in dados["itens"]:
        i["bytes"] = somas.get(i["id"], 0)
        i["exceto"] = contidos.get(i["id"], [])
        if all(disco.chave(c) in sairam for c in i["caminhos"]):
            i["saiu"] = i["bytes"] < 2**20
            if i["decisao"] == "reduzir":
                i["decisao"] = "manter"
        if i["decisao"] == "reduzir" and not 0 < float(i.get("ganho_gb") or 0) * disco.GB <= i["bytes"] * 1.001:
            erros.append(f"{i['id']}: ganho_gb deve ser maior que 0 e no máximo {i['bytes']/disco.GB:.2f}")
    return erros, soltas(pastas, bruto, topo, sum(d["medido"] for d in medicao["discos"]))


def soltas(pastas, bruto, topo, medido):
    """Maiores pastas que nenhum item reivindica, para completar o itens.json."""
    maes = set()
    for k in topo:
        while os.path.dirname(k) != k:
            k = os.path.dirname(k)
            maes.add(k)
    livres, minimo = [], min(disco.GB / 2, medido * 0.005)
    for k, (onde, ocupado, _, _) in pastas.items():
        mae = os.path.dirname(k)
        coberta = k in bruto or k in maes
        if not coberta and (mae in maes) and ocupado >= minimo:
            livres.append((ocupado, onde))
    return sorted(livres, reverse=True)


def atualizar_livre(dados, medicao):
    """Depois da limpeza: tira da página o que saiu e mede de novo o espaço livre."""
    dados["sairam"] = [i for i in dados["itens"] if i.pop("saiu", False)]
    dados["itens"] = [i for i in dados["itens"] if i not in dados["sairam"]]
    for d in medicao["discos"]:
        antes = d["livre"]
        d["total"], d["livre"], d["usado"] = disco.espaco(d["raiz"])
        d["medido"] = max(0, d["medido"] - max(0, d["livre"] - antes))


def fechar_conta(dados, medicao):
    """Acrescenta por disco o bloco do que não foi detalhado, para a soma bater."""
    avisos = []
    for n, d in enumerate(medicao["discos"]):
        soma = sum(i["bytes"] for i in dados["itens"] if i["disco"] == n)
        base = d["total"] - d["livre"]  # no Linux inclui a reserva do administrador, que não é falta
        resto = base - soma
        if resto < -base * 0.02:
            avisos.append(f"{d['raiz']}: os itens somam {-resto/disco.GB:.1f} GB a mais que o espaço usado")
        if resto <= 0:
            continue
        alvo, limite = (d.get("usado", base), d["total"] * 0.02) if d["disco_inteiro"] else (d["medido"], d["medido"] * 0.02)
        if alvo - soma > limite:
            avisos.append(f"{d['raiz']}: {(alvo-soma)/disco.GB:.2f} GB sem explicação (limite {limite/disco.GB:.2f})")
        dados["itens"].append({
            "id": f"{RESTO}{n}", "disco": n, "fora": not d["disco_inteiro"], "tipo": "Sistema", "decisao": "manter", "bytes": resto, "caminhos": [],
            "nome": "O que não foi detalhado" if d["disco_inteiro"] else "Resto do disco, fora desta análise",
            "resumo": "Áreas que só o administrador vê, espaço reservado e muitas pastas pequenas." if d["disco_inteiro"]
            else "Você pediu a análise de uma parte do disco."})
    return avisos


def comparar(dados, medicao, antes):
    try:
        with open(os.path.join(antes, "calculado.json"), encoding="utf-8") as f:
            velho = json.load(f)
    except FileNotFoundError:
        print("Sem comparação na página: a análise anterior foi só medida. Use varrer.py cresceu.")
        return None
    if (velho.get("identidade") or velho["maquina"]) != (medicao["identidade"] if velho.get("identidade") else medicao["maquina"]):
        sys.exit("Erro: a análise anterior é de outra máquina.")
    por_caminho = {disco.chave(c): i for i in velho["itens"] for c in i["caminhos"]}
    for i in dados["itens"]:
        pares = {por_caminho[k]["id"]: por_caminho[k] for c in i["caminhos"] if (k := disco.chave(c)) in por_caminho}
        if i["caminhos"]:
            i["antes"] = sum(p["bytes"] for p in pares.values()) if pares else None
    return {"data": velho["data"], "livres": {d["raiz"]: d["livre"] for d in velho["discos"]}}


def main():
    for fluxo in (sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--saida", required=True, type=os.path.expanduser)
    p.add_argument("--antes", type=os.path.expanduser)
    a = p.parse_args()
    try:
        with open(os.path.join(a.saida, "medicao.json"), encoding="utf-8") as f:
            medicao = json.load(f)
        with open(os.path.join(a.saida, "itens.json"), encoding="utf-8-sig") as f:
            dados = json.load(f)
    except FileNotFoundError as e:
        sys.exit(f"Erro: falta {e.filename}. Rode varrer.py medir e escreva itens.json na mesma pasta.")
    except json.JSONDecodeError as e:
        sys.exit(f"Erro: itens.json não é JSON válido: {e}. Use / nos caminhos do Windows.")

    erros, donos = validar(dados, medicao)
    if not erros:
        sairam = ja_sairam(a.saida)
        erros, livres = calcular(dados, medicao, donos, a.saida, sairam)
    if erros:
        sys.exit("itens.json tem erros:\n- " + "\n- ".join(erros))
    if sairam:
        atualizar_livre(dados, medicao)
    avisos = fechar_conta(dados, medicao)
    dados["anterior"] = comparar(dados, medicao, a.antes) if a.antes else None
    dados.update({k: medicao[k] for k in ("maquina", "identidade", "sistema", "data", "discos", "gb") if k in medicao})
    doentes = [d for d in medicao["discos"] if d.get("saude")]
    if doentes:
        dados["avisos"] = [{"titulo": "Seu disco precisa de reparo antes da limpeza",
                            "texto": "; ".join(d["saude"] for d in doentes)[:1].upper() + "; ".join(d["saude"] for d in doentes)[1:]
                            + ". Copie o que é importante para outro lugar e repare o disco antes de apagar."}] + dados.get("avisos", [])[:2]
    dados["pasta"] = os.path.abspath(a.saida).replace("\\", "/")
    dados["tipos"] = TIPOS
    with open(os.path.join(a.saida, "calculado.json"), "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    modelo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "modelo.html")
    with open(modelo, encoding="utf-8") as f:
        html = f.read()
    # "<" escapado: um nome de arquivo com </script> não pode sair do bloco de dados.
    html = html.replace("/*DADOS*/null", json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c"))
    pagina = os.path.join(a.saida, "mapa.html")
    with open(pagina, "w", encoding="utf-8", errors="replace") as f:
        f.write(html)

    for n, d in enumerate(medicao["discos"]):
        do = [i for i in dados["itens"] if i["disco"] == n and not i.get("fora")]
        partes = [f"{x} {sum(i['bytes'] for i in do if i['decisao'] == x)/disco.GB:.1f}" for x in ("apagar", "reduzir", "decidir", "manter")]
        print(f"{d['raiz']}  {' | '.join(partes)} | livre {d['livre']/disco.GB:.1f} GB")
    for v in avisos:
        print("ATENÇÃO:", v)
    if avisos and livres:
        print("Maiores pastas que nenhum item cita:")
        print("\n".join(f"{o/disco.GB:9.2f} GB  {c}" for o, c in livres[:25]))
    print("página:", os.path.abspath(pagina))


if __name__ == "__main__":
    main()
