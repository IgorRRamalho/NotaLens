from datetime import timedelta

import pytest

from api.domain import Policy, Receipt, evaluate, today, valid_cnpj
from api.extract import parse


def sample(**updates):
    data = dict(
        vendor="Teste",
        cnpj="12.ABC.345/01DE-35",
        issued=today(),
        category="Alimentação",
        total=17000,
        items=[
            dict(name="Refeição", amount=13500),
            dict(name="Vinho tinto", amount=3500),
        ],
    )
    return Receipt(**(data | updates))


@pytest.mark.parametrize(
    "cnpj,valid",
    [
        ("12.ABC.345/01DE-35", True),
        ("12.ABC.345/01DE-34", False),
        ("11.222.333/0001-81", True),
        ("11111111111111", False),
        ("00.000.000/0000-00", False),
        ("", False),
    ],
)
def test_digits(cnpj, valid):
    assert valid_cnpj(cnpj) == valid


def test_discount_before_cap():
    result = evaluate(sample(), Policy())
    assert result["eligible"] == 13500 and result["excess"] == 0
    assert result["blocked"] == [1]
    result = evaluate(sample(fees=3000, discount=1000, total=19000), Policy())
    assert (result["eligible"], result["excess"], result["excluded"]) == (
        15000,
        500,
        3500,
    )
    assert evaluate(sample(total=17001), Policy())["eligible"] is None
    assert evaluate(sample(), Policy(blocked=[]))["eligible"] == 15000


@pytest.mark.parametrize(
    "kwargs,code",
    [
        (dict(issued=today() + timedelta(days=1)), "future"),
        (dict(issued=today() - timedelta(days=61)), "old"),
        (dict(issued=None), "issued"),
        (dict(cnpj=""), "cnpj"),
        (dict(category="Outros"), "category"),
        (dict(items=[]), "items"),
        (dict(total=None), "total"),
    ],
)
def test_blocks(kwargs, code):
    result = evaluate(sample(**kwargs), Policy())
    assert result["eligible"] is None
    assert code in {i["code"] for i in result["issues"]}


def test_parse():
    lines = [
        "Restaurante",
        "CNPJ 11.222.333/0001-81",
        "NFC-e 1245 12/05/2026",
        "001 Arroz 2 UN x 10,00 20,00",
        "Suco 8,00",
        "SUBTOTAL 28,00",
        "Taxa 2,00",
        "Desconto 1,50",
        "VALOR A PAGAR R$ 28,50",
        "Dinheiro 30,00",
        "Troco 1,50",
    ]
    r, e = parse([dict(text=x) for x in lines])
    assert (r.vendor, r.cnpj, r.number, r.issued.isoformat()) == (
        "Restaurante",
        "11.222.333/0001-81",
        "1245",
        "2026-05-12",
    )
    assert r.total == 2850 and r.fees == 200 and r.discount == 150
    assert [(i.name, i.amount) for i in r.items] == [("Arroz", 2000), ("Suco", 800)]
    assert e["item1"] == 4 and e["total"] == 8
