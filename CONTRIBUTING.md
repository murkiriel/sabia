# Como ajudar o Sabiá

Três coisas ajudam muito: dizer onde o dado está errado, indicar uma fonte melhor e mandar código. Trate as pessoas com
respeito; quem cuida do projeto faz isso no tempo livre.

## Achei um dado errado

Primeiro, veja de onde ele pode ter vindo. O banco só diz a fonte de um caso (a tabela `item_source` marca o posto que
só a ANP tem); para o resto, vale o que segue.

- **Rua, bairro, cidade, rodovia e a maior parte dos lugares:** vêm do OpenStreetMap. Procure o lugar em
  [openstreetmap.org](https://www.openstreetmap.org). Se o erro está lá, o conserto é lá: vale para o Sabiá e para todo
  mundo que usa o mapa, e chega aqui na geração seguinte (a cada 29 dias). Como editar:
  [guia para iniciantes](https://wiki.openstreetmap.org/wiki/Pt:Guia_para_iniciantes).
- **Número de casa e CEP:** vêm do cadastro de endereços do Censo 2022 (CNEFE, do IBGE); CEP, também do mapa. Número que
  falta ou está deslocado pode ser erro de casamento nosso: avise aqui.
- **Comércio que não está no mapa** pode vir da Overture Maps; hospital 24 horas, do CNES; escola, do INEP; quilômetro de
  rodovia, do DNIT ou do DER. A lista completa está no [README](README.md#licença-e-atribuição).
- **A busca não acha o que está no banco:** é problema nosso. Mande o texto exato que você digitou e o estado.

[Abra uma issue](https://github.com/Murkiriel/sabia/issues/new/choose) com o lugar, o que a busca diz, o que há na rua e
como você sabe. Relato não muda o dado sozinho: muda o código, a fonte ou o mapa.

Não mande dado pessoal: nome de morador, telefone, foto com placa ou rosto, nem o arquivo de uma viagem.

## Conheço uma fonte melhor

Precisa de: ser oficial ou aberta; ter licença que combine com a ODbL; ter posição (coordenada ou endereço); e dar para
ler por programa. Abra uma issue de "fonte nova" com o link. Uma fonte só entra com medida de que melhora a busca.

## Quero mandar código

O gerador é Python 3.12, na pasta `gerador/`:

```
cd gerador
python3.12 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements.txt -r requirements-dev.txt
python scripts/install_sqlite.py     # o SQLite 3.22 que alguns testes usam
python -m unittest discover -s tests -t .
python -m ruff check .
python -m mypy .
```

Conserto vem com um teste que falhava antes. Os testes não usam a rede. Não mude nome, coluna nem sentido do que já é
publicado: há aplicativos lendo; o que for novo entra como acréscimo. Se mudar a busca, atualize
[`docs/CONSUMO.md`](docs/CONSUMO.md) e os casos de [`docs/CONFORMIDADE.md`](docs/CONFORMIDADE.md). Não edite
`catalogo.json` nem o que está entre as marcas `<!-- …:start -->` e `<!-- …:end -->` no README e em `docs/`: a geração
os escreve. Nada de dado pessoal em código, teste ou commit. Como o gerador é feito: [`gerador/README.md`](gerador/README.md).

## O que não entra

- Dado copiado de base fechada ou com licença que não permite redistribuir (inclusive mapas comerciais e a lista de CEPs
  dos Correios, que é paga).
- Dado raspado de site que não libera a cópia.
- Cadastro de pessoas: o Sabiá é de lugares e endereços, não de quem mora neles.

## English

Report wrong data through the issue forms, with the place, what the search says, what is on the street and how you
know. If the same mistake is on OpenStreetMap, please fix it there: it reaches this dataset on the next generation
(every 29 days). Code is welcome (Python 3.12, commands above; add a test that fails without your fix; documentation
and messages in Portuguese).
