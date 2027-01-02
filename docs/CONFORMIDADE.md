# Conformidade da busca

A busca descrita em [`CONSUMO.md`](CONSUMO.md) tem uma versão de referência em Python
([`gerador/sabia/search.py`](../gerador/sabia/search.py), com `search_rules.py`, `text.py`, `ranks.py` e, para o CEP,
`postal_search.py`, descrito em [`CEP.md`](CEP.md)). Quem a
porta para outra linguagem (Kotlin num aplicativo Android, JavaScript na web) precisa conferir que o porte dá os
mesmos resultados. Para isso, cada geração publica um **conjunto de conformidade**: casos com a entrada (o texto
digitado, a posição, o banco) e a saída da referência (os primeiros resultados, com a nota e os critérios da ordem de
cada um), em JSON, independente de linguagem. Um verificador roda os casos no porte e compara.

| O quê | Onde |
|---|---|
| O conjunto de cada geração | Na release da geração: `sabia-conformidade.json.zst`, com o sha256 em `sabia-conformidade.json.zst.sha256` (formato do `sha256sum`) |
| Um exemplo pequeno, sem baixar nada | [`gerador/conformidade-exemplo.json`](../gerador/conformidade-exemplo.json): todas as funções puras, os textos com CEP e 12 buscas da base, de GO e do DF (as com CEP entram com a primeira geração que tiver a tabela) |
| Quem gera | [`gerador/scripts/build_conformance.py`](../gerador/scripts/build_conformance.py) e a etapa `conformance` da geração ([`gerador/sabia/conformance.py`](../gerador/sabia/conformance.py)) |
| O verificador de referência | [`gerador/scripts/check_conformance.py`](../gerador/scripts/check_conformance.py): roda o próprio `search.py` contra o conjunto (passa 100%) e é o modelo do verificador de um porte |

O `catalogo.json` traz o nome, o tamanho e o sha256 dele na chave `conformance` ([O catálogo](#o-catálogo), no fim).

## O conjunto é de uma geração

As notas e a ordem dependem dos registros do banco (a importância, os nomes, os ids que desempatam), então o conjunto
vale só para os bancos da geração em que foi feito: ele traz o `build_id`, o `format_version` e o sha256 de cada
pacote usado. Um caso de um banco de outra geração (ou ausente) é **pulado**, com aviso, nunca comparado. As funções
puras (`unit`) não dependem do banco e valem para qualquer geração do mesmo `conformance_version`.

## O arquivo (versão 1)

JSON em UTF-8 (no `.zst`, compactado com zstd 19). Campos do topo:

| Campo | O que é |
|---|---|
| `conformance_version` | A versão deste formato (1). **Recuse uma maior** que a que o seu verificador conhece |
| `build_id`, `format_version` | A geração e o formato dos bancos (`meta.build_id`, `meta.format_version`) |
| `generator_commit` | O commit do gerador que fez o conjunto |
| `reference` | O arquivo da busca de referência (`gerador/sabia/search.py`) |
| `unicode_version` | A versão do Unicode do Python que fez o conjunto (a de `unicodedata`): a decomposição e as classes de caractere dependem dela |
| `limit` | Quantos resultados cada busca pede (10) |
| `states`, `packages` | As UFs e os pacotes usados: `{"GO": {"file": "sabia-GO.sqlite.zst", "sha256": "..."}, "base": {...}}` |
| `constants` | As constantes que o porte escreve no código (não estão no banco): palavras vazias, palavras que levam número no nome, os pesos `W_*`, `MAX_COMBINATIONS`, `MAX_ROWS`, `CATEGORY_RINGS`, `MAX_STREET_DISTANCE_M`, as casas da nota... Confira as suas com estas |
| `rules` | As tabelas de regras dos pacotes (`word_form`, `category`, `brand`), iguais em todos os bancos da geração (a geração confere): servem às funções puras sem banco |
| `unit_fixtures` | Um vocabulário (`vocab`: palavra, registros) e uma lista de municípios (id, nome) pequenos, para `correct` e `parse` sem banco |
| `unit` | Os casos das funções puras |
| `search` | Os casos de busca |
| `which_street` | Os casos de "que rua é esta?" |
| `postal_code_query` | O CEP e o resto de cada texto, sem banco. Um conjunto de antes da busca por CEP não tem esta seção nem a seguinte |
| `postal_code` | Os casos de busca com um CEP no texto, no formato de `search` |

### `unit`: as funções puras

`{"id": "fold-07", "fn": "fold", "args": {"text": "𝐆𝐨𝐢𝐚̂𝐧𝐢𝐚"}, "expected": "Goiania", "note": "matemático negrito"}`.
`tol` (quando há) é a diferença máxima dos números com vírgula (relativa acima de 1, absoluta abaixo); `informative:
true` marca um caso de Unicode raro em que um porte bem-feito pode diferir por causa da biblioteca de Unicode da
plataforma: a diferença vira aviso, não falha. Os resultados são valores JSON (tuplas viram listas; `null` é "nenhum").

| `fn` | `args` | `expected` | Na referência |
|---|---|---|---|
| `fold` | `text` | texto dobrado | `text.fold` |
| `index_text` | `name` | o nome como vai para o índice, com a outra forma dos números | `database.index_text`, com `numerals.find` (o critério 1 da ordem casa com ele) |
| `edit_distance` | `a`, `b` | inteiro | `search.edit_distance` |
| `max_errors` | `length` | erros aceitos pelo tamanho | `search.max_errors` |
| `same_sound` | `a`, `b` (uma letra) | booleano | `search._same_sound` |
| `house_number_in` | `words` | `{"number", "words"}` ou `null` | `search.house_number_in` |
| `letter_number` | `words` | `[as palavras com "n" antes do último número, a letra que vem antes dele]`; `[[], ""]` se não vem uma letra solta | `search.letter_number` |
| `block_in` | `words` | a quadra citada, como `street_block` a grava (`"12a"`), ou `""` | `search.block_in` |
| `address_forms` | `words`, `short` | as palavras com o endereço como a busca o lê: sem o "s/n" e o andar, quadra e lote separados do valor, a letra junto do número; com `short`, também "q 12" e "l 5" | `search.address_forms` |
| `looser` | `words` | os textos a procurar, em ordem, quando o inteiro não acha nada (lista de listas) | `search.looser` |
| `other_forms` | `words` | os textos com a letra e o número de outro jeito (lista de listas) | `search.other_forms` |
| `street_parts` | `words` (sem a cidade), `first` (palavras antes da primeira vírgula) | os pedaços que podem ser só a rua, do mais comprido ao mais curto (lista de listas) | `search.street_parts` |
| `street_cover` | `street` (palavras), `name` | `[quanto do nome a busca traz, 0 a 1; o tipo é o mesmo?]` | `search.street_cover` (com `rules`) |
| `other_place` | `words`, `uf`, `cities` (nomes dobrados) | a sigla de outro estado ou a cidade que o texto traz no fim, ou `""` | `search.other_place` |
| `before_state` | `words`, `uf` | `[as palavras antes do estado, se é a sigla]`; `[[], false]` sem ele | `search.before_state` |
| `options` | `word`, `last` | `[[termo, inteiro?], ...]`, na ordem | `_Rules.options` (com `rules`) |
| `name_score` | `words`, `name`, `prefix_last` | 0 a 3 | `search.name_score` |
| `name_cover` | `words`, `name`, `prefix_last` | 0 a 1 | `search.name_cover` |
| `name_hits` | `words`, `name`, `last_word` | inteiro | `search._name_hits` |
| `parse` | `folded` (já corrigido) | `{"words", "text", "kinds", "category_words", "municipality", "municipality_words"}` | `search._parse` (com `rules` e os municípios de `unit_fixtures`) |
| `correct` | `word`, `prefix`, `force` | a palavra (trocada ou não) | `_Rules.correct` (com `rules` e o `vocab` de `unit_fixtures`) |
| `neighbours` | `word`, `prefix` | as vizinhas da palavra para a troca de uma só, da mais perto e mais comum para a menos, no máximo `one_word_neighbours` | `_Rules.neighbours` (como `correct`) |
| `ladder_position` | `rungs` (inteiros de 5 em 5, como `house_number.rungs`), `number` | `[lat, lng]` ou `null` | `search.ladder_position` |
| `cell` | `lat`, `lng` | inteiro | `geo.cell` |
| `cells_around` | `lat`, `lng`, `ring` | lista de inteiros, na ordem | `search._cells_around` |
| `dist_m` | `lat1`, `lng1`, `lat2`, `lng2` | metros | `geo.dist_m` |
| `closeness` | `meters` | 0 a 1 | `search._closeness` |
| `distance_to_line` | `lat`, `lng`, `coords` (`[[lat, lng], ...]`) | metros | `street_lines.distance_to_line` |
| `closest` | os mesmos | `[metros, lat, lng]`, com o lugar da linha mais perto do ponto | `street_lines.closest` |
| `score` | `full`, `partial`, `rank`, `place_rank`, `mun_hits`, `mun_words`, `cover` (`null`: busca só pela categoria), `distance_m` (`null`: sem posição) | a nota | `search.score` |
| `label` | `name`, `kind`, `house_number`, `district`, `municipality` | o rótulo | `search.Result.label` |

### `search`: as buscas

```json
{
 "id": "GO-numero_casa", "type": "numero_casa", "origin": "receita", "uf": "GO", "db": "GO",
 "query": "avenida castelo branco 202 goiania", "limit": 10,
 "expected": [
  {"name": "Avenida Castelo Branco", "cls": "street", "kind": "highway=trunk", "municipality": "Goiânia",
   "district": "Aeroviário", "lat": -16.672378, "lng": -49.302206, "house_number": 202,
   "label": "Avenida Castelo Branco, 202, Aeroviário, Goiânia",
   "hits": 3, "house": true, "elsewhere": false, "kind_match": false, "score": 0.971764706},
  ...
 ],
 "compare": {"order_exact": 3, "same_set": 8, "score_tol": 1e-06, "coord_tol_m": 1.5, "distance_tol_m": 0.5},
 "trace": {"folded": "...", "corrected": "...", "forced": null, "words": [...], "text": [...], "kinds": [],
           "category_words": [], "municipality": "Goiânia", "house_number": 202}
}
```

- **Entrada:** `db` (o banco: a UF ou `base`), `query` (o texto como foi digitado, com acento, maiúscula e Unicode
  como vier), `near` (`[lat, lng]`, só quando a busca é feita de uma posição) e `limit`. `type` e `origin` só
  classificam o caso (abaixo); `known_gap: true` marca uma [lacuna conhecida](#lacunas-conhecidas).
- **Saída esperada:** os `limit` primeiros resultados da referência (menos, se ela achou menos; `[]` se nada), na
  ordem. Cada um com o que o identifica **de forma estável entre portes**: `name`, `cls`, `kind`, `municipality` (o
  nome) e o ponto `lat`, `lng` (em graus, 6 casas; o do número da casa, interpolado na escada); o `id` do registro não
  entra (muda a cada geração). E mais: `district`, `house_number`, `label`, `distance_m` (com `near`) e os
  **critérios da ordem** ([`CONSUMO.md`](CONSUMO.md), passo 9): `hits` (palavras casadas no nome ou no bairro citado),
  `house` (a rua com o número na escada), `elsewhere` (fora do município citado), `kind_match` (do tipo da categoria) e
  `score` (a nota, arredondada a 9 casas, como na ordenação). O que está a mais de `near_m` de quem procura também vem
  depois, nas buscas com número e sem município citado: sai do `distance_m`, e não tem campo.
- **`trace`**, as etapas da análise da referência, para diagnóstico: o texto dobrado, o corrigido (sem o estado do fim
  e com os erros de digitação trocados), o da troca forçada quando a busca não achou nada (`forced`), as palavras sem as
  vazias (`words`), as de texto (`text`), os tipos da categoria ou marca (`kinds`), as palavras da categoria, o
  município citado e o número da casa. Não é comparado como falha: quando uma busca falha, o verificador mostra a primeira etapa que difere.

### `which_street`: "que rua é esta?"

`{"id": "GO-que_rua-rua", "db": "GO", "lat": -16.660233, "lng": -49.329062, "expected": {"name": "Avenida
Anhanguera", "cls": "street", "kind": "highway=trunk", "municipality": "Goiânia", "district": "Capuava", "lat":
-16.65611, "lng": -49.32943, "distance_m": 8.02}, "compare": {"coord_tol_m": 1.5, "distance_tol_m": 0.5}}`. O ponto
do registro é o da rua (o `item`), e `distance_m` a distância do ponto até o traçado; `expected` `null` quando não há
rua a até 75 m.

### `postal_code_query` e `postal_code`: a busca por CEP

Em seções próprias, e não em `unit` e `search`, para um verificador que não conhece o CEP continuar valendo: ele não as
lê, e o `conformance_version` não muda.

- `postal_code_query`: `{"id": "cep-16", "query": "Rua 10, 152 - Setor Oeste, Goiânia - GO, 74120-020, Brasil",
  "expected": {"cep": 74120020, "words": ["rua", "10", "152", "setor", "oeste", "goiania"], "head": ["rua", "10"]}}`:
  o CEP do texto, o resto dele e a primeira parte ([`CEP.md`](CEP.md), passo 1). `expected` `null`: não há CEP
  (telefone, CPF, coordenada, CEP pela metade).
- `postal_code`: como em `search`, sem o `trace`. O resultado que é o lugar do CEP tem `cls` `postal_code`, `kind`
  `postal_code=street` (ou `area`, `city`, `nearby`, `municipality`) e dois campos a mais, `postal_code` (o número) e
  `radius_m` (metros, ou `null`), e não tem os critérios da ordem; os outros são de uma busca comum.

## Como comparar

O que um verificador faz, para cada caso (é `conformance.compare_search`, `compare_which_street` e `compare_unit`):

1. **O mesmo registro** é o mesmo `name`, `cls`, `kind` e `municipality`, com o ponto a até `coord_tol_m` metros
   (1,5 m).
2. **Busca:**
   1. o mesmo número de resultados (com o mesmo `limit`);
   2. nas `order_exact` primeiras posições (3, ou menos se houver menos resultados), o mesmo registro na mesma
      posição;
   3. nas `same_set` primeiras (todas as esperadas), os mesmos registros, em qualquer ordem;
   4. em cada registro casado: `hits`, `house`, `elsewhere`, `kind_match`, `district`, `house_number`, `postal_code` e
      `radius_m` iguais, a nota a até `score_tol` (10⁻⁶) e `distance_m` a até `distance_tol_m` (0,5 m). As buscas com
      CEP comparam do mesmo jeito; `postal_code_query`, valores iguais.
3. **"Que rua é esta?":** `null` se e só se esperado `null`; senão o mesmo registro e `distance_m` a até 0,5 m.
4. **Funções puras:** valores JSON iguais, com os números com vírgula a até `tol`; booleano não é número.
5. Um caso `informative` ou `known_gap` que difere é **aviso**; os outros, **falha**. O porte passa quando não há
   falha.

A tolerância de cada caso sai da própria referência: se duas notas vizinhas são quase iguais (diferença menor que
10⁻⁶ e maior que zero, com os outros critérios iguais), um porte pode trocá-las por arredondamento, e o gerador baixa
`order_exact` (ou `same_set`, na fronteira do `limit`) para antes delas. Na geração 2026-11-10-c17dff60 nenhum caso
precisou disso. Notas exatamente iguais não trocam: o desempate é o tamanho do nome e o `id`, e o porte lê o mesmo
banco.

## A receita

Os casos de busca vêm de duas fontes, nesta ordem (uma busca repetida, mesmo banco, texto e posição, entra uma vez):

1. **As travas** (`origin: "buscas.json"`, `type: "trava"`): todos os casos de
   [`gerador/buscas.json`](../gerador/buscas.json) das UFs geradas, com o texto e a posição deles, ids
   `trava-<UF>-<n>` na ordem do arquivo. O conjunto não diminui quando o `buscas.json` cresce.
2. **A receita por UF** (`origin: "receita"`, ids `<UF>-<tipo>`, `-2` na segunda do mesmo tipo), escolhida das
   tabelas do próprio banco, sem sorteio: o "mais importante" é sempre o de maior `rank` e, no empate, o menor `id`.
   A posição (`near`) é a sede da capital (tabela `municipality`). O rodízio usa a posição da UF em ordem alfabética
   (AC 0, AL 1... TO 26).

| `type` | O caso |
|---|---|
| `municipio` | A capital escrita como o IBGE escreve ("Florianópolis", acento e maiúscula); e o município mais importante depois dela (no DF, o lugar mais importante), dobrado |
| `municipio_estado` | Esse segundo município com o estado no fim, dos dois jeitos: "Anápolis - GO" e "Anápolis, Goiás, Brasil" |
| `normalizacao` | A capital escrita de outro jeito, em rodízio: maiúsculas ("GOIÂNIA"), letras matemáticas em negrito ("𝐌𝐚𝐜𝐞𝐢𝐨́"), largura total ("Ｍａｎａｕｓ") e "Cidade de Campo-Grande." (pontuação e a expressão dispensável) |
| `erro_digitacao` | A capital e o bairro (com a capital) com um erro: na palavra mais longa só de letras, de 4 letras ou mais, as duas letras do meio trocadas de lugar ("goiania" → "goainia"; iguais, a do meio sai) |
| `bairro` | O bairro (`place=suburb`, `neighbourhood` ou `quarter`) mais importante da capital, com a capital |
| `rua` | A avenida mais importante da capital (senão a rua), com "avenida" abreviada ("av anhanguera goiania") |
| `prefixo` | A mesma, sem a capital e com a última palavra pela metade, pelo menos 3 letras ("av anhan"): o autocompletar |
| `rua_comum` | O nome de rua mais repetido da UF que existe na capital, com a capital ("rua 2 goiania") |
| `categoria` | "hospital" e a capital |
| `categoria_perto` | "posto" da sede da capital |
| `marca` | Da sede, em rodízio: "ipiranga", "shell", "petrobras", "posto shell" |
| `frase_categoria` | Da sede, em rodízio: "posto de saude", "pronto socorro", "caixa eletronico", "lava jato", "posto de gasolina", "area de descanso" |
| `numero_casa` | Na rua da capital com escada do CNEFE mais importante em que a referência acha o número (das 30 primeiras): um par entre os dois degraus do meio do primeiro pedaço do lado par (interpolado) com a capital ("avenida castelo branco 202 goiania"), e o degrau do meio do lado ímpar com "n" antes ("avenida castelo branco n 669") |
| `numero_casa_estado` | O primeiro `numero_casa` com a sigla do estado no fim ("avenida castelo branco 202 goiania go") |
| `numero_casa_erro` | O primeiro `numero_casa` com um erro no nome da rua, feito como o do `erro_digitacao` ("avenida catselo branco 202 goiania"); só entra se a referência acha o número (em 2026-12, 23 das 27 UFs) |
| `numero_casa_perto` | O mesmo endereço, certo e sem a cidade, da sede da capital ("avenida castelo branco 202") |
| `numero_casa_interior` | O número par da regra do `numero_casa`, no município mais importante da UF depois da capital (o DF não tem) |
| `sem_numero` | A rua do caso `rua`, escrita como num cadastro: "Avenida Anhanguera, s/n, Goiânia" |
| `endereco_inteiro` | O primeiro `numero_casa` com um bairro que não existe, de três jeitos: com o complemento e a cidade ("avenida castelo branco 202, bloco B, apto 101 - Jardim Que Não Existe, Goiânia - GO"); sem vírgula nem cidade, da sede da capital; e com o tipo da rua trocado |
| `perto_primeiro` | Uma rua da capital que tem números e existe, sem eles, noutra cidade a mais de 60 km: o número, com e sem o bairro dela, de quem está nessa outra cidade ("avenida anhanguera 44", de Itapuranga) |
| `rodovia` | A BR do município mais importante da UF que tem uma, com o município ("br-101 joinville") |
| `quadra_lote` | Endereços por quadra e lote do DF e de GO, em que o número é do nome da quadra ou o lote não está no pacote |
| `rua_e_bairro` | Em GO, a avenida que passa pelo bairro citado e tem o meio noutro ("avenida t 63 setor bueno goiania"), também com o número e o endereço inteiro |
| `lacuna` | As [lacunas conhecidas](#lacunas-conhecidas) (em GO) |
| `cep_rua` | O CEP de uma rua da capital: a mais importante com CEP e números em que a referência acha pelo CEP um número do meio da escada. Escrito de um jeito em rodízio: "74120-020", "74120020", "CEP 74120-020", "74120 020", "74.120-020" |
| `cep_numero`, `cep_endereco`, `cep_e_busca` | O mesmo CEP com o número da casa; no fim do endereço inteiro ("Alameda das Sibipirunas, 3096 - Aldeia do Vale, Goiânia - GO, 74680-510, Brasil"); e com "farmacia" na frente, da sede da capital |
| `cep_so_nome`, `cep_area`, `cep_cidade` | O primeiro CEP da UF de uma rua que o mapa não tem, o primeiro só de bairro e o primeiro geral de uma cidade |
| `cep_cidade_e_rua` | O CEP geral dessa cidade com a rua mais importante dela, que tem de vir na frente |
| `cep_fora_da_lista` | O número seguinte a um CEP da capital, quando não está na lista: os vizinhos respondem |
| `cep_base` | Na base, em cada UF: um CEP com o primeiro começo da capital |
| `base` | Na base: em cada UF, o segundo município mais importante (no DF, o único) com a sigla ("joinville sc"); e "br 101", "BR-116", "br 153 goias" |

"Que rua é esta?" (`which_street`), em cada UF: um ponto 8 m ao lado do meio do primeiro segmento do traçado da
avenida da capital (`<UF>-que_rua-rua`) e o primeiro ponto em volta da sede, a 0,02°, 0,05°, 0,1° ou 0,2° nas 8
direções, sem rua a até 75 m (`<UF>-que_rua-sem_rua`).

As funções puras são uma lista fixa de entradas em `sabia/conformance.py` (`unit_inputs`), escolhidas pelos pontos que
mais divergem num porte ([abaixo](#onde-um-porte-costuma-divergir)); a saída é a da referência.

### Casos levados às travas

A mesma receita propôs 4 casos por UF para o [`buscas.json`](../gerador/buscas.json) das 25 UFs que só tinham 3
(`python scripts/build_conformance.py --dbs PASTA --validation-candidates`), no formato das travas e com folga, para
a geração não ficar mais frágil: o nome da capital com o erro de digitação (o município em 1º), "posto" da sede (um
posto a até 3 km em 1º), "hospital <capital>" (um hospital da capital até o 3º) e a rua da capital com o número da
casa (a rua com o número até o 3º). Só entra o que a trava aceita na geração atual: no MA, "sao lius" não é corrigido
("Lius" existe no pacote, na Vila São Lius), e o caso ficou de fora. Com eles, o `buscas.json` passou de 168 para 267
casos, 6 ou mais por UF (GO 72, DF 21, MA 6, as outras 7), e todos passam na geração 2026-11-10-c17dff60, também no
SQLite 3.22. Depois entraram os 31 com CEP: um de rua por UF, da amostra conferida em [`CEP.md`](CEP.md), e 4 de Goiás; e 3 de km de
rodovia (dois em Goiás e um em São Paulo, [D17](DECISOES.md)).

Em 2026-12-25 entraram mais 112, escritos à mão, de 3 a 11 por UF, e o `buscas.json` foi para 413 casos:

- **77 com o número da casa**, em ruas conhecidas da capital e do interior, 26 deles com um erro no nome da rua
  ("avenida cristiano machdo 373 belo horizonte"). A rua com o número tem de vir até o 3º lugar **e** a até 150 m do
  ponto em que a referência a punha. O ponto foi conferido no CNEFE: o endereço está a até 100 m dele (66 casos) ou,
  quando o número exato não existe lá (11), há números antes e depois dele, do mesmo lado da mesma rua, a até 150 m. Um
  número na rua errada é pior que nenhum. O DF ficou sem: quase não tem número de casa.
- **35 sem número**, um lugar conhecido com um erro ("copacabna rio de janeiro", "cristo redentro"), em 1º lugar, ou
  até o 3º quando a nota do segundo é parecida.

O erro é sempre de letra trocada de lugar, a mais ou a menos, que não existe em nome nenhum. "Barrozo" e "Dumond" são
erros mais comuns, mas também são sobrenomes: um lugar novo com esse nome faria a busca deixar de corrigir, e a trava
cairia sem defeito. Os 112 estão em 1º lugar nas gerações 2026-11-10-c17dff60 e 2026-12-08-ce43353d.

Em 2027-01-02 entraram mais 24, e o `buscas.json` foi para 437: o endereço inteiro, com o complemento e, na metade, um
bairro que não existe ("Avenida Marcelino Pires, 1649, sala 5 - Jardim Que Não Existe, Dourados - MS"), um em cada UF
que já tinha uma busca com número sem erro de digitação (menos AC, DF e RO). A rua com o número tem de vir em 1º lugar,
no mesmo ponto da busca simples dela. A busca da geração 2026-12-08-ce43353d acha 4 dos 24
([D28](DECISOES.md)).

## O conjunto da geração 2027-01-02-5148bb3f

- **1.949 casos:** 450 das funções puras, 1.112 buscas, 54 de "que rua é esta?", 35 de `postal_code_query` e 298 de
  `postal_code`.
- **Arquivo:** 209 kB compactado (`sabia-conformidade.json.zst`), 3,1 MB de JSON; 7.024 resultados esperados nas buscas.
- **Buscas por tipo:** `trava` 406, `endereco_inteiro` 81, `municipio_estado` 54, `numero_casa` 51, `perto_primeiro` 38,
  `municipio` 37, `base` 30, `erro_digitacao` 30, `bairro` 27, `rua` 27, `prefixo` 27, `rua_comum` 27,
  `normalizacao` 27, `categoria_perto` 27, `marca` 27, `frase_categoria` 27, `numero_casa_estado` 27,
  `numero_casa_perto` 27, `sem_numero` 27, `numero_casa_interior` 26, `rodovia` 26, `numero_casa_erro` 25,
  `quadra_lote` 6, `categoria` 2 (o "hospital <capital>" das outras 25 UFs já está nas travas), `rua_e_bairro` 2,
  `lacuna` 1.
- **Por banco** (buscas e "que rua é esta?"): GO 120, DF 53, SP 48, RJ 42, a base 30, as outras de 36 a 40.
- **Funções puras:** `fold` 35, `address_forms` 34, `looser` 31, `index_text` 24, `name_score`, `name_cover` e
  `name_hits` 23 cada, `options` 21, `house_number_in` 18, `other_place` 17, `street_cover` e `ladder_position` 15 cada,
  `street_parts`, `parse` e `correct` 14 cada, `edit_distance`, `block_in` e `before_state` 13 cada, `same_sound` 12,
  `max_errors` e `neighbours` 11 cada, `other_forms` 10, `closeness` 9, `letter_number` 8, `cell` 7, `dist_m`,
  `distance_to_line`, `closest`, `score` e `label` 4 cada, `cells_around` 2.
- **Os 298 de `postal_code`:** 31 travas, 27 da base e 240 da receita (9 por UF, 7 no DF, que não tem CEP geral de
  cidade, e 8 em GO, em que esse já é uma trava).
- Na geração, fazer o conjunto e a referência conferir levou 5 min.

## Como a geração publica

Depois das travas (etapa `validate`), a etapa `conformance` do `generate.py` faz o conjunto sobre os bancos de
`data/build/`, roda a própria referência contra ele (tem de passar inteira; senão a geração para, sem catálogo) e grava
`data/dist/sabia-conformidade.json.zst` e o `.sha256` ao lado. O `scripts/publish.py` não publica uma geração sem o
conjunto, com o `.sha256` que não bate ou com o conjunto de outra geração ou formato, e sobe os dois arquivos na
release, depois dos pacotes. A etapa build apaga o conjunto da geração anterior em `data/dist/`.

À mão, sobre os bancos de uma release:

```
gh release download 2026-11-10-c17dff60 -R Murkiriel/sabia -p 'sabia-*.sqlite.zst' -D bancos
(cd bancos && for f in *.zst; do zstd -d "$f"; done)
python scripts/build_conformance.py --dbs bancos --out sabia-conformidade.json.zst
python scripts/check_conformance.py sabia-conformidade.json.zst --dbs bancos
python scripts/check_conformance.py conformidade-exemplo.json    # só as funções puras, sem bancos
```

O exemplo versionado sai de `--example conformidade-exemplo.json`; os testes conferem que as funções puras dele são as
da referência de hoje (mudou o código da busca, regenere o exemplo).

## Como um porte usa

1. **Baixe** o conjunto da mesma geração dos bancos que o porte usa: `<release_url>sabia-conformidade.json.zst` do
   `catalogo.json` (ou o exemplo do repositório, para começar sem rede), confira o sha256 com o
   `sabia-conformidade.json.zst.sha256` e descompacte (zstd). Recuse `conformance_version` maior que a conhecida.
2. **Abra os bancos** de `packages` e confira `meta.build_id`: de outra geração, pule os casos dele (e diga).
3. **Escreva o adaptador**, as cinco chamadas da classe `Reference` de
   [`sabia/conformance.py`](../gerador/sabia/conformance.py), que devolvem os mesmos campos que a referência:
   - `unit(fn, args)`: chama a função do porte; as que precisam de regras (`options`, `name_*`, `parse`, `correct`,
     `neighbours`) montam as regras a partir de `rules` e `unit_fixtures` do arquivo, não do banco;
   - `search(db, query, near, limit)`: a busca do porte, cada resultado com `name`, `cls`, `kind`, `municipality`,
     `district`, `lat`, `lng` (em graus; o do número da casa, interpolado), `house_number`, `distance_m` (com `near`) e,
     se o porte os expõe, os critérios `hits`, `house`, `elsewhere`, `kind_match` e `score` (sem eles, só não são
     comparados); o do CEP, com `postal_code` e `radius_m`;
   - `which_street(db, lat, lng)`: a rua, com `distance_m`, ou nada;
   - `postal_code_query(query)`: `{"cep", "words", "head"}`, ou nada;
   - `trace(...)`, opcional, as etapas da análise.
4. **Compare** como em [Como comparar](#como-comparar) e falhe o teste se houver falha.

Em **Kotlin** (Android): as funções puras num teste de JVM comum (JUnit), com o exemplo em `src/test/resources`; as
buscas num teste instrumentado, no aparelho ou no emulador, com os bancos da geração copiados para o armazenamento do
app: o SQLite que vale é o do aparelho (FTS4, sem FTS5). Para o `fold`: `s.lowercase(Locale.ROOT)`, depois
`java.text.Normalizer.normalize(s, Normalizer.Form.NFKD)`, depois tirar cada caractere com classe combinatória
diferente de 0 (`android.icu.lang.UCharacter.getCombiningClass(cp) != 0`; `Character.getType(cp) ==
Character.NON_SPACING_MARK` dá o mesmo no português, não em todas as escritas) e trocar por espaço o que não é letra
nem número (`Character.isLetterOrDigit` não basta: `Character.isLetter(cp) || Character.getType(cp)` em
`DECIMAL_DIGIT_NUMBER`, `LETTER_NUMBER` ou `OTHER_NUMBER`), percorrendo por **code point**.

Em **JavaScript** (web): `s.toLowerCase().normalize("NFKD")`, tirar `/\p{M}/gu` (o mesmo no português; a referência
tira só as marcas de classe combinatória diferente de 0, e marcas como a vogal `ि` do devanágari viram espaço nela: os
casos `informative`), trocar `/[^\p{L}\p{N}]+/gu` por espaço; os tamanhos e índices de palavra por code point
(`[...palavra]`), não por `length`. As buscas com o SQLite da plataforma (num navegador, um SQLite em WebAssembly
compilado com FTS4), os bancos da geração e o mesmo `limit`; o verificador pode ser um teste do Node que lê o
`.json.zst` (por exemplo com um descompactador zstd em WebAssembly) ou o JSON já descompactado.

## Onde um porte costuma divergir

Os casos das funções puras cobrem estes pontos:

- **`fold`:** as minúsculas vêm **antes** da decomposição NFKD. Uma maiúscula que só a decomposição revela (as letras
  matemáticas: "𝐆" vira "G") fica maiúscula: `fold("𝐆𝐨𝐢𝐚̂𝐧𝐢𝐚")` é `"Goiania"`, não `"goiania"` (o FTS4 acha do
  mesmo jeito, porque o tokenizador `simple` põe em minúscula as letras ASCII da consulta; o município citado e o
  vocabulário, não). "º" e "ª" viram "o" e "a" ("nº" é o conector `no`), o hífen suave e a junção de largura zero
  separam palavras, "ß", "æ", "ø" e "đ" ficam. Os casos de outras escritas são `informative`.
- **Números:** "dígito" é o decimal do Unicode, como o `str.isdigit` do Python (na prática, 0 a 9 depois do `fold`);
  um número por extenso casa só inteiro ("10" e "dez", nunca "dezesseis"); no índice, "um" e "uma" não ganham o "1"
  (`index_text("Rua Um")` é `"rua um"`), só o "1" ganha o "um". A exceção é o dia primeiro: `"Rua Um de Maio"` é
  `"rua um 1 de maio"`.
- **O número de mais de uma palavra, o romano e o ordinal** (`numerals.find`): o algarismo entra depois da última palavra
  do número, e as formas de cada palavra continuam (`"rua vinte 20 e cinco 5 25 de marco"`). "Quinze Dezesseis" são dois
  números; o romano de uma letra só conta no fim do nome, depois de "Pedro", "João", "Paulo" ou "Pio"; e o "vi" de
  "Bem-te-vi" não conta. `name_score` e `name_cover` leem o nome dos dois jeitos e ficam com o melhor.
- **Distância de edição:** a de transposição simples (OSA), não a de Damerau completa: `edit_distance("ca", "abc")` é 3.
- **Tamanhos por code point**, não por unidade UTF-16 (`String.length` do Kotlin e do JavaScript), em `max_errors`, no
  prefixo da última palavra e no desempate pelo tamanho do nome.
- **Ordem das alternativas** (`options`): a própria palavra primeiro, depois as outras em ordem de code point de
  `(termo, inteiro?)`; as combinações seguem o produto cartesiano (a última palavra varia mais rápido), cortado em
  `MAX_COMBINATIONS` (16). Uma ordem diferente muda quais combinações sobram.
- **Consultas:** uma `MATCH` por combinação, cada uma com `LIMIT 2000` (`MAX_ROWS`), na ordem do `docid`; nada de `OR`
  dentro da `MATCH`. A busca no vocabulário compara bytes (`word >= ? AND word < ?||'{'`).
- **Nota:** a soma na ordem de `search.score` e arredondada a 9 casas antes de ordenar (`round` do Python, metade
  para o par sobre o valor binário); compare com tolerância. A distância é a do plano local com o cosseno da latitude
  média (`geo.dist_m`), e `closeness` usa `log10`.
- **Coordenadas:** inteiros do banco ÷ 100.000; o "que rua é esta?" mede num plano local com o cosseno da latitude do
  ponto, e o ponto do número da casa interpola lat e lng separadamente entre os degraus.

## Lacunas conhecidas

`-16.68, -49.25` (coordenada digitada) não acha nada: a referência não faz essa busca. Fica no conjunto (`type:
"lacuna"`, `known_gap: true`) com o resultado vazio; um porte que já a resolva recebe aviso, não falha.

## O que fica de fora

- **Juntar vários bancos:** [`CONSUMO.md`](CONSUMO.md) e [`CEP.md`](CEP.md) mandam rodar a busca em cada estado
  instalado e juntar, mas a referência busca um banco por vez; cada caso tem um banco só.
- **O bairro de um ponto** (os polígonos de `district`) e o "mais perto" fora da busca por categoria não estão em
  `search.py` e não têm casos.

## O catálogo

O conjunto está no `catalogo.json`, numa chave de topo ao lado de `base` e `states`:

```
"conformance": {
  "file": "sabia-conformidade.json.zst",   o arquivo na release (release_url + file)
  "bytes": 132575,                         o tamanho do .zst
  "sha256": "...",                         o mesmo do .sha256 ao lado
  "bytes_unpacked": 1870246,               o tamanho do JSON
  "conformance_version": 1,                a versão do formato do conjunto
  "cases": {"unit": 241, "search": 640, "which_street": 54}      os casos de cada seção
}
```
