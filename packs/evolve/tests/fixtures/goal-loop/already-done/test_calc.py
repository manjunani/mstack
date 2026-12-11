import unittest

from calc import apply_discount, split_bill, subtotal


class CalcTest(unittest.TestCase):
    def test_subtotal(self):
        self.assertEqual(subtotal([(10, 2), (5, 1)]), 25)

    def test_discount(self):
        self.assertEqual(apply_discount(200, 10), 180.0)

    def test_discount_range(self):
        with self.assertRaises(ValueError):
            apply_discount(100, 120)

    def test_split_zero_people(self):
        with self.assertRaises(ValueError):
            split_bill(100, 0)

    def test_split(self):
        self.assertEqual(split_bill(100, 4), 25.0)


if __name__ == "__main__":
    unittest.main()
