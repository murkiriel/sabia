# Gerador do Sabiá

Código que gera os bancos de busca por estado, a base nacional e o `catalogo.json` a partir do extrato do Brasil no
OpenStreetMap e dos municípios do IBGE.

## Requisitos

- Python 3.12 (o do Actions; o `requirements.txt` é travado para ele)
- `pip install --require-hashes -r requirements.txt`: `osmium` (pyosmium, leitura do extrato), `shapely` (município e
  bairro de cada registro), `zstandard` (compactação) e `pyarrow` (os lugares da Overture, GeoParquet no S3). Num
  Python sem venv (a distribuição "embeddable" do Windows), use
  `pip install --require-hashes --target .pylib -r requirements.txt`; o `generate.py` põe `.pylib/` no caminho de
  import.
- As dependências diretas ficam no `requirements.in`, com a versão fixa; o `requirements.txt` sai dele, com todas as
  transitivas (numpy, requests...) fixadas e o sha256 de cada arquivo do PyPI, pelo comando do topo dele (da pasta
  `gerador/`): `uv pip compile requirements.in --generate-hashes --python-version 3.12 -o requirements.txt`. Para
  subir uma versão, mude o `.in` e rode o comando; os dois arquivos vão juntos no commit. Os testes
  (`tests/test_workflows.py`) conferem que o lock tem versão e hash em tudo e as versões do `.in`, e que os workflows
  só instalam com `--require-hashes`.
- Para conferir o código: `ruff` e `mypy` (configurados no `pyproject.toml`), que também rodam no CI. As versões ficam
  no `requirements-dev.in` e travadas, com hash, no `requirements-dev.txt` (mesmo comando do `uv`, com os nomes
  trocados); instalam-se com `pip install --require-hashes -r requirements-dev.txt`.

## Como rodar

Da pasta `gerador/`:

```
python scripts/install_sqlite.py        # uma vez: o SQLite 3.22 da trava G7e, em data/tools/
python generate.py                      # geração completa em data/dist/
python generate.py --states DF,GO       # só esses estados
python generate.py --from validate      # só as travas (e o catálogo) sobre os bancos já gerados
python scripts/build_conformance.py     # o conjunto de conformidade da busca (a geração já faz; docs/CONFORMIDADE.md)
python scripts/check_conformance.py data/dist/sabia-conformidade.json.zst --dbs data/build   # a referência contra ele
python scripts/publish.py               # confere a geração (não publica nada)
python scripts/publish.py --release     # sobe os pacotes numa release e grava o catalogo.json na raiz
python scripts/preflight.py             # as fontes baixadas na hora respondem? (GET de 1 byte em cada, ~1 min)
python scripts/due.py                   # está na hora de gerar de novo? (só responde; não gera)
python scripts/update_copies.py         # renova as cópias do IBGE, do SNV, da ANAC e da PRF (de uma conexão no Brasil)
python scripts/update_copies.py --state-roads   # renova a dos marcos das rodovias estaduais
python -m unittest discover -s tests -t .
python -m ruff check .
python -m mypy .
```

`--osm-file` usa um extrato já baixado (um regional, por exemplo) no lugar do do Brasil; a data da geração vem do
cabeçalho do arquivo, e o catálogo sai com `osm.url` = `local` (não serve para publicar).

## Fontes

| Fonte | Arquivo em `data/raw/` | Para quê |
|---|---|---|
| Extrato do Brasil no OpenStreetMap (openstreetmap.fr, ~2,3 GB) | `brazil-latest.osm.pbf` | Todos os registros. Só é baixado de novo quando há versão nova (md5 publicado ao lado); o md5 é conferido |
| Malha municipal do IBGE (API de malhas v3, qualidade intermediária, ~12 MB; **cópia versionada** `gerador/ibge_malha_municipios.json.gz`) | `ibge_malha_municipios.json` | O município de cada registro, por polígono |
| Municípios do IBGE (API de localidades, ~2 MB; **cópia versionada** `gerador/ibge_municipios.json.gz`) | `ibge_municipios.json` | Nome oficial e UF de cada município; é a lista dos municípios |
| Base de Localidades do IBGE (2022, GeoPackage num zip, ~6 MB) | `ibge_localidades.zip` | Povoados, vilas, aldeias, quilombos e outras localidades (HS1) |
| Postos da PRF (ANTT, dados abertos, conjunto "PRF", JSON, ~50 kB; **cópia versionada** `gerador/antt_postos_prf.json.gz`) | `antt_postos_prf.json` | As unidades da Polícia Rodoviária Federal nas rodovias concedidas (HS2) |
| CNES (Ministério da Saúde, CSV nacional num zip, ~56 MB, refeito todo dia) | `cnes_estabelecimentos.zip` | Hospitais, UPAs e prontos-socorros abertos 24 horas (HS3) |
| Overture Maps, lugares (versão mais nova pela listagem do S3 público; recorte do Brasil, ~190 MB, ~6 min daqui) | `overture_lugares.parquet` | Comércio e serviços que faltam no OpenStreetMap (HS4) |
| SNV do DNIT (WFS do DNITGeo, a versão em vigor, só eixo principal construído; **cópia versionada** dos marcos já calculados, `gerador/dnit_snv_marcos.json.gz`, 0,9 MB) | `dnit_snv_marcos.json` | Os quilômetros das rodovias federais (HS6) |
| Rodovias estaduais: a malha e as placas do DER-SP, os marcos da Artesp e a malha da GOINFRA (~60 MB; **cópia versionada** dos marcos já calculados, `gerador/rodovias_estaduais_marcos.json.gz`, 0,2 MB) | `rodovias_estaduais_marcos.json` | Os quilômetros das rodovias estaduais de São Paulo e de Goiás |
| Aeródromos públicos e privados da ANAC (dados abertos, JSON, ~0,3 e ~2,5 MB; **cópias versionadas** `gerador/anac_aerodromos_*.json.gz`) | `anac_aerodromos_publicos.json`, `anac_aerodromos_privados.json` | Aeroportos e pistas (HS8) |
| GeoNames, o Brasil e os nomes alternativos do Brasil (CC BY 4.0, ~7 e ~3 MB) | `geonames_lugares.zip`, `geonames_nomes.zip` | Nomes alternativos em português e pontos turísticos (HS9) |
| Wikidata, consulta SPARQL dos pontos turísticos do Brasil (CC0, JSON) | `wikidata_turismo.json` | Pontos turísticos e os apelidos deles (HS9) |
| API de revendedores da ANP (sem conta; UF por UF, com 5 s entre pedidos por causa do limite do Cloudflare; ~46 mil postos, ~3 min) | `anp_postos.json` | Postos de combustível em operação, com a posição geográfica (HS10) |
| Catálogo de Escolas do INEP com ponto, no parquet do pacote geobr (GitHub do Ipea, ~18 MB, um arquivo por ano) | `inep_escolas.parquet` | Escolas ativas que faltam no mapa, e o nome oficial das que ele tem |

A malha municipal, a lista de municípios, o SNV, as rodovias estaduais, as listas da ANAC e a da PRF **não são
baixadas**: a geração usa as cópias versionadas no repositório (gzip), conferidas pelo sha256 do conteúdo
(`config.*_COPY_SHA256`) e pela regra de cada uma (o país inteiro; o mínimo de marcos e de aeródromos; a lista da PRF);
só então vão para `data/raw/`. De 2026-11-04 a 2026-11-09 todas as gerações agendadas caíram no download da malha: a API
do IBGE não respondia aos executores do GitHub Actions; uma sonda de 2026-11-10 mostrou o mesmo no WFS do DNIT e nos
dados abertos da ANAC (as outras fontes responderam), e na tarde do mesmo dia a ANTT passou a recusar também. Do SNV
(128 MB) a cópia guarda só os marcos de km já calculados.

Para renovar as cópias (município novo, versão nova do SNV, aeródromos novos): `python scripts/update_copies.py` de uma
conexão que alcance as fontes, que confere cada uma e imprime os sha256 e as datas para o `config.py`; depois, testes e
uma geração local. As fontes mudam pouco (a malha uma vez por ano, o SNV algumas vezes por ano), então 3 renovações por
ano bastam. Uma cópia com mais de 120 dias (`copies.STALE_DAYS`) não trava a geração, mas vira aviso no log do Actions,
no `relatorio.json` (`old_copies`), nas notas da release e na issue "Cópias para renovar" (abaixo). A dos marcos das
rodovias estaduais se renova à parte, com `--state-roads`: baixa os quatro arquivos, usa o CNEFE de Goiás, refaz a conta
(`sabia/state_roads.py`) e diz quantos km entram (~1 min).

**Próxima renovação: até 2027-03-10** (as cópias de agora são de 2026-11-10; a das rodovias estaduais, de 2026-12-25).
Na mesma hora, ver se o Ipea já publicou as escolas do Censo Escolar seguinte (`config.SCHOOLS_URL`, hoje as de 2025) e
a GOINFRA, a malha de outro ano (`config.STATE_ROADS_GO_URL`, hoje a de 2025): são endereços de um ano, que não mudam
sozinhos.

As outras fontes são conferidas no cache e no download: uma API pode responder 200 com uma página de erro. Com
resposta ruim (status de erro ou conteúdo que não passa), são até 3 tentativas, com 30 s e depois 60 s de espera, e
cada tentativa faz até 3 conexões de 45 s sem resposta (~10 min no pior caso por arquivo, antes ~40);
cada uma vai para o log com o status, o `Content-Type`, o tamanho e o começo do corpo, e o corpo fica em
`data/raw/<arquivo>.<tentativa>.invalido` (o workflow leva esses arquivos para o artefato). Conta como resposta ruim
também o arquivo que derruba a própria conferência (um zip de tamanho certo e miolo estragado, um `null` no lugar da
lista) e o corpo que não descomprime; o recorte da Overture e cada página da ANP seguem a mesma regra, e uma página
vazia que não é a primeira é pedida de novo.

**Última cópia boa** (`sabia/last_good.py`): se as localidades do IBGE, o GeoNames, o Wikidata, a ANP ou as escolas do
INEP não respondem (rede, bloqueio, página de erro), a geração usa a cópia da última geração publicada, com
`::warning::` e a data no log, em vez de cair. Os arquivos (~35 MB em gzip; da ANP, só os campos que o gerador lê) ficam
na release fixa [`fontes-ultima`](https://github.com/Murkiriel/sabia/releases/tag/fontes-ultima), e o índice, com o
sha256 e a data de cada um, em `gerador/fontes-ultima.json`. A publicação os guarda, depois de a geração passar nas
travas; a primeira publicação com este código cria a release e o índice. Uma cópia com mais de 90 dias não serve: a
geração falha de verdade. O extrato do OpenStreetMap, o CNEFE, a Overture e o CNES ficam fora pelo tamanho: sem eles a
geração falha, como sempre. O registro da geração (`geracao.json`) marca com `last_good_copy` a fonte lida da cópia, com
a data dela.

As fontes novas (Parte 9 da pesquisa) são baixadas e conferidas desse jeito, cada uma com
a sua regra (formato, colunas, um mínimo de registros). A data de cada fonte conferida (o `Last-Modified` do site;
sem ele, o dia do download) fica ao lado do arquivo, em `data/raw/<arquivo>.fonte.json`; a etapa sources junta todas,
com a data do extrato, em `data/build/fontes.json`, e o registro da geração (`data/dist/geracao.json`) as leva em
`sources`.

Os testes também rodam no GitHub Actions a cada push e pull request (`.github/workflows/testes.yml`), com as
dependências travadas do `requirements.txt` e sem dados baixados.

## Como funciona

| Etapa | Módulo | O que faz |
|---|---|---|
| sources | `sabia/sources.py` | Extrato do OpenStreetMap e arquivos do IBGE (acima) |
| build | `sabia/osm_reader.py` | Uma passada pelo extrato (pyosmium): lugares, vias com nome ou `ref`, pontos de interesse (pontos, vias e relações); um filtro de chaves no C++ descarta antes do Python o que não interessa |
| build | `sabia/records.py` | Os registros de cada estado, cada um no município cujo polígono contém o ponto dele (`sabia/municipalities.py`) |
| build | `sabia/districts.py`, `sabia/census_districts.py` | Os bairros de cada estado e o bairro de cada registro: a área do mapa e, sem ela, o bairro que os endereços do CNEFE em volta dizem |
| build | `sabia/street_lines.py` | O traçado de cada rua, simplificado a 10 m, para o "que rua é esta?" |
| build | `sabia/cnefe.py`, `sabia/street_names.py` | A rua de cada endereço do CNEFE do Censo 2022, pelo nome e pelo traçado que passa ao lado, e a escada de números de cada rua (um zip por UF, 2,8 GB ao todo, lido uma vez, linha a linha) ([`docs/ENDERECOS.md`](../docs/ENDERECOS.md)) |
| build | `sabia/street_blocks.py` | Só em Goiás: o ponto de cada quadra em cada rua, pela mediana dos endereços do CNEFE (`street_block`, D26; [`docs/ENDERECOS.md`](../docs/ENDERECOS.md)). Se a conta falha, o pacote sai sem a tabela, com um aviso |
| build | `sabia/osm_postal.py`, `sabia/postal_codes.py`, `sabia/postal_table.py` | O CEP: os do OpenStreetMap numa leitura própria do extrato (20 s); os do CNEFE na mesma leitura dos números, separados em arquivos temporários; em que ponto fica cada um; e a tabela, com a rua e o bairro do pacote ([`docs/CEP.md`](../docs/CEP.md)) |
| build | `sabia/database.py` | Os bancos SQLite (FTS4, tabelas de busca de `sabia/search_rules.py`, números dos nomes em algarismo de `sabia/numerals.py`, `meta`) e a compactação zstd 19; formato em [`docs/FORMATO.md`](../docs/FORMATO.md) |
| build | `sabia/build.py` | A etapa inteira: lê o extrato uma vez, grava os bancos em `data/build/` e os pacotes e o `pacotes.json` em `data/dist/` |
| validate | `sabia/validation.py` | As travas (abaixo) e o `data/dist/relatorio.json` |
| conformance | `sabia/conformance.py` | O conjunto de conformidade da busca, `data/dist/sabia-conformidade.json.zst` e o `.sha256` ao lado, que sobem na release; a referência roda contra ele antes de gravar ([`docs/CONFORMIDADE.md`](../docs/CONFORMIDADE.md)) |
| catalog | `sabia/catalog.py` | O `data/dist/catalogo.json`: tamanho, sha256, retângulo e contagens de cada pacote |

Cada geração grava `data/dist/geracao.json` (`sabia/run_record.py`): minutos de cada etapa, pico de disco em `data/`
e o resultado. Enquanto roda, existe a marca `data/dist/GERACAO_EM_ANDAMENTO`; se ela sobrar, a geração caiu no meio e
a publicação recusa. Medido num computador comum em 2026-12-28 (com `--osm-file`, as fontes já baixadas): DF e GO em 4,5
min, com 2,7 GB de memória; São Paulo, o maior estado (20,8 milhões de endereços do CNEFE), em 15 min, com 3,5 GB de
memória e 0,83 GB em `data/` além das fontes.

**Registros** (`sabia/records.py`, tipos em `sabia/kinds.py`):

- `place`: cada município do IBGE (`kind` `municipality`, com o nome oficial; a sede é o lugar do OpenStreetMap de
  mesmo nome dentro dele, cidade antes de vila, senão um ponto dentro do polígono) e os lugares com nome (`place=`
  cidade, vila, povoado, bairro, localidade, fazenda, ilha). Um lugar desenhado só como área entra pelo centro dela,
  se não houver um ponto de mesmo nome a até 2 km no município.
- `street` (D5): vias com nome, juntadas por município e nome quando se tocam (nó em comum) ou têm pontas a menos de
  60 m, em cadeia. A posição é o meio do trecho mais central; o `kind` é o do trecho mais importante. Uma rua só de
  vias locais com mais de 3 km de ponta a ponta fica marcada como suspeita de junção errada.
- `road`: uma por `ref` e município, das vias motorway a tertiary (`BR 153` vira `BR-153`; `ref` que não é sigla e
  número, como um CEP, fica de fora).
- `poi` (D7): pontos, vias e relações com `amenity`, `shop`, `tourism`, `leisure`, `craft`, `office`, `healthcare`,
  `emergency` ou `historic` e nome, mais aeroporto, cachoeira, pico, praia, caverna, autódromo, pedágio e áreas de
  descanso; os de viagem (posto, hospital, clínica, polícia, farmácia, recarga, borracharia, oficina, pedágio)
  entram sem nome, com a marca (`brand`) no lugar do nome quando houver.

**Fontes novas** (Parte 9 da pesquisa): cada uma num módulo próprio, juntada aos registros depois dos do
OpenStreetMap e antes dos bairros (ganha bairro como os outros). O município é o do ponto, pela malha
(`sabia/merge.py`); o que repete um registro já existente a até o raio medido da fonte não entra.

| Fonte | Módulo | O que entra | Sem repetir |
|---|---|---|---|
| Localidades do IBGE | `sabia/localities.py` | `place` `ibge=<categoria>`, sem as sedes | Mesmo nome no mesmo município a até 3 km |
| Postos da PRF (ANTT) | `sabia/prf.py` | `poi` `amenity=police`, "PRF - Polícia Rodoviária Federal, BR-060 km 182", só os ativos | Posto de polícia da PRF (pelo nome) ou sem nome a até 250 m: em GO e no DF, 14 das 16 unidades já estão no OpenStreetMap, a 4 a 202 m |
| Overture Maps | `sabia/overture.py` | `poi` com o `kind` do OpenStreetMap quando a categoria tem um que a busca usa (posto, hospital, farmácia, hotel, restaurante, oficina, borracharia...), senão `overture=<categoria>`; só confiança de 0,6 ou mais, com categoria, sem lugares naturais e marcos (ficam com o OpenStreetMap) e sem o que vem da Foursquare | Lugar ou ponto de interesse de nome parecido (as palavras de um contidas nas do outro, ou metade em comum) a até 300 m, ou sem nome e do mesmo `kind` |
| SNV do DNIT | `sabia/snv.py` | `poi` `highway=milestone`, "BR-060 km 120": um por km inteiro de cada trecho de eixo principal construído, na fração da linha entre o km inicial e o final; o km recomeça em cada UF. Contra 572 pontos de km conhecidos (PRF e edificações da ANTT): mediana de 286 m, 71% a até 1 km; em trechos concedidos com numeração antiga, a placa fica a vários km | Marco de mesmo nome a até 1 km |
| DER-SP, Artesp e GOINFRA | `sabia/state_roads.py` | `poi` `highway=milestone`, "SP-330 km 50", só o km que uma segunda fonte confirma: em São Paulo, as placas (16.792 dos 17.046 km da malha); em Goiás, os endereços do Censo (187 dos 21.415). Contra 1.066 radares do DER-SP: mediana de 75 m, 97% a até 1 km ([`docs/DECISOES.md`](../docs/DECISOES.md), D17) | Marco de mesmo nome a até 1 km |
| ANAC | `sabia/anac.py` | `poi` `aeroway=aerodrome`, "Aeródromo Fazenda Boa Vista (SWXX)" (sem "Aeródromo" quando o nome já diz), sem os interditados | Aeródromo do OpenStreetMap a até 1,5 km, qualquer nome: em GO, 17 dos 19 públicos a até 676 m; 82 dos 243 privados a até 1 km |
| GeoNames | `sabia/geonames.py` | Os nomes em português e os históricos de cada lugar habitado e ponto turístico vão para o índice de busca do registro de nome parecido a até 3 km (o nome mostrado não muda; até 5 por registro); cachoeiras, cavernas, praias, picos, fontes e parques novos entram como `poi` com o `kind` do OpenStreetMap | Registro de nome parecido a até 2 km |
| Wikidata | `sabia/wikidata.py` | Como o GeoNames, com os itens de cachoeira, caverna, praia, montanha, atração turística, mirante, parque nacional, fonte termal e torre de observação, e os apelidos em português | Como o GeoNames |
| ANP | `sabia/anp.py` | `poi` `amenity=fuel`, "Posto Ipiranga" (Vibra é Petrobras; Raízen, Shell) ou, bandeira branca, a razão social sem "Ltda"; sem os interditados. O posto sem nome do pacote a até 100 m ganha o nome da ANP | Posto do pacote a até 100 m: em GO, 1.122 dos 2.019 postos da ANP (59 por acaso, com os pontos deslocados 333 m) |
| INEP | `sabia/schools.py`, `sabia/school_names.py` | `poi` `amenity=school`, só as ativas com ponto que não contradiz o endereço; o nome arrumado (o tipo na frente, por extenso quando não há dúvida, os acentos do pacote) e as palavras da rede no índice ("escola municipal", numa EMEF). A escola do pacote que só diz o tipo ganha o nome; a que tem o nome mais curto, o oficial no índice | Casadas uma a uma com o pacote pelo nome, a até 3 km. A que sobra não entra a até 100 m de outra, com palavra em comum a até 500 m, nem com o nome de uma do município, a não ser que essa já seja outra do cadastro. No país: 57.028 entram, 70.700 já estavam, 17.729 ficam de fora ([`docs/DECISOES.md`](../docs/DECISOES.md), D16) |
| CNES (Ministério da Saúde) | `sabia/cnes.py` | `poi` `amenity=hospital`: hospital geral ou especializado, unidade mista, pronto-socorro e UPA com atendimento 24 horas, sem desativação, com o ponto no município que o cadastro declara; nome fantasia em caixa de título | Registro de saúde (hospital, clínica, consultório, `healthcare=*`) a até 500 m sem nome ou com uma palavra do nome em comum (fora as genéricas) |
| Todas, no fim | `sabia/dedup.py` | Nada novo: o mesmo lugar duas vezes vira um (o ponto e a área do mesmo lugar no OpenStreetMap, a Overture com o nome escrito de outro jeito). Fica o do mapa, depois o nome com acento; os outros nomes vão para o índice de busca dele. GO e DF de 2026-09: 577 juntados | Ponto de interesse ou lugar do mesmo `kind` a até 150 m com o mesmo nome palavra por palavra (sem artigo nem "Ltda"), com erro de digitação só em palavra de 4 letras ou mais; número, letra solta e direção ("leste", "oeste", "entrada"...) iguais |

**Bairros** (`sabia/districts.py`, G4): as áreas de bairro (relações e vias fechadas com `place` suburb, quarter ou
neighbourhood, e limites administrativos de nível 10, bairro, e 9, distrito) e os pontos de bairro sem área de mesmo
nome no município. O distrito-sede não entra: tem o nome do município, cobre a cidade toda e tomava o lugar do ponto de
bairro ao lado da rua (1,54 milhão de registros da geração de 2026-12-08 saíam como "Rua X, Campinas, Campinas"). O
bairro de um registro é, nesta ordem: o do polígono que o contém (bairro antes de vizinhança; no mesmo nível, o menor
polígono); o que os endereços do CNEFE em volta dizem, nas ruas e nos pontos de interesse (`sabia/census_districts.py`,
[`docs/DECISOES.md`](../docs/DECISOES.md), D21); o ponto de bairro mais próximo, a até 500 m, no mesmo município; e o
polígono de distrito. Os bairros que só o CNEFE tem entram na lista com o ponto e sem polígono, e o registro cujo
bairro no mapa é outro que o do CNEFE se acha pelos dois. Em Goiás, no ensaio de 2026-12-28: 7.513 bairros, 4.053 deles
só do CNEFE; dos 144.607 registros que pedem um bairro, 38% têm o da área, 55% o do CNEFE e 6% ficam sem.

**Traçados** (`sabia/street_lines.py`, G5, D6): cada trecho de rua com nome (e cada trecho sem nome de rodovia)
simplificado a 10 m e cortado em pedaços de até 2 km, cada um com o quadrado do zoom 13 do meio dele. Em Goiás:
142.696 pedaços, 7,2 MB no SQLite, e a medição de 4.000 pontos (meio de trechos de rua, até 12 m para o lado) refeita
com este código acerta a rua de 99,0% deles, procurando só nos 9 quadrados em volta.

**Número das casas** (`sabia/cnefe.py` e `sabia/street_names.py`, D9): cada endereço com número do CNEFE vai para a rua
do município, de mesmo nome e tipo, que passa a até 60 m dele ou, sem ela, a até 300 m (150 m se o nome é só número ou
letra); sem nenhuma, para a de mesmo nome e outro tipo, ou de nome parecido, ao lado. Cada rua guarda uma escada com os
números dela, quebrada onde a cidade tem, no mesmo nome, um número entre dois seguidos. Em São Paulo a etapa (ler o zip
e casar) leva perto de 4 a 5 minutos e ocupa mais 1 GB, menos que a regra de antes (1,3 GB). A regra e as medidas:
[`docs/ENDERECOS.md`](../docs/ENDERECOS.md).

**Pacotes** (`sabia/database.py`, G6): os tamanhos da geração publicada estão em
[`docs/FORMATO.md`](../docs/FORMATO.md#tamanhos), e o que cada parte pesa, em
[`docs/QUALIDADE.md`](../docs/QUALIDADE.md#o-que-pesa-no-pacote). O país foi de 376,4 MB na geração 2026-11-10-c17dff60
para 437,0 MB na 2027-01-02-5148bb3f, com os CEPs, as quadras do Distrito Federal e de Goiás e mais ruas com número. Em
2026-10-05, só com o OpenStreetMap, o extrato do Centro-Oeste (`--states DF,GO`, 51 s ao todo, 25 s de leitura) dava
30.934 registros no DF (7,4 MB, 1,5 MB compactado) e 92.760 em GO (23,8 MB, 6,2 MB).

Os pacotes são determinísticos: as mesmas entradas dão o mesmo arquivo, byte a byte (ordem fixa, compactação sem
threads). As entradas, porém, não são arquivadas: só a geração corrente é reproduzível (seção "Reprodutibilidade" do
README da raiz).

Conferido com o extrato do Centro-Oeste de 2026-09-29: Goiás dá 92.131 registros (3.426 lugares, 74.809 ruas, 963
rodovias, 12.933 pontos de interesse), os 246 municípios, e os casos medidos da regra de juntar ruas (Av. Anhanguera
em Goiânia em 5 registros, Av. T-63 e Av. Goiás em 1, Av. Brasil em Anápolis em 7, 163 ruas locais suspeitas); o
DF, 30.847. A leitura do extrato regional (206 MB) leva ~20 s.

## Travas (G7)

A etapa `validate` não deixa montar o catálogo se:

- **(a) buscas de verdade:** algum caso de [`buscas.json`](buscas.json) não traz o resultado esperado até a posição
  `top` (nome igual ou contido, município, bairro, tipo, número da casa e/ou um ponto com raio; com `near`, a busca
  é feita dessa posição e `within_m` limita a distância), pela busca de referência (`sabia/search.py`, as regras de
  [`docs/CONSUMO.md`](../docs/CONSUMO.md)). Hoje, 413 casos: em Goiás, as 50 buscas da medição (menos a PUC, escrita
  "universidadfe" no OpenStreetMap), número da casa, erro de digitação e 18 buscas com a posição; 21 do DF; em cada
  uma das outras 25 UFs, a capital, uma segunda cidade e uma avenida da capital, e os 4 casos da receita de
  [`docs/CONFORMIDADE.md`](../docs/CONFORMIDADE.md#casos-levados-às-travas) (3 no MA); e 31 com CEP: uma rua em cada UF,
  com o nome e o ponto conferidos em outra fonte ([`docs/CEP.md`](../docs/CEP.md)), e 4 de Goiás; e 3 de km de rodovia
  (dois de Goiás e um de São Paulo); e 112 com o número da casa ou com erro de digitação, de 3 a 11 por UF, os de
  número com o ponto. O `relatorio.json` traz também o MRR (a média de 1/posição do resultado certo) e o placar de cada UF.
  O mapa muda sozinho e tira do lugar uma busca ou outra: até 2% delas (8 das 413), e até 2 num estado (4% nos que têm
  mais de 50), a que falha vira aviso (`missed_searches`); passando disso, todas travam. A de município, de CEP e de km
  de rodovia, que vêm de cadastro, trava sempre ([`docs/DECISOES.md`](../docs/DECISOES.md), D20);
- **(b) cobertura:** falta no banco do estado algum município do IBGE com polígono, ou falta ponto na base para um
  município de estado gerado;
- **(e) SQLite antigo:** o esquema usa algo que o SQLite 3.22 (o do Android 10) não tem (FTS5, R-Tree, STRICT,
  WITHOUT ROWID, coluna gerada), o banco não passa no `integrity_check` do 3.22, ou alguma busca dá outro resultado no
  3.22 que no SQLite do Python. O 3.22 vem de `scripts/install_sqlite.py` (no Linux, compilado do código oficial só
  com FTS3 e FTS4, como o Android; no Windows, a DLL oficial); sem ele, a trava falha.

E registra no `relatorio.json`:

- **(d) ruas locais longas:** as ruas só de vias locais juntadas com mais de 3 km de ponta a ponta, suspeitas de
  junção errada (não travam; confira as que mudarem de uma geração para outra);
- **cópias velhas:** cada cópia versionada com mais de 120 dias (`old_copies`, `copies.stale`; não trava, e também
  sai como aviso no log do Actions e nas notas da release);
- **fontes fora do ar:** cada fonte lida da última cópia boa, com a data dela (`last_good_copies`; não trava, e também
  vai para as notas da release);
- **buscas que o mapa tirou do lugar:** as da trava (a) que falharam dentro do limite (`missed_searches`; não travam, e
  também saem como aviso no log do Actions e nas notas da release). Confira o lugar no mapa e corrija o caso em
  `buscas.json`: elas se acumulam, e a geração para quando passarem do limite;
- o resultado de cada busca e os problemas.

A **(c) queda de registros** em relação à geração publicada (mais de 5% no total de um estado, ou numa classe com pelo
menos 1.000 registros, ou nos CEPs, ou um estado que sumiu) é conferida na publicação, contra o `catalogo.json`
publicado (`validation.drops`).

Medido aqui (DF e GO, extrato do Centro-Oeste de 2026-09-29): 69 de 69 buscas, 0 problemas, as buscas iguais no
SQLite 3.22, 184 ruas locais suspeitas (163 em GO, 21 no DF); a etapa leva ~4 s.

## Publicação (G8)

`scripts/publish.py` (a lógica em `sabia/publishing.py`, o mesmo molde de release com rascunho e retomada) não
publica se:

- a geração ainda roda ou caiu no meio (marca `GERACAO_EM_ANDAMENTO`),
- o formato do catálogo não é o do gerador (`database.FORMAT_VERSION`),
- a geração foi feita de um extrato local (`--osm-file`, `osm.url` = `local`),
- a geração não passou nas travas (`data/dist/relatorio.json` com problemas, ou sem ele),
- algum pacote falta, não bate o sha256 ou passa do limite do GitHub Releases,
- falta o conjunto de conformidade (`sabia-conformidade.json.zst`), ele não bate com o `.sha256` ao lado ou é de
  outra geração ou formato,
- algum estado sumiu ou perdeu mais de 5% dos registros em relação ao `catalogo.json` publicado, no total ou numa
  classe com 1.000 registros ou mais (`--accept-drop` para passar),
- a geração usa um OpenStreetMap mais antigo que o da publicada (`--accept-older`),
- o README da raiz não tem os marcadores da tabela "Baixar por estado",
- já existe uma release PUBLICADA com o mesmo `build_id` (menos no caso do fim desta seção),
- com `--commit`, o git do repositório não está com o e-mail anônimo do GitHub (`…@users.noreply.github.com`).

A release sobe como rascunho, sem arquivos; cada pacote (e, depois deles, o conjunto de conformidade, o `.sha256`
dele e o `catalogo.json` da geração) que ainda não está lá (ou está com outro tamanho ou sha256) sobe; só com todos
presentes e conferidos ela é publicada. Se a subida cair no meio, rodar o mesmo comando retoma do que falta. Em seguida,
as fontes pequenas que a geração leu na hora vão para a release fixa `fontes-ultima` (a última cópia boa, acima); se
isso falhar, seja qual for o erro, vira aviso e vale a cópia de antes. Só depois mudam, no mesmo commit, o
`catalogo.json`, a tabela "Baixar por estado" do README da raiz, o índice das cópias (`gerador/fontes-ultima.json`) e os
números que os documentos tiram do catálogo: o resumo do começo do README, a cobertura de `docs/QUALIDADE.md` e os
tamanhos de `docs/FORMATO.md` (`publishing.BLOCKS`; um documento sem as marcas de começo e de fim do trecho fica como
está, com aviso, e não segura a publicação). Com `--push`, o commit é refeito sobre o ramo de agora
(`git pull --rebase`) e o push é tentado duas vezes (alguém pode ter empurrado durante a geração; um conflito no
`catalogo.json` ou no README para com aviso, com a release já publicada), e as releases antigas são apagadas no fim
(ficam 3 gerações, `SABIA_KEEP_GENERATIONS` muda; `python scripts/publish.py --prune --dry-run` mostra o que seria
apagado; a `fontes-ultima` nunca entra, só perde os arquivos que o índice não cita mais). O repositório das releases é
`SABIA_REPO`, senão o do Actions (`GITHUB_REPOSITORY`), senão `Murkiriel/sabia`. Cada comando do `gh` e do `git` tem
30 min (`config.GH_TIMEOUT`): uma subida presa vira erro, em vez de segurar o job até o limite dele.

Se a publicação cair **depois** da release no ar e **antes** do push (o push recusado duas vezes, a máquina que some),
a raiz continua com o catálogo de antes, que vale. O disparo seguinte do mesmo dia lê o mesmo extrato, com o mesmo
`build_id`, e acha a release já publicada: como a raiz ainda não aponta para ela, e ela confere com o `catalogo.json`
que traz (cada arquivo, pelo tamanho e pelo sha256), é esse catálogo que vai para a raiz
(`publishing.published_catalog`).

## Agendamento (G9)

A geração inteira roda no Actions, no workflow `gerar` (`.github/workflows/gerar.yml`), **a cada 29 dias**: ele
dispara todo dia às 03:47 e às 09:47 de Brasília, o job `interval` pergunta ao `scripts/due.py` (lógica em
`sabia/schedule.py`) se a geração publicada (`built_at` do `catalogo.json`) já tem 29 dias, e só então a geração roda
e publica. Se falhar, o disparo seguinte tenta de novo. Dois horários, fora da hora cheia, porque o GitHub atrasa ou
pula disparos agendados sem avisar. Disparado à mão, gera na hora e só publica com `publish` marcado. **Num fork, o
agendamento não gera** (`github.repository == 'Murkiriel/sabia'`).

Antes de instalar as dependências, o passo "Fontes respondem?" roda `scripts/preflight.py` (lógica em
`sabia/preflight.py`): um GET de 1 byte (`Range: bytes=0-0`), com 3 tentativas de 20 s, em cada fonte baixada na hora
(OpenStreetMap, localidades e CNEFE do IBGE, CNES, Overture, GeoNames, Wikidata, ANP, INEP). Se alguma não responde ao
executor, a geração falha ali, em ~1 min, e o erro lista o que não respondeu e por quê; as de cópia versionada não
entram. Uma fonte com a última cópia boa em dia (e no ar) só dá aviso, e a geração segue.

Quem avisa são quatro issues fixas, com o rótulo `alerta-geracao`, que abrem e fecham sozinhas (lógica em
`sabia/alert.py`). Só contam as que o próprio robô abriu: num repositório público, qualquer pessoa pode abrir uma com o
mesmo título. A primeira é do job `notify` do `gerar`, no fim de todo disparo agendado (`scripts/alert.py`; é o único
job dele com `issues: write`):

- "Geração falhando": abre ou comenta quando o `interval` ou o `generate` falha, e fecha quando uma geração publica.

As outras dependem só do que está no repositório e são de outro workflow, o `vigia` (`.github/workflows/vigia.yml`,
`scripts/watch.py`), todo dia às 18:23 de Brasília. Fica separado porque um aviso dentro do `gerar` cala junto quando ele
está desligado, com erro no arquivo ou sem disparar:

- "Publicação parada": abre quando a geração publicada tem mais de 35 dias (os 29 do ciclo e 6 de folga), ou quando o
  `catalogo.json` não existe ou não se lê; ganha um comentário por semana e fecha quando sai uma geração nova;
- "Cópias para renovar": abre quando uma cópia versionada passa de 120 dias, sem comentários, e fecha quando as cópias
  novas entram no repositório;
- "Fonte fora do ar": abre quando a geração publicada leu uma fonte da última cópia boa, também sem comentários, e fecha
  na primeira geração publicada que lê a fonte de novo.

Num repositório público, o GitHub desliga todos os agendamentos depois de 60 dias sem atividade, o do `vigia` também.
Cada geração publicada é um commit, então isso só acontece com a publicação parada há mais de um mês: a issue, aberta
desde o 36º dia, diz a data. Para religar: Actions, o workflow, "Enable workflow".

Para uma geração fora do intervalo sem disparar à mão, a variável `GENERATE_FROM` do job `interval` marca um dia
(`AAAA-MM-DD`, UTC): a partir dele, o agendamento gera se a geração publicada for de antes desse dia.

O job da geração liga 12 GB de swap (`SWAP_GB`), instala as dependências e o SQLite 3.22 (compilado), gera o Brasil
inteiro (sem `--osm-file` nem `--states`), guarda como artefato os logs, o `relatorio.json` das travas, o
`geracao.json` e as medições de memória, swap e disco a cada 30 s, e publica pelo
`scripts/publish.py --release --commit --push`. O repositório das releases é o do próprio Actions
(`GITHUB_REPOSITORY`). Só ele escreve no repositório: o token dos outros jobs só lê (e o do `notify` mexe nas issues).
Medido no executor de repositório público (4 CPUs, 15 GiB de RAM, 114 GB livres depois da limpeza): a geração
2027-01-02-5148bb3f levou 87 min, com pico de 8,2 GB de RSS e até 8,7 GB em `data/` (a 2026-12-08-ce43353d, sem CEPs
nem as quadras, 60 min). No de repositório privado, até
2026-11-11 (2 CPUs e 7,7 GiB), foram 90 min, 7,1 GiB e até 7,5 GiB de swap, e 75 min e 6,9 GiB depois da redução de
memória (`sabia/memory.py`, leitura do extrato em duas passadas). Os números estão no comentário do começo do workflow e
no artefato `relatorio-da-geracao` de cada run.

## Convenções

Ver a seção "Convenções" do README da raiz: código, módulos, opções de linha de comando e formato dos dados em
inglês; nomes de arquivos de dados, comentários, documentação, logs e commits em português.

## Licença

Código: MIT (`LICENSE` desta pasta). Os pacotes gerados são base derivada do OpenStreetMap, sob a ODbL 1.0 (ver o
README da raiz).
