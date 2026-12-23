import unittest
from types import SimpleNamespace
from unittest.mock import patch

from mandacor.infrastructure.gestaoclick import (
    check_availability, color_key, is_manipulated, SHOPS,
)


def formula(**changes):
    data = dict(display_code="211-03109", universal_code="U-EXAMPLE", description="PRATA BARI",
                system="POLIESTER", finish_label="METÁLICO", manufacturer="FIAT")
    return SimpleNamespace(**(data | changes))


def row(code, name, stock, **changes):
    return {"id": code, "codigo_interno": code, "nome": name, "estoque": stock,
            "ativo": "1", "possui_variacao": "0"} | changes


class AvailabilityTest(unittest.TestCase):
    def mock(self, products, *, more=False):
        calls = []
        def read(shop, params):
            calls.append((shop, params))
            items = products if "nome" in params else [p for p in products if p["codigo_interno"] == params["codigo"]]
            return {"status": "success", "data": [{"Produto": x} for x in items],
                    "meta": {"total_paginas": 9 if more else 1,
                             "proxima_pagina": int(params["pagina"])+1 if more else None}}
        return read, calls

    def test_mani_names(self):
        for name in ["BP TESTE (MANIP)", "BP TESTE (Mani)", "(MANIP SKYLACK )**", "MANIPULADO"]:
            self.assertTrue(is_manipulated(name))
        self.assertFalse(is_manipulated("BP MANIFESTO C/900ML"))

    def test_variant_and_pack(self):
        self.assertEqual(color_key("BP PRATA BARI II MET FIAT 03/16 C/0,900L**", "POLIESTER"), "PRATA BARI II")
        self.assertEqual(color_key("BP PRATA BARI C/0,900L", "POLIESTER"), "PRATA BARI")

    def test_ready_and_manipulated_detected_without_confusing_variants(self):
        read, calls = self.mock([
            row("211-03109", "BP PRATA BARI MET FIAT 03/16 1LT (MANIP)**", 99),
            row("READY-001", "BP PRATA BARI MET. FIAT 02-26 C/0,900L SKYLACK", "7,00"),
            row("wrong2", "BP PRATA BARI II MET FIAT C/0,900L", 45),
            row("wrong3", "PU PRATA BARI MET FIAT C/0,900L", 50),
            row("wrong4", "BP PRATA BARI MET VW C/0,900L", 40),
            row("wrong5", "BP PRATA BARI LISA FIAT C/0,900L", 20),
        ])
        value = check_availability(formula(), "ARARIPINA", read)
        self.assertEqual(value["status"], "ready_in_stock")
        self.assertEqual([x["code"] for x in value["products"]], ["READY-001", "211-03109"])
        self.assertIsNone(value["products"][1]["stock"])
        self.assertEqual(value["products"][1]["status"], "made_to_order")
        self.assertEqual(value["products"][0]["stock"], 7)
        self.assertTrue(all(shop == "ARARIPINA" for shop, _ in calls))

    def test_manip_when_ready_zero(self):
        read, calls = self.mock([
            row("ready", "BP PRATA BARI MET FIAT C/0,900L", 0),
            row("211-03109", "BP PRATA BARI MET FIAT (MANI)", 7),
        ])
        value = check_availability(formula(), "SIMOES", read)
        self.assertEqual(value["status"], "made_to_order")
        self.assertTrue(all(shop == "SIMOES" for shop, _ in calls))

    def test_ready_zero_distinct_from_not_found(self):
        read, _ = self.mock([row("ready", "BP PRATA BARI MET FIAT C/900ML", 0)])
        self.assertEqual(check_availability(formula(), "ARARIPINA", read)["status"], "ready_out_of_stock")
        read, _ = self.mock([])
        self.assertEqual(check_availability(formula(), "ARARIPINA", read)["status"], "not_found")

    def test_incomplete_or_unknown_stock_is_not_available(self):
        for v in [None, "", "NaN", 0.5, "invalid"]:
            read, _ = self.mock([row("ready", "BP PRATA BARI MET FIAT C/900ML", v)])
            self.assertEqual(check_availability(formula(), "ARARIPINA", read)["status"], "review")
        read, _ = self.mock([row("ready", "BP PRATA BARI MET FIAT C/900ML", 50)], more=True)
        self.assertEqual(check_availability(formula(), "ARARIPINA", read)["status"], "review")

    def test_bad_credential_or_network_never_means_zero(self):
        def fail(*args):
            raise OSError("secret should not appear")
        value = check_availability(formula(), "ARARIPINA", fail)
        self.assertEqual(value["status"], "unavailable")
        self.assertEqual(value["products"], [])
        self.assertNotIn("secret", str(value))
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(check_availability(formula(), "ARARIPINA")["status"], "unconfigured")

    def test_real_shops_only_and_inactive_not_available(self):
        self.assertEqual(set(SHOPS), {"ARARIPINA", "SIMOES"})
        with self.assertRaises(ValueError):
            check_availability(formula(), "ARARIPINA TESTE", lambda *_: {})
        read, _ = self.mock([row("ready", "BP PRATA BARI MET FIAT C/900ML", 9, ativo=0)])
        self.assertEqual(check_availability(formula(), "ARARIPINA", read)["status"], "not_found")

    def test_wrong_shop_config_prevents_product_lookup(self):
        with patch.dict("os.environ", {
            "GESTAOCLICK_ACCESS_TOKEN": "dummy", "GESTAOCLICK_SECRET_ACCESS_TOKEN": "dummy",
            "GESTAOCLICK_ARARIPINA_SHOP_ID": "123"
        }, clear=True), patch("mandacor.infrastructure.gestaoclick._request", return_value={
            "data": [{"Loja": {"id": "123", "nome": "ARARIPINA TESTE"}}]
        }) as request:
            value = check_availability(formula(), "ARARIPINA")
            self.assertEqual(value["status"], "review")
            self.assertEqual(request.call_count, 1)
            self.assertEqual(request.call_args.args[0], "lojas")

    def test_no_pagination_metadata_does_not_confirm(self):
        def read(*args):
            return {"data": [], "meta": {}}
        self.assertEqual(check_availability(formula(), "ARARIPINA", read)["status"], "review")


if __name__ == "__main__":
    unittest.main()
