# dados-mercado

Dados públicos de mercado, prontos para as ferramentas de [julianocustodio.life](https://julianocustodio.life).
Atualizados sozinhos: O Fundamentalista pelo agendador do GitHub (aba Actions); o Tesouro Direto por uma rotina diária do Claude. Não há nada pessoal aqui: só dados oficiais e os
scripts que os baixam.

| Pasta | O que tem | Fonte | Quando atualiza |
|---|---|---|---|
| `o-fundamentalista/` | `dados.json` (indicadores de cada ação), `base/series/` e `base/grupos.json` (histórico), e o banco em `base/` (cotações diárias e balanços desde 2010) | CVM (DFP, ITR, FCA, FRE) e B3 (COTAHIST) | Cotações: terça a sábado, 6h43. Balanços: segunda, 6h17 |
| `tesouro-direto/` | `indice.json` e um arquivo por tipo de título (preço e taxa por dia desde 2004), mais `macro.json` (Selic e IPCA) | Tesouro Nacional (Tesouro Transparente) e Banco Central (SGS) | Terça a sábado, 7h23 (por uma rotina do Claude: o site do Tesouro recusa as máquinas do GitHub) |

Horários de Brasília. Antes de gravar, `conferir.py` verifica os arquivos; se a fonte vier incompleta ou o
formato mudar, o fluxo falha sem gravar nada e o GitHub avisa o dono por e-mail.

Rodar à mão: aba **Actions**, escolher o fluxo, **Run workflow**.

Os dados são informativos e não constituem recomendação de investimento.

`componentes/grafico-tesouro.js` é a peça que desenha gráficos e quadros do Tesouro dentro dos textos do blog, lendo os dados daqui. Como usar: `PARA-O-SITE.md`, seção 6.
