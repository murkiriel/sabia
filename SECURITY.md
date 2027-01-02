# Segurança

O que é falha de segurança aqui: um arquivo de uma release trocado por outro; uma dependência ou uma ação do GitHub
comprometida; um jeito de o workflow publicar o que não devia ou de vazar um segredo; um arquivo publicado que faça mal a
quem o abre.

Dado errado não é falha de segurança: para isso, [abra uma issue](https://github.com/Murkiriel/sabia/issues/new/choose).

**Como avisar, em particular:** aba **Security** do repositório, botão **Report a vulnerability**. Se o botão não aparecer,
abra uma issue pedindo um canal, sem os detalhes. Vale a versão mais recente: a última release e o `main`.

**Como conferir um arquivo baixado:** o `sha256` de cada arquivo está no [`catalogo.json`](catalogo.json).

```
sha256sum sabia-SE.sqlite.zst     # compare com states.SE.sha256 do catalogo.json
```

As gerações publicadas a partir de janeiro de 2027 levam também um selo de origem do GitHub, que diz que o arquivo saiu
do workflow deste repositório:

```
gh attestation verify sabia-SE.sqlite.zst -R Murkiriel/sabia
```
