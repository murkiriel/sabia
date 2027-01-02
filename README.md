# Sabiá — busca de lugares sem internet, por estado

[![testes](https://github.com/Murkiriel/sabia/actions/workflows/testes.yml/badge.svg)](https://github.com/Murkiriel/sabia/actions/workflows/testes.yml)
[![gerar](https://github.com/Murkiriel/sabia/actions/workflows/gerar.yml/badge.svg)](https://github.com/Murkiriel/sabia/actions/workflows/gerar.yml)

**Para quem faz um aplicativo, um site ou um script que precisa achar lugares no Brasil sem internet.** Um banco SQLite
por estado, com cidades, bairros, ruas, número da casa, CEP, rodovias e comércios (postos, borracharias, hospitais,
pedágios…), lido pelo SQLite do próprio aparelho, sem servidor e sem cobrança por consulta. Os dados são abertos:
OpenStreetMap, Censo 2022 do IBGE e outros cadastros. O nome vem do trocadilho: o Sabiá **sabia** onde fica.

![Busca por "avenida t 63 1000 goiânia" no pacote de Goiás: o primeiro resultado é a Avenida T-63, 1000, no Setor Jardim América, marcada no mapa de ruas](docs/img/busca.png)

<sub>A busca de referência no pacote publicado de Goiás; o mapa é o traçado de ruas que vem dentro do pacote.
© colaboradores do OpenStreetMap; número da casa: IBGE (CNEFE).</sub>

| | |
|---|---|
| O Brasil inteiro | 379 MB para baixar, em 28 arquivos (a base e os 27 estados); um estado vai de 1,3 MB (AP) a 87,6 MB (SP) |
| O que tem | 1,6 milhão de ruas (1,0 milhão com número de casa), 2,1 milhões de comércios e serviços, os 5.571 municípios |
| Onde roda | SQLite com FTS4, o que o Android tem desde a versão 10; para descompactar, zstd |
| De quando é | uma geração nova a cada 29 dias; a data está em [Baixar por estado](#baixar-por-estado) |
| CEP | entra nas gerações feitas depois de 2026-12-25 |

Números da geração 2026-12-08-ce43353d. Quanto acerta, quanto erra e o que não faz: [`docs/QUALIDADE.md`](docs/QUALIDADE.md).

## Experimente

Só com o Python, sem instalar nada (para descompactar, Python 3.14, o módulo `zstandard` ou o programa `zstd`):

```
curl -sSO https://raw.githubusercontent.com/Murkiriel/sabia/main/exemplos/buscar.py
python3 buscar.py SE "rodoviaria aracaju"
```

```
Rodoviária de Aracaju  [amenity=bus_station]  Aracaju  -10.91661,-37.08863
```

O programa baixa o pacote de Sergipe (3,7 MB), confere o `sha256` e busca. É um começo de leitor, não a busca completa:
ver [`exemplos/`](exemplos/), com o mesmo trecho em Kotlin, e [como usar os pacotes](#usar).

> **Aviso.** Os dados vêm do OpenStreetMap e de cadastros públicos e podem estar incompletos ou errados.

**Índice:** [`catalogo.json`](catalogo.json) · **Pacotes:** [releases](https://github.com/Murkiriel/sabia/releases)
(a etiqueta de cada uma é o `build_id` da geração) · **Ajudar:** [`CONTRIBUTING.md`](CONTRIBUTING.md)

## Baixar e usar

### Baixar por estado

<!-- downloads:start -->
Geração **2027-01-02-5148bb3f**: OpenStreetMap de 2027-01-01, formato 1. Baixe a base e os estados que quiser; confira o sha256 pelo [`catalogo.json`](catalogo.json).

| Pacote | Arquivo | Tamanho |
|---|---|---:|
| **Base** (os municípios do Brasil e as rodovias federais) | [sabia-base.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-base.sqlite.zst) | 0,5 MB |
| Acre (AC) | [sabia-AC.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-AC.sqlite.zst) | 1,6 MB |
| Alagoas (AL) | [sabia-AL.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-AL.sqlite.zst) | 4,2 MB |
| Amapá (AP) | [sabia-AP.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-AP.sqlite.zst) | 1,4 MB |
| Amazonas (AM) | [sabia-AM.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-AM.sqlite.zst) | 5,6 MB |
| Bahia (BA) | [sabia-BA.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-BA.sqlite.zst) | 23,9 MB |
| Ceará (CE) | [sabia-CE.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-CE.sqlite.zst) | 13,5 MB |
| Distrito Federal (DF) | [sabia-DF.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-DF.sqlite.zst) | 4,1 MB |
| Espírito Santo (ES) | [sabia-ES.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-ES.sqlite.zst) | 9,1 MB |
| Goiás (GO) | [sabia-GO.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-GO.sqlite.zst) | 15,2 MB |
| Maranhão (MA) | [sabia-MA.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-MA.sqlite.zst) | 9,0 MB |
| Mato Grosso (MT) | [sabia-MT.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-MT.sqlite.zst) | 9,8 MB |
| Mato Grosso do Sul (MS) | [sabia-MS.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-MS.sqlite.zst) | 7,9 MB |
| Minas Gerais (MG) | [sabia-MG.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-MG.sqlite.zst) | 51,9 MB |
| Pará (PA) | [sabia-PA.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-PA.sqlite.zst) | 10,5 MB |
| Paraíba (PB) | [sabia-PB.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-PB.sqlite.zst) | 7,3 MB |
| Paraná (PR) | [sabia-PR.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-PR.sqlite.zst) | 29,8 MB |
| Pernambuco (PE) | [sabia-PE.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-PE.sqlite.zst) | 14,2 MB |
| Piauí (PI) | [sabia-PI.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-PI.sqlite.zst) | 6,1 MB |
| Rio Grande do Norte (RN) | [sabia-RN.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-RN.sqlite.zst) | 6,7 MB |
| Rio Grande do Sul (RS) | [sabia-RS.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-RS.sqlite.zst) | 33,9 MB |
| Rio de Janeiro (RJ) | [sabia-RJ.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-RJ.sqlite.zst) | 26,4 MB |
| Rondônia (RO) | [sabia-RO.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-RO.sqlite.zst) | 3,9 MB |
| Roraima (RR) | [sabia-RR.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-RR.sqlite.zst) | 1,5 MB |
| Santa Catarina (SC) | [sabia-SC.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-SC.sqlite.zst) | 24,9 MB |
| São Paulo (SP) | [sabia-SP.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-SP.sqlite.zst) | 106,9 MB |
| Sergipe (SE) | [sabia-SE.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-SE.sqlite.zst) | 4,1 MB |
| Tocantins (TO) | [sabia-TO.sqlite.zst](https://github.com/murkiriel/sabia/releases/download/2027-01-02-5148bb3f/sabia-TO.sqlite.zst) | 3,3 MB |
<!-- downloads:end -->

### Usar

Com os pacotes instalados, dá para:

1. **Buscar sem internet:** "Rua 10, Setor Oeste", "Avenida Brasil, 1500, Anápolis", "70040-010", "posto ipiranga
   anápolis", "br-153 anápolis", "BR-060 km 120"; e o endereço inteiro, como vem num recibo: "Av. Anhanguera, 5000, bloco
   B, apto 101 - Jardim Tal, Goiânia - GO".
2. **Dizer "que rua é esta?"** a partir de uma coordenada (o traçado simplificado de cada rua vai no pacote).
3. **Achar o mais perto** por categoria: "posto", "borracharia", "hospital".

Para instalar (um exemplo pronto, em Python e em Kotlin: [`exemplos/`](exemplos/)):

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

O que cada chave do [`catalogo.json`](catalogo.json) diz, e os tamanhos dos pacotes abertos:
[`docs/FORMATO.md`](docs/FORMATO.md#catalogojson); o contrato comum aos quatro geradores:
[`docs/CATALOGO.md`](docs/CATALOGO.md#sabia). Tudo em WGS84 e com a **latitude primeiro**, também no `bbox` do catálogo
(`[lat_min, lon_min, lat_max, lon_max]`, ao contrário do GeoJSON).

## Cobertura e limitações

- **As 27 UFs e todos os municípios do IBGE**; um registro fica no estado do município que o contém, pela malha
  municipal do IBGE.
- **O número da casa só existe onde o CNEFE casa com uma rua do mapa**: nos nove estados medidos, foram para uma rua
  de 57% (BA) a 89% (SP) dos endereços que têm número. A posição é a de um endereço do CNEFE ou interpolada entre os
  vizinhos, e em parte dos casos fica a mais de 100 m. O endereço "SN" com quadra e lote, 42% dos de
  Goiás, vai para o ponto da quadra na rua, não para o do lote ([`docs/ENDERECOS.md`](docs/ENDERECOS.md)).
- **O CEP é o do Censo 2022 e o do mapa**, não a lista de hoje dos Correios, que é paga: um CEP novo pode faltar (a busca
  responde pelos vizinhos, dizendo que é aproximado), e o ponto erra por mais de 2 km em 0,6 a 2,5% dos CEPs de rua,
  conforme a fonte com que se confere ([`docs/CEP.md`](docs/CEP.md)).
- **A ordem dos resultados é de quem consome:** o FTS4 não ordena por relevância, e as regras (correção de erros de
  digitação, município citado, categorias, nota) estão em [`docs/CONSUMO.md`](docs/CONSUMO.md).
- **Um endereço só se acha se o mapa tem a rua com aquele nome:** de 1.296 endereços de cadastros públicos, 22% ficam sem
  resposta, quase todos por isso; os outros mostram a rua ([`docs/QUALIDADE.md`](docs/QUALIDADE.md)).
- **"Que rua é esta?"** responde só até ~75 m de uma via com nome.
- **Posição sem conferência no mapa:** os postos que só a ANP tem entram no ponto declarado à ANP, marcados na tabela
  `item_source`.
- **Faltam escolas de verdade:** a do cadastro do INEP que fica a até 100 m de outra do mapa, ou que tem o nome de uma
  do município, só entra se for provado que são duas; e o cadastro não dá o ponto de uma em cada cinco
  ([`docs/DECISOES.md`](docs/DECISOES.md), D16).
- **Os dados são os das fontes no dia da geração**, com as lacunas delas; a cada 29 dias o pacote fica mais velho que
  o mapa e as rotas, que saem toda semana.

## Situação

| Item | Como está |
|---|---|
| Geração publicada | A mais recente está sempre em [Baixar e usar](#baixar-e-usar), que cada geração reescreve, e no `built_at` do [`catalogo.json`](catalogo.json); as fontes, em [Licença e atribuição](#licença-e-atribuição) |
| Próxima geração | 29 dias depois dela ([Geração e reprodutibilidade](#geração-e-reprodutibilidade)) |
| Pacotes | 28 arquivos por geração (a base e os 27 estados); na 2026-12-08-ce43353d, 379 MB para baixar e 1,37 GB descompactados |
| Gerações no ar | As 3 mais recentes |
| Formato | SQLite com FTS4, compactado em zstd: [`docs/FORMATO.md`](docs/FORMATO.md) (tabelas novas são acrescentadas sem mudar a versão); catálogo no `schema` 1 |
| Repositório | Público desde 2026-11-11; as decisões e as medições que levaram ao formato estão em [`docs/DECISOES.md`](docs/DECISOES.md) |

## Geração e reprodutibilidade

O conjunto é gerado de novo **a cada 29 dias**, com o extrato do Brasil mais recente do OpenStreetMap, pelo GitHub
Actions (workflow [`gerar`](.github/workflows/gerar.yml), com disparos às 03:47 e 09:47 de Brasília). Cada geração é
uma release nova; o `catalogo.json` da raiz sempre aponta para a mais recente. Ficam no ar as **3 gerações mais
recentes**: use sempre o `release_url` do `catalogo.json`, não um link fixo de release. Cada estado é independente:
dá para atualizar um sem mexer nos outros.

Uma geração só é publicada se passar nas travas: 437 buscas de verdade (10 ou mais em cada uma das 27 UFs) com o resultado esperado, todos os municípios do
IBGE presentes, nenhuma queda grande de registros em relação à geração anterior, e o banco abrindo e respondendo igual
no SQLite 3.22 (o do Android 10). Como é gerado: [`gerador/README.md`](gerador/README.md).

**Só a geração corrente é reproduzível**, e só enquanto as fontes ainda servem os mesmos dados; gerações antigas não
podem ser refeitas. O que fica no git: o código (`generator_commit` do `catalogo.json`), o Python 3.12, as
dependências travadas com versão e hash ([`gerador/requirements.txt`](gerador/requirements.txt), gerado do
`requirements.in` e instalado com `pip install --require-hashes`; as versões são as que a geração
2026-11-10-c17dff60 instalou, menos a do pyarrow, que em 2027-01-02 subiu para a 26.0.1 por um alerta de segurança), as
actions fixadas pelo SHA do commit e as cópias versionadas do IBGE (malha e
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
lines for reverse lookup, and a national base pack with every municipality. In Goiás, where many addresses
are block and lot with no house number, the pack also has the point of each block on each street. The whole country is a 379 MB download
(1.3 to 87.6 MB per state; generation 2026-12-08). Try it with Python alone: [`exemplos/buscar.py`](exemplos/buscar.py);
accuracy and limits, measured: [`docs/QUALIDADE.md`](docs/QUALIDADE.md) (in Portuguese). Packs are GitHub release
assets indexed by [`catalogo.json`](catalogo.json). Coordinates are WGS84, latitude first (also in the catalogue `bbox`:
`[lat_min, lon_min, lat_max, lon_max]`, unlike GeoJSON). Only the current generation is reproducible: dependencies are
locked with hashes and actions pinned by commit SHA, but the inputs (the "latest" OpenStreetMap extract and the other
live sources) are not archived. Data under the ODbL 1.0 (© OpenStreetMap contributors); generator code under MIT.
Sister projects: basemap ([Carcará](https://github.com/Murkiriel/carcara)), routing
([Andorinha](https://github.com/Murkiriel/andorinha)) and speed cameras and limits
([Pardal](https://github.com/Murkiriel/pardal)).

<sub>Palavras-chave: busca offline Brasil, geocodificação offline, geocoding Brasil, endereços Brasil, CEP, SQLite FTS4,
OpenStreetMap Brasil, CNEFE, pontos de interesse, busca sem internet.</sub>
