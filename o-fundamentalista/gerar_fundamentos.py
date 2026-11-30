"""Etapa 1 (semanal): lê os arquivos da CVM e grava fundamentos.json, a base de balanços do screener.

Fonte: dados.cvm.gov.br  DFP (anual), ITR (trimestral) e FCA (cadastro e tickers). A CVM atualiza esses
arquivos uma vez por semana.

Uso:  python3 gerar_fundamentos.py <pasta_com_os_zips_da_cvm> <fundamentos.json> [--base]
Com --base, acrescenta também os balanços do ano e do anterior ao banco histórico (base/).
A pasta precisa ter dfp_cia_aberta_{A-9,A-7,A-5,A-3,A-1,A}.zip, itr_cia_aberta_A.zip e fca_cia_aberta_A.zip (A = ano
corrente); `sh baixar.sh cvm <pasta>` baixa todos.

Para cada companhia com ação na B3 e balanço recente, guarda os números do último balanço e os fluxos dos
últimos 12 meses (acumulado do ano + exercício anterior completo - mesmo acumulado do ano anterior).
Os indicadores que dependem de preço são calculados na etapa 2 (gerar_dados.py).
"""
import csv
import datetime as dt
import io
import json
import re
import sys
import zipfile
from collections import defaultdict

csv.field_size_limit(10**9)
PASTA, SAIDA = sys.argv[1], sys.argv[2]
ANO = max(int(m.group(1)) for m in (re.search(r"itr_cia_aberta_(\d{4})\.zip", f) for f in __import__("os").listdir(PASTA)) if m)


def ler(zipname, membro):
    """Linhas (dict) de um CSV dentro de um zip da CVM (latin-1, separador ;)."""
    try:
        z = zipfile.ZipFile(f"{PASTA}/{zipname}")
        f = z.open(membro)
    except (FileNotFoundError, KeyError):
        return
    yield from csv.DictReader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")


# ---------- 1. demonstrações ----------
# dem[(cnpj, 'con'|'ind')][(doc, dt_refer)] = {'v': versao, 'rows': {(conta, ordem, ini, fim): (valor, descricao)}}
dem = defaultdict(dict)
nomes = {}


# linha do fluxo de caixa de financiamento que é provento pago aos acionistas da companhia
PAGOS = lambda ds: (re.search(r"dividend|capital pr[óo]pri|jcp|provento", ds) is not None
                    and re.search(r"recebid|n[ãa]o[- ]?controlador|minorit|scp|spe\b", ds) is None)

# linha do fluxo de caixa operacional que soma de volta a depreciação e a amortização
DEPREC = lambda ds: (re.search(r"deprecia|amortiza|exaust", ds) is not None
                     and re.search(r"juros|empr[ée]stimo|d[íi]vida|financiamento|deb[êe]nture|custo de capta", ds) is None)

# linha do fluxo de caixa de investimento que é compra de imobilizado ou intangível (capex)
CAPEX = lambda ds: (re.search(r"imobiliz|intang", ds) is not None
                    and re.search(r"venda|aliena|recebiment|baixa|resgate|juros", ds) is None)

# colunas da DMPL: acionistas da controladora, minoritários e total consolidado
COLUNAS_DMPL = {"Patrimônio Líquido": "|PL", "Participação dos Não Controladores": "|NC", "Patrimônio Líquido Consolidado": "|PLC"}


def interessa(tipo, conta):
    n = conta.count(".")
    if tipo == "DRE":
        return n <= 2 or conta.startswith("3.99.01.")
    if tipo == "DMPL":
        return conta.startswith("5.04.") and n == 2
    if tipo == "DVA":
        return n == 3
    if tipo.startswith("DFC"):  # proventos pagos (financiamento) e depreciação/amortização (operacional)
        return (conta.startswith(("6.02.", "6.03.")) and n == 2) or (conta.startswith("6.01.") and n == 3) or conta == "6.01"
    return n <= 2 or conta.startswith("1.02.04")


def carregar(doc, ano):
    zipname = f"{doc.lower()}_cia_aberta_{ano}.zip"
    for tipo in ("DRE", "BPA", "BPP", "DMPL", "DVA", "DFC_MI", "DFC_MD"):
        for kind in ("con", "ind"):
            for r in ler(zipname, f"{doc.lower()}_cia_aberta_{tipo}_{kind}_{ano}.csv"):
                conta = r["CD_CONTA"]
                if not interessa(tipo, conta):
                    continue
                cnpj = r["CNPJ_CIA"]
                nomes[cnpj] = r["DENOM_CIA"]
                d = dem[(cnpj, kind)]
                chave = (doc, r["DT_REFER"])
                v = int(r["VERSAO"])
                reg = d.get(chave)
                if reg is None or v > reg["v"]:
                    reg = d[chave] = {"v": v, "rows": {}}
                elif v < reg["v"]:
                    continue
                ds = r["DS_CONTA"].strip()
                if tipo == "DVA" and ds.lower() not in ("juros sobre o capital próprio", "dividendos"):
                    continue
                if tipo.startswith("DFC"):
                    if conta.startswith("6.03."):
                        if not PAGOS(ds.lower()):
                            continue
                    elif conta == "6.01":
                        conta = "CFO|6.01"
                    elif conta.startswith("6.02."):
                        if not CAPEX(ds.lower()):
                            continue
                        conta = "CAPEX|" + conta
                    elif DEPREC(ds.lower()):
                        conta = "DA|" + conta
                    else:
                        continue
                if tipo == "DMPL":
                    col = COLUNAS_DMPL.get(r["COLUNA_DF"])
                    if not col or not re.search(r"dividendo|juros sobre", ds.lower()):
                        continue
                    conta += col
                try:
                    val = float(r["VL_CONTA"])
                except ValueError:
                    continue
                if not conta.startswith("3.99") and r["ESCALA_MOEDA"].upper().startswith("MIL"):
                    val *= 1000  # lucro por ação vem sempre em reais
                ordem = "U" if r["ORDEM_EXERC"].upper().startswith("Ú") else "P"
                reg["rows"][(conta, ordem, r.get("DT_INI_EXERC", ""), r["DT_FIM_EXERC"])] = (val, ds)


# cada DFP traz o exercício e o anterior: de A-9 a A-1, de dois em dois, cobrem os dez últimos exercícios fechados
for doc, ano in (("DFP", ANO - 9), ("DFP", ANO - 7), ("DFP", ANO - 5), ("DFP", ANO - 3), ("DFP", ANO - 1), ("DFP", ANO), ("ITR", ANO)):
    carregar(doc, ano)
    print("lido", doc, ano, file=sys.stderr)


class Cia:
    """Acesso às contas de uma companhia, no consolidado quando existe."""

    def __init__(self, cnpj):
        con, ind = dem.get((cnpj, "con"), {}), dem.get((cnpj, "ind"), {})
        ult = lambda d: max((k[1] for k in d), default="")
        self.kind = "con" if con and ult(con) >= ult(ind) else "ind"
        self.d = con if self.kind == "con" else ind
        refs = sorted((k[1], k[0]) for k in self.d if k[1][:4] >= str(ANO - 1))
        self.ref, self.doc = refs[-1] if refs else ("", "")
        self.rows = self.d[(self.doc, self.ref)]["rows"] if self.ref else {}

    def saldo_anual(self, pred, ano):
        """Conta de balanço no fim do exercício dado: da DFP daquele ano ou da coluna de comparação da seguinte."""
        for ref_ano, ordem in ((ano, "U"), (ano + 1, "P")):
            for (doc, ref), reg in self.d.items():
                if doc != "DFP" or ref[:4] != str(ref_ano):
                    continue
                cands = sorted((c, v) for (c, o, ini, fim), (v, ds) in reg["rows"].items()
                               if o == ordem and not ini and (ordem == "P" or fim == ref) and pred(c, ds.lower()))
                if cands:
                    return cands[0][1]
        return None

    def saldo(self, conta, desc=None):
        """Conta de balanço na data do último documento."""
        for (c, o, _, fim), (v, ds) in self.rows.items():
            if c == conta and o == "U" and fim == self.ref and (desc is None or desc in ds.lower()):
                return v
        return None

    def achar(self, pred):
        """Código da primeira conta (do último período) cuja descrição satisfaz pred."""
        cands = sorted(c for (c, o, _, fim), (_, ds) in self.rows.items() if o == "U" and fim == self.ref and pred(c, ds.lower()))
        return cands[0] if cands else None

    def contas(self, prefixo):
        return sorted({c for (c, o, _, fim) in self.rows if c.startswith(prefixo) and o == "U"})

    def acumulado(self, conta):
        return self._valor(self.rows, lambda c, ds: c == conta, "U", self.ref, False)[0]

    @staticmethod
    def _valor(rows, pred, ordem, fim, soma):
        """(valor, início) do período mais longo das contas que satisfazem pred, num documento."""
        porconta = defaultdict(list)
        for (c, o, ini, f), (v, ds) in rows.items():
            if o == ordem and ini and (fim is None or f == fim) and pred(c, ds.lower()):
                porconta[c].append((ini, v))
        if not porconta:
            return None, None
        contas = sorted(porconta) if soma else [min(porconta)]
        ini = min(min(porconta[c])[0] for c in contas)
        return sum(min(porconta[c])[1] for c in contas), ini

    def ttm(self, pred, soma=False):
        """Fluxo dos últimos 12 meses: acumulado do ano + exercício anterior - mesmo acumulado do ano anterior."""
        if not self.ref:
            return None
        if isinstance(pred, str):
            conta = pred
            pred = lambda c, ds: c == conta
        ytd, ini = self._valor(self.rows, pred, "U", self.ref, soma)
        if ytd is None:
            return None
        meses = (int(self.ref[:4]) - int(ini[:4])) * 12 + int(self.ref[5:7]) - int(ini[5:7]) + 1
        if self.doc == "DFP" or meses >= 12:
            return ytd
        ant, _ = self._valor(self.rows, pred, "P", None, soma)
        fim_fy = (dt.date.fromisoformat(ini) - dt.timedelta(days=1)).isoformat()
        fy_doc = self.d.get(("DFP", fim_fy))
        if fy_doc is None:
            return None
        fy, _ = self._valor(fy_doc["rows"], pred, "U", fim_fy, soma)
        if fy is None or ant is None:
            return None if not soma else ytd + (fy or 0) - (ant or 0)
        return ytd + fy - ant

    def tri(self, pred, soma=False):
        """Valor do último trimestre isolado (só quando o último documento é um ITR)."""
        if self.doc != "ITR":
            return None
        if isinstance(pred, str):
            conta = pred
            pred = lambda c, ds: c == conta
        porconta = defaultdict(list)
        for (c, o, ini, f), (v, ds) in self.rows.items():
            if o == "U" and ini and f == self.ref and pred(c, ds.lower()):
                porconta[c].append((ini, v))
        if not porconta:
            return None
        return sum(max(porconta[c])[1] for c in (sorted(porconta) if soma else [min(porconta)]))

    def anual(self, pred, ano, soma=False):
        """Valor do exercício encerrado no ano dado: da DFP daquele ano ou, na falta, da coluna de
        comparação ("penúltimo") da DFP do ano seguinte."""
        if isinstance(pred, str):
            conta = pred
            pred = lambda c, ds: c == conta
        for (doc, ref), reg in self.d.items():
            if doc == "DFP" and ref[:4] == str(ano):
                v = self._valor(reg["rows"], pred, "U", ref, soma)[0]
                if v is not None:
                    return v
        for (doc, ref), reg in self.d.items():
            if doc == "DFP" and ref[:4] == str(ano + 1):
                return self._valor(reg["rows"], pred, "P", None, soma)[0]
        return None

    def tem_dfp(self, ano):
        """Há demonstração anual cobrindo o exercício (a do próprio ano ou a seguinte, que o traz como comparação)?"""
        return any(doc == "DFP" and ref[:4] in (str(ano), str(ano + 1)) for (doc, ref) in self.d)


# data em que a CVM recebeu cada documento (para marcar balanço novo)
recebido = {}
for doc, ano in (("DFP", ANO - 1), ("DFP", ANO), ("ITR", ANO)):
    for r in ler(f"{doc.lower()}_cia_aberta_{ano}.zip", f"{doc.lower()}_cia_aberta_{ano}.csv"):
        k = (r["CNPJ_CIA"], doc, r["DT_REFER"])
        if k not in recebido or int(r["VERSAO"]) <= recebido[k][0]:  # a primeira entrega é a que conta como notícia
            recebido[k] = (int(r["VERSAO"]), r["DT_RECEB"])

# ---------- 2. ações em circulação (última composição do capital) ----------
capital = {}
for zipname, membro in ((f"dfp_cia_aberta_{ANO-1}.zip", f"dfp_cia_aberta_composicao_capital_{ANO-1}.csv"),
                        (f"dfp_cia_aberta_{ANO}.zip", f"dfp_cia_aberta_composicao_capital_{ANO}.csv"),
                        (f"itr_cia_aberta_{ANO}.zip", f"itr_cia_aberta_composicao_capital_{ANO}.csv")):
    for r in ler(zipname, membro):
        k = (r["DT_REFER"], int(r["VERSAO"]))
        if r["CNPJ_CIA"] not in capital or k >= capital[r["CNPJ_CIA"]][0]:
            n = lambda c: float(r[c] or 0)
            capital[r["CNPJ_CIA"]] = (k, n("QT_ACAO_ORDIN_CAP_INTEGR") - n("QT_ACAO_ORDIN_TESOURO"),
                                      n("QT_ACAO_PREF_CAP_INTEGR") - n("QT_ACAO_PREF_TESOURO"))

# ---------- 3. cadastro: tickers e setor ----------
tickers = defaultdict(dict)  # cnpj -> {ticker: (tipo, composicao_unit)}
for r in ler(f"fca_cia_aberta_{ANO}.zip", f"fca_cia_aberta_valor_mobiliario_{ANO}.csv"):
    t, vm = r["Codigo_Negociacao"].strip().upper(), r["Valor_Mobiliario"]
    if r["Mercado"] != "Bolsa" or not re.fullmatch(r"[A-Z0-9]{4}\d{1,2}", t):
        continue
    tipo = "ON" if "Ordin" in vm else "PN" if "Prefer" in vm else "UNT" if vm == "Units" else None
    if tipo:
        tickers[r["CNPJ_Companhia"]][t] = (tipo, r["Composicao_BDR_Unit"])
# Cadastros da CVM com o código de negociação preenchido errado ("000000", "4030", "ADR"...)
APELIDOS = {"BCO BTG PACTUAL S.A.": ("BPAC11", "UNT"), "CIA SIDERURGICA NACIONAL": ("CSNA3", "ON"),
            "CSN MINERAÇÃO S.A.": ("CMIN3", "ON"), "MARFRIG GLOBAL FOODS S.A.": ("MBRF3", "ON")}
for r in ler(f"fca_cia_aberta_{ANO}.zip", f"fca_cia_aberta_valor_mobiliario_{ANO}.csv"):
    if r["Nome_Empresarial"] in APELIDOS and r["Mercado"] == "Bolsa":
        t, tipo = APELIDOS[r["Nome_Empresarial"]]
        tickers[r["CNPJ_Companhia"]].setdefault(t, (tipo, r["Composicao_BDR_Unit"] if tipo == "UNT" else ""))
setor_cvm = {}
for r in ler(f"fca_cia_aberta_{ANO}.zip", f"fca_cia_aberta_geral_{ANO}.csv"):
    setor_cvm[r["CNPJ_Companhia"]] = r["Setor_Atividade"].strip()

FIN = ("Bancos", "Intermediação Financeira", "Seguradoras e Corretoras", "Arrendamento Mercantil",
       "Securitização de Recebíveis", "Crédito Imobiliário", "Bolsas de Valores")
UTIL = ("Energia Elétrica", "Saneamento, Serv. Água e Gás")

# ---------- 4. números de cada companhia ----------
cias, sem_balanco = [], 0
for cnpj, tks in tickers.items():
    c = Cia(cnpj)
    if not c.ref or c.ref < f"{ANO}-03-31":
        sem_balanco += 1
        continue
    _, n_on, n_pn = capital.get(cnpj, (None, 0, 0))
    s = c.saldo
    # Para conferir a escala da quantidade de ações (algumas companhias informam em milhares):
    # ações implícitas no lucro por ação da DRE (lucro / LPA) sobre a quantidade informada.
    k_l = next((k for k in (c.achar(lambda cc, ds: cc.startswith("3.") and ds.startswith("atribuído") and "controlador" in ds and "não controlador" not in ds),
                             c.achar(lambda cc, ds: cc.startswith("3.") and cc.count(".") == 1 and "operações" not in ds and re.match(r"lucro(/| ou )prejuízo .*período", ds) is not None))
                if k and c.acumulado(k)), None)
    lpa = next((v for v in (c.acumulado(k) for k in c.contas("3.99.01.")) if v), None)
    l_ytd = c.acumulado(k_l) if k_l else None
    razao = (l_ytd / lpa) / (n_on + n_pn) if lpa and l_ytd and (n_on + n_pn) else None
    p_ebit = lambda cc, ds: cc == "3.05" and "antes do resultado financeiro" in ds
    nao_fin = c.achar(p_ebit) is not None  # plano de contas de empresa não financeira
    # lucro dos acionistas da controladora; o código muda entre planos, então vale a descrição
    k_ctrl = lambda cc, ds: cc.startswith("3.") and ds.startswith("atribuído") and "controlador" in ds and "não controlador" not in ds
    k_cons = lambda cc, ds: (cc.startswith("3.") and cc.count(".") == 1 and "operações" not in ds
                             and re.match(r"lucro(/| ou )prejuízo .*período", ds) is not None)
    # algumas companhias deixam a linha "atribuído à controladora" zerada: vale então o lucro consolidado
    k_lucro = k_ctrl if c.ttm(k_ctrl) else k_cons
    k_pl = c.achar(lambda cc, ds: cc.startswith("2.") and cc.count(".") == 1 and ds.startswith("patrimônio líquido"))
    k_min = c.achar(lambda cc, ds: k_pl and cc.startswith(k_pl + ".") and "não controladores" in ds)
    # proventos pagos em 12 meses (fluxo de caixa); na falta, os declarados (mutações do patrimônio e DVA)
    pagos = c.ttm(lambda cc, ds: cc.startswith("6.03."), soma=True)
    dmpl = lambda col: c.ttm(lambda cc, ds: cc.startswith("5.04.") and cc.endswith(col), soma=True)
    prov = dmpl("|PL")
    if prov is None and dmpl("|PLC") is not None:  # plano dos bancos: total consolidado menos minoritários
        prov = dmpl("|PLC") - (dmpl("|NC") or 0)
    proventos = max(-(pagos or 0), 0) or max(-(prov or 0), 0)
    if not proventos:  # reserva: remuneração de capitais próprios da DVA (JCP + dividendos)
        proventos = max(c.ttm(lambda cc, ds: cc.startswith("7."), soma=True) or 0, 0)

    da = c.ttm(lambda cc, ds: cc.startswith("DA|"), soma=True)  # depreciação e amortização em 12 meses
    # EBIT recorrente: resultado bruto - despesas com vendas - despesas gerais e administrativas.
    # Fica de fora o que a conta 3.05 inclui a mais: outras receitas/despesas operacionais e equivalência.
    k_ebit = lambda cc, ds: cc in ("3.03", "3.04.01", "3.04.02")
    tem_bruto = nao_fin and c.ttm("3.03") is not None
    cfo = c.ttm(lambda cc, ds: cc == "CFO|6.01") if nao_fin else None
    capex = c.ttm(lambda cc, ds: cc.startswith("CAPEX|"), soma=True) if nao_fin else None
    anos10 = list(range(ANO - 10, ANO))
    lucros10 = [c.anual(k_lucro, y) for y in anos10]  # os dez últimos exercícios fechados
    lucros5 = lucros10[-5:]
    p_pl = lambda cc, ds: cc.startswith("2.") and cc.count(".") == 1 and ds.startswith("patrimônio líquido")

    def cagr(conta):
        a, b = c.anual(conta, ANO - 6), c.anual(conta, ANO - 1)
        return (b / a) ** 0.2 - 1 if a and b and a > 0 and b > 0 else None

    nf = lambda v: v if nao_fin else None  # contas que só existem no plano das não financeiras
    cias.append({
        "cnpj": cnpj, "n": nomes.get(cnpj, ""), "ref": c.ref, "doc": c.doc, "base": c.kind, "cv": setor_cvm.get(cnpj, ""),
        "receb": recebido.get((cnpj, c.doc, c.ref), (0, ""))[1],
        # os cinco últimos exercícios fechados: receita, lucro e patrimônio (para os gráficos da ficha)
        "hist": {"anos": anos10, "receita": [c.anual("3.01", y) for y in anos10], "lucro": lucros10,
                 "pl": [c.saldo_anual(p_pl, y) for y in anos10],
                 # proventos pagos em cada exercício (fluxo de caixa); None quando não há demonstração do ano
                 "pagos": [(-(c.anual(lambda cc, ds: cc.startswith("6.03."), y, soma=True) or 0) if c.tem_dfp(y) else None) for y in anos10]},
        "nao_fin": nao_fin, "tickers": {t: list(v) for t, v in sorted(tks.items())},
        "n_on": n_on, "n_pn": n_pn, "razao_lpa": razao,
        "receita": c.ttm("3.01"), "bruto": nf(c.ttm("3.03")), "ebit": c.ttm(k_ebit, soma=True) if tem_bruto else None, "lucro": c.ttm(k_lucro),
        "receita_3m": c.tri("3.01"), "ebit_3m": c.tri(k_ebit, soma=True) if tem_bruto else None, "lucro_3m": c.tri(k_lucro),
        "deprec": nf(abs(da)) if da else None,
        "proventos": proventos, "ativo": s("1"), "pl_total": s(k_pl) if k_pl else None,
        "minor": (s(k_min) or 0) if k_min else 0,
        "ac": nf(s("1.01", "ativo circulante")), "pc": nf(s("2.01", "passivo circulante")),
        "caixa": nf((s("1.01.01") or 0) + (s("1.01.02") or 0)),
        "div_cp": nf(s("2.01.04", "empréstimos") or 0), "div_lp": nf(s("2.02.01", "empréstimos") or 0),
        "imob": nf(s("1.02.03", "imobilizado")), "pnc": nf(s("2.02", "passivo não circulante")),
        "cagrr": cagr("3.01"), "cagrl": cagr(k_lucro),
        "cfo": cfo, "capex": capex,
        "lucros5": lucros5,
    })

cias.sort(key=lambda r: r["n"])
json.dump({"fonte": "CVM (DFP, ITR e FCA)", "ano": ANO, "gerado": dt.date.today().isoformat(),
           "unidade": "reais; fluxos dos últimos 12 meses; saldos na data ref", "cias": cias},
          open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(len(cias), "companhias; sem balanço recente:", sem_balanco, file=sys.stderr)

# ---------- 5. banco histórico: acrescenta os balanços do ano corrente e do anterior ----------
import os
import subprocess
AQUI = os.path.dirname(os.path.abspath(__file__))
if "--base" in sys.argv and os.path.isdir(f"{AQUI}/base"):
    subprocess.run([sys.executable, f"{AQUI}/gerar_base.py", PASTA, f"{AQUI}/base", str(ANO - 1), str(ANO)], check=True)
    open(f"{AQUI}/base/.series_pendentes", "w").write("balanços novos: refazer as séries\n")
