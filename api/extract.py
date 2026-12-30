"""Parse Brazilian receipts. Evidence indexes refer to lines in the unedited source."""

import re
from datetime import datetime

from .domain import Receipt, norm

VALUE = re.compile(r"(?<!\d)(\d{1,3}(?:\.\d{3})+|\d+)[,.]\s?(\d\d)(?!\d)")
CNPJ = re.compile(
    r"(?<![A-Z0-9])([A-Z0-9]{2}\s*\.?\s*[A-Z0-9]{3}\s*\.?\s*[A-Z0-9]{3}\s*/?\s*[A-Z0-9]{4}\s*-?\s*\d\d)(?!\w)"
)
DATE = re.compile(r"\b(\d\d?)[/.-](\d\d?)[/.-](\d{4}|\d\d)\b")
CLASSES = {
    "Hospedagem": r"HOTEL|POUSADA|HOSPEDAGEM|DIARIA",
    "Transporte": r"POSTO|TRANSPORT|MOBILIDADE|ESTACIONAMENTO|TAXI|UBER|CORRIDA|GASOLINA|PEDAGIO",
    "Compras": r"PAPELARIA|MATERIAL|ATACAD|SUPERMERCADO|INFORMATICA|ELETRONICA|FERRAGENS|LIVRARIA",
    "Alimentação": r"RESTAURANTE|BISTRO|COZINHA|CAFE|CANTINA|PADARIA|LANCH|GRILL|PIZZA|SUCO|ALMOCO|REFEICAO|PRATO|SANDUICHE|MASSAS|GASTRO|CHURRASC",
}


def cents(match):
    return int(match[1].replace(".", "")) * 100 + int(match[2])


def parse(lines):
    result = dict(vendor="", cnpj="", issued=None, total=None, items=[], number="")
    evidence = {}
    totals = []
    stop = False

    def assign(key, val):
        result[key] = val
        evidence[key] = index

    for index, line in enumerate(lines):
        raw = line["text"].strip()
        s = norm(raw)
        if not s:
            continue
        match = CNPJ.search(s.split("CNPJ")[-1])
        if (
            match
            and not result["cnpj"]
            and ("CNPJ" in s or "/" in match[1] or match[1].isdigit())
        ):
            assign("cnpj", re.sub(r"\s", "", match[1]))
        when = DATE.search(s)
        if when and not result["issued"]:
            try:
                assign(
                    "issued",
                    datetime.strptime(
                        "/".join(when.groups()),
                        "%d/%m/" + ("%Y" if len(when[3]) == 4 else "%y"),
                    ).date(),
                )
            except ValueError:
                pass
        number = re.search(
            r"\b(?:NFC-?E|NF-?E|CUPOM|EXTRATO|COO|NOTA|RECIBO)\s*(?:N[O°.]*)?\s*[#:. -]*([0-9]{2,20})\b",
            s,
        )
        if number and not result["number"]:
            assign("number", number[1])
        if (
            not result["vendor"]
            and re.search("[A-Z]{3}", s)
            and not re.search(
                r"CNPJ|CPF|DANFE|AUXILIAR|CONSUMIDOR|DOCUMENTO|CUPOM|RECIBO|NAO FISCAL|NOTA FISCAL|^RUA |^AV\b|^DATA|EXTRATO|EMISSAO|NFC-?E|SEM VALOR",
                s,
            )
        ):
            assign(
                "vendor",
                re.sub(
                    r"^(?:Fornecedor|Emitente|Raz.o Social)\s*:\s*",
                    "",
                    raw,
                    flags=re.IGNORECASE,
                )[:180],
            )
        prices = list(VALUE.finditer(raw))
        if (match and ("CNPJ" in s or "/" in match[1])) or when or not prices:
            continue
        val = cents(prices[-1])
        if val > 9999999999:
            continue
        if re.search(
            r"SUB\s*TOTAL|QTD\.?\s*TOTAL|TOTAL DE ITENS|TRIBUT|IMPOST|ICMS|CARGA TRIB|BASE DE CALCULO|TOTAL (?:DE )?(?:PRODUTOS|MERCADORIAS)",
            s,
        ):
            continue
        if re.search(r"DESCONTO|^DESC\b", s):
            assign("discount", val)
            continue
        if re.search(r"^\s*(?:TAXA|SERVICO|ACRESCIMO|GORJETA|FRETE)", s):
            assign("fees", val)
            continue
        if re.search(r"\bTOTAL\b|A PAGAR|VALOR PAGO|VALOR DA NOTA", s):
            rank = 3 if "A PAGAR" in s else 1 if "VALOR PAGO" in s else 2
            totals.append((rank, index, val))
            stop = True
            continue
        if stop or re.search(
            r"^\s*(?:DINHEIRO|CARTAO|PIX|TROCO|CREDITO|DEBITO|PAGAMENTO|SALDO|VALOR RECEBIDO)",
            s,
        ):
            continue
        name = raw[: prices[-1].start()].strip()
        name = re.sub(r"^(?:\d{3,}\s+)+", "", name)
        name = re.split(
            r"\s+\d+(?:[,.]\d+)?\s*(?:UN|KG|UND|LT|X|PC)\b", name, flags=re.IGNORECASE
        )[0]
        name = re.sub(r"\s*R\$\s*$", "", name, flags=re.IGNORECASE).strip(" .,:-|")
        if re.search("[A-Z]{2}", norm(name)):
            evidence["item" + str(len(result["items"]))] = index
            result["items"].append(dict(name=name[:180], amount=val))
    if totals:
        _, index, val = max(totals)
        assign("total", val)
    content = norm(
        result["vendor"] + " " + " ".join(i["name"] for i in result["items"])
    )
    result["category"] = next(
        (k for k, v in CLASSES.items() if re.search(v, content)), "Outros"
    )
    return Receipt(**result), evidence
