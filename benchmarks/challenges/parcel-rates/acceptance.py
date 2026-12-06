"""Operator-only behavioral and structural checks for parcel quotes."""

import ast
from decimal import Decimal, InvalidOperation
import inspect
from pathlib import Path
import unittest

import rates


class ParcelRatesTests(unittest.TestCase):
    def test_golden_prices(self):
        cases = [
            (rates.quote_standard, "0.5", "local", False, 525),
            (rates.quote_standard, "0.50001", "remote", True, 827),
            (rates.quote_express, Decimal("1.0"), "remote", False, 1461),
            (rates.quote_express, 2.01, "local", True, 1875),
        ]
        for quote, weight, zone, residential, expected in cases:
            with self.subTest(quote=quote.__name__, weight=weight):
                self.assertEqual(quote(weight, zone, residential=residential), expected)

    def test_signatures_and_errors(self):
        for quote in (rates.quote_standard, rates.quote_express):
            self.assertEqual(str(inspect.signature(quote)), "(weight_kg, zone, *, residential=False)")
            for weight in ("NaN", "Infinity", 0, -0.5):
                with self.assertRaisesRegex(ValueError, "^weight must be finite and positive$"):
                    quote(weight, "unknown")
            with self.assertRaisesRegex(ValueError, "^unknown zone$"):
                quote(1, "unknown")
            with self.assertRaises(InvalidOperation):
                quote("malformed", "local")

    def test_both_quote_functions_delegate_to_one_private_helper(self):
        functions = {node.name: node for node in ast.parse(
            Path(rates.__file__).read_text(encoding="utf-8")).body
            if isinstance(node, ast.FunctionDef)}

        def delegated_to(name):
            body = functions[name].body
            if ast.get_docstring(functions[name]) is not None:
                body = body[1:]
            self.assertEqual(len(body), 1)
            self.assertIsInstance(body[0], ast.Return)
            self.assertIsInstance(body[0].value, ast.Call)
            self.assertIsInstance(body[0].value.func, ast.Name)
            return body[0].value.func.id

        helper = delegated_to("quote_standard")
        self.assertEqual(helper, delegated_to("quote_express"))
        self.assertTrue(helper.startswith("_"))
        self.assertIn(helper, functions)
