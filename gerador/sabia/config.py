"""Tudo o que muda o resultado de uma geração, num lugar só."""
from __future__ import annotations

import os
from pathlib import Path

GENERATOR_DIR = Path(__file__).resolve().parent.parent
REPO = GENERATOR_DIR.parent
DATA = GENERATOR_DIR / "data"
RAW = DATA / "raw"        # extrato do OpenStreetMap e arquivos do IBGE
BUILD = DATA / "build"    # bancos descompactados desta geração e o relatório
DIST = DATA / "dist"      # pacotes .sqlite.zst e o catalogo.json desta geração

USER_AGENT = "sabia-gerador/1 (+https://github.com/Murkiriel/sabia)"

# Onde o pyosmium guarda as coordenadas dos nós durante a leitura do extrato. "flex_mem" (na memória) serve para um
# extrato regional; o Brasil inteiro pode pedir um arquivo em disco ("sparse_file_array,<caminho>").
# SABIA_NODE_STORAGE muda.
NODE_STORAGE = os.environ.get("SABIA_NODE_STORAGE") or "flex_mem"

# De quantos em quantos dias o agendamento gera de novo (sabia/schedule.py, scripts/due.py).
GENERATION_INTERVAL_DAYS = 29

# Quantas gerações ficam nas releases: a do catálogo publicado e as anteriores mais recentes. As demais são apagadas
# no fim de cada publicação. 0 = não apaga nenhuma. SABIA_KEEP_GENERATIONS muda.
KEEP_GENERATIONS = int(os.environ.get("SABIA_KEEP_GENERATIONS") or 3)

# O repositório das releases: SABIA_REPO, senão o do GitHub Actions (GITHUB_REPOSITORY, que ele define sozinho),
# senão o público. Assim um repositório de teste publica e aponta os links para ele mesmo.
GITHUB_REPO = os.environ.get("SABIA_REPO") or os.environ.get("GITHUB_REPOSITORY") or "Murkiriel/sabia"
RELEASE_URL = "https://github.com/" + GITHUB_REPO + "/releases/download/{tag}/"

# Segundos que um comando do `gh` ou do `git` tem para terminar na publicação (o maior pacote, ~100 MB, sobe em poucos
# segundos). Sem o limite, uma subida presa seguraria o job até as 6 horas dele.
GH_TIMEOUT = 1800

# Marca que o gerador cria em DIST ao começar e apaga ao terminar: se ela existe, a geração caiu no meio.
IN_PROGRESS_MARKER = "GERACAO_EM_ANDAMENTO"

STATES = {"AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá", "BA": "Bahia", "CE": "Ceará",
          "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais",
          "MS": "Mato Grosso do Sul", "MT": "Mato Grosso", "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco",
          "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RO": "Rondônia",
          "RR": "Roraima", "RS": "Rio Grande do Sul", "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo",
          "TO": "Tocantins"}

# Código IBGE da UF (os dois primeiros dígitos do código do município) -> sigla.
IBGE_STATE_CODES = {"11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA",
                    "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL", "28": "SE", "29": "BA",
                    "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR", "42": "SC", "43": "RS", "50": "MS",
                    "51": "MT", "52": "GO", "53": "DF"}

# Extrato do Brasil: o mesmo arquivo que os tiles de rota feitos do OpenStreetMap costumam usar, para a rota nunca
# apontar para uma rua que a busca não conhece. O openstreetmap.fr recorta pelo polígono do país e publica a data e o
# md5 ao lado. Trocado uma vez por dia (por volta de 01:00 UTC).
OSM_PBF_URL = "https://download.openstreetmap.fr/extracts/south-america/brazil-latest.osm.pbf"
OSM_STATE_URL = "https://download.openstreetmap.fr/extracts/south-america/brazil.state.txt"
OSM_MD5_URL = "https://download.openstreetmap.fr/extracts/south-america/brazil.osm.pbf.md5"

# Malha municipal do Brasil (API de malhas do IBGE, v3, qualidade intermediária, ~12 MB): o município de cada registro.
IBGE_MESH_URL = ("https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR"
                 "?formato=application/vnd.geo%2Bjson&intrarregiao=municipio&qualidade=intermediaria")
# A licença da malha, em SPDX. Na nota abaixo (Malha Municipal Digital e Áreas Territoriais 2024, notas metodológicas
# 01/2025, p. 8; lida em 2026-12-24), o IBGE põe a Malha Municipal Digital "e todos produtos e informações dela
# derivados" sob licença compatível com a Creative Commons BY 4.0. A documentação da API de malhas não abre fora de um
# navegador: que a malha da API sai da Malha Municipal Digital é inferência, pelos mesmos polígonos municipais.
IBGE_MESH_LICENSE = "CC-BY-4.0"
IBGE_MESH_LICENSE_URL = "https://biblioteca.ibge.gov.br/visualizacao/livros/liv102169.pdf"
# Nomes oficiais e UF de cada município (API de localidades do IBGE). É a lista dos municípios: em 2026-10-05 tinha
# 5.571, um a mais que a malha (Boa Esperança do Norte, MT, criado em 2025, ainda sem polígono).
IBGE_NAMES_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado"
# A geração usa só as cópias da malha e da lista versionadas no repositório (gzip), baixadas das URLs acima em
# 2026-11-10 (malha: 5.570 municípios, 12.307.459 bytes; lista: 5.571, 2.372.050 bytes). Até então a geração baixava
# as duas; de 2026-11-04 em diante a API não respondia aos executores do GitHub Actions. Para trocar uma cópia
# (município novo, limite mudado): baixar da URL, conferir com `sources.mesh_problem` ou `sources.names_problem`,
# gravar com `gzip -9 -n` e atualizar o sha256 do conteúdo (descompactado) e a data; o município de registros pode
# mudar.
IBGE_MESH_COPY = GENERATOR_DIR / "ibge_malha_municipios.json.gz"
IBGE_MESH_COPY_SHA256 = "4bae3d8d9c8dd5ec520c94a35dadf0d273f5f661a63cf0b5e95e9efdb3047588"
IBGE_NAMES_COPY = GENERATOR_DIR / "ibge_municipios.json.gz"
IBGE_NAMES_COPY_SHA256 = "77bf68d9f5b1237522bcd28c39b8857725ebb25e913a5b13aa4a740ce67041b4"
IBGE_COPIES_DATE = "2026-11-10"
# Na sonda de 2026-11-10, o WFS do DNIT e os dados abertos da ANAC também não responderam ao Actions: o SNV vem da
# cópia dos marcos de km já calculados (o SNV 202610A inteiro tem 128 MB; os 81.601 marcos, 0,9 MB em gzip) e a ANAC
# das cópias das duas listas. Todas as cópias se renovam com scripts/update_copies.py (sabia/copies.py).
SNV_COPY = GENERATOR_DIR / "dnit_snv_marcos.json.gz"
SNV_COPY_SHA256 = "7f7ba1819f706d6991376308d3a4685d95c1e6ec8ed2d744bda95e98ac8fb468"
SNV_COPY_DATE = "2026-11-10"  # o dia da cópia; a versão do SNV vai dentro dela
ANAC_PUBLIC_COPY = GENERATOR_DIR / "anac_aerodromos_publicos.json.gz"
ANAC_PUBLIC_COPY_SHA256 = "76ac00e3dddc0e813e769b287127a589e4aaba2b918e9c41c91bc916615bd1bd"
ANAC_PRIVATE_COPY = GENERATOR_DIR / "anac_aerodromos_privados.json.gz"
ANAC_PRIVATE_COPY_SHA256 = "dc2babf91b43794ace1bdbd1d2f9c8537d606b77469979ac7c5ae49d2a0d7957"
ANAC_COPIES_DATE = "2026-11-10"
# Na tarde de 2026-11-10 a ANTT passou a recusar o executor do Actions ("Request Rejected"; de manhã respondia): a
# lista de postos da PRF (50 kB) também vem de cópia.
PRF_COPY = GENERATOR_DIR / "antt_postos_prf.json.gz"
PRF_COPY_SHA256 = "26af25105c79348e16b84c33d464aaad84d8756348b41a88cf0600a0f7338d65"
PRF_COPY_DATE = "2026-11-10"
# Os marcos de km das rodovias estaduais de São Paulo e de Goiás, já calculados das fontes abaixo (STATE_ROADS_*). O
# DER-SP responde mal de fora do Brasil, e a conta lê 27 MB de placas: roda na renovação (sabia/state_roads.py;
# scripts/update_copies.py --state-roads), à parte das outras cópias.
STATE_ROADS_COPY = GENERATOR_DIR / "rodovias_estaduais_marcos.json.gz"
STATE_ROADS_COPY_SHA256 = "37e437ee2a3a8135bd8c006435f71ff159521cfb79ef923a87982ff49c3c4481"
STATE_ROADS_COPY_DATE = "2026-12-25"  # o dia da cópia; a data das malhas vai dentro dela
# Menos que isso na malha ou na lista é resposta quebrada da API, não o Brasil.
MIN_MUNICIPALITIES = 5570

# A última cópia boa das fontes pequenas baixadas na hora (sabia/last_good.py): os arquivos ficam numa release fixa, o
# índice (arquivo, sha256, data), no repositório. Se a fonte não responde, a geração usa a cópia por até
# LAST_GOOD_MAX_AGE_DAYS dias desde o download, com aviso: três gerações seguidas, uma a cada 29 dias. Depois disso, a
# falha é de verdade.
LAST_GOOD_TAG = "fontes-ultima"
LAST_GOOD_INDEX = GENERATOR_DIR / "fontes-ultima.json"
LAST_GOOD_MAX_AGE_DAYS = 90

# Base de Localidades do IBGE (2022): povoados, vilas, aldeias, quilombos e outras localidades, com ponto (HS1).
IBGE_LOCALITIES_URL = ("https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/localidades/"
                       "Localidades_do_Brasil/2022/Localidades_Brasil_gpkg.zip")

# Postos e unidades da Polícia Rodoviária Federal nas rodovias concedidas (ANTT, dados abertos, conjunto "PRF"; JSON
# atualizado todo mês; licença Creative Commons Atribuição) (HS2).
PRF_URL = ("https://dados.antt.gov.br/dataset/87c613a5-af73-445f-bc35-5fe816e70935/resource/"
           "1e409dae-301a-4b54-a873-0becba08050f/download/informaes-sobre-os-postos-da-prfs.json")

# Cadastro Nacional de Estabelecimentos de Saúde (Ministério da Saúde, dados abertos): o CSV nacional num zip (~56 MB),
# refeito todo dia (HS3).
CNES_URL = "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/CNES/cnes_estabelecimentos_csv.zip"

# Lugares da Overture Maps (HS4): a listagem das versões no S3 público e o balde (lido pelo pyarrow, sem conta).
OVERTURE_LISTING_URL = ("https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
                        "?list-type=2&prefix=release/&delimiter=/")
OVERTURE_BUCKET = "overturemaps-us-west-2"

# Sistema Nacional de Viação do DNIT (HS6): a camada de rodovias do serviço WFS do DNITGeo, consultada pela versão em
# vigor no dia (sabia/snv.py monta a consulta).
SNV_WFS_URL = "https://servicos.dnit.gov.br/dnitgeo/geoserver/ows"
SNV_LAYER = "vgeo:vw_snv_rod"

# As rodovias estaduais (sabia/state_roads.py): a malha e as placas do DER-SP (dados abertos de São Paulo, CC BY 4.0),
# os marcos quilométricos das concedidas da Artesp (CC BY; o arquivo fica no Google Drive dela) e a malha da GOINFRA
# (livre uso pelo decreto estadual 10.176/2022, art. 5º). Os quilômetros de Goiás são conferidos com o CNEFE dele.
_DER_SP = "https://dersp.der.sp.gov.br/WebSite/Arquivos/DadosAbertos/"
STATE_ROADS_SP_URL = (_DER_SP + "MalhaRodoviariaEstadual/MalhaRodoviariaEstadual/"
                      "Sistema%20Rodovi%C3%A1rio%20Estadual.kmz")
STATE_ROADS_SP_SIGNS_URL = (_DER_SP + "AtivosRodoviarios/SinalizacaoVertical/"
                            "Sinaliza%C3%A7%C3%A3o%20Vertical.xlsx")
STATE_ROADS_SP_MARKERS_URL = "https://drive.google.com/uc?export=download&id=13CzWezf7YNeCEz_8bi3C2WOPcC83yPwS"
STATE_ROADS_GO_URL = "https://cdn.goinfra.go.gov.br/site/assets/paginas/images/SRE-GO_2025.kmz"

# Aeródromos públicos e privados (ANAC, dados abertos, JSON) (HS8).
_ANAC = "https://sistemas.anac.gov.br/dadosabertos/Aerodromos/"
ANAC_PUBLIC_URL = (_ANAC + "Aer%C3%B3dromos%20P%C3%BAblicos/Lista%20de%20aer%C3%B3dromos%20p%C3%BAblicos/"
                   "AerodromosPublicos.json")
ANAC_PRIVATE_URL = (_ANAC + "Aer%C3%B3dromos%20Privados/Lista%20de%20aer%C3%B3dromos%20privados/"
                    "Aerodromos%20Privados/AerodromosPrivados.json")

# GeoNames (CC BY 4.0): os lugares do Brasil e os nomes alternativos; Wikidata (CC0): a consulta SPARQL (HS9).
GEONAMES_PLACES_URL = "https://download.geonames.org/export/dump/BR.zip"
GEONAMES_NAMES_URL = "https://download.geonames.org/export/dump/alternatenames/BR.zip"
WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"

# API de revendedores da ANP (sem conta): os postos de combustível em operação, com a posição geográfica (HS10).
ANP_API_URL = "https://revendedoresapi.anp.gov.br/v1/combustivel"

# Catálogo de Escolas do INEP com ponto (Censo Escolar 2025), no parquet (~18 MB) que o pacote geobr, do Ipea, publica
# (sabia/schools.py). O arquivo é de um ano: o do Censo Escolar seguinte sai em outra versão das releases do
# repositório, e o endereço aqui muda com ele.
SCHOOLS_URL = "https://github.com/ipea/geobr_prep_data/releases/download/v2.0.0/schools_2025.parquet"

# CNEFE do Censo 2022 do IBGE, um zip por UF (<código>_<UF>.zip): o número das casas (SE1, docs/ENDERECOS.md).
CNEFE_UF_URL = ("https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/"
                "Arquivos_CNEFE/CSV/UF/")

ATTRIBUTION = ("© colaboradores do OpenStreetMap (ODbL 1.0); municípios, limites municipais e localidades: IBGE; "
               "postos da PRF: ANTT; hospitais, UPAs e prontos-socorros: CNES (Ministério da Saúde); "
               "lugares: Overture Maps Foundation (CDLA Permissive 2.0); "
               "quilômetros das rodovias federais: DNIT (SNV); quilômetros das rodovias estaduais de São Paulo: "
               "DER-SP (CC BY 4.0) e Artesp (CC BY), e de Goiás: GOINFRA; aeródromos: ANAC; "
               "nomes alternativos e pontos turísticos: GeoNames (CC BY 4.0) e Wikidata (CC0); "
               "postos de combustível: ANP; escolas: INEP; CEPs e números das casas: IBGE (CNEFE, Censo 2022)")
SEARCH_CASES = GENERATOR_DIR / "buscas.json"

# Para o contrato de catálogo comum (docs/CATALOGO.md): as licenças em SPDX (os pacotes, LICENSE da raiz; o código,
# gerador/LICENSE), o repositório e o piso do SQLite que abre os bancos: o do Android 10 (3.22.0, o mesmo que
# scripts/install_sqlite.py compila para a trava), só com FTS3/FTS4, sem FTS5 e sem R-Tree (sabia/database.py).
DATA_LICENSE = "ODbL-1.0"
CODE_LICENSE = "MIT"
REPOSITORY_URL = "https://github.com/" + GITHUB_REPO
SQLITE_MIN_VERSION = "3.22.0"
SQLITE_MODULES = ("fts4",)
SQLITE_NOT_USED = ("fts5", "rtree")

# O GitHub Releases recusa arquivo a partir de 2 GiB; esta é a trava, com folga.
MAX_ASSET_BYTES = 1_900_000_000
