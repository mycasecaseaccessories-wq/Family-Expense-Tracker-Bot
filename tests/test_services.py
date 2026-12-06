import unittest
from decimal import Decimal

from app.services import parse_amount, calculate_wallet_balance


class ParseAmountTests(unittest.TestCase):
    def test_parses_integer_amount(self):
        self.assertEqual(parse_amount("5000"), Decimal("5000.00"))

    def test_parses_comma_separated_amount(self):
        self.assertEqual(parse_amount("1,250.50"), Decimal("1250.50"))

    def test_rejects_zero_and_negative_amounts(self):
        for value in ("0", "-1"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_amount(value)

    def test_rejects_non_numeric_and_non_finite_amounts(self):
        for value in ("abc", "NaN", "Infinity"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_amount(value)

    def test_rejects_amount_above_limit(self):
        with self.assertRaises(ValueError):
            parse_amount("1000000000000")


if __name__ == "__main__":
    unittest.main()


class WalletBalanceCalculationTests(unittest.TestCase):
    def test_opening_balance_and_linked_transactions(self):
        self.assertEqual(
            calculate_wallet_balance("1000", "500", "200"),
            Decimal("1300"),
        )

    def test_transfers_reconcile_between_wallets(self):
        self.assertEqual(
            calculate_wallet_balance("1000", "500", "200", "300", "400"),
            Decimal("1200"),
        )

    def test_zero_activity_keeps_opening_balance(self):
        self.assertEqual(calculate_wallet_balance("2500"), Decimal("2500"))
