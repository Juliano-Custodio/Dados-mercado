# Para o site: como ler os dados deste repositório

**Por quê.** Hoje a página de O Fundamentalista no site lê uma cópia dos dados feita no dia da publicação
(`/dados/o-fundamentalista/`). Os dados novos saem todo dia, mas não chegam ao site: em 30/11 o site mostrava
cotações de 23/11. A partir de agora os dados ficam num repositório público que se atualiza sozinho:
`https://github.com/Juliano-Custodio/dados-mercado`.

**O pedido, em uma frase:** fazer `/dados/...` do site apontar para esse repositório, com cache de uma hora,
e apagar as cópias que estão dentro do site.

## 1. No `next.config`

```js
async rewrites() {
  return [{
    source: "/dados/:caminho*",
    destination: "https://raw.githubusercontent.com/Juliano-Custodio/dados-mercado/main/:caminho*",
  }];
},
async headers() {
  return [{
    source: "/dados/:caminho*",
    headers: [{ key: "Cache-Control", value: "public, s-maxage=3600, stale-while-revalidate=86400" }],
  }];
},
```

Se preferir uma rota (`app/dados/[...caminho]/route.ts`) com `fetch(url, { next: { revalidate: 3600 } })`,
serve do mesmo jeito. O importante: o visitante recebe do nosso domínio, e o site consulta o GitHub no máximo
uma vez por hora.

## 2. Apagar do site as cópias em `public/dados/o-fundamentalista/`

Com a cópia lá, o arquivo local tem prioridade sobre o `rewrite` e a página continua velha.

## 3. Caminhos

| Ferramenta | A página pede | Vem de (no repositório) |
|---|---|---|
| O Fundamentalista | `/dados/o-fundamentalista/dados.json`, `/dados/o-fundamentalista/base/grupos.json`, `/dados/o-fundamentalista/base/series/0.json` a `9.json` | `o-fundamentalista/` (mesmos nomes de hoje) |
| Central do Tesouro Direto (nova) | `/dados/tesouro-direto/indice.json`, `macro.json` e um arquivo por tipo (`prefixado.json`, `ipca-juros.json`...) | `tesouro-direto/` |
| Fundos Imobiliários | `/dados/fundos-imobiliarios/dados.json`, `fichas/0.json` a `9.json` e `relatorios.json` (resumos dos relatórios gerenciais e fatos relevantes, guia Relatórios da ficha) | `fundos-imobiliarios/` |

A página do Tesouro está neste repositório, em `paginas/central-do-tesouro-direto.html`. Ela já sabe onde buscar: quando roda em `julianocustodio.life`, lê de `/dados/tesouro-direto/`; fora do site, lê da pasta `dados/` ao lado. **Não é preciso trocar nenhum caminho dentro do arquivo.** Endereço sugerido: `/ferramentas/central-do-tesouro-direto`, ao lado de O Fundamentalista. Testada em 30/11/2026 contra os dados que o site já serve: os 8 tipos de título abrem, sem erro, no computador e no celular.

## 4. Como conferir que funcionou

- Abrir `https://julianocustodio.life/dados/o-fundamentalista/dados.json`: o campo `"cotacao"` deve ser o
  último pregão (num dia útil, o de ontem).
- Na página, a faixa "Dados oficiais" mostra a mesma data.
- No Tesouro, a faixa "Dados oficiais" mostra "preços e taxas até" o último dia útil.

## 5. O que não muda

As páginas (HTML) continuam sendo entregues como hoje. Só os dados mudam de lugar.

## 6. Gráficos do Tesouro dentro dos textos (guias), desde 01/12/2026

Os guias do blog usam peças que leem os dados daqui e se atualizam sozinhas. É um arquivo só, sem dependência:
`componentes/grafico-tesouro.js`. Incluir uma vez na página do guia e manter no texto as marcações abaixo.

| Marcação | O que vira |
|---|---|
| `<div data-td="grafico" data-tipo="ipca" data-venc="2045-05-15" data-anos="5">` | Gráfico de preço e taxa, vivo, dos últimos 5 anos (`data-anos="t"` = tudo) |
| o mesmo, com `data-de="2017-02-08" data-ate="2023-12-29"` | Gráfico com o período travado, para um caso histórico citado no texto |
| `data-medir="2019-11-04,2023-02-03"`, `data-selic`, `data-ipca` | Intervalo já marcado e linhas ligadas ao abrir |
| `<div data-td="tabela">` | Os títulos à venda hoje, por tipo |
| `<span data-td="hoje" data-tipo="selic">` | Frase com os prazos e as taxas de hoje daquele tipo |

- **De onde lê:** em `julianocustodio.life`, de `/dados/tesouro-direto/` (a mesma rota da Central). Precisa passar também a subpasta `titulos/`, que tem um arquivo leve por vencimento (`titulos/ipca-2045-05-15.json`, cerca de 40 KB). Se a subpasta não passar, a peça usa o arquivo do tipo inteiro, mais pesado.
- **Reserva:** o que estiver dentro da marcação (uma imagem, um texto) aparece até a peça carregar e continua lá se ela não carregar. É também o que o Google, as IAs e a newsletter enxergam.
- **Carrega só quando chega perto da tela,** então não pesa na abertura da página.
- **Texto novo na página depois de aberta:** chamar `GraficoTesouro.iniciar()`.
- **Estilo:** as classes começam com `tdg-` e as cores são variáveis `--tdg-*`, para ajustar à identidade do site sem mexer no arquivo.


## 7. Fundos Imobiliários: ficha em cinco guias (07/12/2026)

A página está em `paginas/fundos-imobiliarios.html` e, como a do Tesouro, já sabe onde buscar os dados (no site, `/dados/fundos-imobiliarios/`). A ficha do fundo passou a ter cinco guias: Indicadores, Relatórios, Gráficos, Portfólio e Rendimentos. A guia Relatórios lê o arquivo novo `fundos-imobiliarios/relatorios.json`; se ele não passar pela rota, a guia avisa que não carregou e o resto da página funciona normalmente. O endereço guarda a guia aberta (`#v=ficha&f=HGLG11&p=rel`). Para conferir: abrir a ficha do HGLG11 e clicar em Relatórios; deve aparecer o resumo do relatório gerencial de outubro de 2026.
