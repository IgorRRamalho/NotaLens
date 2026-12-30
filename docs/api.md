# Integração com o NotaLens

O painel e a API usam a mesma origem. O prefixo é `/api/v1`. O serviço padrão responde em [127.0.0.1:3084](http://127.0.0.1:3084). Veja o esquema em [OpenAPI](http://127.0.0.1:3084/openapi.json) e as rotas em [Swagger UI](http://127.0.0.1:3084/docs). A interface do Swagger pode carregar recursos externos. O painel e a leitura funcionam localmente.

## Acesso

Envie `Authorization: Bearer <chave>`. A chave de revisão, exibida por `./notalens key`, permite todas as operações. A chave de envio, exibida por `./notalens ingest-key`, serve somente para importar. O painel guarda a chave de revisão em `sessionStorage` até a saída ou o encerramento da aba. Não inclua chaves nas URLs.

| Método | Rota relativa ao prefixo | Resultado |
| --- | --- | --- |
| POST | `/receipts` | Multipart com um ou mais campos `files`. Retorna `receipts` e `errors`. |
| GET | `/inbox` | Resumo da fila inteira, política e indicador de webhook configurado. |
| GET | `/receipts/{id}` | Dados, leitura original, evidências, política e histórico. |
| GET | `/receipts/{id}/pages/{page}` | Prévia JPEG. A primeira página tem índice zero. |
| PUT | `/receipts/{id}` | Corpo com `version` e o objeto `data` completo. Recalcula os alertas. |
| POST | `/receipts/{id}/decision` | Registra aprovação ou recusa. |
| POST | `/policy/simulate` | Recebe a política proposta e estima seu efeito nas pendências sem gravar. |
| PUT | `/policy` | Substitui a política global. |
| GET | `/export.csv` | Aprovadas por padrão. Use `?state=all` para exportar a fila inteira. |

Fora do prefixo, `GET /health` retorna `{"status":"ok"}` sem chave quando o servidor responde. Não testa qualidade de OCR nem conectividade com o webhook.

## Enviar e revisar

A API espera Content-Length nas escritas. Envie de 1 a 12 arquivos, no máximo 12 MiB cada e até 40 MiB por requisição, com margem para os campos multipart. O limite do corpo completo é 41 MiB. A imagem pode ter até 24 megapixels. As páginas de um PDF, até seis, formam uma única nota. Prefira separar documentos antes do envio.

```sh
base=http://127.0.0.1:3084/api/v1
curl -fsS "$base/receipts" \
  -H "Authorization: Bearer $(./notalens ingest-key)" \
  -F 'files=@cupom.jpg' -F 'files=@nota.pdf'
```

O processamento é síncrono. Um lote pode ter erros individuais com HTTP 200. Um comprovante ilegível pode entrar com campos ausentes e aprovação bloqueada. A chave de envio recebe apenas dados da própria importação. O identificador de outra nota potencialmente duplicada só aparece para revisão.

Use a chave administrativa para ler a nota desejada. Substitua `1` pelo ID recebido.

```sh
id=1
curl -fsS "$base/receipts/$id" -H "Authorization: Bearer $(./notalens key)"
```

- `data` contém `vendor`, `cnpj`, `number`, `issued` (AAAA-MM-DD), `category`, `items` (nome em `name`, total da linha em `amount`), `fees`, `discount` e `total`. O resumo da fila omite os itens. Todas as quantias da API são centavos inteiros de BRL.
- `original` conserva os dados extraídos. `fields` aponta para índices em `lines`, com página, texto e, no OCR, topo e base normalizados em relação à prévia. Os índices de itens se referem à leitura inicial. Correções guardam valores anteriores em `events`.
- `check.eligible` é o reembolso permitido ou `null` quando há bloqueio. `check.issues` distingue avisos de impedimentos por `block`. `blocked` contém índices de itens, `excluded` soma os valores vetados e `excess` mede o que sobra acima do limite depois das exclusões.
- `state` é `pending`, `approved` ou `rejected`. Uma nota conforme ainda requer decisão humana. A recusa exige `reason`. A aprovação aceita apenas o valor recalculado no servidor. Uma decisão final não pode ser sobrescrita pela API.

Para uma aprovação, envie o corpo abaixo com a versão retornada na última leitura. Uma revisão concorrente que altere os dados ou o resultado invalida a versão anterior. Releia a nota em caso de HTTP 409.

```json
{
  "version": "0123456789abcdef01234567",
  "state": "approved"
}
```

## Política e duplicidade

O exemplo corresponde aos parâmetros iniciais. Envie o objeto completo com `Content-Type: application/json` para a simulação e, quando decidir, para a substituição.

```json
{
  "limits": {
    "Alimentação": 15000,
    "Transporte": 12000,
    "Hospedagem": 50000,
    "Compras": 30000,
    "Outros": 0
  },
  "blocked": ["cerveja", "vinho", "whisky", "chope", "chopp", "cigarro"],
  "days": 60
}
```

A simulação responde com `pending`, `changed`, `before` e `after`. Os totais incluem apenas valores elegíveis. O contador de mudanças considera valor ou lista de alertas. A avaliação usa a data de São Paulo. Os termos vetados são palavras ou expressões, ignorando caixa e acentos e admitindo um “s” final. Revise abreviações, descontos globais e taxas. A regra desconta o valor integral do item bloqueado, sem ratear taxas ou descontos.

A busca primeiro considera arquivos idênticos por SHA-256. Também procura mesmo CNPJ e dia com número igual. Se algum número estiver ausente, compara o total. O segundo envio é bloqueado. A revisão pode corrigir o número de documentos diferentes. Uma recusa libera o próximo candidato. Comprovantes já aprovados têm prioridade. Esses critérios podem gerar coincidências e não detectam toda fraude.

## CSV e webhook

O CSV é UTF-8 com BOM, delimitado por ponto e vírgula e com vírgula decimal. O valor aprovado é zero nas pendentes e recusadas. Para preservar zeros à esquerda, importe CNPJ e número como texto.

Configure `WEBHOOK_URL` e uma chave aleatória independente em `WEBHOOK_SECRET` com 24 caracteres ou mais no arquivo `.env`. Use um endpoint HTTPS sob seu controle e rode `./notalens up` novamente. Uma decisão e seu evento são gravados na mesma transação quando o destino está configurado. O serviço envia POST JSON com `event_id`, `at`, `receipt_id`, `state`, `reason`, `amount`, `data`, `policy` e `check`. Não envia a imagem.

Verifique o corpo bruto antes de interpretar o JSON e deduplique por `Idempotency-Key`, igual a `event_id`.

```python
import hashlib
import hmac
import os


def valid_signature(body: bytes, header: str) -> bool:
    secret = os.environ["WEBHOOK_SECRET"].encode()
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header, expected)
```

O cabeçalho é `X-NotaLens-Signature`. O serviço considera 2xx sucesso, não segue redirecionamentos e tenta até oito vezes com espera crescente a partir de 10 segundos. Não há garantia de ordem. Eventos esgotados permanecem na tabela `outbox`. Não há botão para reenvio. Ao trocar o destino, confira se há entregas antigas pendentes, pois elas usarão a nova configuração.

## Operação

- A instalação padrão usa um processo Uvicorn, uma fila de OCR serializada em memória e SQLite. Mantenha um único processo para o despachante. A fila completa é destinada a pequenos volumes. Uma requisição interrompida pode ter gravado parte do lote.
- Defina `PORT` para mudar a porta local. Para rotacionar as chaves, atualize `.env`, rode `./notalens up` e atualize os clientes. Sem o script, forneça as duas chaves antes de iniciar o Compose.
- A aplicação guarda prévias JPEG, texto, dados, histórico e entregas em `/data/notalens.db`. Não guarda o arquivo original. Não há exclusão automática, controle individual de acesso ou registro de identidade por operador. Restrinja a rede e o acesso ao volume.
- Para um backup protegido com a escrita em pausa, rode `docker compose stop app`, depois `docker compose cp app:/data/notalens.db ./backup.db` e `docker compose start app`. Guarde o banco fora do repositório e teste a restauração em uma instalação isolada. O comando `./notalens down` preserva o volume.
