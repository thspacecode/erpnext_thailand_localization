"""Whole-entry Add/Remove tests. Source and history reads are mocked."""

from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import (
	amount,
	get_adjustment_rows,
	get_removal_amounts,
	validate_adjustments,
	validate_row,
)


class TestPP30Adjustments(TestCase):
	def make_filing(self, **values):
		"""Build a filing without linked master records or database writes."""
		return frappe.get_doc(
			doctype="PP30 Filing",
			company="Company",
			company_tax_address="Office",
			tax_year=2569,
			tax_month="01",
			combined_filing=0,
			original_filing="REG",
			additional_filing_number=2,
			**values,
		)

	def make_entry(self, direction="Sales"):
		"""Model a submitted mixed-category source with permission checks isolated."""
		return frappe._dict(
			doctype=direction + " VAT Entry",
			name="VAT",
			docstatus=1,
			company="Company",
			company_tax_address="Office",
			company_currency="THB",
			tax_amount=700,
			vat_details=[
				frappe._dict(vat_category="Taxable", tax_base=10000, tax_amount=700),
				frappe._dict(vat_category="Zero Rated", tax_base=500, tax_amount=0),
				frappe._dict(vat_category="Exempt", tax_base=2000, tax_amount=0),
			],
			check_permission=lambda permission: None,
			validate_report_details=lambda: None,
		)

	def test_amount(self):
		"""Preserve credit-note signs and reject non-finite amounts."""
		self.assertEqual(amount(-700), Decimal("-700.00"))
		for value in ("NaN", "Infinity", "invalid"):
			with self.subTest(value=value), self.assertRaisesRegex(frappe.ValidationError, "finite numbers"):
				amount(value)

	def test_validate_row(self):
		"""Add every sales category and reject a repeated whole source."""
		# Arrange: Caller amounts are not trusted; the source has 12500 base and 700 VAT.
		doc = self.make_filing()
		row = doc.append(
			"sales_vat_adjustment",
			dict(
				action="Add",
				direction="Sales",
				source_doctype="Sales VAT Entry",
				source_name="VAT",
				after_tax_base=999,
				after_vat=999,
			),
		)
		with (
			patch("frappe.get_doc", return_value=self.make_entry()),
			patch("frappe.get_all", return_value=[]),
			patch.object(type(doc), "get_other_return", return_value=None),
		):
			seen = set()
			validate_row(doc, row, seen)
			# Act and assert: One row includes both categories without editable amounts.
			self.assertEqual((row.tax_base_delta, row.vat_delta), (12500, 700))
			self.assertEqual((row.taxable_base_delta, row.exempt_base_delta), (10000, 2000))
			self.assertEqual(row.zero_rated_base_delta, 500)
			self.assertEqual(row.after_tax_base, 0)
			with self.assertRaisesRegex(frappe.ValidationError, "whole VAT Entry only once"):
				validate_row(doc, row, seen)
			row.action = "Change"
			with self.assertRaisesRegex(frappe.ValidationError, "Change adjustments are not supported"):
				validate_row(doc, row, set())

	def test_add_purchase_credit_note(self):
		"""Add a purchase credit note with its signed input VAT."""
		doc = self.make_filing()
		entry = self.make_entry("Purchase")
		entry.vat_details = [frappe._dict(vat_category="Taxable", tax_base=-10000, tax_amount=-700)]
		entry.tax_amount = -700
		row = doc.append(
			"purchase_vat_adjustment",
			dict(action="Add", direction="Purchase", source_doctype="Purchase VAT Entry", source_name="VAT"),
		)
		with (
			patch("frappe.get_doc", return_value=entry),
			patch("frappe.get_all", return_value=[]),
			patch.object(type(doc), "get_other_return", return_value=None),
		):
			validate_row(doc, row, set())
			self.assertEqual(
				(row.tax_base_delta, row.vat_delta, row.claimable_vat_delta), (-10000, -700, -700)
			)

	def test_remove_regular_entry(self):
		"""Remove all categories and use the previously filed purchase claim."""
		doc = self.make_filing()
		prior = self.make_filing(name="REG", filing_type="Regular Filing", docstatus=1)
		prior.append("purchase_entries", dict(name="ROW", vat_entry="VAT", claimable_vat=350))
		row = doc.append(
			"purchase_vat_adjustment",
			dict(
				action="Remove",
				direction="Purchase",
				source_doctype="Purchase VAT Entry",
				source_name="VAT",
				prior_filing="REG",
				prior_row_id="ROW",
			),
		)
		entry = self.make_entry("Purchase")
		with (
			patch(
				"frappe.get_doc", side_effect=lambda dt, name, **kw: prior if dt == "PP30 Filing" else entry
			),
			patch.object(type(doc), "check_permission"),
			patch("frappe.get_all", return_value=[]),
		):
			validate_row(doc, row, set())
			self.assertEqual(
				(row.tax_base_delta, row.vat_delta, row.claimable_vat_delta), (-12500, -700, -350)
			)
			row.prior_row_id = "OTHER"
			with self.assertRaisesRegex(frappe.ValidationError, "does not match the selected source"):
				validate_row(doc, row, set())

	def test_remove_additional_entry(self):
		"""Remove a prior whole Add, but never remove a Remove or legacy Change."""
		doc = self.make_filing()
		prior = self.make_filing(name="ADD1", filing_type="Additional Filing", docstatus=1)
		prior.additional_filing_number = 1
		previous = prior.append(
			"sales_vat_adjustment",
			dict(
				name="ROW",
				action="Add",
				direction="Sales",
				source_doctype="Sales VAT Entry",
				source_name="VAT",
				tax_base_delta=12000,
				vat_delta=700,
				taxable_base_delta=10000,
				exempt_base_delta=2000,
			),
		)
		row = doc.append(
			"sales_vat_adjustment",
			dict(
				action="Remove",
				direction="Sales",
				source_doctype="Sales VAT Entry",
				source_name="VAT",
				prior_filing="ADD1",
				prior_row_id="ROW",
			),
		)
		entry = self.make_entry()
		with (
			patch(
				"frappe.get_doc", side_effect=lambda dt, name, **kw: prior if dt == "PP30 Filing" else entry
			),
			patch.object(type(doc), "check_permission"),
			patch("frappe.get_all", return_value=[]),
		):
			validate_row(doc, row, set())
			self.assertEqual((row.tax_base_delta, row.vat_delta), (-12000, -700))
			self.assertEqual((row.taxable_base_delta, row.exempt_base_delta), (-10000, -2000))
			previous.action = "Remove"
			with self.assertRaisesRegex(frappe.ValidationError, "Only a whole-entry Add"):
				get_removal_amounts(doc, row, entry)

	def test_add_guards(self):
		"""Reject already filed entries and conflicting prior-row references."""
		doc = self.make_filing()
		row = doc.append(
			"sales_vat_adjustment",
			dict(action="Add", direction="Sales", source_doctype="Sales VAT Entry", source_name="VAT"),
		)
		with (
			patch("frappe.get_doc", return_value=self.make_entry()),
			patch.object(type(doc), "get_other_return", return_value="REG"),
		):
			with self.assertRaisesRegex(frappe.ValidationError, "already included"):
				validate_row(doc, row, set())
			row.prior_filing = "REG"
			with self.assertRaisesRegex(frappe.ValidationError, "Add must not reference"):
				validate_row(doc, row, set())

	def test_repeated_removal(self):
		"""Block removal of an occurrence already consumed by a submitted filing."""
		doc = self.make_filing()
		prior = self.make_filing(name="REG", docstatus=1, filing_type="Regular Filing")
		row = frappe._dict(prior_filing="REG", prior_row_id="ROW")
		with (
			patch("frappe.get_doc", return_value=prior),
			patch.object(type(doc), "check_permission"),
			patch("frappe.get_all", return_value=["ADD1"]),
			patch("frappe.db.exists", return_value="ADD1"),
		):
			with self.assertRaisesRegex(frappe.ValidationError, "already corrected"):
				get_removal_amounts(doc, row, self.make_entry())

	def test_get_prior_adjustment_rows(self):
		"""Offer one whole sales row despite its multiple categories."""
		doc = self.make_filing()
		prior = self.make_filing(name="REG", docstatus=1, filing_type="Regular Filing")
		prior.append("sales_entries", dict(name="ROW", vat_entry="VAT"))
		with (
			patch(
				"frappe.get_doc",
				side_effect=lambda dt, name: prior if dt == "PP30 Filing" else self.make_entry(),
			),
			patch.object(type(doc), "check_permission"),
		):
			self.assertEqual(doc.get_prior_adjustment_rows("REG", "Sales"), [{"id": "ROW", "source": "VAT"}])

	def test_validate_adjustments(self):
		"""Keep regular entry tables out of additional filings."""
		doc = self.make_filing(sales_entries=[dict(vat_entry="VAT")])
		with self.assertRaisesRegex(frappe.ValidationError, "must use Adjustments"):
			validate_adjustments(doc)

	def test_get_adjustment_rows(self):
		"""Derive each row direction from its table and reject conflicting directions."""
		doc = self.make_filing(
			sales_vat_adjustment=[dict(action="Add")], purchase_vat_adjustment=[dict(action="Add")]
		)
		self.assertEqual([r.direction for r in get_adjustment_rows(doc)], ["Sales", "Purchase"])
		doc.sales_vat_adjustment[0].direction = "Purchase"
		with self.assertRaisesRegex(frappe.ValidationError, "direction must match"):
			get_adjustment_rows(doc)

	def test_remove_sales_entry(self):
		"""Remove each sales category with its original sign in one row."""
		doc = self.make_filing()
		prior = self.make_filing(name="REG", filing_type="Regular Filing", docstatus=1)
		prior.append("sales_entries", dict(name="ROW", vat_entry="VAT"))
		row = doc.append(
			"sales_vat_adjustment",
			dict(
				action="Remove",
				direction="Sales",
				source_doctype="Sales VAT Entry",
				source_name="VAT",
				prior_filing="REG",
				prior_row_id="ROW",
			),
		)
		with (
			patch(
				"frappe.get_doc",
				side_effect=lambda dt, name, **kw: prior if dt == "PP30 Filing" else self.make_entry(),
			),
			patch.object(type(doc), "check_permission"),
			patch("frappe.get_all", return_value=[]),
		):
			validate_row(doc, row, set())
			self.assertEqual((row.tax_base_delta, row.vat_delta), (-12500, -700))
			self.assertEqual(
				(row.taxable_base_delta, row.zero_rated_base_delta, row.exempt_base_delta),
				(-10000, -500, -2000),
			)

	def test_source_guards(self):
		"""Reject invalid source scope before deriving any signed amounts."""
		doc = self.make_filing()
		row = doc.append(
			"sales_vat_adjustment",
			dict(action="Add", direction="Sales", source_doctype="Sales VAT Entry", source_name="VAT"),
		)
		entry = self.make_entry()
		entry.docstatus = 2
		with patch("frappe.get_doc", return_value=entry):
			with self.assertRaisesRegex(frappe.ValidationError, "source must be submitted"):
				validate_row(doc, row, set())
			entry.docstatus = 1
			entry.company = "Other"
			with self.assertRaisesRegex(frappe.ValidationError, "source must be submitted"):
				validate_row(doc, row, set())
