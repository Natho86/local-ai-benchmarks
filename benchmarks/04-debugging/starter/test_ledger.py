import unittest

import ledger


class TestLedger(unittest.TestCase):
    def test_days(self):
        self.assertEqual(ledger.days(3, 4), [3, 4])

    def test_valid_json(self):
        self.assertEqual(ledger.parse('{"kind":"dispatch"}'), {"kind": "dispatch"})


if __name__ == "__main__":
    unittest.main()
