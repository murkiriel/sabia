# Qualidade: o que o Sabiá cobre, quanto acerta e quanto erra

Medido em 2027-01-02, salvo onde há outra data. Escrito à mão: os números envelhecem a cada geração. Os tamanhos e as
contagens do dia estão no [`catalogo.json`](../catalogo.json).

Há dois conjuntos de números aqui: a **geração publicada** (2026-12-08-ce43353d, mapa de 2026-12-07) e o **código atual**
(ensaio dos 27 estados em 2026-12-28, que não foi publicado; é o que a geração seguinte usa).

## Idade do dado

| Dado | De quando |
|---|---|
| Ruas, bairros, lugares, rodovias | OpenStreetMap do dia da geração; a geração é refeita a cada 29 dias |
| Comércio (Overture), hospitais (CNES), postos (ANP), nomes (GeoNames, Wikidata) | a versão mais nova no dia da geração |
| Número das casas e CEPs | CNEFE do Censo 2022: não muda |
| Escolas | Censo Escolar 2025 |

## Cobertura por estado

Todos os 5.571 municípios do IBGE. "com número" é a parte das ruas do mapa que tem número de casa (do CNEFE). Geração
publicada, mapa de 2026-12-07:

| Estado | Ruas | com número | Bairros e povoados | Comércios e serviços | Download |
|---|---:|---:|---:|---:|---:|
| AC | 6.602 | 70% | 2.194 | 5.783 | 1,5 MB |
| AL | 19.334 | 58% | 3.248 | 15.168 | 3,7 MB |
| AM | 19.881 | 61% | 9.130 | 24.964 | 5,5 MB |
| AP | 3.597 | 64% | 1.267 | 7.292 | 1,3 MB |
| BA | 101.225 | 63% | 40.406 | 89.376 | 21,3 MB |
| CE | 44.084 | 66% | 13.639 | 67.051 | 11,7 MB |
| DF | 15.424 | 0% | 989 | 29.856 | 2,6 MB |
| ES | 33.244 | 62% | 8.424 | 42.590 | 8,0 MB |
| GO | 74.929 | 37% | 5.008 | 57.494 | 11,6 MB |
| MA | 38.518 | 67% | 12.784 | 36.734 | 7,9 MB |
| MG | 206.127 | 71% | 32.556 | 196.612 | 47,4 MB |
| MS | 24.164 | 70% | 3.117 | 39.637 | 7,3 MB |
| MT | 34.057 | 60% | 5.747 | 43.533 | 8,5 MB |
| PA | 38.463 | 63% | 9.080 | 44.957 | 9,1 MB |
| PB | 30.974 | 64% | 9.474 | 28.470 | 6,5 MB |
| PE | 65.220 | 66% | 10.091 | 54.493 | 12,5 MB |
| PI | 22.095 | 60% | 10.438 | 28.915 | 5,8 MB |
| PR | 96.743 | 73% | 7.011 | 169.112 | 26,1 MB |
| RJ | 95.147 | 67% | 5.432 | 151.719 | 21,8 MB |
| RN | 28.871 | 72% | 2.343 | 28.436 | 5,9 MB |
| RO | 11.991 | 68% | 1.153 | 17.384 | 3,6 MB |
| RR | 3.787 | 67% | 2.359 | 7.372 | 1,5 MB |
| RS | 99.560 | 68% | 13.835 | 194.665 | 30,3 MB |
| SC | 93.164 | 63% | 8.965 | 138.346 | 22,2 MB |
| SE | 19.796 | 58% | 3.809 | 15.289 | 3,7 MB |
| SP | 371.280 | 69% | 27.501 | 574.259 | 87,6 MB |
| TO | 16.803 | 49% | 2.166 | 12.074 | 3,5 MB |

No Distrito Federal o endereço é por quadra e lote, não por rua e número ([`DECISOES.md`](DECISOES.md), D19). CEPs na
busca entram na geração seguinte (a publicada não os tem).

## Quanto acerta

**Buscas de conferência.** 437 buscas escritas à mão, 10 ou mais por estado, com o resultado esperado. Nos pacotes do
ensaio de 2026-12-28: 437 certas, e o certo vem quase sempre em primeiro (MRR 0,992, a média de 1 dividido pela posição).
São escolhidas por nós e servem de trava: não são uma amostra do que as pessoas digitam.

**Nomes sorteados, com e sem erro de digitação.** 800 nomes sorteados dos pacotes dos 27 estados (200 cidades, 200
ruas, 200 bairros, 200 lugares), buscados com a busca de referência. "Achou" é o nome entre os 10 primeiros. As duas
colunas usam os mesmos pacotes: a de 2026-12-28 é a busca de antes, a de 2027-01-02 tem a troca de uma palavra só
([`CONSUMO.md`](CONSUMO.md), passo 7).

| O que foi digitado | 2026-12-28 | 2027-01-02 |
|---|---:|---:|
| O nome certo | 800 de 800 | 800 de 800 (794 em primeiro) |
| Com um erro (1.573 buscas) | 87,9% | 95,8% |
| letra apagada | 74,7% | 90,3% |
| letra a mais | 96,6% | 99,4% |
| duas letras trocadas de lugar | 92,2% | 98,4% |
| tecla vizinha | 90,6% | 96,9% |
| letra de mesmo som | 85,3% | 93,9% |

Das 1.573 buscas com erro, a busca de 2026-12-28 falhava em 190, e 145 dessas não traziam nada. A causa, contada nas
190: em 100, a palavra errada existe no pacote (ou é começo de uma) e por isso não é trocada; em 70 foi trocada por
outra; em 13 tinha menos de 4 letras; em 7 não havia palavra parecida para a troca. A de 2027-01-02 falha em 66: das 145
que não traziam nada, 124 passam a achar o certo, 2 passam a mostrar outra coisa e 19 continuam sem nada. A troca só
roda quando nada se achou: nessas buscas, em Python num computador, acrescenta 6 ms na metade delas e até 0,7 s na pior
(medido sem o aparelho). Nenhuma busca que já respondia mudou.

**Endereço escrito por inteiro** ("rua, número - bairro, cidade"), achado a até 1 km do endereço do CNEFE, em
2026-12-28: com as regras de busca da geração publicada, 20,5% em Goiás (600 sorteados) e 17% em São Paulo (120); com o
código atual, 69,2% e 78%. Parte do ganho depende de quem consome seguir as regras novas
([`CONSUMO.md`](CONSUMO.md)): só com os pacotes novos, sem elas, ficam em 53,9% e 70%.

### Endereço de cadastro, inteiro

Como vem num cadastro, num recibo ou numa mensagem: "RUA X, 100, LOJA 2, CENTRO, ANÁPOLIS - GO". São 1.296 endereços
sorteados, 48 por estado, dos postos da ANP e das unidades de saúde do CNES, escritos por quem os cadastrou, contra a
coordenada do próprio cadastro. Medido em 2027-01-02 nos pacotes publicados, com a busca da geração publicada e com a
atual ([`DECISOES.md`](DECISOES.md), D27 e D28). As distâncias são as do primeiro resultado:

| Tipo | Sem resposta | A até 300 m | A até 1 km |
|---|---:|---:|---:|
| Posto com complemento (324) | 94,1% → 23,8% | 3,7% → 42,0% | 5,2% → 61,7% |
| Posto sem complemento (324) | 60,5% → 18,2% | 30,2% → 52,5% | 35,8% → 68,2% |
| Saúde, com número (324) | 46,6% → 13,9% | 34,0% → 50,0% | 43,5% → 67,6% |
| Saúde, "S/N" (324) | 100,0% → 32,7% | 0,0% → 33,3% | 0,0% → 48,5% |
| **Todos (1.296)** | **75,3% → 22,1%** | **17,0% → 44,4%** | **21,1% → 61,5%** |

O cadastro também erra (o ponto na sede da cidade, o endereço antigo), então uma parte do que aparece longe está certa: a
tabela serve para comparar as duas buscas, não como taxa de acerto. Dos 287 que seguem sem resposta, 267 são de uma rua
que o pacote não tem naquela cidade com aquele nome. Para repetir:
`python scripts/measure_addresses.py --dbs PASTA --raw PASTA`.

O que isso custa: nada nas buscas que já respondiam. Nas outras, que antes desistiam, a média em Python num computador vai
de 0,17 para 0,23 s, e a pior, de 2,4 para cerca de 3,5 s (o aparelho não foi medido).

### Endereço sem a cidade

Os mesmos endereços digitados à mão, sem vírgula e sem a cidade ("rua x 100 centro"), com a posição de quem procura.
"Antes" é a busca com o endereço inteiro (D28) e "depois", a com o que está perto primeiro
([`DECISOES.md`](DECISOES.md), D29), medidas em 2027-01-02 nos mesmos pacotes:

| De onde se procura | Sem resposta | O primeiro a até 1 km | O primeiro a mais de 30 km |
|---|---:|---:|---:|
| A 3 km, com o bairro "Centro" (397) | 69 → 69 | 217 → 264 | 71 → 18 |
| A 3 km, com outro bairro (877) | 269 → 237 | 446 → 476 | 32 → 25 |
| De outra cidade do estado, a mais de 50 km (1.241) | 639 → 634 | 345 → 338 | 180 → 192 |

Na busca da geração publicada, 65% dos endereços digitados assim a 3 km dali ficavam sem resposta. Sem o bairro ("rua x
100", 320), o primeiro a até 1 km vai de 56% para 61%.

Com uma cidade de outro estado no fim, a rua de mesmo nome perto de quem procura não serve, e a resposta certa é
nenhuma: uma cidade grande, 3 de 319 respondem (3 antes); uma cidade sorteada, 14 de 318 (8 antes).

### Endereço como nos cadastros

"Rua X, s/n", "Qd12 Lt5", "Q. 12, L. 5", "Quadra 12-A". Medido em 2027-01-02, nos mesmos pacotes, antes e depois de a
busca ler essas formas ([`CONSUMO.md`](CONSUMO.md), passo 7).

| O que foi digitado | Antes | Depois |
|---|---:|---:|
| "rua, s/n - bairro, cidade - UF": a rua em primeiro (100 ruas em GO, SP, BA, PE e CE) | 0 | 98 a 100 |
| GO, 30 ruas com quadra: "Quadra 12, S/N", "Qd12 Lt5", "Q. 12, L. 5", "Lote 5-A"...: no ponto da quadra | 0 ou 1 | 30 |
| GO, 40 quadras com letra: "12-A", "12 A lote 5": no ponto da quadra | 0 ou 1 | 39 |
| GO, 500 endereços com quadra e lote, com a localidade: até 100 m do endereço | 67,6% | 69,8% |

Nenhuma das buscas de conferência nem das 2.373 com os nomes sorteados mudou. Das 1.000 buscas de quadra e lote em
Goiás, 3 mudaram, e das 710 das formas acima, 16: todas de outra rua ("Rua 12-A" para quem pediu a "Rua 12, lote 5-A")
para a pedida. Fica de fora: num "Lt 5/6" ou "n 50" o número que sobra continua valendo como o da casa.

## Quanto erra a posição

**Número da casa.** Medido com a regra atual, em endereços do CNEFE que a montagem não viu, o que mede o número
interpolado ([`ENDERECOS.md`](ENDERECOS.md)): o primeiro resultado tem o número a até 100 m em 32% (AM, BA, GO) a 63%
(PR) das buscas; um ponto com o número a mais de 100 m de qualquer endereço de mesmo nome e número aparece em 3,8 a
12,3%. O resto é rua sem o número. Goiás e o Norte têm o pior resultado: endereço por quadra e lote, sem número.

**Quadra e lote em Goiás** (2027-01-02, [`ENDERECOS.md`](ENDERECOS.md#a-quadra-em-goiás-2027-01-02)): com o ponto da
quadra, o endereço sem número fica a até 100 m em 68% das buscas, contra 32% sem ele; a mediana, dos que dão numa rua,
cai de 132 para 29 m. O endereço medido entra na conta da quadra dele; e o lote não é posicionado.

**CEP de rua** (código atual, [`CEP.md`](CEP.md)): mediana de 64 m e 9 em cada 10 a até 355 m, contra o
OpenStreetMap; 143 m e 652 m contra CNES e ANP.

**A fonte dos números.** O CNEFE também erra. Um estudo da UFMG, sem relação com este projeto, comparou o CNEFE com o
cadastro da prefeitura de Belo Horizonte: 90,0% dos endereços pareados, mediana de 9,84 m, 9 em cada 10 a até 35,59 m e
2,80% a mais de 100 m ([geocoding-quality-analysis](https://github.com/mcatrinque/geocoding-quality-analysis), lido em
2027-01-02).

## O que pesa no pacote

Medido em 2027-01-02 com os pacotes do código atual: quanto o download (zstd 19) encolhe sem cada parte, em MB. Serve
para quem monta o próprio pacote e quer cortar o que não usa. As partes não somam o total: sobram os nomes, os tipos e a
estrutura do banco.

| Parte | Para que serve | DF | SE | GO | SP |
|---|---|---:|---:|---:|---:|
| **Pacote inteiro** | | **4,09** | **4,11** | **13,78** | **109,09** |
| Índice de texto (`item_text`) | a busca pelo nome | 1,08 | 1,02 | 3,87 | 31,52 |
| Número das casas (`house_number`) | "Rua X, 123" | 0,54 | 1,17 | 2,41 | 30,92 |
| Traçado das ruas (`street_line`) | "que rua é esta?" e desenhar a rua | 0,46 | 0,61 | 2,70 | 16,00 |
| Comércios e serviços (os registros) | achar posto, hospital, loja | 0,78 | 0,45 | 1,62 | 16,05 |
| CEPs (`postal_code`) | busca por CEP | 0,38 | 0,10 | 0,76 | 4,99 |
| Dicionário de palavras (`vocab`) | corrigir erro de digitação | 0,26 | 0,21 | 0,49 | 2,84 |
| Índice por quadrado (`item_cell`) | o que há perto de um ponto | 0,12 | 0,13 | 0,33 | 2,45 |
| Polígonos de bairro | saber em que bairro se está | 0,01 | 0,04 | 0,39 | 0,85 |

## Alternativas

Comparação por leitura das páginas de cada projeto em 2027-01-02. Nada foi instalado nem executado, então não há medida
de acerto entre eles.

| Projeto | Como se usa sem internet | Dado do Brasil | Onde ele faz mais que o Sabiá |
|---|---|---|---|
| **Sabiá** | um arquivo SQLite por estado, lido pelo SQLite do aparelho | 379 MB o país (publicado; 437 MB no ensaio do código atual) | |
| [Nominatim](https://nominatim.org) | servidor PostgreSQL; exportação para SQLite em teste | importação própria; [na Alemanha](https://nominatim.org/2023/12/13/sqlite-search.html), 30 GB em SQLite | busca estruturada, endereço de um ponto |
| [Photon](https://github.com/komoot/photon) | servidor Java | [dump do Brasil](https://download1.graphhopper.com/public/south-america/brazil/): 729 MB | tolerância a erro, busca enquanto se digita |
| [Pelias](https://github.com/pelias/pelias) | vários serviços e Elasticsearch | importação própria | autocompletar, endereço de um ponto |
| [Organic Maps](https://organicmaps.app) | dentro do aplicativo dele | 23 arquivos, 1,97 GB (mapa, busca e rotas juntos) | erro de digitação, mapa e rota |
| [gridpin](https://github.com/gridpin/gridpin) | um arquivo por país, biblioteca própria | endereços 677 MB, lugares 543 MB, CEP 22,5 MB | erro de digitação, endereço de um ponto, versões assinadas |

O que o Sabiá não faz: dar o endereço completo de um ponto (só a rua mais perto), posicionar o lote fora do
Distrito Federal (em Goiás o ponto é o da quadra), e entender texto livre fora das regras de [`CONSUMO.md`](CONSUMO.md).
