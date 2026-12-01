/* Gráficos do Tesouro Direto para dentro de um texto (guias de julianocustodio.life).
 *
 * Uso: incluir este arquivo uma vez na página e marcar no HTML onde cada peça entra. O que estiver dentro da
 * marcação (imagem de reserva, texto) aparece até a peça carregar, e continua lá se ela não carregar.
 *
 *   <div data-td="grafico" data-tipo="ipca" data-venc="2045-05-15"
 *        data-de="2017-02-08" data-ate="2023-12-29"      período travado (história); sem os dois, fica vivo
 *        data-anos="5"                                    período vivo: os últimos N anos (padrão 5; "t" = tudo)
 *        data-medir="2019-11-04,2023-02-03"               intervalo já marcado ao abrir
 *        data-selic data-ipca>...reserva...</div>         linhas ligadas ao abrir
 *   <div data-td="tabela">...</div>                       os títulos à venda hoje, por tipo
 *   <span data-td="hoje" data-tipo="selic">...</span>     frase curta: prazos e taxas de hoje daquele tipo
 *
 * Dados: Tesouro Nacional e Banco Central, de github.com/Juliano-Custodio/dados-mercado (pasta tesouro-direto).
 * No site vêm de /dados/tesouro-direto/; fora dele, de data-td-base no <script> ou da pasta "dados/" ao lado.
 * Cada gráfico só busca os dados quando chega perto da tela.
 */
(() => {
  const eu = document.currentScript;
  const BASE = (eu && eu.dataset.tdBase) || (/(^|\.)julianocustodio\.life$/.test(location.hostname) ? "/dados/tesouro-direto/" : "dados/");
  const FERRAMENTA = (eu && eu.dataset.tdFerramenta) || "https://julianocustodio.life/ferramentas/central-do-tesouro-direto";
  const cache = new Map();
  const baixar = caminho => { if (!cache.has(caminho)) cache.set(caminho, fetch(BASE + caminho).then(r => { if (!r.ok) throw new Error(caminho + " " + r.status); return r.json(); })); return cache.get(caminho); };
  // a série de um título: primeiro o arquivo leve; se não existir, o arquivo do tipo inteiro
  const serieDe = (tipo, venc) => baixar(`titulos/${tipo}-${venc}.json`).catch(() => baixar(`${tipo}.json`).then(D => D[venc]));

  const nf = d => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fR = v => "R$ " + nf(2).format(v), fT = v => nf(2).format(v) + "%", fEixoR = v => nf(Math.abs(v) >= 100 ? 0 : 2).format(v);
  const dataBR = iso => iso.split("-").reverse().join("/"), MS = 864e5;
  const dia = iso => Math.round(Date.parse(iso + "T00:00:00Z") / MS), isoDe = n => new Date(n * MS).toISOString().slice(0, 10);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const sinal = v => (v > 0 ? "+" : "") + nf(2).format(v);

  const css = `
.tdg{--tdg-preco:#004031;--tdg-taxa:#c2410c;--tdg-ipca:#6d28d9;--tdg-tinta:#141414;--tdg-cinza:#585858;--tdg-linha:#00000014;--tdg-fundo:#f3f4f3;--tdg-papel:#fff;--tdg-sobe:#00805f;--tdg-desce:#b3261e;
  font-family:inherit;color:var(--tdg-tinta);background:var(--tdg-fundo);border-radius:18px;padding:18px;margin:22px 0;font-size:15px;line-height:1.45}
.tdg *{box-sizing:border-box}.tdg-cab{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline;justify-content:space-between}
.tdg-cab b{font-size:1.08em;color:var(--tdg-preco)}.tdg-selo{font-size:.72em;text-transform:uppercase;letter-spacing:.06em;font-weight:600;color:var(--tdg-cinza)}
.tdg-leg{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:.86em;color:var(--tdg-cinza);margin:8px 0 2px}
.tdg-leg span,.tdg-leg label{display:inline-flex;align-items:center;gap:6px}.tdg-leg label{color:var(--tdg-tinta);cursor:pointer}
.tdg-leg i{width:18px;height:3px;border-radius:2px;display:inline-block}.tdg-leg i.tr{height:0;border-top:3px dashed currentColor;background:none}.tdg-leg i.pt{border-top-style:dotted}
.tdg-leg input{width:15px;height:15px;accent-color:var(--tdg-preco)}
.tdg-box{position:relative}.tdg-box svg{width:100%;height:auto;display:block;touch-action:pan-y;cursor:crosshair;user-select:none;-webkit-user-select:none}
.tdg-dica{position:absolute;top:4px;transform:translateX(-50%);background:var(--tdg-papel);border:1px solid var(--tdg-linha);border-radius:10px;padding:6px 9px;font-size:.8em;pointer-events:none;box-shadow:0 4px 14px #0000001f;white-space:nowrap}
.tdg-dica div{display:flex;align-items:center;gap:6px}.tdg-dica i{width:12px;height:3px;border-radius:2px;display:inline-block}
.tdg-med{background:var(--tdg-papel);border-radius:12px;padding:10px 12px;margin-top:10px;font-size:.92em}
.tdg-med .cab{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline}.tdg-med button{margin-left:auto;font:inherit;font-size:.86em;border:1px solid var(--tdg-linha);background:var(--tdg-fundo);border-radius:999px;padding:2px 10px;cursor:pointer;color:inherit}
.tdg-itens{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-top:8px}
.tdg-item{border-left:4px solid var(--tdg-linha);padding-left:9px;display:grid;gap:1px;min-width:0}.tdg-item.p{border-left-color:var(--tdg-preco)}.tdg-item.t{border-left-color:var(--tdg-taxa)}
.tdg-item span{font-size:.72em;text-transform:uppercase;letter-spacing:.06em;font-weight:600;color:var(--tdg-cinza)}.tdg-item b{font-size:1.12em;font-weight:600;font-variant-numeric:tabular-nums}
.tdg-item b.sobe{color:var(--tdg-sobe)}.tdg-item b.desce{color:var(--tdg-desce)}.tdg-item small{font-size:.8em;color:var(--tdg-cinza)}
.tdg-pe{display:flex;flex-wrap:wrap;gap:4px 14px;justify-content:space-between;font-size:.8em;color:var(--tdg-cinza);margin-top:8px}.tdg-pe a{color:var(--tdg-preco);font-weight:600}
.tdg-tab{width:100%;border-collapse:collapse;font-size:.94em;background:var(--tdg-papel);border-radius:12px;overflow:hidden}
.tdg-tab th{font-size:.74em;text-transform:uppercase;letter-spacing:.06em;color:var(--tdg-cinza);text-align:left;padding:9px 10px;border-bottom:1px solid var(--tdg-linha)}
.tdg-tab td{padding:9px 10px;border-bottom:1px solid var(--tdg-linha);vertical-align:top}.tdg-tab tr:last-child td{border-bottom:0}
.tdg-tab td.n{font-variant-numeric:tabular-nums;white-space:nowrap}.tdg-tab a{color:var(--tdg-preco);font-weight:600;text-decoration:none}.tdg-tab a:hover{text-decoration:underline}
.tdg-rol{overflow-x:auto}.tdg-hoje{background:#e7efe9;border-radius:6px;padding:1px 6px;white-space:normal}
@media (max-width:600px){.tdg{padding:13px;border-radius:14px;margin:18px -4px}.tdg-tab th:nth-child(4),.tdg-tab td:nth-child(4){display:none}.tdg-tab{font-size:.86em}.tdg-tab th,.tdg-tab td{padding:8px 7px}.tdg-tab td.n{white-space:normal}}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);

  // ---------- Selic e IPCA ----------
  let MACRO = null;
  const macro = () => baixar("macro.json").then(m => (MACRO = m)).catch(() => null);
  const selicEm = iso => { const L = MACRO.selic; if (iso < L[0][0]) return null; let lo = 0, hi = L.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (L[m][0] <= iso) lo = m; else hi = m - 1; } return L[lo][1]; };
  const mesIdx = iso => (+iso.slice(0, 4) - +MACRO.ipca.m0.slice(0, 4)) * 12 + (+iso.slice(5, 7) - +MACRO.ipca.m0.slice(5, 7));
  const ipca12Em = iso => { const v = MACRO.ipca.v, i = Math.min(mesIdx(iso) - 1, v.length - 1); if (i < 11) return null; let f = 1; for (let k = i - 11; k <= i; k++) f *= 1 + v[k] / 100; return (f - 1) * 100; };
  const selicAcum = (a, b) => { let f = 0; const L = MACRO.selic; for (let i = 0; i < L.length; i++) { const ini = Math.max(dia(L[i][0]), a), fim = Math.min(i + 1 < L.length ? dia(L[i + 1][0]) : Infinity, b); if (fim > ini) f += Math.log(1 + L[i][1] / 100) * (fim - ini) / 365.25; } return (Math.exp(f) - 1) * 100; };
  const ipcaAcum = (A, B) => { const v = MACRO.ipca.v, i0 = mesIdx(A), i1 = Math.min(mesIdx(B), v.length); if (i1 <= i0 || i0 < 0) return null; let f = 1; for (let k = i0; k < i1; k++) f *= 1 + v[k] / 100; return (f - 1) * 100; };

  // ---------- escalas ----------
  const passoBom = bruto => { const p10 = Math.pow(10, Math.floor(Math.log10(bruto))); return [1, 2, 2.5, 5, 10].map(f => f * p10).find(p => p >= bruto); };
  const escala = (vals, n) => { let lo = Math.min(...vals), hi = Math.max(...vals); if (hi === lo) { hi += Math.abs(hi) * 0.01 || 0.1; lo -= Math.abs(lo) * 0.01 || 0.1; } const p = passoBom((hi - lo) / n); lo = Math.floor(lo / p) * p; hi = Math.ceil(hi / p) * p; const t = []; for (let v = lo; v <= hi + p / 1e6; v += p) t.push(+v.toFixed(8)); return { lo, hi, t }; };
  const escalaN = (vals, k) => { let mn = Math.min(...vals), mx = Math.max(...vals); if (mx === mn) { mx += 0.1; mn -= 0.1; } let p = passoBom((mx - mn) / (k - 1)), lo = Math.floor(mn / p) * p; for (let i = 0; i < 6 && lo + p * (k - 1) < mx - p / 1e6; i++) { p = passoBom(p * 1.01); lo = Math.floor(mn / p) * p; } const t = []; for (let i = 0; i < k; i++) t.push(+(lo + p * i).toFixed(8)); return { lo, hi: t[k - 1], t }; };

  const NOMES = { prefixado: "Prefixado", "prefixado-juros": "Prefixado com Juros Semestrais", ipca: "IPCA+", "ipca-juros": "IPCA+ com Juros Semestrais", selic: "Selic", renda: "RendA+", educa: "Educa+", "igpm-juros": "IGP-M+ com Juros Semestrais" };
  const UNID = {};  // todas as taxas são ao ano; no Tesouro Selic, o texto já diz "Selic + x%"

  // ---------- gráfico ----------
  function grafico(el) {
    const tipo = el.dataset.tipo, venc = el.dataset.venc, travado = !!(el.dataset.de && el.dataset.ate);
    const est = { selic: el.hasAttribute("data-selic"), ipca: el.hasAttribute("data-ipca"), a: null, b: null };
    Promise.all([serieDe(tipo, venc), macro()]).then(([S]) => {
      if (!S) return;
      const base = dia(S.d0), n0 = S.d.length;
      let a = 0, b = n0;
      if (travado) { const de = dia(el.dataset.de) - base, ate = dia(el.dataset.ate) - base; while (a < n0 - 1 && S.d[a] < de) a++; while (b > a + 2 && S.d[b - 1] > ate) b--; }
      else if (el.dataset.anos !== "t") { const corte = S.d[n0 - 1] - Math.round((+el.dataset.anos || 5) * 365.25); while (a < n0 - 1 && S.d[a] < corte) a++; }
      const dd = S.d.slice(a, b), tt = S.t.slice(a, b), pp = S.p.slice(a, b), n = dd.length, iso = i => isoDe(base + dd[i]);
      const perto = alvoIso => { const alvo = dia(alvoIso) - base; let m = 0; for (let i = 1; i < n; i++) if (Math.abs(dd[i] - alvo) < Math.abs(dd[m] - alvo)) m = i; return m; };
      if (el.dataset.medir) { const [x, y] = el.dataset.medir.split(","); est.a = perto(x); est.b = perto(y); }
      const g = {};
      const desenhar = () => {
        const estreito = el.clientWidth < 560, W = estreito ? 560 : 1000, H = estreito ? 380 : 400, fs = estreito ? 15 : 12, m = { t: estreito ? 16 : 30, r: estreito ? 58 : 70, b: 30, l: estreito ? 70 : 84 };
        const extras = [];
        if (MACRO && est.selic) extras.push({ rot: "Selic", cor: "var(--tdg-tinta)", traco: "7 4", vals: dd.map((_, i) => selicEm(iso(i))) });
        if (MACRO && est.ipca) extras.push({ rot: "IPCA em 12 meses", cor: "var(--tdg-ipca)", traco: "2 4", vals: dd.map((_, i) => ipca12Em(iso(i))) });
        const eP = escala(pp, 5), eT = escalaN(tt.concat(...extras.map(x => x.vals.filter(v => v !== null))), eP.t.length);
        const x0 = dd[0], x1 = dd[n - 1], X = d => m.l + (x1 === x0 ? 0 : (d - x0) / (x1 - x0)) * (W - m.l - m.r);
        const yP = v => m.t + (eP.hi - v) / (eP.hi - eP.lo) * (H - m.t - m.b), yT = v => m.t + (eT.hi - v) / (eT.hi - eT.lo) * (H - m.t - m.b);
        const pT = eT.t[1] - eT.t[0], inteiro = v => Math.abs(v - Math.round(v)) < 1e-9, casas = inteiro(pT) ? 0 : inteiro(pT * 10) ? 1 : 2;
        let s = "";
        eP.t.forEach((v, i) => { const y = yP(v); s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" style="stroke:var(--tdg-linha)"/><text x="${m.l - 8}" y="${y + 4}" text-anchor="end" font-size="${fs}" style="fill:var(--tdg-preco)">${fEixoR(v)}</text><text x="${W - m.r + 8}" y="${y + 4}" font-size="${fs}" style="fill:var(--tdg-taxa)">${nf(casas).format(eT.t[i])}%</text>`; });
        const anos = (x1 - x0) / 365.25, d0 = new Date((base + x0) * MS), d1 = new Date((base + x1) * MS), cada = anos > 14 ? 4 : anos > 7 ? 2 : 1, meses = anos <= 3.2, cadaMes = anos <= 1.2 ? (estreito ? 3 : 2) : anos <= 2 ? (estreito ? 6 : 3) : 6;
        for (let y = d0.getUTCFullYear(), mes = meses ? d0.getUTCMonth() + 1 : 0; ;) { if (meses) { mes++; if (mes > 11) { mes = 0; y++; } } else y++; const t = Date.UTC(y, mes, 1); if (t > +d1) break; if (!meses && y % cada) continue; if (meses && mes % cadaMes) continue; const xx = X(t / MS - base);
          s += `<text x="${xx}" y="${H - 8}" text-anchor="middle" font-size="${fs}" style="fill:var(--tdg-cinza)">${meses ? ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][mes] + "/" + String(y).slice(2) : y}</text>`; }
        const salto = Math.max(1, Math.ceil(n / 1100)), caminho = (vals, Y) => { let d = "", pen = false; for (let i = 0; i < n; i += salto) { if (vals[i] === null) { pen = false; continue; } d += (pen ? "L" : "M") + X(dd[i]).toFixed(1) + " " + Y(vals[i]).toFixed(1); pen = true; } if ((n - 1) % salto && vals[n - 1] !== null) d += "L" + X(dd[n - 1]).toFixed(1) + " " + Y(vals[n - 1]).toFixed(1); return d; };
        for (const x of extras) s += `<path d="${caminho(x.vals, yT)}" fill="none" style="stroke:${x.cor}" stroke-width="1.8" stroke-dasharray="${x.traco}"/>`;
        s += `<path d="${caminho(tt, yT)}" fill="none" style="stroke:var(--tdg-taxa)" stroke-width="2" stroke-linejoin="round"/><path d="${caminho(pp, yP)}" fill="none" style="stroke:var(--tdg-preco)" stroke-width="2.4" stroke-linejoin="round"/>`;
        if (!estreito) s += `<text x="${m.l - 8}" y="12" text-anchor="end" font-size="11.5" font-weight="600" style="fill:var(--tdg-preco)">Preço (R$)</text><text x="${W - m.r + 8}" y="12" font-size="11.5" font-weight="600" style="fill:var(--tdg-taxa)">Taxa</text>`;
        Object.assign(g, { W, H, m, x0, x1, extras });
        const nome = `Tesouro ${NOMES[tipo] || tipo} ${venc.slice(0, 4)}`;
        const vivo = travado ? `período de ${dataBR(iso(0))} a ${dataBR(iso(n - 1))}` : `atualizado até ${dataBR(iso(n - 1))}`;
        el.classList.add("tdg");
        el.innerHTML = `<div class="tdg-cab"><b>${esc(nome)}</b><span class="tdg-selo">${travado ? "período fixo" : "ao vivo"} · ${vivo}</span></div>` +
          `<div class="tdg-leg"><span><i style="background:var(--tdg-preco)"></i>Preço (esquerda)</span><span><i style="background:var(--tdg-taxa)"></i>Taxa (direita)</span>` +
          (MACRO ? `<label><input type="checkbox" data-x="selic"${est.selic ? " checked" : ""}><i class="tr" style="color:var(--tdg-tinta)"></i>Selic</label><label><input type="checkbox" data-x="ipca"${est.ipca ? " checked" : ""}><i class="tr pt" style="color:var(--tdg-ipca)"></i>IPCA em 12 meses</label>` : "") + `</div>` +
          `<div class="tdg-box"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Preço e taxa do ${esc(nome)}, ${vivo}">${s}<rect class="fx" y="${m.t}" height="${H - m.t - m.b}" width="0" style="fill:#00c796;opacity:.16" visibility="hidden"/><line class="pa" y1="${m.t}" y2="${H - m.b}" style="stroke:var(--tdg-tinta)" stroke-width="1.5" visibility="hidden"/><line class="pb" y1="${m.t}" y2="${H - m.b}" style="stroke:var(--tdg-tinta)" stroke-width="1.5" visibility="hidden"/><line class="cur" y1="${m.t}" y2="${H - m.b}" style="stroke:var(--tdg-tinta);opacity:.35" visibility="hidden"/><rect x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/></svg><div class="tdg-dica" hidden></div></div>` +
          `<div class="tdg-med"></div><div class="tdg-pe"><span>Fonte: Tesouro Nacional e Banco Central.</span><a href="${FERRAMENTA}#${tipo}-${venc}-t">Abrir na Central do Tesouro Direto</a></div>`;
        medir();
      };
      const xDe = i => g.m.l + (g.x1 === g.x0 ? 0 : (dd[i] - g.x0) / (g.x1 - g.x0)) * (g.W - g.m.l - g.m.r);
      const idxDe = clientX => { const svg = el.querySelector("svg"), c = svg.getBoundingClientRect(), px = (clientX - c.left) / c.width * g.W, alvo = g.x0 + Math.max(0, Math.min(1, (px - g.m.l) / (g.W - g.m.l - g.m.r))) * (g.x1 - g.x0); let lo = 0, hi = n - 1; while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (dd[mid] < alvo) lo = mid; else hi = mid; } return alvo - dd[lo] < dd[hi] - alvo ? lo : hi; };
      const medir = () => {
        const svg = el.querySelector("svg"), box = el.querySelector(".tdg-med"), ln = (c, i) => { const l = svg.querySelector(c); if (i === null) l.setAttribute("visibility", "hidden"); else { l.setAttribute("x1", xDe(i)); l.setAttribute("x2", xDe(i)); l.setAttribute("visibility", "visible"); } };
        ln(".pa", est.a); ln(".pb", est.b); const fx = svg.querySelector(".fx");
        if (est.a === null || est.b === null || est.a === est.b) { fx.setAttribute("visibility", "hidden"); box.innerHTML = est.a === null ? `<span style="color:var(--tdg-cinza)">Para medir um intervalo, <b>arraste</b> sobre o gráfico ou toque em dois pontos.</span>` : `<span style="color:var(--tdg-cinza)">Primeiro ponto em <b>${dataBR(iso(est.a))}</b>. Toque no segundo.</span>`; return; }
        const i = Math.min(est.a, est.b), j = Math.max(est.a, est.b), dias = dd[j] - dd[i], anos = dias / 365.25, vp = (pp[j] / pp[i] - 1) * 100, dt = tt[j] - tt[i], cls = v => v > 0 ? "sobe" : v < 0 ? "desce" : "";
        fx.setAttribute("x", xDe(i)); fx.setAttribute("width", xDe(j) - xDe(i)); fx.setAttribute("visibility", "visible");
        let h = `<div class="cab"><b>De ${dataBR(iso(i))} a ${dataBR(iso(j))}</b><span style="color:var(--tdg-cinza)">${dias < 60 ? dias + " dias" : anos < 1 ? Math.round(dias / 30.44) + " meses" : nf(1).format(anos) + " anos"}</span><button type="button" data-limpar>Limpar</button></div><div class="tdg-itens">` +
          `<div class="tdg-item p"><span>Preço</span><b class="${cls(vp)}">${sinal(vp)}%</b><small>de ${fR(pp[i])} para ${fR(pp[j])}</small></div>` +
          `<div class="tdg-item t"><span>Taxa</span><b class="${cls(dt)}">${sinal(dt)} p.p.</b><small>de ${fT(tt[i])} para ${fT(tt[j])}</small></div>`;
        if (MACRO) { const sa = selicAcum(base + dd[i], base + dd[j]), ia = ipcaAcum(iso(i), iso(j)), sA = selicEm(iso(i)), sB = selicEm(iso(j));
          h += `<div class="tdg-item"><span>Selic</span><b>≈ ${sinal(sa)}%</b><small>acumulada${sA !== null && sB !== null ? " · a taxa foi de " + fT(sA) + " para " + fT(sB) : ""}</small></div>` + (ia !== null ? `<div class="tdg-item"><span>IPCA</span><b>${sinal(ia)}%</b><small>acumulado no intervalo</small></div>` : ""); }
        box.innerHTML = h + `</div>`;
      };
      let arr = null;
      el.addEventListener("pointerdown", e => { if (!e.target.closest("svg") || (e.pointerType === "mouse" && e.button)) return; arr = { x: e.clientX, i: idxDe(e.clientX), moveu: false }; });
      el.addEventListener("pointermove", e => { const svg = e.target.closest && e.target.closest("svg");
        if (arr && Math.abs(e.clientX - arr.x) > 6) { arr.moveu = true; est.a = arr.i; est.b = idxDe(e.clientX); medir(); }
        if (!svg) return; const i = idxDe(e.clientX), xx = xDe(i), cur = svg.querySelector(".cur"), dica = el.querySelector(".tdg-dica"); cur.setAttribute("x1", xx); cur.setAttribute("x2", xx); cur.setAttribute("visibility", "visible");
        dica.innerHTML = `<b>${dataBR(iso(i))}</b><div><i style="background:var(--tdg-preco)"></i>Preço: <b>${fR(pp[i])}</b></div><div><i style="background:var(--tdg-taxa)"></i>Taxa: <b>${fT(tt[i])}</b></div>` + g.extras.map(x => x.vals[i] === null ? "" : `<div><i style="background:${x.cor}"></i>${x.rot}: <b>${fT(x.vals[i])}</b></div>`).join("");
        dica.hidden = false; dica.style.left = Math.min(Math.max(xx / g.W * 100, 16), 84) + "%"; });
      const soltar = () => { if (!arr) return; if (!arr.moveu) { if (est.a === null || est.b !== null) { est.a = arr.i; est.b = null; } else est.b = arr.i; medir(); } arr = null; };
      el.addEventListener("pointerup", soltar); el.addEventListener("pointercancel", () => { arr = null; });
      el.addEventListener("pointerleave", () => { const c = el.querySelector(".cur"), d = el.querySelector(".tdg-dica"); if (c) c.setAttribute("visibility", "hidden"); if (d) d.hidden = true; });
      el.addEventListener("click", e => { if (e.target.closest("[data-limpar]")) { est.a = est.b = null; medir(); } });
      el.addEventListener("change", e => { const c = e.target.closest("[data-x]"); if (!c) return; est[c.dataset.x] = c.checked; desenhar(); });
      let larg = el.clientWidth < 560; addEventListener("resize", () => { const agora = el.clientWidth < 560; if (agora !== larg) { larg = agora; desenhar(); } });
      desenhar();
    }).catch(e => console.error("grafico-tesouro:", e));
  }

  // ---------- os títulos à venda hoje ----------
  const faixa = (lista, f) => { const v = lista.map(f), mn = Math.min(...v), mx = Math.max(...v); return mn === mx ? [mn] : [mn, mx]; };
  const resumoHoje = t => { const v = t.tit.filter(x => x.st === "venda"); if (!v.length) return null; const anos = faixa(v, x => +x.v.slice(0, 4)), tx = faixa(v, x => x.taxa), pre = t.idx === "pré" ? "" : t.idx === "Selic" ? "Selic + " : t.idx + " + ";
    return { n: v.length, prazos: anos.join(" a "), taxas: pre + tx.map(x => nf(2).format(x)).join("% a ") + "%" }; };
  function tabela(el) {
    baixar("indice.json").then(I => {
      el.classList.add("tdg");
      el.innerHTML = `<div class="tdg-cab"><b>Os títulos à venda hoje</b><span class="tdg-selo">ao vivo · atualizado até ${dataBR(I.ate)}</span></div><div class="tdg-rol"><table class="tdg-tab"><thead><tr><th>Título</th><th>Vencimentos à venda</th><th>Taxa de compra</th><th>Como devolve</th></tr></thead><tbody>` +
        I.tipos.map(t => { const r = resumoHoje(t); if (!r) return ""; const dev = /juros/.test(t.k) ? "Juros a cada seis meses" : t.k === "renda" ? "Renda mensal por 20 anos" : t.k === "educa" ? "Renda mensal por 5 anos" : "Tudo no vencimento";
          return `<tr><td><a href="${FERRAMENTA}#${t.k}">Tesouro ${esc(NOMES[t.k] || t.n)}</a></td><td class="n">${r.n === 1 ? r.prazos : r.n + ", de " + r.prazos}</td><td class="n">${r.taxas}</td><td>${dev}</td></tr>`; }).join("") +
        `</tbody></table></div><div class="tdg-pe"><span>Fonte: Tesouro Nacional. Taxas ao ano, mudam todo dia útil. O Tesouro Reserva não tem taxa diária e fica fora desta tabela.</span><a href="${FERRAMENTA}">Abrir a Central do Tesouro Direto</a></div>`;
    }).catch(e => console.error("grafico-tesouro:", e));
  }
  function hoje(el) {
    baixar("indice.json").then(I => { const t = I.tipos.find(x => x.k === el.dataset.tipo), r = t && resumoHoje(t); if (!r) return;
      el.classList.add("tdg-hoje"); el.textContent = `Em ${dataBR(I.ate)}: ${r.n} ${r.n === 1 ? "vencimento" : "vencimentos"} à venda, ${r.n === 1 ? "em" : "de"} ${r.prazos}, pagando ${r.taxas} ${UNID[t.k] || "ao ano"}.`; }).catch(() => {});
  }

  const MONTAR = { grafico, tabela, hoje };
  function iniciar() {
    const peças = [...document.querySelectorAll("[data-td]")].filter(e => !e.dataset.tdOk && MONTAR[e.dataset.td]);
    const montar = e => { if (e.dataset.tdOk) return; e.dataset.tdOk = "1"; MONTAR[e.dataset.td](e); };
    if (!("IntersectionObserver" in window)) { peças.forEach(montar); return; }
    const obs = new IntersectionObserver(es => es.forEach(x => { if (x.isIntersecting) { obs.unobserve(x.target); montar(x.target); } }), { rootMargin: "500px 0px" });
    peças.forEach(e => obs.observe(e));
  }
  window.GraficoTesouro = { iniciar };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
