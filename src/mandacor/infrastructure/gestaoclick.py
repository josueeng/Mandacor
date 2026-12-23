"""Read-only GestãoClick stock lookup for a SkyMix formula candidate.

The ERP identifies sellable SKUs, not spectral equivalence. Never infer an
available paint from a MANIP/Mani marker, a fuzzy match, or missing stock.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

SHOPS = {"ARARIPINA": "LOJA ARARIPINA", "SIMOES": "LOJA DE SIMÕES"}
SHOP_ENV = {"ARARIPINA": "GESTAOCLICK_ARARIPINA_SHOP_ID", "SIMOES": "GESTAOCLICK_SIMOES_SHOP_ID"}
SYSTEMS = {
    "POLIESTER": ("BP", "BASE POLIESTER"),
    "PU": ("PU", "POLIURETANO"),
    "ESMALTE_SINTETICO": ("ES", "ESMALTE SINTETICO"),
    "LACA": ("LN", "LACA NITROCELULOSE", "LACA"),
    "EPOXI": ("EPOXI", "EP"),
}
MANIP = re.compile(r"\bMANI(?:P(?:ULAD[AO]S?|ULACAO)?)?\b")
FINISH = re.compile(r"\b(?:LIS[AO]|MET(?:ALIC[AO])?|PER(?:OLIZAD[AO])?|TRICAMADA|TRICOAT)\b")
PACK = re.compile(r"\b(?:C\s+)?\d+(?:\s+\d+)?\s*(?:ML|LITROS?|LTS?|LT|L|KG|G)\b")
MAKER = re.compile(r"\b(?:FIAT|VW|VOLKSWAGEN|GM|CHEVROLET|FORD|HONDA|TOYOTA|HYUNDAI|RENAULT|NISSAN|MITSUBISHI|AUDI|BMW|JEEP|PEUGEOT|CITROEN|MERCEDES|SCANIA|SKYLACK|LAZZUDUR|LAZZURIL)\b")
TRUE = {"1", "true", "s", "sim", "yes"}
FALSE = {"0", "false", "n", "nao", "no"}


def normalized(value):
    raw = unicodedata.normalize("NFKD", str("" if value is None else value))
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", "".join(c for c in raw if not unicodedata.combining(c)).upper()).split())


def is_manipulated(name):
    return bool(MANIP.search(normalized(name)))


def strip_prefix(value, system):
    text = normalized(value)
    for prefix in sorted(SYSTEMS.get(system, ()), key=len, reverse=True):
        if text == prefix:
            return ""
        if text.startswith(prefix + " "):
            return text[len(prefix) + 1:]
    return None


def color_key(value, system):
    text = normalized(value)
    stripped = strip_prefix(value, system)
    if stripped is not None:
        text = stripped
    # Keep roman numerals, letters and numbers that distinguish color variants.
    # Stop only at explicit metadata boundaries, never at a shared name prefix.
    ends = [m.start() for pattern in (FINISH, PACK, MAKER, MANIP) if (m := pattern.search(text))]
    return text[:min(ends)].strip() if ends else text


def finish(value):
    m = FINISH.search(normalized(value))
    if not m:
        return None
    t = m.group()
    return "LISA" if t.startswith("LIS") else "MET" if t.startswith("MET") else "PER" if t.startswith("PER") else "TRI"


def vehicle_maker(value):
    found = MAKER.search(normalized(value))
    if not found or found.group() in {"SKYLACK", "LAZZUDUR", "LAZZURIL"}:
        return None
    name = found.group()
    return {"VW": "VOLKSWAGEN", "GM": "CHEVROLET"}.get(name, name)


def yes_no(value):
    v = normalized(value).lower() if not isinstance(value, bool) else str(value).lower()
    if v in TRUE:
        return True
    if v in FALSE:
        return False
    return None


def parse_stock(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value).strip().replace(",", "."))
        return float(d) if d.is_finite() and abs(d) <= Decimal("1000000000") else None
    except (InvalidOperation, ValueError, OverflowError):
        return None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(route, params):
    access = os.environ.get("GESTAOCLICK_ACCESS_TOKEN")
    secret = os.environ.get("GESTAOCLICK_SECRET_ACCESS_TOKEN")
    if not access or not secret:
        raise RuntimeError("not configured")
    request = Request(
        "https://api.gestaoclick.com/api/" + route + "?" + urlencode(params),
        headers={"access-token": access, "secret-access-token": secret, "Accept": "application/json"},
    )
    with build_opener(NoRedirect()).open(request, timeout=5) as response:
        raw = response.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError("oversize response")
    result = json.loads(raw)
    if result.get("status") != "success" or not isinstance(result.get("data"), list) or not isinstance(result.get("meta"), dict):
        raise ValueError("unconfirmed response")
    return result


def _read(shop, params):
    return _request("produtos", {**params, "loja_id": os.environ[SHOP_ENV[shop]]})


def _verify_shop(shop):
    expected_id = os.environ.get(SHOP_ENV[shop], "")
    if not re.fullmatch(r"[0-9]{1,20}", expected_id):
        return False
    # Refuse a misconfigured test branch even if its numeric ID is valid.
    response = _request("lojas", {"limite": "100"})
    matches = []
    for item in response["data"]:
        if not isinstance(item, dict):
            continue
        row = item.get("Loja") or item.get("loja") or item
        if isinstance(row, dict) and str(row.get("id")) == expected_id:
            matches.append(normalized(row.get("nome") or row.get("nome_fantasia")))
    return matches == [normalized(SHOPS[shop])]


def _search(shop, params, read, max_pages=3):
    rows = []
    page = 1
    for _ in range(max_pages):
        data = read(shop, {**params, "limite": "100", "pagina": str(page)})
        for item in data["data"]:
            if not isinstance(item, dict):
                raise ValueError("invalid product")
            row = item.get("Produto") or item.get("produto") or item
            if not isinstance(row, dict):
                raise ValueError("invalid product")
            rows.append(row)
        meta = data["meta"]
        if "proxima_pagina" not in meta and "total_paginas" not in meta:
            return rows, False
        following = meta.get("proxima_pagina")
        total_pages = int(meta.get("total_paginas") or 0)
        if not following and total_pages <= page:
            return rows, True
        if following:
            if isinstance(following, bool) or not str(following).isdigit() or int(following) <= page:
                return rows, False
            page = int(following)
        else:
            page += 1
    return rows, False


def _summarize(row, exact_code):
    name = str(row.get("nome") or "")
    active = yes_no(row.get("ativo"))
    has_variant = yes_no(row.get("possui_variacao"))
    stock = parse_stock(row.get("estoque"))
    kind = "manipulated" if is_manipulated(name) else "ready"
    status = "review"
    if active is True and has_variant is False:
        if kind == "manipulated":
            status = "made_to_order"
        elif stock is not None and stock <= 0:
            status = "out_of_stock"
        elif stock is not None and stock >= 1 and stock.is_integer():
            status = "in_stock"
    elif active is False:
        status = "inactive"
    return {
        "code": str(row.get("codigo_interno") or ""),
        "name": name,
        "kind": kind,
        "stock": stock if kind == "ready" and active is True and has_variant is False else None,
        "status": status,
        "identity": "formula_code" if exact_code else "color_name_system",
    }


def check_availability(product, shop, read=None):
    if shop not in SHOPS:
        raise ValueError("Loja não autorizada.")
    checked_at = datetime.now(timezone.utc).isoformat()
    def result(status, products=(), message="", complete=False):
        return {
            "shop_id": shop, "shop_name": SHOPS[shop],
            "formula_code": product.display_code, "universal_code": product.universal_code,
            "status": status, "products": list(products), "message": message,
            "checked_at": checked_at, "complete": complete,
        }

    if read is None:
        if not all(os.environ.get(env) for env in ("GESTAOCLICK_ACCESS_TOKEN", "GESTAOCLICK_SECRET_ACCESS_TOKEN", SHOP_ENV[shop])):
            return result("unconfigured", message="Conexão de consulta do GestãoClick e loja ainda não configuradas no servidor MANDACOR.")
        try:
            if not _verify_shop(shop):
                return result("review", message="A loja configurada não corresponde à loja real selecionada. Nenhum estoque foi consultado.")
        except Exception:
            return result("unavailable", message="Não foi possível validar a loja real no GestãoClick.")
        read = _read

    try:
        system = product.system
        key = color_key(product.description, system)
        if not key or system not in SYSTEMS:
            return result("review", message="Nome ou sistema da fórmula insuficiente para conferir o estoque.")
        codes, ok_code = _search(shop, {"codigo": product.display_code}, read)
        named, ok_name = _search(shop, {"nome": key}, read)
        complete = ok_code and ok_name
        rows = {}
        reference_finish = finish(product.finish_label) or finish(product.description)
        reference_maker = vehicle_maker(product.manufacturer)
        for row in codes + named:
            name = str(row.get("nome") or "")
            code = str(row.get("codigo_interno") or "")
            if not code or not name or strip_prefix(name, system) is None:
                continue
            if color_key(name, system) != key:
                continue
            row_maker = vehicle_maker(name)
            if reference_maker and row_maker and row_maker != reference_maker:
                continue
            row_finish = finish(name)
            if reference_finish and row_finish and row_finish != reference_finish:
                continue
            # Two ERP records under the same identifier but different data are
            # not silently collapsed. Surface them for manual review instead.
            exact = code == product.display_code
            summary = _summarize(row, exact)
            ident = str(row.get("id") or code)
            old = rows.get(ident)
            if old is not None and old != summary:
                return result("review", message="Dados divergentes da mesma identificação no GestãoClick.")
            rows[ident] = summary
        items = sorted(rows.values(), key=lambda x: (x["kind"] != "ready", x["name"], x["code"]))
        if len(items) > 40:
            return result("review", message="Muitos cadastros similares; confira o código da fórmula.")
        active = [x for x in items if x["status"] != "inactive"]
        if not complete:
            status = "review"
            message = "Pesquisa incompleta no GestãoClick. Confirme a disponibilidade antes de usar."
        elif any(x["status"] == "in_stock" for x in active):
            status = "ready_in_stock"
            message = "Há tinta pronta cadastrada para esta cor candidata. Confirme variante, volume e chapinha."
        elif any(x["status"] == "review" for x in active):
            status = "review"
            message = "Há cadastros com estoque ou identificação não confirmados."
        elif any(x["status"] == "made_to_order" for x in active):
            status = "made_to_order"
            message = "Sem tinta pronta confirmada em estoque; há cadastro de manipulação. Consulte a fórmula e prepare a chapinha."
        elif any(x["status"] == "out_of_stock" for x in active):
            status = "ready_out_of_stock"
            message = "Tinta pronta cadastrada, porém sem estoque disponível nesta loja. Confira a possibilidade de preparar a fórmula."
        else:
            status = "not_found"
            message = "Nenhum cadastro correspondente confirmado nesta loja. Continue a análise da fórmula."
        return result(status, items, message, complete)
    except Exception:
        # Never leak token, URL, raw ERP payload, or substitute a zero stock.
        return result("unavailable", message="GestãoClick indisponível. Estoque não confirmado; a análise de cor continua normalmente.")
