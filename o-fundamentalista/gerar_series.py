"""Banco histórico, parte 2: cruza balanços, ações e cotações e grava as séries que a página lê.

Uso:  python3 gerar_series.py <base> <dados.json> [setores-b3.json]

Lê   base/balancos/*.csv, base/acoes.csv, base/cadastro.csv (gerar_base.py) e base/cotacoes/* (gerar_cotacoes.py).
Grava
  base/series/<d>.json       dez pacotes (d = último dígito do CNPJ) com as companhias do screener: balanços por
                             trimestre (o que foi divulgado, com a data da divulgação) e, mês a mês, valor de
                             mercado, preço ajustado e volume. A página calcula os indicadores a partir disso.
  base/grupos.json           mediana mês a mês de cada setor e subsetor, o mercado inteiro e os dados do BC
  base/ajustes.csv           desdobramentos e grupamentos detectados nas cotações (código, data, fator)
  base/macro.csv             Selic, IPCA em 12 meses e dólar, por mês (Banco Central, SGS)

Regras:
  - Em cada mês vale o último balanço que JÁ tinha sido entregue à CVM naquele dia (sem olhar o futuro).
  - Fluxos em 12 meses = soma dos quatro últimos trimestres. Os trimestres saem do acumulado do exercício.
  - Valor de mercado = preço do dia x ações daquela data. Quando o desdobramento aparece no preço e na
    quantidade de ações em datas diferentes, o intervalo entre as duas é corrigido.
"""
import csv
import datetime as dt
import glob
import gzip
import io
import json
import math
import os
import re
import sys
import unicodedata
import urllib.request
from collections import defaultdict

BASE, DADOS = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
SETORES_B3 = json.load(open(sys.argv[3], encoding="utf-8")) if len(sys.argv) > 3 else {}
LIQ_MIN = 200_000  # volume médio diário mínimo (R$) para a ação entrar na mediana do setor naquele mês
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode()).strip("-")
digitos = lambda cnpj: re.sub(r"\D", "", cnpj)
SUF = lambda t: t[4:]


def aviso(*a):
    print(*a, file=sys.stderr)


# ---------- 1. cotações diárias ----------
cot = defaultdict(list)  # código -> [(data, fechamento, volume)]
for caminho in sorted(glob.glob(f"{BASE}/cotacoes/*.csv*")):
    f = gzip.open(caminho, "rt", encoding="utf-8") if caminho.endswith(".gz") else open(caminho, encoding="utf-8")
    next(f)
    for linha in f:
        c = linha.split(",")
        cot[c[1]].append((c[0], float(c[5]), float(c[6])))
for s in cot.values():
    s.sort()
ULTIMO = max(s[-1][0] for s in cot.values())
aviso("cotações:", len(cot), "códigos até", ULTIMO)

# meses da série: de dez/2010 ao mês do último pregão
MESES = []
a, m = 2010, 12
while f"{a}-{m:02d}" <= ULTIMO[:7]:
    MESES.append(f"{a}-{m:02d}")
    a, m = (a + 1, 1) if m == 12 else (a, m + 1)
IDX = {mes: i for i, mes in enumerate(MESES)}
NM = len(MESES)


def fim_do_mes(mes):
    a, m = int(mes[:4]), int(mes[5:])
    d = (dt.date(a + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).isoformat()
    return min(d, ULTIMO)


FIM = [fim_do_mes(mes) for mes in MESES]

# ---------- 2. cadastro: de quem é cada código ----------
cad = defaultdict(dict)  # cnpj -> {código: (tipo, primeiro, último, composição)}
nome, setor_cvm = {}, {}
for r in csv.DictReader(open(f"{BASE}/cadastro.csv", encoding="utf-8")):
    cad[r["cnpj"]][r["codigo"]] = (r["tipo"], int(r["primeiro_ano"]), int(r["ultimo_ano"]), r["composicao_unit"])
    nome[r["cnpj"]], setor_cvm[r["cnpj"]] = r["nome"], r["setor_cvm"]
# o screener atual é a referência de quem negocia hoje (inclui correções feitas à mão na etapa diária)
cnpj_de_nome = {v: k for k, v in nome.items()}
atuais = defaultdict(list)  # cnpj -> linhas do dados.json
for l in DADOS["linhas"]:
    if l.get("cn"):
        atuais[l["cn"]].append(l)
dono_prefixo = defaultdict(set)
for cnpj, tks in cad.items():
    for t in tks:
        dono_prefixo[t[:4]].add(cnpj)
for cnpj, ls in atuais.items():
    for l in ls:
        dono_prefixo[l["t"][:4]].add(cnpj)
# completa as classes que negociam e não estão no cadastro, quando o prefixo é de uma companhia só
SUFIXO = {"3": "ON", "4": "PN", "5": "PN", "6": "PN", "7": "PN", "8": "PN", "11": "UNT"}
for t in cot:
    donos = dono_prefixo.get(t[:4], ())
    if len(donos) == 1 and SUF(t) in SUFIXO:
        cnpj = next(iter(donos))
        cad[cnpj].setdefault(t, (SUFIXO[SUF(t)], 0, 9999, ""))
# código reivindicado por mais de uma companhia: em cada ano vale a que o tinha no cadastro
donos_codigo = defaultdict(list)
for cnpj, tks in cad.items():
    for t, v in tks.items():
        donos_codigo[t].append((v[1], v[2], cnpj))


def dono(t, ano):
    ds = donos_codigo[t]
    if len(ds) == 1:
        return ds[0][2]
    dentro = [d for d in ds if d[0] <= ano <= d[1]]
    return max(dentro or ds, key=lambda d: (d[0], d[2]))[2] if dentro else min(ds, key=lambda d: min(abs(ano - d[0]), abs(ano - d[1])))[2]


# ---------- 3. série diária por companhia e por classe (junta trocas de código) ----------
classe = defaultdict(lambda: defaultdict(dict))  # cnpj -> sufixo -> {data: (fechamento, volume)}
for t, serie in cot.items():
    if t not in donos_codigo:
        continue
    unico = donos_codigo[t][0][2] if len(donos_codigo[t]) == 1 else None
    for d, p, v in serie:
        if p <= 0:
            continue
        c = unico or dono(t, int(d[:4]))
        atual = classe[c][SUF(t)].get(d)
        if atual is None or v > atual[1]:
            classe[c][SUF(t)][d] = (p, v)

ajustes = []


def mensal(cnpj, suf):
    """Por mês: (preço bruto, fator para a base de hoje, volume médio diário). None onde não negociou."""
    dias = sorted(classe[cnpj][suf].items())
    if not dias:
        return None
    fator, fat = 1.0, [1.0] * len(dias)
    for i in range(len(dias) - 1, -1, -1):  # do mais recente para trás
        fat[i] = fator
        if i:
            ant = dias[i - 1][1][0]
            r = dias[i][1][0] / ant if ant else 1
            if r < 0.52 or r > 1.9:  # salto de um pregão para o outro: desdobramento ou grupamento
                fator *= r
                ajustes.append((cnpj, suf, dias[i][0], round(r, 6)))
    out = [None] * NM
    vol, n, fat_mes = defaultdict(float), defaultdict(int), {}
    for i, (d, (p, v)) in enumerate(dias):
        j = IDX.get(d[:7])
        if j is None:
            continue
        vol[j] += v
        n[j] += 1
        out[j] = [p, fat[i], 0]
        fat_mes[j] = fat[i]
    for j in vol:
        out[j][2] = vol[j] / 21  # média por pregão num mês cheio; mês com poucos negócios fica com volume baixo
    # mês sem negócio: vale o último preço por até seis meses, com volume zero (ação pouco negociada)
    for j in range(1, NM):
        if out[j] is None:
            k = next((k for k in range(j - 1, max(j - 7, -1), -1) if out[k] and out[k][2] > 0), None)
            if k is not None:
                out[j] = [out[k][0] * out[k][1] / fat_mes.get(j, out[k][1]), fat_mes.get(j, out[k][1]), 0]
    return out


# ---------- 4. balanços ----------
FLUXOS = ["rec", "bru", "dv", "dga", "eb5", "rfin", "luc", "lcons", "dep", "cfo", "capex", "pag"]
SALDOS = ["ativo", "ac", "cx", "imob", "pc", "dcp", "dlp", "pnc", "pl", "minor"]
ZERO_SE_FALTA = {"dep", "capex", "pag", "dv", "dga"}  # linhas que a companhia omite quando são zero
bal = defaultdict(dict)  # cnpj -> {ref: registro}
for caminho in sorted(glob.glob(f"{BASE}/balancos/*.csv")):
    for r in csv.DictReader(open(caminho, encoding="utf-8")):
        ant = bal[r["cnpj"]].get(r["ref"])
        if ant and ant["doc"] == "DFP" and r["doc"] == "ITR":
            continue
        for k in FLUXOS + SALDOS + ["lpa"]:
            r[k] = float(r[k]) if r[k] != "" else None
        bal[r["cnpj"]][r["ref"]] = r
aviso("balanços:", sum(len(v) for v in bal.values()), "de", len(bal), "companhias")


def meses_entre(ini, fim):
    return (int(fim[:4]) - int(ini[:4])) * 12 + int(fim[5:7]) - int(ini[5:7]) + 1


def menos_meses(ref, n):
    a, m = int(ref[:4]), int(ref[5:7]) - n
    while m <= 0:
        a, m = a - 1, m + 12
    return f"{a}-{m:02d}"


def trimestres(cnpj):
    """Lista de balanços em ordem, com o trimestre isolado ('q') e os 12 meses ('t') de cada fluxo."""
    regs = [bal[cnpj][k] for k in sorted(bal[cnpj])]
    for i, r in enumerate(regs):
        r["meses"] = meses_entre(r["ini"], r["ref"]) if r["ini"] else None
        ant = next((p for p in reversed(regs[:i]) if p["ini"] == r["ini"] and r["ini"]), None)
        r["q"], r["span"] = {}, None
        if r["meses"] is None:
            continue
        r["span"] = r["meses"] - ant["meses"] if ant else r["meses"]
        for k in FLUXOS:
            v, va = r[k], ant[k] if ant else 0
            if k in ZERO_SE_FALTA:
                v, va = v or 0, va or 0
            r["q"][k] = v - va if v is not None and va is not None else None
    for i, r in enumerate(regs):
        r["t"] = {}
        corte = menos_meses(r["ref"], 12)
        janela = [p for p in regs[:i + 1] if p["ref"][:7] > corte and p["span"]]
        if sum(p["span"] for p in janela) != 12:
            continue
        for k in FLUXOS:
            vals = [p["q"].get(k) for p in janela]
            r["t"][k] = sum(vals) if None not in vals else None
    for r in regs:  # data em que virou público; sem registro de entrega, supõe o prazo legal
        if not r["receb"]:
            d = dt.date.fromisoformat(r["ref"]) + dt.timedelta(days=90 if r["doc"] == "DFP" else 45)
            r["receb"] = d.isoformat()
    return regs


# ---------- 5. ações ao longo do tempo ----------
acoes = defaultdict(list)
for r in csv.DictReader(open(f"{BASE}/acoes.csv", encoding="utf-8")):
    acoes[r["cnpj"]].append((r["data"], float(r["on"]), float(r["pn"])))
for v in acoes.values():
    v.sort()


def no_tempo(lista, data, chave=lambda x: x[0]):
    """Último item da lista (ordenada) com chave <= data."""
    lo, hi = 0, len(lista)
    while lo < hi:
        mid = (lo + hi) // 2
        if chave(lista[mid]) <= data:
            lo = mid + 1
        else:
            hi = mid
    return lista[lo - 1] if lo else None


# ---------- 6. série mensal de cada companhia ----------
div = lambda a, b: a / b if a is not None and b not in (None, 0) else None
pos = lambda x: x if x is not None and x > 0 else None


def serie(cnpj):
    regs = trimestres(cnpj)
    if not regs or cnpj not in acoes:
        return None
    por_pub = sorted(regs, key=lambda r: (r["receb"], r["ref"]))
    pm = {s: mensal(cnpj, s) for s in classe[cnpj]}
    pm = {s: v for s, v in pm.items() if v}
    if not pm:
        return None
    comp = {}
    for t, v in cad[cnpj].items():
        m = re.findall(r"(?<![A-Za-z0-9])(\d+)\s+(?=[A-Za-zÀ-ú])", v[3] or "")
        if v[0] == "UNT" and m:
            comp["11"] = sum(int(q) for q in m)
    vm, qi, na, escala = [None] * NM, [None] * NM, [None] * NM, [1] * NM
    visto = -1
    for j in range(NM):
        # último balanço já público no fim do mês (o de data mais recente entre os entregues)
        pubs = [r for r in por_pub if r["receb"] <= FIM[j]]
        if not pubs:
            continue
        r = max(pubs, key=lambda x: x["ref"])
        qi[j] = regs.index(r)
        ac = no_tempo(acoes[cnpj], FIM[j])
        if not ac:
            ac = acoes[cnpj][0] if acoes[cnpj][0][0][:4] <= str(int(FIM[j][:4]) + 1) else None
        if not ac:
            continue
        melhor = lambda sufs: max(((pm[s][j][2], pm[s][j][0], pm[s][j][1]) for s in sufs if s in pm and pm[s][j]), default=None)
        on, pn = melhor(["3"]), melhor(["4", "5", "6", "7", "8"])
        if not on and not pn and "11" in pm and pm["11"][j] and comp.get("11"):
            u = pm["11"][j]
            on = pn = (u[2], u[0] / comp["11"], u[1])
        if not on and not pn:
            continue
        n_on, n_pn = ac[1], ac[2]
        v = n_on * (on or pn)[1] + n_pn * (pn or on)[1]
        if v <= 0:
            continue
        # quantidade de ações informada em milhares: confere com o lucro por ação e com o patrimônio
        impl = r["luc"] * 1000 / r["lpa"] if r["lpa"] and r["luc"] else None
        razao = impl / (n_on + n_pn) if impl else None
        pl0 = abs(r["pl"] or 0) * 1000
        # (o lucro por ação antigo vinha às vezes por lote de mil: só vale se o valor de mercado também destoar do patrimônio)
        if (pl0 and v < 0.02 * pl0) or (razao and 300 < razao < 3000 and (not pl0 or v < 0.1 * pl0)):
            v, escala[j] = v * 1000, 1000
        ref_p = max((x for x in (on, pn) if x), key=lambda x: x[0])
        vm[j] = v
        na[j] = (n_on + n_pn) * escala[j] / ref_p[2]  # ações na base de hoje
    # desdobramento que aparece no preço e na quantidade em meses diferentes: as "ações na base de hoje"
    # dão um salto e voltam. Corrige o intervalo pelo valor anterior.
    idx = [j for j in range(NM) if na[j]]
    k = 1
    while k < len(idx):
        a0, j = na[idx[k - 1]], idx[k]
        r0 = na[j] / a0
        if r0 < 0.55 or r0 > 1.8:
            volta = next((kk for kk in range(k + 1, min(k + 16, len(idx))) if 0.8 < na[idx[kk]] / a0 < 1.25), None)
            if volta:
                for kk in range(k, volta):
                    jj = idx[kk]
                    vm[jj] *= a0 / na[jj]
                    na[jj] = a0
                k = volta
                continue
            # salto absurdo (mais de 20 vezes) que depois some: mês de reestruturação em que preço e ações não casam
            fora = next((kk for kk in range(k + 1, min(k + 16, len(idx))) if 0.05 < na[idx[kk]] / a0 < 20), None) if (r0 > 20 or r0 < 0.05) else None
            if fora:
                for kk in range(k, fora):
                    vm[idx[kk]] = na[idx[kk]] = None
                del idx[k:fora]
                continue
        k += 1
    return {"regs": regs, "vm": vm, "qi": qi, "na": na, "pm": pm}


def indicadores(s, j):
    """Indicadores do mês j (os mesmos do planilhão), para as medianas de setor."""
    v, q = s["vm"][j], s["qi"][j]
    if v is None or q is None:
        return None
    regs = s["regs"]
    r = regs[q]
    t = next((regs[i]["t"] for i in range(q, -1, -1) if regs[i]["t"]), None)  # últimos 12 meses conhecidos
    if not t:
        return None
    nf = r["nf"] == "1"
    mil = v / 1000  # balanços em milhares
    pl = r["pl"] - (r["minor"] or 0) if r["pl"] is not None else None
    ebit = (t["bru"] + (t["dv"] or 0) + (t["dga"] or 0)) if nf and t.get("bru") is not None else None
    ebitda = ebit + t["dep"] if ebit is not None and t.get("dep") else None
    dl = (r["dcp"] or 0) + (r["dlp"] or 0) - (r["cx"] or 0) if nf else None
    ev = mil + dl + (r["minor"] or 0) if nf else None
    cap = r["pl"] + dl if nf and r["pl"] is not None and r["pl"] > 0 else None
    return {
        "vm": v, "luc": t["luc"],
        "pl": div(mil, pos(t["luc"])), "pvp": div(mil, pos(pl)), "psr": div(mil, pos(t["rec"])),
        "evebit": div(ev, pos(ebit)), "evebitda": div(ev, pos(ebitda)),
        "dy": 100 * t["pag"] / mil if t.get("pag") is not None else None,
        "roe": 100 * t["luc"] / pl if t["luc"] is not None and pos(pl) else None,
        "roic": 100 * ebit / cap if ebit is not None and pos(cap) else None,
        "ml": 100 * t["luc"] / t["rec"] if t["luc"] is not None and pos(t["rec"]) else None,
        "me": 100 * ebit / t["rec"] if ebit is not None and pos(t["rec"]) else None,
        "dlebitda": div(dl, pos(ebitda)),
    }


# ---------- 7. calcula tudo ----------
series = {}
for cnpj in sorted(cad):
    if cnpj in bal:
        s = serie(cnpj)
        if s and any(s["vm"]):
            series[cnpj] = s
aviso("séries:", len(series), "companhias;", sum(1 for c in series if c in atuais), "no screener de hoje")

mi = lambda x, casas=1: None if x is None else round(x / 1000, casas)  # milhares -> milhões
arr = lambda vals, casas=1: [None if x is None or not math.isfinite(x) else round(x, casas) for x in vals]
os.makedirs(f"{BASE}/series", exist_ok=True)


def gravar_json(caminho, obj):
    texto = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if not os.path.exists(caminho) or open(caminho, encoding="utf-8").read() != texto:
        open(caminho, "w", encoding="utf-8").write(texto)


feitos, pacotes = set(), defaultdict(dict)
for cnpj, linhas in atuais.items():
    s = series.get(cnpj)
    if not s:
        continue
    regs = s["regs"]
    T = lambda k: [mi(r["t"].get(k)) if r["t"] else None for r in regs]
    Q = lambda k: [mi(r["q"].get(k)) if r["span"] == 3 else None for r in regs]
    S = lambda k: [mi(r[k]) for r in regs]
    ebit_de = lambda r, d: mi(d["bru"] + (d["dv"] or 0) + (d["dga"] or 0)) if d and d.get("bru") is not None and r["nf"] == "1" else None
    ebit_t = [ebit_de(r, r["t"]) for r in regs]
    ebit_q = [ebit_de(r, r["q"] if r["span"] == 3 else None) for r in regs]
    pj = min(j for j in range(NM) if s["vm"][j] is not None)
    px, lq = {}, {}
    for l in linhas:
        m = s["pm"].get(SUF(l["t"]))
        if m:
            px[l["t"]] = arr([x[0] * x[1] if x else None for x in m[pj:]], 2)
            lq[l["t"]] = arr([x[2] / 1e6 if x else None for x in m[pj:]], 2)
    pacotes[digitos(cnpj)[-1]][digitos(cnpj)] = {
        "n": nome.get(cnpj, linhas[0]["n"]), "nf": int(regs[-1]["nf"] == "1"), "ate": ULTIMO,
        # trimestres: data do balanço, data em que foi entregue, e valores em R$ milhões
        "q": {"ref": [r["ref"] for r in regs], "pub": [r["receb"] for r in regs],
              # fluxos do trimestre isolado
              "rec3": Q("rec"), "ebit3": ebit_q, "luc3": Q("luc"),
              # fluxos em 12 meses
              "rec": T("rec"), "bru": T("bru"), "ebit": ebit_t, "dep": T("dep"), "luc": T("luc"), "prov": T("pag"),
              "cfo": T("cfo"), "capex": T("capex"),
              # saldos na data do balanço
              "at": S("ativo"), "ac": S("ac"), "pc": S("pc"), "cx": S("cx"), "imob": S("imob"),
              "db": [mi((r["dcp"] or 0) + (r["dlp"] or 0)) if r["nf"] == "1" else None for r in regs],
              "plt": S("pl"), "min": S("minor")},
        # meses: a partir de `m0`, um ponto por mês (fim do mês; o último é o pregão mais recente)
        "m0": MESES[pj],
        "vm": arr([x / 1e6 if x else None for x in s["vm"][pj:]]),         # valor de mercado, R$ milhões
        "na": arr([x / 1e6 if x else None for x in s["na"][pj:]], 3),      # ações na base de hoje, milhões
        "qi": s["qi"][pj:],                                                # trimestre conhecido em cada mês
        "px": px, "liq": lq,                                               # preço ajustado e volume (R$ mi/dia) por código
    }
    feitos.add(digitos(cnpj))
for velho in glob.glob(f"{BASE}/series/*.json"):
    os.remove(velho) if os.path.basename(velho)[:-5] not in pacotes else None
for d, conteudo in pacotes.items():
    gravar_json(f"{BASE}/series/{d}.json", dict(sorted(conteudo.items())))
aviso("gravadas", len(feitos), "séries de companhias")

# ---------- 8. setores e mercado ----------
def grupos_de(cnpj):
    prefs = {t[:4] for t in cad[cnpj]}
    b3 = next((SETORES_B3[p] for p in sorted(prefs) if p in SETORES_B3), None)
    if cnpj in atuais:
        l = atuais[cnpj][0]
        return [l["ss"], l["s"]]
    return [b3[1], b3[0]] if b3 else []


def mediana(v):
    v = sorted(x for x in v if x is not None and math.isfinite(x))
    if not v:
        return None
    m = len(v) >> 1
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


CHAVES = ["pl", "pvp", "psr", "evebit", "evebitda", "dy", "roe", "roic", "ml", "me", "dlebitda"]
membros = defaultdict(list)
for cnpj in series:
    for g in dict.fromkeys(x for x in grupos_de(cnpj) if x):
        membros[g].append(cnpj)
    membros["mercado"].append(cnpj)
ind_mes, todos_grupos = {}, {}
for cnpj, s in series.items():
    liq = [max((s["pm"][x][j][2] for x in s["pm"] if s["pm"][x][j]), default=0) for j in range(NM)]
    ind_mes[cnpj] = [indicadores(s, j) if liq[j] >= LIQ_MIN else None for j in range(NM)]
feitos = set()
for g, cnpjs in membros.items():
    if g != "mercado" and len(cnpjs) < 3:
        continue
    out = {"nome": g, "m0": MESES[0], "ate": ULTIMO, "n": [0] * NM}
    for k in CHAVES:
        out[k] = [None] * NM
    extra = {"plag": [None] * NM, "barat": [None] * NM} if g == "mercado" else {}
    for j in range(NM):
        vivos = [ind_mes[c][j] for c in cnpjs if ind_mes[c][j]]
        out["n"][j] = len(vivos)
        if len(vivos) < 3:
            continue
        for k in CHAVES:
            out[k][j] = mediana([i[k] for i in vivos])
        if extra:
            lucro = sum(i["luc"] for i in vivos if i["luc"] is not None)
            extra["plag"][j] = sum(i["vm"] for i in vivos if i["luc"] is not None) / 1000 / lucro if lucro > 0 else None
            extra["barat"][j] = 100 * sum(1 for i in vivos if i["pl"] is not None and i["pl"] < 10) / len(vivos)
    for k in CHAVES + list(extra):
        out[k] = arr((out | extra)[k], 2)
    todos_grupos[slug(g)] = out
    feitos.add(slug(g))
aviso("gravados", len(feitos), "grupos (setores, subsetores e mercado)")
if os.environ.get("DEPURAR"):
    for j in map(int, os.environ["DEPURAR"].split(",")):
        top = sorted(((ind_mes[c][j]["vm"] / 1e9, (ind_mes[c][j]["luc"] or 0) / 1e6, nome.get(c, c)) for c in series if ind_mes[c][j]), reverse=True)
        aviso(MESES[j], "maiores:", [(round(a), round(b, 1), n[:18]) for a, b, n in top[:8]], "| piores lucros:", [(round(a), round(b, 1), n[:18]) for a, b, n in sorted(top, key=lambda x: x[1])[:4]])

with open(f"{BASE}/ajustes.csv", "w", encoding="utf-8") as f:
    f.write("cnpj,classe,data,fator\n")
    f.writelines(f"{c},{s},{d},{r}\n" for c, s, d, r in sorted(set(ajustes)))

# ---------- 9. juros, inflação e dólar (Banco Central) ----------
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{}/dados?formato=json&dataInicial={}&dataFinal={}"
macro = defaultdict(dict)
try:
    for chave, cod in (("selic", 4189), ("ipca12", 13522), ("dolar", 3696)):
        for ini, fim in (("01/12/2010", "31/12/2019"), ("01/01/2020", "31/12/2029")):  # o SGS limita a janela a dez anos
            req = urllib.request.Request(SGS.format(cod, ini, fim), headers={"User-Agent": "screener"})
            for p in json.load(urllib.request.urlopen(req, timeout=60)):
                d, m, a = p["data"].split("/")
                macro[f"{a}-{m}"][chave] = p["valor"]
    with open(f"{BASE}/macro.csv", "w", encoding="utf-8") as f:
        f.write("mes,selic,ipca12,dolar\n")
        f.writelines(f"{mes},{v.get('selic', '')},{v.get('ipca12', '')},{v.get('dolar', '')}\n" for mes, v in sorted(macro.items()))
    aviso("macro:", len(macro), "meses")
except Exception as e:  # sem rede para o Banco Central: fica o arquivo anterior
    aviso("macro não atualizado:", e)
if os.path.exists(f"{BASE}/macro.csv"):
    linhas = {r["mes"]: r for r in csv.DictReader(open(f"{BASE}/macro.csv", encoding="utf-8"))}
    num = lambda mes, k: float(linhas[mes][k]) if mes in linhas and linhas[mes][k] else None
    todos_grupos["macro"] = {"m0": MESES[0], **{k: [num(mes, k) for mes in MESES] for k in ("selic", "ipca12", "dolar")}}
gravar_json(f"{BASE}/grupos.json", {"ate": ULTIMO, "grupos": todos_grupos})
