from unittest import TestCase
from unittest.mock import MagicMock, patch

import frappe

from erpnext_thailand_localization.thai_vat.doctype.pp30_filing import selection


class TestPP30Selection(TestCase):
	def test_get_defaults(self):
		"""Use December's Buddhist Era year in January without guessing a Company."""
		# Arrange: Two companies prevent automatic Company selection.
		with (
			patch.object(selection, "nowdate", return_value="2027-01-05"),
			patch("frappe.has_permission"),
			patch("frappe.db.count", return_value=2),
		):
			# Act: Request new-form defaults at the calendar year boundary.
			values = selection.get_defaults()
		# Assert: The period belongs to the previous year, not today's year.
		self.assertEqual(values.tax_year, "2569")
		self.assertEqual(values.tax_month, "12")
		self.assertEqual(values.filing_date, "2027-01-05")
		self.assertNotIn("company", values)

	def test_primary_address(self):
		"""Use the sole readable Company and its unique primary Address."""
		# Arrange: Mock master reads only; this does not test Address joins.
		company = MagicMock(company_name="Example", tax_id="0105555000013")
		query = MagicMock()
		query.run.return_value = [frappe._dict(name="Office", custom_branch_code="00001")]
		with (
			patch("frappe.has_permission"),
			patch("frappe.db.count", return_value=1),
			patch.object(selection, "nowdate", return_value="2027-01-05"),
			patch("frappe.get_list", return_value=["Example"]),
			patch("frappe.get_doc", return_value=company),
			patch("frappe.qb.get_query", return_value=query),
		):
			# Act and assert: Populate the primary establishment and its branch.
			values = selection.get_defaults()
			self.assertEqual(values.company, "Example")
			self.assertEqual(values.company_tax_address, "Office")
			self.assertEqual(values.branch_no, "00001")
			self.assertEqual(values.taxpayer_name, "Example")
			company.check_permission.assert_called_once_with("read")
			query.run.return_value.append(frappe._dict(name="Other", custom_branch_code="00002"))
			self.assertNotIn("company_tax_address", selection.get_defaults())

	def test_add_vat_entries(self):
		"""Append once without resetting purchase allocation or replacing sales."""
		# Arrange: Keep an existing purchase allocation and sales selection.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Regular Filing",
			docstatus=0,
			purchase_entries=[dict(vat_entry="P1", allocation_percentage=60)],
			sales_entries=[dict(vat_entry="S1")],
		)
		with (
			patch.object(doc, "check_permission"),
			patch.object(doc, "set_company_details"),
			patch.object(doc, "calculate_from_entries") as calculate,
		):
			# Act: Add one existing entry and one new entry twice.
			doc.add_vat_entries("purchase", ["P1", "P2", "P2"])
			# Assert: Real arithmetic is covered by TestPP30Filing, not this mock.
			self.assertEqual([r.vat_entry for r in doc.purchase_entries], ["P1", "P2"])
			self.assertEqual(doc.purchase_entries[0].allocation_percentage, 60)
			self.assertEqual(doc.purchase_entries[1].allocation_percentage, 100)
			self.assertEqual([r.vat_entry for r in doc.sales_entries], ["S1"])
			calculate.assert_called_once_with()
			doc.filing_type = "Additional Filing"
			with self.assertRaisesRegex(frappe.ValidationError, "draft Regular Filing"):
				doc.add_vat_entries("purchase", ["P3"])


class TestPP30SelectionQuery(TestCase):
	def tearDown(self):
		"""Remove query-only records without changing development masters."""
		frappe.db.rollback()
		frappe.local.request_cache.clear()

	def test_get_entries(self):
		"""Apply date, party, status and submitted-filing filters before pagination."""
		from uuid import uuid4

		# Arrange: Reuse development masters. Insert query-only rows directly;
		# this test does not exercise VAT Entry validation or GL posting.
		values = selection.get_defaults()
		self.assertTrue(values.get("company_tax_address"), "Set the development Company's primary Address.")
		prefix = f"selection-{uuid4().hex}"
		base = dict(
			doctype="Purchase VAT Entry",
			company=values.company,
			company_tax_address=values.company_tax_address,
			posting_date="2026-12-15",
			tax_invoice_date="2026-11-10",
			party=prefix,
			tax_base=100,
			tax_amount=7,
			docstatus=1,
		)
		for suffix, changes in (
			("available", {}),
			("filed", {}),
			("draft", dict(docstatus=0)),
			("cancelled", dict(docstatus=2)),
			("other-party", dict(party="Other")),
			("other-period", dict(tax_invoice_date="2026-12-01")),
			("other-invoice-date", dict(tax_invoice_date="2026-10-01")),
		):
			frappe.get_doc({**base, **changes, "name": f"{prefix}-{suffix}"}).db_insert()
		filing = frappe.get_doc(doctype="PP30 Filing", name=prefix, docstatus=1)
		filing.db_insert()
		frappe.get_doc(
			doctype="PP30 Purchase Entry",
			name=prefix,
			parent=prefix,
			parenttype="PP30 Filing",
			parentfield="purchase_entries",
			vat_entry=f"{prefix}-filed",
		).db_insert()
		filters = dict(
			company=values.company,
			company_tax_address=values.company_tax_address,
			period_start="2026-11-01",
			invoice_range=["2026-11-01", "2026-11-30"],
			party=prefix,
		)
		# Act: Run the real permission-aware query with a one-row page.
		rows = selection.get_entries("Purchase VAT Entry", prefix, "name", 0, 1, filters, True)
		# Assert: Already-filed entries cannot consume the page or appear in it.
		self.assertEqual([row.name for row in rows], [f"{prefix}-available"])
		self.assertEqual(selection.get_entries("Purchase VAT Entry", prefix, "name", 1, 1, filters, True), [])
		# A cancelled filing no longer reserves its VAT Entry.
		frappe.db.set_value("PP30 Filing", prefix, "docstatus", 2)
		rows = selection.get_entries("Purchase VAT Entry", prefix, "name", 0, 20, filters, True)
		self.assertEqual({row.name for row in rows}, {f"{prefix}-available", f"{prefix}-filed"})

		# Widening the dialog range includes December despite a November filing period.
		filters["invoice_range"] = ["2026-10-01", "2026-12-31"]
		rows = selection.get_entries("Purchase VAT Entry", prefix, "name", 0, 20, filters, True)
		self.assertEqual(
			{row.name for row in rows},
			{
				f"{prefix}-available",
				f"{prefix}-filed",
				f"{prefix}-other-period",
				f"{prefix}-other-invoice-date",
			},
		)
