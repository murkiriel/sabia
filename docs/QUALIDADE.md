# Qualidade: o que o Sabiá cobre, quanto acerta e quanto erra

A tabela por estado é refeita a cada geração. O resto foi medido à mão, na data dita em cada parte; onde não há data, em
2027-01-02. Os tamanhos e as contagens de todos os pacotes estão no [`catalogo.json`](../catalogo.json).

## Idade do dado

| Dado | De quando |
|---|---|
| Ruas, bairros, lugares, rodovias | OpenStreetMap do dia da geração; a geração é refeita a cada 29 dias |
| Comércio (Overture), hospitais (CNES), postos (ANP), nomes (GeoNames, Wikidata) | a versão mais nova no dia da geração |
| Número das casas e CEPs | CNEFE do Censo 2022: não muda |
| Escolas | Censo Escolar 2025 |

## Cobertura por estado

Todos os 5.571 municípios do IBGE. "com número" é a parte das ruas do mapa que tem número de casa (do CNEFE).

<!-- cobertura:start -->
Geração 2027-01-02-5148bb3f, mapa de 2027-01-01:

| Estado | Ruas | com número | Bairros e povoados | Comércios e serviços | CEPs | Download |
|---|---:|---:|---:|---:|---:|---:|
| AC | 6.602 | 81% | 2.194 | 6.251 | 3.070 | 1,6 MB |
| AL | 19.351 | 71% | 3.266 | 18.382 | 8.653 | 4,2 MB |
| AM | 19.875 | 77% | 9.198 | 30.087 | 10.309 | 5,6 MB |
| AP | 3.598 | 78% | 1.267 | 7.857 | 2.215 | 1,4 MB |
| BA | 101.481 | 74% | 40.479 | 102.784 | 48.294 | 23,9 MB |
| CE | 44.351 | 79% | 13.688 | 77.921 | 24.552 | 13,5 MB |
| DF | 37.459 | 56% | 989 | 32.197 | 26.730 | 4,1 MB |
| ES | 33.246 | 77% | 8.415 | 46.789 | 23.835 | 9,1 MB |
| GO | 74.969 | 48% | 5.055 | 66.724 | 48.539 | 15,2 MB |
| MA | 38.603 | 80% | 12.785 | 39.676 | 11.023 | 9,0 MB |
| MG | 206.375 | 83% | 32.735 | 223.995 | 106.029 | 51,9 MB |
| MS | 24.177 | 81% | 3.117 | 43.495 | 12.072 | 7,9 MB |
| MT | 34.174 | 72% | 5.773 | 47.856 | 17.605 | 9,8 MB |
| PA | 38.559 | 75% | 9.106 | 55.859 | 16.315 | 10,5 MB |
| PB | 31.123 | 77% | 9.521 | 34.001 | 11.778 | 7,3 MB |
| PE | 65.344 | 77% | 10.488 | 63.838 | 33.974 | 14,2 MB |
| PI | 22.140 | 68% | 10.478 | 31.122 | 7.690 | 6,1 MB |
| PR | 96.917 | 83% | 7.086 | 188.951 | 52.939 | 29,8 MB |
| RJ | 95.347 | 80% | 5.572 | 169.854 | 77.921 | 26,4 MB |
| RN | 28.926 | 82% | 2.384 | 33.098 | 12.486 | 6,7 MB |
| RO | 12.161 | 80% | 1.155 | 18.840 | 9.093 | 3,9 MB |
| RR | 3.787 | 75% | 2.359 | 7.822 | 2.366 | 1,5 MB |
| RS | 99.725 | 81% | 13.908 | 212.163 | 49.725 | 33,9 MB |
| SC | 93.353 | 72% | 8.970 | 153.387 | 41.270 | 24,9 MB |
| SE | 19.808 | 71% | 3.814 | 17.510 | 6.016 | 4,1 MB |
| SP | 371.539 | 81% | 27.685 | 657.872 | 280.790 | 106,9 MB |
| TO | 16.848 | 55% | 2.188 | 13.125 | 6.438 | 3,3 MB |
| **Estados** | 1.639.838 | 77% | 253.675 | 2.401.456 | 951.727 | 436,6 MB |
<!-- cobertura:end -->

No Distrito Federal o endereço é por quadra e lote, não por rua e número: lá, "com número" são os lotes de cada quadra
([`DECISOES.md`](DECISOES.md), D19).

## Quanto acerta

**Buscas de conferência.** 437 buscas escritas à mão, 10 ou mais por estado, com o resultado esperado. Nos pacotes da
geração 2027-01-02-5148bb3f: 437 certas, e o certo vem quase sempre em primeiro (MRR 0,992, a média de 1 dividido pela posição).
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
2026-12-28: com os pacotes e a busca da geração 2026-12-08, 20,5% em Goiás (600 sorteados) e 17% em São Paulo (120); com
os daquele dia, 69,2% e 78%. Parte do ganho depende de quem consome seguir as regras novas
([`CONSUMO.md`](CONSUMO.md)): só com os pacotes novos, sem elas, ficam em 53,9% e 70%.

### Endereço de cadastro, inteiro

Como vem num cadastro, num recibo ou numa mensagem: "RUA X, 100, LOJA 2, CENTRO, ANÁPOLIS - GO". São 1.296 endereços
sorteados, 48 por estado, dos postos da ANP e das unidades de saúde do CNES, escritos por quem os cadastrou, contra a
coordenada do próprio cadastro. Medido em 2027-01-02 nos pacotes da geração 2026-12-08, com a busca dela e com a da
geração 2027-01-02 ([`DECISOES.md`](DECISOES.md), D27 e D28). As distâncias são as do primeiro resultado:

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

Na busca da geração 2026-12-08, 65% dos endereços digitados assim a 3 km dali ficavam sem resposta. Sem o bairro ("rua x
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

**CEP de rua** ([`CEP.md`](CEP.md)): mediana de 64 m e 9 em cada 10 a até 355 m, contra o
OpenStreetMap; 143 m e 652 m contra CNES e ANP.

**A fonte dos números.** O CNEFE também erra. Um estudo da UFMG, sem relação com este projeto, comparou o CNEFE com o
cadastro da prefeitura de Belo Horizonte: 90,0% dos endereços pareados, mediana de 9,84 m, 9 em cada 10 a até 35,59 m e
2,80% a mais de 100 m ([geocoding-quality-analysis](https://github.com/mcatrinque/geocoding-quality-analysis), lido em
2027-01-02).

## O que pesa no pacote

Medido em 2027-01-02 nos pacotes da geração 2027-01-02-5148bb3f: quanto o download (zstd 19) encolhe sem cada parte, em MB,
com o banco refeito (`VACUUM`), e por isso o total difere um pouco do publicado. Serve para quem monta o próprio pacote e
quer cortar o que não usa. As partes não somam o total: sobram os nomes, os tipos e a estrutura do banco.

| Parte | Para que serve | DF | SE | GO | SP |
|---|---|---:|---:|---:|---:|
| **Pacote inteiro** | | **4,16** | **4,17** | **15,36** | **108,27** |
| Índice de texto (`item_text`) | a busca pelo nome | 1,10 | 1,00 | 3,76 | 31,18 |
| Número das casas (`house_number`) | "Rua X, 123" | 0,54 | 1,21 | 2,68 | 29,51 |
| Traçado das ruas (`street_line`) | "que rua é esta?" e desenhar a rua | 0,44 | 0,63 | 2,96 | 14,20 |
| Comércios e serviços (os registros) | achar posto, hospital, loja | 0,78 | 0,42 | 1,75 | 15,85 |
| CEPs (`postal_code`) | busca por CEP | 0,38 | 0,10 | 0,68 | 4,86 |
| Dicionário de palavras (`vocab`) | corrigir erro de digitação | 0,22 | 0,21 | 0,39 | 2,59 |
| Índice por quadrado (`item_cell`) | o que há perto de um ponto | 0,14 | 0,10 | 0,27 | 3,05 |
| Pontos das quadras (`street_block`, só Goiás) | pôr a quadra no lugar certo da rua | — | — | 1,20 | — |
| Polígonos de bairro | saber em que bairro se está | 0,01 | 0,03 | 0,29 | 0,78 |

## Alternativas

Comparação por leitura das páginas de cada projeto em 2027-01-02. Nada foi instalado nem executado, então não há medida
de acerto entre eles.

| Projeto | Como se usa sem internet | Dado do Brasil | Onde ele faz mais que o Sabiá |
|---|---|---|---|
| **Sabiá** | um arquivo SQLite por estado, lido pelo SQLite do aparelho | 437 MB o país | |
| [Nominatim](https://nominatim.org) | servidor PostgreSQL; exportação para SQLite em teste | importação própria; [na Alemanha](https://nominatim.org/2023/12/13/sqlite-search.html), 30 GB em SQLite | busca estruturada, endereço de um ponto |
| [Photon](https://github.com/komoot/photon) | servidor Java | [dump do Brasil](https://download1.graphhopper.com/public/south-america/brazil/): 729 MB | tolerância a erro, busca enquanto se digita |
| [Pelias](https://github.com/pelias/pelias) | vários serviços e Elasticsearch | importação própria | autocompletar, endereço de um ponto |
| [Organic Maps](https://organicmaps.app) | dentro do aplicativo dele | 23 arquivos, 1,97 GB (mapa, busca e rotas juntos) | erro de digitação, mapa e rota |
| [gridpin](https://github.com/gridpin/gridpin) | um arquivo por país, biblioteca própria | endereços 677 MB, lugares 543 MB, CEP 22,5 MB | erro de digitação, endereço de um ponto, versões assinadas |

O que o Sabiá não faz: dar o endereço completo de um ponto (só a rua mais perto), posicionar o lote fora do
Distrito Federal (em Goiás o ponto é o da quadra), e entender texto livre fora das regras de [`CONSUMO.md`](CONSUMO.md).
