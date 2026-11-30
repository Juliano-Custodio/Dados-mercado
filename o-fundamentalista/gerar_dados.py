"""Etapa 2 (diária): junta fundamentos.json com as cotações da B3 e grava dados.json, que a página lê.

Fonte: bvmf.bmfbovespa.com.br  COTAHIST (cotações de fechamento, publicado todo dia útil).

Uso:  python3 gerar_dados.py <fundamentos.json> <pasta_com_COTAHIST> <dados.json> [setores-b3.json] [--base] [--series]
Com --base, atualiza também o banco histórico (base/cotacoes e, com balanço novo ou virada de mês, as séries).
A pasta precisa ter COTAHIST_A<ano>.ZIP; o do ano anterior é opcional (máxima de 12 meses).
`sh baixar.sh b3 <pasta>` baixa os dois. fundamentos.json vem da etapa 1 (gerar_fundamentos.py).
"""
import datetime as dt
import json
import math
import re
import sys
import zipfile
from collections import defaultdict

import os

COM_BASE = "--base" in sys.argv  # também atualiza o banco histórico (base/)
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
if os.path.isdir(ARGS[0]):  # forma antiga (<pasta> <dados.json> [setores]): fundamentos.json ao lado deste script
    ARGS.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fundamentos.json"))
FUND, PASTA, SAIDA = json.load(open(ARGS[0], encoding="utf-8")), ARGS[1], ARGS[2]
SETORES_B3 = json.load(open(ARGS[3], encoding="utf-8")) if len(ARGS) > 3 else {}
ANO = max(int(m.group(1)) for m in (re.search(r"COTAHIST_A(\d{4})\.ZIP", f, re.I) for f in os.listdir(PASTA)) if m)
tickers = {c["cnpj"]: {t: tuple(v) for t, v in c["tickers"].items()} for c in FUND["cias"]}

FIN = ("Bancos", "Intermediação Financeira", "Seguradoras e Corretoras", "Arrendamento Mercantil",
       "Securitização de Recebíveis", "Crédito Imobiliário", "Bolsas de Valores")
UTIL = ("Energia Elétrica", "Saneamento, Serv. Água e Gás")

# ---------- 1. cotações (COTAHIST: largura fixa, mercado à vista, lote padrão) ----------
cot = defaultdict(list)  # ticker -> [(data, fechamento, volume, máxima, mínima)]
pregao = {}
datas = set()
for ano_cot in (ANO - 1, ANO):  # o ano anterior é opcional: serve às janelas de 12 meses
    try:
        zc = zipfile.ZipFile(f"{PASTA}/COTAHIST_A{ano_cot}.ZIP")
    except FileNotFoundError:
        continue
    with zc.open(zc.namelist()[0]) as f:
        for raw in f:
            if raw[:2] != b"01" or raw[10:12] != b"02" or raw[24:27] != b"010":
                continue
            d = raw[2:10].decode()
            datas.add(d)
            t = raw[12:24].decode().strip()
            cot[t].append((d, int(raw[108:121]) / 100, int(raw[170:188]) / 100, int(raw[69:82]) / 100, int(raw[82:95]) / 100))
            pregao[t] = raw[27:39].decode("latin-1").strip()  # nome de pregão, como aparece no home broker
for serie in cot.values():
    serie.sort()
# completa as classes que negociam na B3 e não estão no cadastro (mesmo prefixo de 4 letras)
SUFIXO = {"3": "ON", "4": "PN", "5": "PN", "6": "PN", "11": "UNT"}
por_prefixo = defaultdict(list)
for t in cot:
    if t[4:] in SUFIXO:
        por_prefixo[t[:4]].append(t)
for cnpj, tks in tickers.items():
    for pref in {t[:4] for t in tks}:
        for t in por_prefixo[pref]:
            tks.setdefault(t, (SUFIXO[t[4:]], ""))
datas = sorted(datas)
ULTIMO_PREGAO, JANELA = datas[-1], set(datas[-21:])
print("cotações até", ULTIMO_PREGAO, file=sys.stderr)
_d = lambda x: dt.date(int(x[:4]), int(x[4:6]), int(x[6:]))
_s = lambda x: x.strftime("%Y%m%d")


def historico(t):
    """Indicadores de preço da ação: queda desde a máxima, mínima e máxima de 52 semanas e oscilações (em %).

    O COTAHIST não ajusta desdobramentos e grupamentos. Um salto de um pregão para o outro abaixo de 0,52x
    ou acima de 1,9x é tratado como evento desse tipo, e os preços anteriores são trazidos à base de hoje.
    Dividendos não são reinvestidos: as oscilações são só de preço.
    """
    serie = cot.get(t, [])
    if not serie:
        return {}
    fator, adj = 1.0, [None] * len(serie)
    for i in range(len(serie) - 1, -1, -1):  # do mais recente para trás
        adj[i] = fator
        if i:
            r = serie[i][1] / serie[i - 1][1] if serie[i - 1][1] else 1
            if r < 0.52 or r > 1.9:
                fator *= r
    ult_d, ult = serie[-1][0], serie[-1][1]
    hoje = _d(ult_d)
    corte = _s(hoje - dt.timedelta(days=365))
    jan = [(serie[i][3] * adj[i], serie[i][4] * adj[i]) for i in range(len(serie)) if serie[i][0] >= corte]
    mx, mn = max(h for h, _ in jan), min(l for _, l in jan if l > 0)

    def ate(limite):  # fechamento ajustado do último pregão em ou antes da data
        ant = [serie[i][1] * adj[i] for i in range(len(serie)) if serie[i][0] <= limite]
        return ant[-1] if ant else None

    def osc(base):
        return round((ult / base - 1) * 100, 2) if base else None

    primeiro = serie[0][0]
    desde = lambda limite: osc(ate(limite)) if limite >= primeiro else None
    return {
        "dtc": f"{ult_d[:4]}-{ult_d[4:6]}-{ult_d[6:]}",
        "queda": round(min(ult / mx - 1, 0) * 100, 2) if mx > 0 else None,
        "mn52": round(mn, 2), "mx52": round(mx, 2),
        "o1": osc(serie[-2][1] * adj[-2]) if len(serie) > 1 else None,
        "omes": desde(_s(hoje.replace(day=1) - dt.timedelta(days=1))),
        "o30": desde(_s(hoje - dt.timedelta(days=30))),
        "o12": desde(corte),
        "oano": desde(f"{hoje.year - 1}1231"),
    }


def preco_liq(t):
    serie = cot.get(t)
    if not serie:
        return None, 0.0
    if serie[-1][0] < datas[-10]:  # não negocia há 10 pregões
        return None, 0.0
    return serie[-1][1], sum(r[2] for r in serie if r[0] in JANELA) / len(JANELA)


def mi_hist(h):
    """Histórico anual em milhões de reais, para caber no arquivo."""
    if not h:
        return None
    mi = lambda lista: [None if v is None else round(v / 1e6, 1) for v in lista]
    return {"a": h["anos"], "r": mi(h["receita"]), "l": mi(h["lucro"]), "p": mi(h["pl"]), "d": mi(h.get("pagos") or [None] * len(h["anos"]))}


# ---------- 2. indicadores ----------
div = lambda a, b: a / b if a is not None and b not in (None, 0) else None
pos = lambda x: x if x is not None and x > 0 else None
linhas, descartes, escalados = [], defaultdict(int), []
for f in FUND["cias"]:
    cnpj, tks = f["cnpj"], tickers[f["cnpj"]]
    precos = {t: preco_liq(t) for t in tks}
    if not any(p for p, _ in precos.values()):
        descartes["sem negociação recente"] += 1
        continue
    n_on, n_pn = f["n_on"], f["n_pn"]
    melhor = lambda tipo: max(((l, p) for t, (p, l) in precos.items() if tks[t][0] == tipo and p), default=(0, None))[1]
    p_on, p_pn = melhor("ON"), melhor("PN")
    if p_on is None and p_pn is None:  # só a unit negocia: preço por ação pela composição
        for t, (p, l) in precos.items():
            m = re.findall(r"(?<![A-Za-z0-9])(\d+)\s+(?=[A-Za-zÀ-ú])", tks[t][1] or "")
            if p and m and tks[t][0] == "UNT":
                p_on = p_pn = p / sum(int(q) for q in m)
    vm = n_on * (p_on or p_pn or 0) + n_pn * (p_pn or p_on or 0)
    if vm <= 0:
        descartes["sem número de ações"] += 1
        continue
    # Algumas companhias informam a quantidade de ações em milhares. Confere com o lucro por ação da DRE
    # (razao_lpa perto de 1000) ou, na falta, com o valor de mercado contra o patrimônio.
    razao, pl0 = f["razao_lpa"], abs(f["pl_total"] or 0)
    if (razao and 300 < razao < 3000) or (pl0 and vm < 0.02 * pl0):
        vm, n_on, n_pn = vm * 1000, n_on * 1000, n_pn * 1000
        escalados.append(f["n"])

    nao_fin = f["nao_fin"]
    receita, ebit, lucro, bruto, proventos = f["receita"], f["ebit"], f["lucro"], f["bruto"], f["proventos"]
    ativo, pl_total, minor = f["ativo"], f["pl_total"], f["minor"]
    pl = pl_total - minor if pl_total is not None else None
    ac, pc, caixa, div_cp, div_lp, imob, pnc = (f[k] for k in ("ac", "pc", "caixa", "div_cp", "div_lp", "imob", "pnc"))
    divida = div_cp + div_lp if nao_fin else None
    dl = divida - caixa if nao_fin else None
    ev = vm + dl + minor if nao_fin else None
    # Greenblatt: capital tangível = capital de giro líquido (sem caixa e sem dívida de curto prazo) + imobilizado
    giro_liq = max((ac - caixa) - (pc - div_cp), 0) if None not in (ac, pc) else None
    cap_livro = giro_liq + (imob or 0) if giro_liq is not None else None
    # com patrimônio negativo o capital investido encolhe e o ROIC estoura: fica sem ROIC
    cap_inv = pl_total + dl if None not in (pl_total, dl) and pl_total > 0 else None
    ebitda = ebit + f["deprec"] if ebit is not None and f.get("deprec") else None
    nac = n_on + n_pn
    # fluxo de caixa livre: caixa gerado pela operação menos a compra de imobilizado e intangível
    fcf = f["cfo"] + min(f.get("capex") or 0, 0) if f.get("cfo") is not None else None
    l5 = f.get("lucros5") or []
    lp5 = sum(1 for v in l5 if v > 0) if len(l5) == 5 and None not in l5 else None  # anos com lucro, de 5
    # régua original do Graham, em 10 anos: só quando a companhia tem os dez exercícios na base
    h = f.get("hist") or {}
    l10, d10 = h.get("lucro") or [], h.get("pagos") or []
    completo = len(l10) == 10 and None not in l10
    lp10 = sum(1 for v in l10 if v > 0) if completo else None
    dp10 = sum(1 for v in d10 if v and v > 0) if completo and None not in d10 else None
    m_ini, m_fim = (sum(l10[:3]) / 3, sum(l10[-3:]) / 3) if completo else (None, None)
    cg10 = (m_fim / m_ini - 1) if completo and m_ini > 0 and m_fim > 0 else None   # médias de 3 anos, como no livro
    l3 = [v for v in l10[-3:] if v is not None]
    lucro3 = sum(l3) / 3 if len(l3) == 3 else None
    giro = ac - pc if None not in (ac, pc) else None
    dlpcg = (div_lp / giro if giro and giro > 0 else (0.0 if div_lp == 0 else None)) if nao_fin and div_lp is not None else None

    pct = lambda x: None if x is None else round(x * 100, 2)
    r4 = lambda x: None if x is None or not math.isfinite(x) else round(x, 4)
    rnd = lambda x: None if x is None else round(x)
    base = {
        "n": f["n"], "cn": cnpj, "ref": f["ref"], "cv": f["cv"], "receb": f.get("receb", ""),
        "hist": mi_hist(f.get("hist")),
        "fin": int((not nao_fin) or any(x in f["cv"] for x in FIN)),
        "util": int(any(x in f["cv"] for x in UTIL)),
        "vm": round(vm), "dy": pct(div(proventos, vm)), "pl": r4(div(vm, lucro)), "pvp": r4(div(vm, pl)),
        "pat": r4(div(vm, ativo)), "mb": pct(div(bruto, receita)), "me": pct(div(ebit, receita)),
        "ml": pct(div(lucro, receita)), "pebit": r4(div(vm, ebit)), "evebit": r4(div(ev, ebit)),
        # só com EBIT e patrimônio positivos: assim, valor negativo quer dizer caixa maior que a dívida
        "dlebit": r4(div(dl, pos(ebit))), "dlpl": r4(div(dl, pos(pl))), "psr": r4(div(vm, receita)),
        "pcg": r4(div(vm, ac - pc if None not in (ac, pc) else None)),
        "pacl": r4(div(vm, ac - pc - pnc if None not in (ac, pc, pnc) else None)),
        "lc": r4(div(ac, pc)), "roe": pct(div(lucro, pos(pl))), "roa": pct(div(lucro, ativo)),
        "roic": pct(div(ebit, pos(cap_inv))), "roc": pct(div(ebit, pos(cap_livro))),
        "plat": r4(div(pl, ativo)), "passat": r4(div(ativo - pl_total if None not in (ativo, pl_total) else None, ativo)),
        "giro": r4(div(receita, ativo)), "cagrr": pct(f["cagrr"]), "cagrl": pct(f["cagrl"]),
        # valor de Graham sobre o valor de mercado: raiz(22,5 x lucro x patrimônio) / valor de mercado
        "vgr": r4(math.sqrt(22.5 * lucro * pl) / vm) if lucro and pl and lucro > 0 and pl > 0 else None,
        # indicadores com EBITDA (EBIT + depreciação e amortização do fluxo de caixa), payout e por ação
        "evebitda": r4(div(ev, ebitda)), "mebitda": pct(div(ebitda, receita)), "dlebitda": r4(div(dl, pos(ebitda))),
        "payout": pct(div(proventos, pos(lucro))), "ebitat": pct(div(ebit, ativo)),
        "lpa": r4(div(lucro, nac)), "vpa": r4(div(pl, nac)),
        "fcfy": pct(div(fcf, vm)), "lp5": lp5,
        "lp10": lp10, "dp10": dp10, "cg10": pct(cg10), "pl3": r4(div(vm, pos(lucro3))), "dlpcg": r4(dlpcg),
        "mgs": pct(math.sqrt(22.5 * lucro * pl) / vm - 1) if lucro and pl and lucro > 0 and pl > 0 else None,
        # números brutos para a página da empresa (reais)
        "ev": rnd(ev), "nac": rnd(nac), "rec": rnd(receita), "ebit": rnd(ebit), "ebitda": rnd(ebitda), "luc": rnd(lucro),
        "rec3": rnd(f.get("receita_3m")), "ebit3": rnd(f.get("ebit_3m")), "luc3": rnd(f.get("lucro_3m")),
        "prov": rnd(proventos), "cfo": rnd(f.get("cfo")), "fcf": rnd(fcf), "ativo": rnd(ativo), "cx": rnd(caixa), "ac": rnd(ac), "db": rnd(divida), "dl": rnd(dl), "plq": rnd(pl),
    }
    for t, (p, liq) in precos.items():
        if not p:
            continue
        b3 = SETORES_B3.get(t[:4], ["", "", ""])
        linhas.append({"t": t, "np": pregao.get(t, ""), "s": b3[0], "ss": b3[1] or base["cv"], "seg": b3[2], "tipo": tks[t][0], "preco": p, "liq": round(liq), **historico(t), **base})

linhas.sort(key=lambda r: r["t"])
json.dump({
    "fonte": "CVM (DFP, ITR e FCA) e B3 (COTAHIST)",
    "cotacao": f"{ULTIMO_PREGAO[:4]}-{ULTIMO_PREGAO[4:6]}-{ULTIMO_PREGAO[6:]}",
    "balancos": FUND["gerado"],
    "gerado": dt.date.today().isoformat(),
    "linhas": linhas,
}, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("ações em milhares corrigidas:", len(escalados), file=sys.stderr)
print(len(linhas), "ações de", len({r["n"] for r in linhas}), "companhias; descartes:", dict(descartes), file=sys.stderr)

# ---------- 3. banco histórico: cotações do ano e, quando há balanço novo, as séries dos gráficos ----------
import subprocess
AQUI = os.path.dirname(os.path.abspath(__file__))
if COM_BASE and os.path.isdir(f"{AQUI}/base"):
    subprocess.run([sys.executable, f"{AQUI}/gerar_cotacoes.py", PASTA, f"{AQUI}/base/cotacoes", str(ANO)], check=True)
    pendente = f"{AQUI}/base/.series_pendentes"
    # as séries mudam pouco de um dia para o outro: refaz só quando entra balanço (rotina semanal) ou vira o mês
    virou = not os.path.exists(f"{AQUI}/base/grupos.json") or json.load(open(f"{AQUI}/base/grupos.json")).get("ate", "")[:7] != f"{ULTIMO_PREGAO[:4]}-{ULTIMO_PREGAO[4:6]}"
    if os.path.exists(pendente) or virou or "--series" in sys.argv:
        subprocess.run([sys.executable, f"{AQUI}/gerar_series.py", f"{AQUI}/base", SAIDA] + ARGS[3:4], check=True)
        if os.path.exists(pendente):
            os.remove(pendente)
