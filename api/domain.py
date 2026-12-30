"""Expense policy. Amounts are always integer BRL cents."""

import re
import unicodedata
from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Category = Literal["Alimentação", "Transporte", "Hospedagem", "Compras", "Outros"]
Cents = Annotated[int, Field(strict=True, ge=0, le=9999999999)]
Term = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Policy(Model):
    limits: dict[Category, Cents] = Field(
        default_factory=lambda: {
            "Alimentação": 15000,
            "Transporte": 12000,
            "Hospedagem": 50000,
            "Compras": 30000,
            "Outros": 0,
        },
        min_length=5,
    )
    blocked: list[Term] = Field(
        default_factory=lambda: [
            "cerveja",
            "vinho",
            "whisky",
            "chope",
            "chopp",
            "cigarro",
        ],
        max_length=80,
    )
    days: int = Field(ge=1, le=3650, default=60)


class Item(Model):
    name: str = Field(min_length=1, max_length=180)
    amount: Cents


class Receipt(Model):
    vendor: str = Field(max_length=180)
    cnpj: str = Field(max_length=32)
    issued: date | None
    number: str = Field(max_length=60, default="")
    category: Category
    items: list[Item] = Field(max_length=400)
    total: Cents | None
    discount: Cents = 0
    fees: Cents = 0


def norm(s: str):
    return unicodedata.normalize("NFD", s.upper()).encode("ascii", "ignore").decode()


def tax_id(value):
    return re.sub(r"[./\s-]", "", value.upper())


def valid_cnpj(value):
    code = tax_id(value)
    if not re.fullmatch("[A-Z0-9]{12}[0-9]{2}", code) or len(set(code)) == 1:
        return False
    for n in (12, 13):
        remainder = (
            sum((ord(c) - 48) * (2 + i % 8) for i, c in enumerate(reversed(code[:n])))
            % 11
        )
        if int(code[n]) != (0 if remainder < 2 else 11 - remainder):
            return False
    return True


def today():
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def evaluate(data: Receipt, policy: Policy, duplicate=None):
    issues = []

    def flag(code, label, block=True):
        issues.append(dict(code=code, label=label, block=block))

    if not data.vendor:
        flag("vendor", "Informe o fornecedor")
    if not valid_cnpj(data.cnpj):
        flag("cnpj", "Confira o CNPJ")
    if not data.issued:
        flag("issued", "Informe a data de emissão")
    elif data.issued > today():
        flag("future", "Data de emissão futura")
    elif (today() - data.issued).days > policy.days:
        flag("old", f"Mais de {policy.days} dias desde a emissão")
    if duplicate:
        flag("duplicate", "Possível duplicata")
    if not data.total:
        flag("total", "Confira o total")
    subtotal = sum(i.amount for i in data.items)
    computed = subtotal + data.fees - data.discount
    if not data.items:
        flag("items", "Confira os itens")
    elif computed != data.total:
        flag("math", "Soma diferente do total")
    limit = policy.limits[data.category]
    if not limit:
        flag("category", "Categoria fora da política")
    blocked = [
        i
        for i, item in enumerate(data.items)
        if any(
            re.search(r"(?<!\w)" + re.escape(norm(term)) + r"s?(?!\w)", norm(item.name))
            for term in policy.blocked
        )
    ]
    excluded = sum(data.items[i].amount for i in blocked)
    if blocked:
        flag("blocked", "Item fora da política", False)
    base = max(0, (data.total or 0) - excluded)
    excess = max(0, base - limit) if limit else 0
    if excess:
        flag("limit", "Acima do teto", False)
    eligible = min(base, limit)
    if not eligible and not any(i["block"] for i in issues):
        flag("zero", "Sem valor elegível")
    if any(i["block"] for i in issues):
        eligible = None
    return dict(
        issues=issues,
        eligible=eligible,
        duplicate=duplicate,
        limit=limit,
        blocked=blocked,
        excluded=excluded,
        excess=excess,
        computed=computed,
        subtotal=subtotal,
    )
