<p align="center"><img width="100%" src="docs/readme/notalens.svg" alt="NotaLens"></p>

<h1 align="center">How much of this receipt can you reimburse?</h1>

<p align="center">Run receipt OCR on your server, check each expense against your policy and approve the eligible amount.</p>
<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#review-a-receipt">Review a receipt</a> ·
  <a href="docs/api.md">API guide in Portuguese</a> ·
  <a href="LICENSE">MIT</a> ·
  <a href="README.md"><strong>Português</strong></a>
</p>

![Receipt review showing the original BRL 186.50 total and a BRL 150 approval](docs/readme/painel.png)

A meal cost BRL 186.50. The company covers BRL 150. **NotaLens** shows the BRL 36.50 difference and offers partial approval. The CSV keeps the original and reimbursed amounts in separate columns. Screenshots use fictional data. A new installation starts empty.

## Quick start

You need Git, Docker with Compose, OpenSSL and a POSIX shell. The interface and receipt parser are designed for Brazilian Portuguese, BRL and CNPJ tax IDs.

```sh
git clone https://github.com/IgorRRamalho/NotaLens.git
cd NotaLens
./notalens up
./notalens key
```

Open [127.0.0.1:3084](http://127.0.0.1:3084) and enter the review key. On first launch the script creates two separate keys in `.env`. Stop with `./notalens down`. The Docker volume keeps your data. Local OCR requires no cloud account, GPU or model API key.

## Review a receipt

1. Open **Política de reembolso** to edit category limits, blocked terms and the age limit. The simulator calculates how the proposed rules would affect pending expenses before you save. A zero cap blocks a category. Completed decisions retain their original policy.
2. Use **Importar notas** or drag multiple JPG, PNG or PDF files into the queue. Each file represents one expense, up to 12 MiB and six PDF pages.
3. Tap a field or hover over an item to highlight the source line on OCR images. Use **Ver leitura** for raw text and **Editar** to correct fields and rerun validation.
4. Choose **Aprovar** to record the proposed reimbursement or **Recusar** to reject with a reason. **Exportar CSV** downloads approved expenses or the entire queue. No money changes hands.

The [reader](api/reader.py) uses PDFium for text PDFs and Tesseract for images. The [parser](api/extract.py) applies Brazilian receipt patterns. The [policy engine](api/domain.py) reconciles line items, fees and discounts in integer cents, subtracts blocked items, then applies the cap. Invalid dates, mismatched sums and likely duplicates block approval.

## Connect an expense portal

Send one or more multipart fields called `files`. The ingestion key cannot access the review queue.

```sh
curl -fsS http://127.0.0.1:3084/api/v1/receipts \
  -H "Authorization: Bearer $(./notalens ingest-key)" \
  -F 'files=@/path/to/receipt.jpg'
```

Check both `receipts` and `errors` in the JSON response. Use the review key for `GET /api/v1/inbox`. Decisions require the current record version. The optional signed webhook uses `WEBHOOK_URL` and `WEBHOOK_SECRET`. See the [API reference](docs/api.md) or the local [OpenAPI schema](http://127.0.0.1:3084/openapi.json).

> [!IMPORTANT]
> This is a small, trusted-team deployment with shared keys. Review OCR results manually. A matching total cannot prove that every line was read correctly. NotaLens does not check fiscal authenticity or contact tax authorities. Protect the SQLite volume, set a retention policy and keep the original receipts separately. The application stores previews, extracted text and decision history without application-level encryption.

## Development

Use Python 3.11, Node.js 24 and Tesseract with Portuguese language data. From the repository root, run the following commands.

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

The FastAPI service serves the static Next.js build from `web/out`. To run locally, return to the root, set different values of at least 24 characters for `API_KEY` and `INGEST_KEY`, and run `uvicorn api.main:app --reload --port 3084` on an available port. Rebuild after UI changes. Please use anonymized test cases when contributing.

[MIT license](LICENSE) · [Credits and technical references](README.md#licença-e-referências)
