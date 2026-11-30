"""Banco histórico, parte 1: lê os arquivos da CVM e grava as tabelas de balanços, ações e cadastro.

Fonte: dados.cvm.gov.br  DFP (anual, desde 2010), ITR (trimestral, desde 2011), FCA (cadastro) e
FRE (capital social, usado até 2019; de 2020 em diante a quantidade de ações vem no próprio ITR/DFP).

Uso:  python3 gerar_base.py <pasta_com_os_zips_da_cvm> <base> [ano ...]
Sem anos, processa todos os que estiverem na pasta (carga completa). A rotina semanal passa só o ano
corrente e o anterior: os demais arquivos da base ficam como estão.

Saída (texto, uma linha por registro, valores em milhares de reais):
  base/balancos/<ano>.csv  um registro por companhia e por data de balanço (ano = ano da data).
      Fluxos (receita, lucro, caixa...) vêm ACUMULADOS no exercício, como a companhia entrega;
      `ini` é o início do exercício. O gerar_series.py separa os trimestres.
  base/acoes.csv           quantidade de ações ao longo do tempo (cnpj, data, ON, PN, fonte)
  base/cadastro.csv        companhias e códigos de negociação, com o primeiro e o último ano em que aparecem
"""
import csv
import io
import os
import re
import sys
import zipfile
from collections import defaultdict

csv.field_size_limit(10**9)
PASTA, BASE = sys.argv[1], sys.argv[2]
tem = lambda doc, ano: os.path.exists(f"{PASTA}/{doc}_cia_aberta_{ano}.zip")
TODOS = sorted({int(m.group(1)) for m in (re.fullmatch(r"(?:itr|dfp)_cia_aberta_(\d{4})\.zip", f) for f in os.listdir(PASTA)) if m})
ANOS = [int(a) for a in sys.argv[3:]] or TODOS
os.makedirs(f"{BASE}/balancos", exist_ok=True)


def ler(doc, ano, membro):
    """Linhas (dict) de um CSV dentro de um zip da CVM (latin-1, separador ;)."""
    try:
        z = zipfile.ZipFile(f"{PASTA}/{doc}_cia_aberta_{ano}.zip")
        f = z.open(f"{doc}_cia_aberta_{membro}_{ano}.csv" if membro else f"{doc}_cia_aberta_{ano}.csv")
    except (FileNotFoundError, KeyError):
        return
    yield from csv.DictReader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")


def gravar(caminho, cab, linhas):
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cab)
        w.writerows(linhas)


# ---------- 1. cadastro: códigos de negociação em todos os anos ----------
SUFIXO_TIPO = lambda vm: "ON" if "Ordin" in vm else "PN" if "Prefer" in vm else "UNT" if vm == "Units" else None
# Cadastros da CVM com o código de negociação preenchido errado ("000000", "4030", "ADR"...)
APELIDOS = {"BCO BTG PACTUAL S.A.": ("BPAC11", "UNT"), "CIA SIDERURGICA NACIONAL": ("CSNA3", "ON"),
            "CSN MINERAÇÃO S.A.": ("CMIN3", "ON"), "MARFRIG GLOBAL FOODS S.A.": ("MBRF3", "ON")}
cad = {}       # (cnpj, codigo) -> [tipo, primeiro_ano, ultimo_ano, composicao]
nome, setor = {}, {}
if os.path.exists(f"{BASE}/cadastro.csv"):  # atualização parcial: parte do que já está na base
    for r in csv.DictReader(open(f"{BASE}/cadastro.csv", encoding="utf-8")):
        cad[(r["cnpj"], r["codigo"])] = [r["tipo"], int(r["primeiro_ano"]), int(r["ultimo_ano"]), r["composicao_unit"]]
        nome[r["cnpj"]], setor[r["cnpj"]] = r["nome"], r["setor_cvm"]
for ano in sorted(int(m.group(1)) for m in (re.fullmatch(r"fca_cia_aberta_(\d{4})\.zip", f) for f in os.listdir(PASTA)) if m):
    for r in ler("fca", ano, "valor_mobiliario"):
        if r["Mercado"] != "Bolsa":
            continue
        cnpj, t, tipo = r["CNPJ_Companhia"], r["Codigo_Negociacao"].strip().upper(), SUFIXO_TIPO(r["Valor_Mobiliario"])
        if r["Nome_Empresarial"] in APELIDOS:
            t, tipo = APELIDOS[r["Nome_Empresarial"]]
        if not tipo or not re.fullmatch(r"[A-Z0-9]{4}\d{1,2}", t):
            continue
        reg = cad.setdefault((cnpj, t), [tipo, ano, ano, ""])
        reg[1], reg[2] = min(reg[1], ano), max(reg[2], ano)
        reg[3] = (r["Composicao_BDR_Unit"] or "").strip() if tipo == "UNT" else ""
    for r in ler("fca", ano, "geral"):
        nome[r["CNPJ_Companhia"]] = r["Nome_Empresarial"].strip()
        setor[r["CNPJ_Companhia"]] = r["Setor_Atividade"].strip()
LISTADAS = {cnpj for cnpj, _ in cad}
gravar(f"{BASE}/cadastro.csv", ["cnpj", "nome", "setor_cvm", "codigo", "tipo", "primeiro_ano", "ultimo_ano", "composicao_unit"],
       sorted([cnpj, nome.get(cnpj, ""), setor.get(cnpj, ""), t, *v] for (cnpj, t), v in cad.items()))
print("cadastro:", len(LISTADAS), "companhias com código de negociação", file=sys.stderr)

# ---------- 2. quantidade de ações ao longo do tempo ----------
acoes = {}  # (cnpj, data) -> (ordem, on, pn, fonte)
if os.path.exists(f"{BASE}/acoes.csv"):
    for r in csv.DictReader(open(f"{BASE}/acoes.csv", encoding="utf-8")):
        acoes[(r["cnpj"], r["data"])] = (("", 0), float(r["on"]), float(r["pn"]), r["fonte"])
for ano in sorted(int(m.group(1)) for m in (re.fullmatch(r"fre_cia_aberta_(\d{4})\.zip", f) for f in os.listdir(PASTA)) if m):
    if ano >= 2020:
        continue
    for r in ler("fre", ano, "capital_social"):
        if r["Tipo_Capital"] != "Capital Integralizado" or r["CNPJ_Companhia"] not in LISTADAS:
            continue
        data = r["Data_Autorizacao_Aprovacao"] or r["Data_Referencia"]
        k, ordem = (r["CNPJ_Companhia"], data), (r["Data_Referencia"], int(r["Versao"]))
        try:
            on, pn = float(r["Quantidade_Acoes_Ordinarias"] or 0), float(r["Quantidade_Acoes_Preferenciais"] or 0)
        except ValueError:
            continue
        if on + pn > 0 and (k not in acoes or ordem >= acoes[k][0]):
            acoes[k] = (ordem, on, pn, "FRE")
for ano in TODOS:
    for doc in ("dfp", "itr"):
        for r in ler(doc, ano, "composicao_capital"):
            if r["CNPJ_CIA"] not in LISTADAS:
                continue
            n = lambda c: float(r[c] or 0)
            k, ordem = (r["CNPJ_CIA"], r["DT_REFER"]), (r["DT_REFER"], int(r["VERSAO"]))
            on, pn = n("QT_ACAO_ORDIN_CAP_INTEGR") - n("QT_ACAO_ORDIN_TESOURO"), n("QT_ACAO_PREF_CAP_INTEGR") - n("QT_ACAO_PREF_TESOURO")
            if on + pn > 0 and (k not in acoes or acoes[k][3] == "FRE" or ordem >= acoes[k][0]):
                acoes[k] = (ordem, on, pn, doc.upper())
if acoes:
    gravar(f"{BASE}/acoes.csv", ["cnpj", "data", "on", "pn", "fonte"],
           sorted([cnpj, data, round(v[1]), round(v[2]), v[3]] for (cnpj, data), v in acoes.items()))
    print("ações:", len(acoes), "registros", file=sys.stderr)

# ---------- 3. balanços ----------
# linha do fluxo de caixa de financiamento que é provento pago aos acionistas da companhia
PAGOS = lambda ds: (re.search(r"dividend|capital pr[óo]pri|jcp|provento", ds) is not None
                    and re.search(r"recebid|n[ãa]o[- ]?controlador|minorit|scp|spe\b", ds) is None)
# linha do fluxo de caixa operacional que soma de volta a depreciação e a amortização
DEPREC = lambda ds: (re.search(r"deprecia|amortiza|exaust", ds) is not None
                     and re.search(r"juros|empr[ée]stimo|d[íi]vida|financiamento|deb[êe]nture|custo de capta", ds) is None)
# linha do fluxo de caixa de investimento que é compra de imobilizado ou intangível (capex)
CAPEX = lambda ds: (re.search(r"imobiliz|intang", ds) is not None
                    and re.search(r"venda|aliena|recebiment|baixa|resgate|juros", ds) is None)


def interessa(tipo, conta):
    n = conta.count(".")
    if tipo == "DRE":
        return n <= 2 or conta.startswith("3.99.01.")
    if tipo.startswith("DFC"):
        return (conta.startswith(("6.02.", "6.03.")) and n == 2) or (conta.startswith("6.01.") and n == 3) or conta == "6.01"
    return n <= 2


def carregar(doc, ano, docs):
    """docs[(cnpj, base, DOC, data)] = {'v': versão, 'rows': {(conta, início, fim): (valor, descrição)}}"""
    for tipo in ("DRE", "BPA", "BPP", "DFC_MI", "DFC_MD"):
        for kind in ("con", "ind"):
            for r in ler(doc, ano, f"{tipo}_{kind}"):
                conta = r["CD_CONTA"]
                cnpj = r["CNPJ_CIA"]
                if cnpj not in LISTADAS or not interessa(tipo, conta) or not r["ORDEM_EXERC"].upper().startswith("Ú"):
                    continue
                chave = (cnpj, kind, doc.upper(), r["DT_REFER"])
                v = int(r["VERSAO"])
                reg = docs.get(chave)
                if reg is None or v > reg["v"]:
                    reg = docs[chave] = {"v": v, "rows": {}}
                elif v < reg["v"]:
                    continue
                ds = r["DS_CONTA"].strip().lower()
                if tipo.startswith("DFC"):
                    if conta.startswith("6.03."):
                        if not PAGOS(ds):
                            continue
                    elif conta == "6.01":
                        conta = "CFO|6.01"
                    elif conta.startswith("6.02."):
                        if not CAPEX(ds):
                            continue
                        conta = "CAPEX|" + conta
                    elif DEPREC(ds):
                        conta = "DA|" + conta
                    else:
                        continue
                try:
                    val = float(r["VL_CONTA"])
                except ValueError:
                    continue
                if not conta.startswith("3.99") and not r["ESCALA_MOEDA"].upper().startswith("MIL"):
                    val /= 1000  # tudo em milhares de reais; lucro por ação fica em reais
                reg["rows"][(conta, r.get("DT_INI_EXERC", ""), r["DT_FIM_EXERC"])] = (val, ds)


CAMPOS = ["rec", "bru", "dv", "dga", "eb5", "rfin", "luc", "lcons", "dep", "cfo", "capex", "pag", "lpa",
          "ativo", "ac", "cx", "imob", "pc", "dcp", "dlp", "pnc", "pl", "minor"]
K_CTRL = lambda c, ds: c.startswith("3.") and ds.startswith("atribuído") and "controlador" in ds and "não controlador" not in ds
K_CONS = lambda c, ds: (c.startswith("3.") and c.count(".") == 1 and "operações" not in ds
                        and re.match(r"lucro(/| ou )prejuízo .*período", ds) is not None)


def extrair(rows, ref):
    def fluxo(pred, soma=False):
        """Acumulado no exercício (período mais longo que termina na data) das contas que satisfazem pred."""
        if isinstance(pred, str):
            conta = pred
            pred = lambda c, ds: c == conta
        porconta = defaultdict(list)
        for (c, ini, fim), (v, ds) in rows.items():
            if ini and fim == ref and pred(c, ds):
                porconta[c].append((ini, v))
        if not porconta:
            return None, None
        contas = sorted(porconta) if soma else [min(porconta)]
        return sum(min(porconta[c])[1] for c in contas), min(min(porconta[c])[0] for c in contas)

    def saldo(conta, desc=None):
        for (c, ini, fim), (v, ds) in rows.items():
            if c == conta and not ini and fim == ref and (desc is None or desc in ds):
                return v
        return None

    def achar(pred):
        cands = sorted(c for (c, ini, fim), (_, ds) in rows.items() if not ini and fim == ref and pred(c, ds))
        return cands[0] if cands else None

    rec, ini = fluxo("3.01")
    if ini is None:
        ini = min((i for (c, i, f) in rows if i and f == ref), default="")
    nf = fluxo(lambda c, ds: c == "3.05" and "antes do resultado financeiro" in ds)[0] is not None
    so_nf = lambda v: v if nf else None
    lcons = fluxo(K_CONS)[0]
    lctrl = fluxo(K_CTRL)[0]
    da = fluxo(lambda c, ds: c.startswith("DA|"), soma=True)[0]
    pag = fluxo(lambda c, ds: c.startswith("6.03."), soma=True)[0]
    k_pl = achar(lambda c, ds: c.startswith("2.") and c.count(".") == 1 and ds.startswith("patrimônio líquido"))
    k_min = achar(lambda c, ds: k_pl and c.startswith(k_pl + ".") and "não controladores" in ds)
    cx = (saldo("1.01.01") or 0) + (saldo("1.01.02") or 0)
    v = {
        "rec": rec, "bru": so_nf(fluxo("3.03")[0]), "dv": so_nf(fluxo("3.04.01")[0]), "dga": so_nf(fluxo("3.04.02")[0]),
        "eb5": so_nf(fluxo("3.05")[0]), "rfin": so_nf(fluxo(lambda c, ds: c == "3.06" and "financeiro" in ds)[0]),
        # algumas companhias deixam a linha "atribuído à controladora" zerada: vale então o lucro consolidado
        "luc": lctrl if lctrl else lcons, "lcons": lcons,
        "dep": abs(da) if da else None, "cfo": so_nf(fluxo(lambda c, ds: c == "CFO|6.01")[0]),
        "capex": so_nf(fluxo(lambda c, ds: c.startswith("CAPEX|"), soma=True)[0]),
        "pag": max(-pag, 0) if pag is not None else None,
        "lpa": next((x for x in (fluxo(c)[0] for c in sorted({c for (c, i, f) in rows if c.startswith("3.99.01.")})) if x), None),
        "ativo": saldo("1"), "ac": so_nf(saldo("1.01", "ativo circulante")), "cx": so_nf(cx),
        "imob": so_nf(saldo("1.02.03", "imobilizado")), "pc": so_nf(saldo("2.01", "passivo circulante")),
        "dcp": so_nf(saldo("2.01.04", "empréstimos") or 0), "dlp": so_nf(saldo("2.02.01", "empréstimos") or 0),
        "pnc": so_nf(saldo("2.02", "passivo não circulante")),
        "pl": saldo(k_pl) if k_pl else None, "minor": (saldo(k_min) or 0) if k_min else 0,
    }
    return ini, int(nf), v


fmt = lambda k, x: "" if x is None else (f"{x:.4f}".rstrip("0").rstrip(".") if k == "lpa" else str(round(x)))
por_ano = defaultdict(list)
for ano in ANOS:
    docs, recebido = {}, {}
    for doc in ("dfp", "itr"):
        carregar(doc, ano, docs)
        for r in ler(doc, ano, ""):
            k = (r["CNPJ_CIA"], doc.upper(), r["DT_REFER"])
            if k not in recebido or int(r["VERSAO"]) <= recebido[k][0]:  # vale a primeira entrega: é quando virou público
                recebido[k] = (int(r["VERSAO"]), r["DT_RECEB"])
    for (cnpj, doc, ref) in sorted({(c, d, r) for (c, _, d, r) in docs}):
        kind = "con" if (cnpj, "con", doc, ref) in docs else "ind"
        reg = docs[(cnpj, kind, doc, ref)]
        ini, nf, v = extrair(reg["rows"], ref)
        if v["ativo"] is None and v["rec"] is None:
            continue
        por_ano[ref[:4]].append([cnpj, ref, doc, kind, reg["v"], recebido.get((cnpj, doc, ref), (0, ""))[1], ini, nf]
                                + [fmt(k, v[k]) for k in CAMPOS])
    print("lido", ano, len(docs), "documentos", file=sys.stderr)

for ano, linhas in sorted(por_ano.items()):
    # um DFP de exercício que não termina em dezembro cai no arquivo do ano da data; junta com o que já existe
    caminho, antigos = f"{BASE}/balancos/{ano}.csv", {}
    if os.path.exists(caminho) and ANOS != TODOS:
        for r in csv.reader(open(caminho, encoding="utf-8")):
            antigos[(r[0], r[1], r[2])] = r
        antigos.pop(("cnpj", "ref", "doc"), None)
    for l in linhas:
        antigos[(l[0], l[1], l[2])] = [str(x) for x in l]
    gravar(caminho, ["cnpj", "ref", "doc", "base", "versao", "receb", "ini", "nf"] + CAMPOS, [antigos[k] for k in sorted(antigos)])
    print(ano, len(antigos), "balanços", file=sys.stderr)
