from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.service.entry_filing import get_entry_status, update_linked_entries
from erpnext_thailand_localization.thai_wht.controller.pnd_filing import PNDFiling


class TestEntryFiling(TestCase):
	def test_get_entry_status(self):
		"""Use any filing link, with non-deductible VAT taking priority."""
		for doctype in ("Sales VAT Entry", "Purchase VAT Entry", "Purchase WHT Entry"):
			with self.subTest(doctype=doctype):
				doc = frappe._dict(doctype=doctype, name="ENTRY", non_deductible=0)
				with patch("frappe.db.exists", return_value=False):
					self.assertEqual(get_entry_status(doc), "Submitted")
				with patch("frappe.db.exists", return_value=True):
					self.assertEqual(get_entry_status(doc), "Filed")
		with patch("frappe.db.exists") as exists:
			doc = frappe._dict(doctype="Purchase VAT Entry", name="ENTRY", non_deductible=1)
			self.assertEqual(get_entry_status(doc), "Non-Deductible")
			exists.assert_not_called()

	def test_deleted_filing_is_excluded(self):
		"""Ignore the filing being deleted while checking for other links."""
		doc = frappe._dict(doctype="Purchase WHT Entry", name="ENTRY")
		with patch("frappe.db.exists", return_value=False) as exists:
			self.assertEqual(get_entry_status(doc, "DELETED"), "Submitted")
			self.assertEqual(exists.call_count, 2)
			self.assertEqual(exists.call_args.args[1]["parent"], ["!=", "DELETED"])

	def test_update_linked_entries(self):
		"""Refresh removed and retained entry links after a filing save."""
		from unittest.mock import Mock

		field = frappe._dict(options="PP30 Sales Entry", fieldname="sales_entries")
		previous = Mock()
		previous.meta.get_table_fields.return_value = [field]
		previous.get.return_value = [frappe._dict(vat_entry="REMOVED")]
		filing = Mock(name="filing")
		filing.name = "FILING"
		filing.meta.get_table_fields.return_value = [field]
		filing.get.return_value = [frappe._dict(vat_entry="RETAINED")]
		filing.get_doc_before_save.return_value = previous
		entry = Mock(filing_status="Submitted")
		with (
			patch("frappe.db.exists", return_value=True),
			patch("frappe.get_doc", return_value=entry) as get_doc,
			patch(
				"erpnext_thailand_localization.service.entry_filing.get_entry_status", return_value="Filed"
			),
		):
			update_linked_entries(filing)
			self.assertEqual({call.args[1] for call in get_doc.call_args_list}, {"REMOVED", "RETAINED"})
			self.assertEqual(entry.db_set.call_count, 2)

	def test_normalize_period(self):
		"""Default an empty PND period to last month across the year boundary."""
		doc = frappe.get_doc(doctype="PND3 Filing")
		doc.tax_year = None
		doc.tax_month = None
		doc.tax_period = None
		with patch(
			"erpnext_thailand_localization.thai_wht.controller.pnd_filing.today", return_value="2026-01-15"
		):
			PNDFiling.normalize_period(doc)
		self.assertEqual(doc.tax_year, 2568)
		self.assertEqual(doc.tax_month, "12")
		self.assertEqual(str(doc.tax_period), "2025-12-01")
