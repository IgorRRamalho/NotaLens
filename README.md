<p align="center"><img width="100%" src="docs/readme/notalens.svg" alt="NotaLens"></p>

<h1 align="center">Quanto desse cupom pode ser reembolsado?</h1>

<p align="center">
  O <strong>NotaLens</strong> lê fotos e PDFs de recibos brasileiros no seu servidor.<br>
  Confira a linha que originou cada valor, aplique a política da empresa e aprove o reembolso.
</p>

<p align="center">
  <a href="#rodar-com-docker"><img src="docs/readme/docker.svg" alt="Docker Compose"></a>
  <a href="#da-imagem-aos-centavos"><img src="docs/readme/ocr.svg" alt="OCR local"></a>
  <a href="docs/api.md"><img src="docs/readme/api.svg" alt="REST e CSV"></a>
  <a href="LICENSE"><img src="docs/readme/mit.svg" alt="Licença MIT"></a>
</p>

<p align="center">
  <a href="#rodar-com-docker">Instalação</a> ·
  <a href="#primeira-nota">Primeira nota</a> ·
  <a href="#simular-uma-mudança">Simulador</a> ·
  <a href="docs/api.md">API e webhook</a> ·
  <a href="#contribuir">Contribuir</a> ·
  <a href="README.en.md"><strong>English</strong></a>
</p>

![Fila do NotaLens com o valor original, o excedente e a ação de aprovar R$ 150](docs/readme/painel.png)

A conta do bistrô deu **R$ 186,50**. O limite da refeição é **R$ 150,00**. A fila mostra o excesso de R$ 36,50 e oferece aprovação parcial. O CSV conserva as duas quantias. Os dados das capturas são fictícios. Uma instalação nova começa vazia.

## Rodar com Docker

Use Git, Docker com Compose, OpenSSL e um terminal com `sh`. No Windows, use WSL com Docker disponível.

```sh
git clone https://github.com/IgorRRamalho/NotaLens.git
cd NotaLens
./notalens up
./notalens key
```

Abra [127.0.0.1:3084](http://127.0.0.1:3084) e cole a chave de revisão. A primeira inicialização cria o `.env` com duas chaves diferentes. O Docker inclui o leitor em português e serve a interface e a API na mesma porta. O OCR dispensa conta externa, GPU e chave de modelo.

Para parar, rode `./notalens down`. O volume preserva as notas. Veja [configuração](.env.example), [armazenamento e backup](docs/api.md#operação).

## Primeira nota

1. Em **Política de reembolso**, ajuste os tetos, o prazo e os termos não reembolsáveis. Um teto zero bloqueia a categoria.
2. Arraste um ou mais comprovantes para a fila. Cada arquivo corresponde a uma despesa. Use JPG, PNG ou PDF de até 6 páginas e 12 MB por arquivo.
3. Toque em um campo ou passe o cursor sobre um item. Nas fotos, o destaque aponta para a linha lida. Em PDFs com texto, consulte **Ver leitura**. Se faltar algo, use **Editar** e confira o novo cálculo.
4. Aprove o valor sugerido ou recuse com motivo. Em **Exportar CSV**, escolha as aprovadas ou a fila inteira. A decisão fica registrada. O NotaLens não transfere dinheiro.

<details>
<summary>Ver a fila e a conferência no celular</summary>

<p align="center">
  <img src="docs/readme/fila.png" width="37%" align="top" alt="Fila no celular">
  <img src="docs/readme/revisao.png" width="37%" align="top" alt="Item destacado na imagem ao toque">
</p>

</details>

### Integrar com um sistema de despesas

Na raiz do projeto, substitua o caminho pelo seu arquivo. A chave de envio permite a importação sem conceder acesso à fila.

```sh
curl -fsS http://127.0.0.1:3084/api/v1/receipts \
  -H "Authorization: Bearer $(./notalens ingest-key)" \
  -F 'files=@/caminho/cupom.jpg'
```

Confira `receipts` e `errors` na resposta. No painel, clique em **Atualizar fila**. O [guia da API](docs/api.md) traz edição, aprovação com controle de versão, exportação e entrega de eventos assinados.

## Simular uma mudança

<p align="center"><img width="400" src="docs/readme/simulacao.png" alt="Simulação de um novo limite, com cinco pendências e uma alteração"></p>

Antes de salvar, o simulador recalcula as notas pendentes com os parâmetros digitados. No exemplo, elevar o limite de alimentação de R$ 150 para R$ 180 aumenta a previsão de **R$ 630,50 para R$ 660,50**. Fechar a janela descarta o ensaio. Cada decisão concluída mantém uma cópia da política usada.

| Situação | Resultado |
| --- | --- |
| R$ 111 de jantar, incluindo R$ 39 de vinho bloqueado | Sugere R$ 72 e identifica a linha excluída. |
| Item vetado e limite excedido | Subtrai o item primeiro e só então aplica o teto. |
| Soma dos itens, acréscimos e descontos diverge do total | Bloqueia a aprovação até a correção. |
| Mesmo arquivo ou dados de compra coincidentes | Indica a nota anterior para conferência. |
| CNPJ inválido, data futura ou fora do prazo | Bloqueia a aprovação e informa o motivo. |

## Da imagem aos centavos

```mermaid
flowchart LR
    A[Foto ou PDF] --> B[FastAPI]
    B --> C[PDFium ou Tesseract]
    C --> D[Campos e linhas de origem]
    D --> E[Regras em Python]
    E --> F[(SQLite)]
    F --> G[Fila Next.js]
    G --> H[Decisão humana]
    H --> I[CSV]
    H --> J[Webhook opcional]
```

O [leitor](api/reader.py) usa a camada de texto do PDF quando disponível. Para imagens, tenta compensar inclinações pequenas e faz uma segunda leitura com contraste local se a primeira estiver incompleta ou inconsistente. O [extrator](api/extract.py) identifica campos e categorias por padrões. O [motor](api/domain.py) verifica o CNPJ numérico ou alfanumérico e calcula em centavos inteiros.

> [!IMPORTANT]
> A categoria e os itens são estimativas. Papel apagado, cortes, tabelas complexas e abreviações podem causar erros mesmo quando a soma fecha. Confira o comprovante. O sistema não consulta a Sefaz, não atesta autenticidade fiscal e não substitui a guarda do original.

O acesso foi pensado para uma equipe de confiança com chave compartilhada. Imagens de prévia, texto e decisões ficam no volume sem criptografia própria. Proteja o servidor e defina retenção antes de importar dados pessoais. Mantenha a porta local ou adicione autenticação individual e HTTPS na sua infraestrutura.

## Contribuir

Para desenvolvimento, use Python 3.11, Node.js 24 e Tesseract com `por`. A partir da raiz, rode os mesmos testes do projeto e compile o painel.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
ruff check api
ruff format --check api
python -m pytest -q
cd web
npm ci
npm run build
npm run check
```

Para desenvolver fora do Docker, volte à raiz, defina `API_KEY` e `INGEST_KEY` com valores diferentes de pelo menos 24 caracteres cada e rode `uvicorn api.main:app --reload --port 3084` com a porta livre. Recompile a interface após editar `web/app`. O [fluxo de CI](.github/workflows/ci.yml) também testa a inicialização pelo Docker.

Para melhorar um formato de cupom, inclua as linhas anonimizadas e o resultado esperado em [testes do extrator](api/tests/test_policy.py). Para uma mudança na decisão ou no webhook, cubra os casos de falha nos [testes da API](api/tests/test_app.py). Evite anexar documentos reais, chaves ou bancos de dados.

## Licença e referências

[MIT](LICENSE). A assinatura visual usa Bricolage Grotesque em curvas sob [SIL OFL](docs/readme/OFL.txt). O painel também usa Inter e IBM Plex Mono.

O projeto estudou a entrada por [foto e PDF](https://github.com/ZobayerAkib/AI-Invoice-Analyzer), a [validação local](https://github.com/Methila-Meem/AI_Invoice_Analyzer) e o [fluxo de revisão humana](https://github.com/ali-fakhrabadi/document-invoice-extraction). O cálculo dos dígitos segue o [manual técnico da Receita Federal](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/documentos-tecnicos/cnpj/manual-dv-cnpj.pdf).
