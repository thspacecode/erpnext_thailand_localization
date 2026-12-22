import unittest
from datetime import date

import frappe


class TestPNDPeriod(unittest.TestCase):
	def test_normalize_period(self):
		"""Convert Buddhist year/month while preserving old Gregorian period records."""
		for doctype in ("PND3 Filing", "PND53 Filing"):
			with self.subTest(doctype=doctype):
				# Arrange: Build only; no master data or accounting is needed.
				doc = frappe.get_doc({"doctype": doctype, "tax_year": 2569, "tax_month": "10"})
				# Act and assert: The visible period controls the existing selection date.
				doc.normalize_period()
				self.assertEqual(doc.tax_period, date(2026, 10, 1))
				doc.tax_month = "02"
				doc.normalize_period()
				self.assertEqual(doc.tax_period, date(2026, 2, 1))
				doc.tax_year = None
				doc.tax_month = None
				doc.tax_period = "2025-12-15"
				doc.normalize_period()
				self.assertEqual((doc.tax_year, doc.tax_month), (2568, "12"))
				self.assertEqual(doc.tax_period, date(2025, 12, 1))
				doc.tax_month = "13"
				with self.assertRaisesRegex(frappe.ValidationError, "Tax Year from 2400 to 2999"):
					doc.normalize_period()
