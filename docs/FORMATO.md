# Formato dos pacotes

Cada pacote é um banco **SQLite** compactado em **zstd** (nível 19, com o tamanho original e o checksum no cabeçalho
do quadro). Descompacte uma vez, na instalação, e abra o `.sqlite` no lugar, só leitura. O banco usa só o que o
SQLite do Android tem desde o 3.22 (Android 10): **FTS4**, sem FTS5 e sem R-Tree, em modo rollback (não WAL).

A versão do formato está em `meta.format_version` e no `catalogo.json` (`format_version`). Quem consome **recusa uma
versão maior** que a que conhece. A versão sobe quando muda algo que um leitor antigo não entenderia (tabela ou
coluna renomeada ou removida, valor que muda de significado); tabelas e colunas novas não sobem a versão.

## Coordenadas

- **Sistema:** WGS84 (EPSG:4326), em graus. As fontes do IBGE (malha, localidades, CNEFE) vêm em SIRGAS 2000 e entram
  sem conversão: a diferença para o WGS84 é de centímetros, abaixo da precisão do pacote (~1 m).
- **No banco:** sempre **latitude primeiro**, como inteiros, graus × 100.000 (5 casas): as colunas `lat` e `lng`, e
  os blobs (`street_line.coords`, `house_number.rungs`, `district.polygon`) em pares `lat, lng`. Divida por 100.000
  para ter os graus: `lat = -1668634` é −16,68634.
- **No `catalogo.json`:** o `bbox` de cada pacote é `[lat_min, lon_min, lat_max, lon_max]`, em graus, também com a
  **latitude primeiro**, ao contrário do GeoJSON e do cabeçalho do PMTiles (`[lon_min, lat_min, lon_max, lat_max]`).
  É o retângulo dos polígonos dos municípios do estado (na base, do Brasil), arredondado para fora em 2 casas; o do
  ES vai até −29,29 de longitude por causa da Ilha da Trindade. A ordem é a mesma nos catálogos dos outros geradores
  do mesmo molde e foi mantida de propósito ([DECISOES.md](DECISOES.md), D13).

## Banco do estado (`sabia-<UF>.sqlite`)

| Tabela | Colunas | O que é |
|---|---|---|
| `meta` | `key`, `value` | `format_version`, `build_id`, `uf`, `osm_timestamp`, `attribution` |
| `municipality` | `id`, `name`, `lat`, `lng` | Os municípios do estado: `id` é o código do IBGE (7 dígitos), o ponto é a sede |
| `district` | `id`, `municipality`, `name`, `kind`, `lat`, `lng`, `polygon` | Os bairros. `kind`: `suburb`, `quarter`, `neighbourhood`, `admin_level=10`, `admin_level=9`. `polygon` NULL: bairro conhecido só por um ponto, do mapa ou do Censo (`neighbourhood`) |
| `item` | `id`, `cls`, `kind`, `name`, `municipality`, `district`, `lat`, `lng`, `cell`, `rank` | Os registros (abaixo), do mais importante ao menos |
| `item_text` | `name`, `area` (FTS4, `docid` = `item.id`) | O índice de busca |
| `street_line` | `item`, `cell`, `coords` | O traçado das ruas, para "que rua é esta?" |
| `word_form` | `word`, `form`, `rule` | Abreviações, formas e números (regras de busca) |
| `category` | `word`, `kinds` | Palavras e frases de categoria: "posto" → `amenity=fuel`; "posto de saude" → `amenity=clinic,...` |
| `brand` | `word`, `kinds` | Marcas: "ipiranga" → `amenity=fuel` (a palavra fica no texto). Pacote anterior: sem a tabela |
| `house_number` | `street`, `rungs` | O número das casas pelo CNEFE do IBGE: a escada de números de cada rua (veja abaixo). Pacote anterior: sem a tabela |
| `street_block` | `street`, `blocks` | Só em Goiás: onde fica cada quadra na rua, pelo CNEFE (veja abaixo). Pacote anterior e de outro estado: sem a tabela |
| `postal_code` | `cep`, `kind`, `municipality`, `district`, `street`, `name`, `place`, `lat`, `lng`, `radius` | De que rua, bairro ou cidade é cada CEP do estado, e onde fica (veja abaixo). Pacote anterior: sem a tabela |
| `vocab` | `word`, `n` | As palavras do índice (`item_text`, nome e área) só de letras, com 3 letras ou mais, e em quantos registros cada uma aparece: o dicionário da correção de erros de digitação ([`CONSUMO.md`](CONSUMO.md)). Pacote anterior: sem a tabela |
| `item_source` | `item`, `source` | A origem dos registros cuja posição não foi conferida no mapa: `anp` (posto que só a ANP tem). Só os marcados; o registro que não está aqui veio do mapa. Pacote anterior: sem a tabela |

Índices comuns: `item_cell` em `item(cell)` e `street_line_cell` em `street_line(cell)`.

### `item`

| `cls` | `kind` | O que é |
|---|---|---|
| `place` | `municipality` | O município, com o nome oficial do IBGE, na sede |
| `place` | `place=<valor>` | Lugar com nome do OpenStreetMap: `city`, `town`, `village`, `hamlet`, `suburb`, `neighbourhood`, `quarter`, `locality`, `isolated_dwelling`, `farm`, `island`, `islet` |
| `place` | `ibge=<categoria>` | Localidade da Base de Localidades do IBGE (2022) que o OpenStreetMap não tem com o mesmo nome a até 3 km no mesmo município: `povoado`, `vila`, `lugarejo`, `nucleo_urbano`, `nucleo_rural`, `agrovila`, `indigena`, `quilombola`, `regiao_administrativa`, `distrito_estadual`; `localidade` para as outras (e para uma categoria nova do IBGE). As sedes municipais não entram: são o `municipality` |
| `street` | `highway=<valor>` | Uma rua: os trechos de mesmo nome no mesmo município que se tocam ou têm as pontas a menos de 60 m. O `kind` é o do trecho mais importante; o ponto, o meio do trecho mais central |
| `street` | `address=block` | Só no DF: a quadra, o conjunto ou o bloco que o OpenStreetMap não tem ("SQS 111 Bloco D", "QR 425 Conjunto 1"), do Censo 2022, no ponto da porta mais central, sem traçado; os lotes são a escada de `house_number` |
| `road` | `road` | Uma rodovia num município: `name` é a sigla (`BR-153`, `GO-060`) |
| `poi` | `<chave>=<valor>` | Ponto de interesse: `amenity=fuel`, `shop=tyres`, `tourism=hotel`, `natural=waterfall`, `aeroway=aerodrome`, `barrier=toll_booth`... Os de viagem (posto, hospital, clínica, polícia, farmácia, recarga, borracharia, oficina, pedágio, áreas de descanso) entram também sem nome: `name` é a marca (`brand`) ou vazio |
| `poi` | `amenity=police` (PRF) | Unidade da Polícia Rodoviária Federal (ANTT) que o OpenStreetMap não tem: `name` é "PRF - Polícia Rodoviária Federal, BR-060 km 182" |
| `poi` | `overture=<categoria>` | Lugar de comércio ou serviço da Overture Maps sem `kind` equivalente do OpenStreetMap que a busca use: `overture=clothing_store`, `overture=beauty_salon`, `overture=dental_clinic`... (a categoria da Overture, em inglês). Os que têm equivalente (posto, farmácia, hotel, restaurante, oficina, borracharia, banco, escola, igreja...) entram com o `kind` do OpenStreetMap |
| `poi` | `highway=milestone` | Marco de km de rodovia. Das federais, gerado ao longo do SNV do DNIT: `name` é "BR-060 km 120". O km é o do SNV (recomeça em cada estado); em trechos concedidos com numeração antiga, a placa da estrada pode estar a alguns km. Das estaduais de São Paulo e de Goiás, "SP-330 km 50", no lugar da placa ou, em Goiás, onde o Censo confirma a malha do estado; o km que nada confirma não está no pacote (D17) |
| `poi` | `aeroway=aerodrome` (ANAC) | Aeródromo público ou privado da ANAC que o OpenStreetMap não tem: "Aeródromo Fazenda Boa Vista (SWXX)", com o código OACI no fim |
| `poi` | `natural=*`, `tourism=*`, `leisure=park`, `boundary=national_park` (GeoNames, Wikidata) | Cachoeira, caverna, praia, pico, fonte, parque, mirante ou atração turística do GeoNames ou do Wikidata que o pacote não tinha |
| `poi` | `amenity=fuel` (ANP) | Posto em operação da ANP que o pacote não tinha: "Posto Ipiranga", "Posto Petrobras" (bandeira Vibra), "Posto Shell" (Raízen) ou a razão social. Um posto do OpenStreetMap sem nome a até 100 m de um da ANP fica com o nome dele. O que só a ANP tem está em `item_source` com `anp`: o ponto é o declarado à ANP, sem um posto no mapa que o confirme |
| `poi` | `amenity=school` (INEP) | Escola ativa do cadastro do INEP que o pacote não tinha, com o nome arrumado: "EMEF Professora Sandra Regina Siviero", "Escola Municipal Sol Nascente". Uma escola do pacote que só dizia o tipo ("Escola Municipal") fica com o nome dela. As palavras da rede que faltam no nome estão no índice: "escola municipal sol nascente" acha a "EMEF Sol Nascente" |
| `poi` | `amenity=hospital` (CNES) | Hospital, UPA ou pronto-socorro aberto 24 horas do CNES que o OpenStreetMap não tem: `name` é o nome fantasia do cadastro em caixa de título ("Hospital Municipal de Itaberaí") |

- Os registros de outras fontes que não o OpenStreetMap usam o `kind` do OpenStreetMap equivalente quando há um
  (a PRF é `amenity=police`; o CNES, `amenity=hospital`; um posto da Overture, `amenity=fuel`): as palavras de categoria e os ícones valem para eles sem mudar nada em quem consome.
- `municipality`: código do IBGE do município do registro; `district`: o `district.id` do bairro, ou NULL.
- `rank`: a importância do registro, de 0 a 255 (pacote anterior: sem a coluna, leia como 0). Com população (a tag
  `population` do lugar no OpenStreetMap; o município, a da sede), `ln(população) / ln(1,1)`, como no Organic Maps:
  1.000 habitantes dão 72, 100 mil 121, 1,5 milhão 149. Sem população, um valor fixo na mesma escala: lugar pelo tipo
  (cidade 110, município 75, vila 60, bairro 55...), rua pela classe da via (primária 55, residencial 20), rodovia 60,
  ponto de interesse pelo quanto serve de referência (aeroporto e rodoviária 60, hospital e shopping 55, posto 30,
  marco de km 10, os outros 20; os da Overture 8 abaixo do mesmo tipo do mapa, e 12 os de categoria só dela). A
  tabela inteira está em `gerador/sabia/ranks.py`. **Os ids seguem a importância** (o maior `rank` tem o menor `id`;
  no empate, a ordem da geração): o FTS devolve em ordem de `docid`, e o `LIMIT` de uma busca curta fica com os mais
  importantes. Na base, o mesmo (municípios e rodovias federais).
- `lat`, `lng`: inteiros, graus × 100.000 (5 casas, ~1 m), WGS84 ([Coordenadas](#coordenadas)).
- `cell`: o quadrado do mapa no zoom 13 (o tile dos mapas na web, ~4 a 5 km de lado no Brasil), como um número:
  `x × 8192 + y`, com `x = floor((lng + 180) / 360 × 8192)` e
  `y = floor((1 − asinh(tan(lat em radianos)) / π) / 2 × 8192)`. "Mais perto" e "que rua é esta?" olham os 9
  quadrados em volta do ponto: `(x + dx) × 8192 + (y + dy)`, com `dx` e `dy` de −1 a 1.

### `item_text`

FTS4 sem conteúdo (`content=""`), tokenizador `simple`, prefixos de 2 e 3 letras (`prefix="2,3"`). O texto já vem
**dobrado**: sem acento, minúsculo, pontuação virando espaço ("Avenida T-63" → `avenida t 63`).

- `name`: o nome dobrado (e os nomes alternativos, quando há, até 5: os do OpenStreetMap, `alt_name`, `short_name`,
  `old_name`, `official_name`, `loc_name`, `name:pt`, `reg_name` e `nickname`, de todos os trechos de uma rua, "eixao"
  acha o Eixo Rodoviário; os do mesmo lugar repetido que virou um registro; e os do GeoNames e do Wikidata,
  "bonfim" acha Silvânia; o nome mostrado continua o de `item.name`), com cada número também na outra forma logo
  depois ("Rua 14" → `rua 14 quatorze catorze`; "Rua Quatorze" → `rua quatorze 14`). O que não é de uma palavra só
  ganha o algarismo no fim dele: "Rua Vinte e Cinco de Março" → `rua vinte 20 e cinco 5 25 de marco`; "Praça João
  XXIII" → `praca joao xxiii 23`; "Rua Primeiro de Maio" → `rua primeiro 1 de maio` (`sabia/numerals.py`).
- `area`: o município e o bairro, dobrados (`goiania setor oeste`). Quando os endereços do Censo dão ao registro outro
  bairro que o do mapa, o nome dele vem depois (`goiania setor oeste vila sao jose`): `item.district` é o do mapa, e a
  busca acha pelos dois.

Como a tabela não guarda o texto, leia o nome em `item.name` (`JOIN item ON item.id = item_text.docid`).

### `street_line`

Cada trecho de rua com nome (e cada trecho sem nome de uma rodovia), simplificado a 10 m e cortado em pedaços de até
2 km. `item` é o `item.id` da rua (ou da rodovia); `cell` é o quadrado do meio do pedaço; `coords` são int32
little-endian, `lat, lng, lat, lng...` × 100.000. Para achar a rua de um ponto: os pedaços dos 9 quadrados em volta,
a distância do ponto até cada segmento, o menor.

### `house_number`

Uma linha por rua que tem número no CNEFE do Censo 2022 (IBGE). `street` é o `item.id` da rua (a chave da tabela, o
próprio rowid); `rungs` são int32 little-endian de 5 em 5: `lado, pedaço, número, lat, lng` (lado 0 par, 1 ímpar;
lat e lng × 100.000), em ordem de lado, pedaço e número. Cada pedaço é um trecho da rua onde os números seguem
juntos: dois números seguidos a mais de 300 m abrem outro pedaço (a mesma "Rua 1" em dois bairros), e também um número
entre os dois que o CNEFE põe em outro lugar da cidade, no mesmo nome. Para achar
"Rua X, 123": a rua como hoje e, no lado do número (123 é ímpar), o pedaço cujos degraus o cercam; a posição se
interpola entre os dois degraus pelo número. Fora de todos os pedaços, a rua. Degrau a cada 20 números; como o
gerador escolhe a rua de cada endereço e o erro medido: [ENDERECOS.md](ENDERECOS.md).

### `street_block`

A tabela só existe no pacote que tem quadras, o de Goiás. Uma linha por rua em que o CNEFE tem quadras; `street` é o `item.id` da rua. `blocks` guarda as
quadras uma depois da outra, cada uma assim: 1 byte com o tamanho do nome; o nome em ASCII (`12`, `12a`, `a3`: sem
acento, minúsculo, sem espaço e sem zero à esquerda); e o ponto, `lat` e `lng` em int32 little-endian × 100.000. O ponto
é a mediana dos endereços daquela quadra naquela rua. O lote não está no pacote. Como a quadra é escolhida e o erro
medido: [ENDERECOS.md](ENDERECOS.md).

### `postal_code`

Uma linha por CEP do estado (um CEP é de um estado só), pelo CNEFE do Censo 2022 e pelo OpenStreetMap. `cep` é o
número de 8 dígitos sem os zeros da frente (01310-100 é 1310100), a chave da tabela. `kind`: 0 uma rua, 1 só o bairro, 2
a cidade toda (o CEP geral: o ponto é a sede). A rua é `street` (um `item.id`) ou, se o mapa não a tem, o texto em
`name`; o bairro, `district` ou o texto em `place`. `radius`, em metros, cobre 90% dos endereços do CEP em volta do
ponto. As colunas uma a uma, a consulta e o que mostrar em cada caso: [`CEP.md`](CEP.md).

### `district.polygon`

Os anéis do polígono (externos e buracos), simplificados a 10 m. Cada anel é int32 little-endian: o número de
vértices `n` e depois `n` pares `lat, lng` × 100.000, sem repetir o primeiro vértice no fim. Dentro ou fora pela
regra par-ímpar sobre todos os anéis.

### `word_form` e `category`

Tudo dobrado. Ver as regras de uso em [`CONSUMO.md`](CONSUMO.md).

| `rule` | Exemplo | O que vale |
|---|---|---|
| `abbr` | `dr` → `doutor` | Nos dois sentidos |
| `form` | `rodoviaria` → `rodoviario` | A outra forma da mesma palavra |
| `number` | `14` → `quatorze` | Número e número por extenso (o índice já tem os dois), só a palavra inteira; também o ordinal (`1a` → `primeira`), nos dois sentidos, e o romano digitado (`xv` → `15`) |
| `drop_prefix` | `cidade de` → (vazio) | Expressão que pode ser ignorada no começo da busca |

`category.kinds`: os `kind` da palavra, separados por vírgula (`oficina` → `shop=car_repair,shop=motorcycle_repair`).

## Base nacional (`sabia-base.sqlite`)

| Tabela | O que é |
|---|---|
| `meta` | Como no estado, com `uf` = `base` |
| `municipality` | `id`, `name`, `uf`, `lat`, `lng`: todos os municípios do país |
| `item` | Os municípios (`cls` `place`, `kind` `municipality`) e as rodovias federais (`cls` `road`, um registro por sigla, no município do trecho mais central), com `rank` e em ordem de importância como no estado |
| `item_text` | Como no estado; `area` é o nome do estado e a sigla (`goias go`) |
| `vocab` | Como no estado |
| `road_state` | `item`, `uf`: os estados de cada rodovia federal |
| `postal_area` | `prefix`, `municipality`: o município de cada começo de CEP (os 5 primeiros dígitos, como número), para dizer que estado baixar ([`CEP.md`](CEP.md)). Pacote anterior: sem a tabela |
| `word_form`, `category`, `brand` | Como no estado |

Com a base, "Pirenópolis" é achada sem nenhum estado instalado, e a UF diz qual pacote baixar.

## `catalogo.json`

```
schema             versão deste formato de catálogo (1)
format_version     versão do formato dos bancos (meta.format_version): recuse uma maior que a que você conhece
build_id           a geração: data + 8 primeiros do md5 do extrato (ex.: 2026-10-05-93a54bc6), também o nome da release
built_at           quando foi gerada (UTC)
generator_commit   commit do gerador que produziu a geração
osm                data (timestamp), md5 e endereço (url) do extrato do OpenStreetMap usado
release_url        onde baixar os arquivos desta geração
attribution        crédito obrigatório dos dados
base               a base nacional (campos abaixo; counts: municipality, road, postal_area)
states             {UF: pacote}, um por estado
contract           o mesmo catálogo no contrato comum aos quatro geradores (v1): ver CATALOGO.md#sabia
  name             nome do estado (só em states)
  file             nome do arquivo na release (.sqlite.zst)
  bytes            tamanho do arquivo compactado
  sha256           para conferir o download
  bytes_db         tamanho do banco descompactado (o espaço no aparelho)
  bbox             [lat mín, lon mín, lat máx, lon máx] dos municípios do estado (na base, o Brasil), arredondado
                   para fora; use para escolher o que baixar. Latitude primeiro, ao contrário do GeoJSON; graus
                   WGS84, como as coordenadas dos bancos (inteiros × 100.000, lat e lng): "Coordenadas", acima
  counts           registros por classe (place, street, road, poi), bairros (district), pedaços de traçado
                   (street_line), municípios, o total (items), as ruas com número das casas (house_number), os
                   degraus da escada de números delas (house_number_rungs) e os CEPs (postal_code); na base, só
                   municipality, road e os começos de CEP (postal_area)
```

No `bbox` a latitude vem primeiro (no DF, `[-16.05, -48.29, -15.5, -47.3]`): não passe direto para uma biblioteca de
GeoJSON. A ordem fica assim no formato 1 ([`DECISOES.md`](DECISOES.md), D13).

## Tamanhos

<!-- tamanhos:start -->
Geração 2027-01-02-5148bb3f (banco aberto, o espaço no aparelho, e compactado, o download):

| Pacote | Registros | Banco | Compactado (zstd 19) |
|---|---:|---:|---:|
| Base (5.571 municípios, 171 rodovias federais) | 5.742 | 1,6 MB | 0,5 MB |
| Amapá (AP), o menor | 12.762 | 5,1 MB | 1,4 MB |
| Distrito Federal (DF) | 70.780 | 19,8 MB | 4,1 MB |
| Goiás (GO) | 147.711 | 51,3 MB | 15,2 MB |
| São Paulo (SP), o maior | 1.060.473 | 384,8 MB | 106,9 MB |
| **Brasil inteiro** (a base e as 27 UFs) | 4.320.843 | 1.565,9 MB | 437,0 MB |
<!-- tamanhos:end -->

Os de cada estado estão no [`catalogo.json`](../catalogo.json) (`bytes_db` e `bytes`).
