# Sabiá — busca de lugares sem internet, por estado

**Busca offline de lugares no Brasil**, a partir do OpenStreetMap e de dados abertos: cidades, bairros, ruas,
endereços com número, CEPs, rodovias e pontos de interesse (postos, borracharias, hospitais, pedágios…) num banco SQLite
pequeno por estado, pronto para buscar no celular sem sinal. O nome vem do trocadilho: o Sabiá **sabia** onde fica.

> **Aviso.** Os dados vêm do OpenStreetMap e de cadastros públicos e podem estar incompletos ou errados.

**Índice:** [`catalogo.json`](catalogo.json) · **Pacotes:** [releases](https://github.com/Murkiriel/sabia/releases)
(a etiqueta de cada uma é o `build_id` da geração)

## Situação

Em 2026-11-11:

| Item | Como está |
|---|---|
| Geração publicada | `2026-11-10-c17dff60`: OpenStreetMap de 2026-11-09, formato 1, com todas as fontes da seção [Licença e atribuição](#licença-e-atribuição). A mais recente está sempre em [Baixar e usar](#baixar-e-usar) e no `built_at` do [`catalogo.json`](catalogo.json) |
| Próxima geração | Por volta de 2026-12-09: uma a cada 29 dias ([Geração e reprodutibilidade](#geração-e-reprodutibilidade)) |
| Pacotes | 28 arquivos por geração (a base e os 27 estados): 376 MB para baixar, 1,35 GB descompactados |
| Gerações no ar | As 3 mais recentes; hoje são 2 |
| Formato | SQLite com FTS4, compactado em zstd: [`docs/FORMATO.md`](docs/FORMATO.md) (tabelas novas são acrescentadas sem mudar a versão); catálogo no `schema` 1 |
| Repositório | Público desde 2026-11-11; as decisões e as medições que levaram ao formato estão em [`docs/DECISOES.md`](docs/DECISOES.md) |

## Baixar e usar

### Baixar por estado

<!-- downloads:start -->
Geração **2026-12-08-ce43353d**: OpenStreetMap de 2026-12-07, formato 1. Baixe a base e os estados que quiser; confira o sha256 pelo [`catalogo.json`](catalogo.json).

| Pacote | Arquivo | Tamanho |
|---|---|---:|
| **Base** (os municípios do Brasil e as rodovias federais) | [sabia-base.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-base.sqlite.zst) | 0,4 MB |
| Acre (AC) | [sabia-AC.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-AC.sqlite.zst) | 1,5 MB |
| Alagoas (AL) | [sabia-AL.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-AL.sqlite.zst) | 3,7 MB |
| Amapá (AP) | [sabia-AP.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-AP.sqlite.zst) | 1,3 MB |
| Amazonas (AM) | [sabia-AM.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-AM.sqlite.zst) | 5,5 MB |
| Bahia (BA) | [sabia-BA.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-BA.sqlite.zst) | 21,3 MB |
| Ceará (CE) | [sabia-CE.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-CE.sqlite.zst) | 11,7 MB |
| Distrito Federal (DF) | [sabia-DF.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-DF.sqlite.zst) | 2,6 MB |
| Espírito Santo (ES) | [sabia-ES.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-ES.sqlite.zst) | 8,0 MB |
| Goiás (GO) | [sabia-GO.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-GO.sqlite.zst) | 11,6 MB |
| Maranhão (MA) | [sabia-MA.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-MA.sqlite.zst) | 7,9 MB |
| Mato Grosso (MT) | [sabia-MT.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-MT.sqlite.zst) | 8,5 MB |
| Mato Grosso do Sul (MS) | [sabia-MS.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-MS.sqlite.zst) | 7,3 MB |
| Minas Gerais (MG) | [sabia-MG.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-MG.sqlite.zst) | 47,4 MB |
| Pará (PA) | [sabia-PA.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-PA.sqlite.zst) | 9,1 MB |
| Paraíba (PB) | [sabia-PB.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-PB.sqlite.zst) | 6,5 MB |
| Paraná (PR) | [sabia-PR.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-PR.sqlite.zst) | 26,1 MB |
| Pernambuco (PE) | [sabia-PE.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-PE.sqlite.zst) | 12,5 MB |
| Piauí (PI) | [sabia-PI.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-PI.sqlite.zst) | 5,8 MB |
| Rio Grande do Norte (RN) | [sabia-RN.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-RN.sqlite.zst) | 5,9 MB |
| Rio Grande do Sul (RS) | [sabia-RS.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-RS.sqlite.zst) | 30,3 MB |
| Rio de Janeiro (RJ) | [sabia-RJ.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-RJ.sqlite.zst) | 21,8 MB |
| Rondônia (RO) | [sabia-RO.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-RO.sqlite.zst) | 3,6 MB |
| Roraima (RR) | [sabia-RR.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-RR.sqlite.zst) | 1,5 MB |
| Santa Catarina (SC) | [sabia-SC.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-SC.sqlite.zst) | 22,2 MB |
| São Paulo (SP) | [sabia-SP.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-SP.sqlite.zst) | 87,6 MB |
| Sergipe (SE) | [sabia-SE.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-SE.sqlite.zst) | 3,7 MB |
| Tocantins (TO) | [sabia-TO.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2026-12-08-ce43353d/sabia-TO.sqlite.zst) | 3,5 MB |
<!-- downloads:end -->

### Usar

Com os pacotes instalados, dá para:

1. **Buscar sem internet:** "Rua 10, Setor Oeste", "Avenida Brasil, 1500, Anápolis", "70040-010", "posto ipiranga
   anápolis", "br-153 anápolis", "BR-060 km 120".
2. **Dizer "que rua é esta?"** a partir de uma coordenada (o traçado simplificado de cada rua vai no pacote).
3. **Achar o mais perto** por categoria: "posto", "borracharia", "hospital".

Para instalar:

1. Leia o `catalogo.json` e escolha os pacotes: a **base** (todos os municípios do país) e os estados que interessam,
   pelo `bbox`.
2. Baixe cada arquivo de `release_url` + `file` e confira o `sha256`. Use sempre o `release_url` do catálogo, não um
   link fixo de release.
3. Descompacte (zstd) uma vez e abra o `.sqlite` no lugar, só leitura.
4. Confira `meta.format_version` e **recuse uma versão maior** que a que o seu código conhece.

Como buscar (as regras que quem consome aplica sobre o pacote), achar a rua de um ponto e o mais perto:
[`docs/CONSUMO.md`](docs/CONSUMO.md); a busca por CEP: [`docs/CEP.md`](docs/CEP.md). A busca de referência, a mesma que as travas usam, está em
[`gerador/sabia/search.py`](gerador/sabia/search.py). Para conferir que um porte da busca (Kotlin, JavaScript...) dá os
mesmos resultados que a de referência, cada release traz um conjunto de casos de conformidade:
[`docs/CONFORMIDADE.md`](docs/CONFORMIDADE.md).

## Formato

```
sabia-base.sqlite.zst    os 5.571 municípios (nome, UF, ponto da sede, código do IBGE), as rodovias federais e a
                         cidade de cada começo de CEP
sabia-<UF>.sqlite.zst    o estado: registros, índice de busca, traçados das ruas, bairros, números das casas, CEPs,
                         tabelas de busca
catalogo.json            o índice: tamanho, sha256, retângulo e contagens de cada pacote, e a versão do formato
```

Cada pacote é um banco **SQLite com índice FTS4**, que o SQLite do Android (desde o 3.22) lê sem biblioteca a mais,
compactado em **zstd** e descompactado uma vez, na instalação. Um estado não depende do vizinho: cada um pode ser
instalado e atualizado sozinho. Tabelas, colunas e codificações: [`docs/FORMATO.md`](docs/FORMATO.md).

Tamanhos da geração 2026-11-10-c17dff60 (banco aberto, o espaço no aparelho, e compactado, o download):

| Pacote | Registros | Banco | Compactado (zstd 19) |
|---|---:|---:|---:|
| Base (5.571 municípios, 172 rodovias federais) | 5.743 | 1,3 MB | 0,4 MB |
| Amapá (AP), o menor | 12.176 | 4,7 MB | 1,3 MB |
| Distrito Federal (DF) | 46.307 | 11,1 MB | 2,6 MB |
| Goiás (GO) | 138.188 | 40,7 MB | 10,9 MB |
| São Paulo (SP), o maior | 976.272 | 323,7 MB | 90,2 MB |
| **Brasil inteiro** (a base e as 27 UFs) | 4.007.858 | 1.354,9 MB | 376,4 MB |

Os de cada estado estão no `catalogo.json` (`bytes_db` e `bytes`).

### `catalogo.json`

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
contract           o mesmo catálogo no contrato comum aos quatro geradores (v1): ver docs/CATALOGO.md#sabia
  name             nome do estado (só em states)
  file             nome do arquivo na release (.sqlite.zst)
  bytes            tamanho do arquivo compactado
  sha256           para conferir o download
  bytes_db         tamanho do banco descompactado (o espaço no aparelho)
  bbox             [lat mín, lon mín, lat máx, lon máx] dos municípios do estado (na base, o Brasil), arredondado
                   para fora; use para escolher o que baixar. Latitude primeiro, ao contrário do GeoJSON; graus
                   WGS84, como as coordenadas dos bancos (inteiros × 100.000, lat e lng): docs/FORMATO.md
  counts           registros por classe (place, street, road, poi), bairros (district), pedaços de traçado
                   (street_line), municípios, o total (items), as ruas com número das casas (house_number), os
                   degraus da escada de números delas (house_number_rungs) e os CEPs (postal_code); na base, só
                   municipality, road e os começos de CEP (postal_area)
```

**Coordenadas e ordem do `bbox`.** Tudo em WGS84 (EPSG:4326) e com a **latitude primeiro**: `lat` e `lng` no banco
(inteiros, graus × 100.000) e `[lat_min, lon_min, lat_max, lon_max]` no `bbox` do catálogo (no DF,
`[-16.05, -48.29, -15.5, -47.3]`). É o contrário do GeoJSON: não passe o `bbox` direto para uma biblioteca de
GeoJSON. A ordem fica assim no formato 1 ([`docs/DECISOES.md`](docs/DECISOES.md), D13).

## Cobertura e limitações

- **As 27 UFs e todos os municípios do IBGE**; um registro fica no estado do município que o contém, pela malha
  municipal do IBGE.
- **O número da casa só existe onde o CNEFE casa com uma rua do mapa**: nos nove estados medidos, foram para uma rua
  de 57% (BA) a 89% (SP) dos endereços que têm número. A posição é a de um endereço do CNEFE ou interpolada entre os
  vizinhos, e em parte dos casos fica a mais de 100 m. O endereço "SN" com quadra e lote, quase dois terços dos de
  Goiás, fica sem número ([`docs/ENDERECOS.md`](docs/ENDERECOS.md)).
- **O CEP é o do Censo 2022 e o do mapa**, não a lista de hoje dos Correios, que é paga: um CEP novo pode faltar (a busca
  responde pelos vizinhos, dizendo que é aproximado), e o ponto erra por mais de 2 km em 0,6 a 2,5% dos CEPs de rua,
  conforme a fonte com que se confere ([`docs/CEP.md`](docs/CEP.md)).
- **A ordem dos resultados é de quem consome:** o FTS4 não ordena por relevância, e as regras (correção de erros de
  digitação, município citado, categorias, nota) estão em [`docs/CONSUMO.md`](docs/CONSUMO.md).
- **"Que rua é esta?"** responde só até ~75 m de uma via com nome.
- **Posição sem conferência no mapa:** os postos que só a ANP tem entram no ponto declarado à ANP, marcados na tabela
  `item_source`.
- **Faltam escolas de verdade:** a do cadastro do INEP que fica a até 100 m de outra do mapa, ou que tem o nome de uma
  do município, só entra se for provado que são duas; e o cadastro não dá o ponto de uma em cada cinco
  ([`docs/DECISOES.md`](docs/DECISOES.md), D16).
- **Os dados são os das fontes no dia da geração**, com as lacunas delas; a cada 29 dias o pacote fica mais velho que
  o mapa e as rotas, que saem toda semana.

## Geração e reprodutibilidade

O conjunto é gerado de novo **a cada 29 dias**, com o extrato do Brasil mais recente do OpenStreetMap, pelo GitHub
Actions (workflow [`gerar`](.github/workflows/gerar.yml), com disparos às 03:47 e 09:47 de Brasília). Cada geração é
uma release nova; o `catalogo.json` da raiz sempre aponta para a mais recente. Ficam no ar as **3 gerações mais
recentes**: use sempre o `release_url` do `catalogo.json`, não um link fixo de release. Cada estado é independente:
dá para atualizar um sem mexer nos outros.

Uma geração só é publicada se passar nas travas: 413 buscas de verdade (10 ou mais em cada uma das 27 UFs) com o resultado esperado, todos os municípios do
IBGE presentes, nenhuma queda grande de registros em relação à geração anterior, e o banco abrindo e respondendo igual
no SQLite 3.22 (o do Android 10). Como é gerado: [`gerador/README.md`](gerador/README.md).

**Só a geração corrente é reproduzível**, e só enquanto as fontes ainda servem os mesmos dados; gerações antigas não
podem ser refeitas. O que fica no git: o código (`generator_commit` do `catalogo.json`), o Python 3.12, as
dependências travadas com versão e hash ([`gerador/requirements.txt`](gerador/requirements.txt), gerado do
`requirements.in` e instalado com `pip install --require-hashes`; as versões são as que a geração
2026-11-10-c17dff60 instalou), as actions fixadas pelo SHA do commit e as cópias versionadas do IBGE (malha e
municípios), do SNV, das rodovias estaduais, da ANAC e da PRF, conferidas pelo sha256.

O que **não é arquivado**:

- o extrato do OpenStreetMap "latest" do openstreetmap.fr, trocado todo dia (em 2026-11-11 o endereço já servia
  outro extrato que o da geração 2026-11-10-c17dff60); o `catalogo.json` guarda só a data e o md5 dele;
- as fontes baixadas na hora, sem versão fixa: Overture (a versão mais nova da listagem), CNES (refeito todo dia),
  GeoNames, Wikidata (consulta SPARQL), ANP (API), as escolas do INEP, CNEFE e a Base de Localidades do IBGE. A data de
  cada uma vai no `geracao.json` do artefato da geração no Actions (guardado por 14 dias), não o conteúdo. Das pequenas
  (localidades do IBGE, GeoNames, Wikidata, ANP e INEP) fica só a última cópia boa, na release `fontes-ultima`, que não
  tem pacotes: serve para a geração seguinte sair se a fonte não responder, e as notas da release dizem quando isso
  aconteceu.

Com as mesmas entradas, o gerador dá os mesmos pacotes, byte a byte.

## Licença e atribuição

Os **pacotes** são uma base derivada do OpenStreetMap, distribuída sob a **Open Database License (ODbL) 1.0** (texto
em [`LICENSE`](LICENSE)).

- Cite "© colaboradores do OpenStreetMap".
- Se você publicar uma base derivada destes pacotes, ela precisa manter a ODbL.

Outras fontes, citadas no `attribution` do `catalogo.json` e na tabela `meta` de cada banco:

- os municípios e as localidades (povoados, vilas, aldeias, quilombos): IBGE;
- os limites municipais: IBGE, que publica a Malha Municipal Digital e os derivados dela sob licença compatível com a
  CC BY 4.0 ([nota metodológica](https://biblioteca.ibge.gov.br/visualizacao/livros/liv102169.pdf), p. 8);
- os postos da Polícia Rodoviária Federal nas rodovias concedidas: ANTT, dados abertos (Creative Commons
  Atribuição);
- os hospitais, UPAs e prontos-socorros abertos 24 horas: CNES, Cadastro Nacional de Estabelecimentos de Saúde
  (Ministério da Saúde, dados abertos);
- lojas, restaurantes, oficinas e outros lugares de comércio e serviço: Overture Maps Foundation, sob a CDLA
  Permissive 2.0 (<https://cdla.dev/permissive-2-0/>);
- os quilômetros das rodovias federais ("BR-060 km 120"): Sistema Nacional de Viação do DNIT, dados abertos;
- os das rodovias estaduais ("SP-330 km 50"), calculados de: em São Paulo, a
  [malha](https://dadosabertos.sp.gov.br/dataset/sistema-rodoviario-estadual) e as
  [placas](https://dadosabertos.sp.gov.br/dataset/sinalizacao-vertical) do DER-SP
  ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) e os marcos das concessões da
  [Artesp](https://dadosabertos.artesp.sp.gov.br/dataset/programacao-de-obras) (Creative Commons Atribuição); em Goiás,
  a malha da GOINFRA (Sistema Rodoviário do Estado de Goiás);
- os aeródromos públicos e privados: ANAC, dados abertos;
- nomes alternativos e pontos turísticos: GeoNames (<https://www.geonames.org/>, CC BY 4.0) e Wikidata (CC0);
- os postos de combustível em operação: ANP, cadastro de revendedores;
- as escolas ativas: INEP, Catálogo de Escolas (Censo Escolar 2025), no arquivo do pacote geobr, do Ipea;
- o número das casas e os CEPs: IBGE, Cadastro Nacional de Endereços para Fins Estatísticos (CNEFE) do Censo 2022 (os
  CEPs, também do OpenStreetMap).

O **código** (pasta `gerador/`) é **MIT** ([`gerador/LICENSE`](gerador/LICENSE)).

## Convenções

- Nomes de arquivos e pastas de dados e documentos: português, sem acento, sem espaço (`catalogo.json`,
  `sabia-GO.sqlite.zst`, `DECISOES.md`). Exceção: os nomes que o ecossistema espera (`README.md`, `LICENSE`,
  `requirements.in`, `requirements.txt`).
- Código: nomes de variáveis, funções, classes, módulos e arquivos de código em inglês; siglas como são (`osm`,
  `ibge`, `uf`). Opções de linha de comando e identificadores de automação também.
- Formato dos dados: tabelas e colunas do banco, chaves do `catalogo.json` e valores com significado em inglês.
- Comentários, docstrings, documentação, mensagens de log e de erro, notas das releases, nomes dos passos do workflow e
  mensagens de commit: português.
- Datas em `AAAA-MM-DD`; horários do catálogo em UTC.
- Commits só com a identidade anônima do GitHub (`…@users.noreply.github.com`).

## Projetos irmãos

Quatro geradores independentes de dados abertos do Brasil para uso offline, um pacote por UF:

- [**Carcará**](https://github.com/Murkiriel/carcara): o mapa base, em PMTiles.
- [**Andorinha**](https://github.com/Murkiriel/andorinha): as rotas, em tiles do Valhalla.
- **Sabiá** (este): a busca de lugares e endereços, em SQLite.
- [**Pardal**](https://github.com/Murkiriel/pardal): os radares e os limites de velocidade, em CSV, GeoJSON, KML, GPX
  e SQLite.

Os quatro dividem o país nas mesmas 27 UFs, pelos limites do IBGE, e publicam um `catalogo.json` com o `sha256` de
cada arquivo e o `bbox` de cada UF em `[lat_min, lon_min, lat_max, lon_max]`, no WGS84. Carcará, Andorinha e Sabiá
seguem o mesmo molde de catálogo e de release (`schema` 1, `build_id` como etiqueta da release, `release_url`,
`base` e `states`) e dão o mesmo `bbox` para cada UF; o catálogo do Pardal tem formato próprio (`ufs`). O Sabiá e o
Andorinha leem o mesmo extrato do OpenStreetMap, e com o mesmo extrato o `build_id` dos dois termina com os mesmos 8
caracteres do md5 (`c17dff60` nas gerações publicadas em 2026-11-11). O banco SQLite do Pardal segue as mesmas
convenções do Sabiá: coordenadas em inteiros × 100.000, latitude primeiro, e a mesma célula do zoom 13.

## English

**Sabiá** builds offline place search packs for Brazil from OpenStreetMap and Brazilian open data (rebuilt every 29
days): one small SQLite database per state with an FTS4 index (readable by Android's built-in SQLite), with cities,
neighbourhoods, streets, highways, points of interest, house numbers and postal codes (CEP), plus simplified street
lines for reverse lookup, and a national base pack with every municipality. Packs are GitHub release assets indexed by
[`catalogo.json`](catalogo.json). Coordinates are WGS84, latitude first (also in the catalogue `bbox`:
`[lat_min, lon_min, lat_max, lon_max]`, unlike GeoJSON). Only the current generation is reproducible: dependencies are
locked with hashes and actions pinned by commit SHA, but the inputs (the "latest" OpenStreetMap extract and the other
live sources) are not archived. Data under the ODbL 1.0 (© OpenStreetMap contributors); generator code under MIT.
Sister projects: basemap ([Carcará](https://github.com/Murkiriel/carcara)), routing
([Andorinha](https://github.com/Murkiriel/andorinha)) and speed cameras and limits
([Pardal](https://github.com/Murkiriel/pardal)).

<sub>Palavras-chave: busca offline Brasil, geocodificação offline, geocoding Brasil, endereços Brasil, CEP, SQLite FTS4,
OpenStreetMap Brasil, CNEFE, pontos de interesse, busca sem internet.</sub>
