"""Focused correction calculation and evidence tests; no tax-form mapping is asserted."""

from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import (
	amount,
	get_before,
	get_category_amounts,
	get_filed_category_amounts,
	validate_adjustments,
	validate_row,
)


class TestPP30Adjustments(TestCase):
	def test_amount(self):
		"""Accept credit-note signs but reject non-finite amounts."""
		# Act and assert: Currency precision does not discard the credit-note sign.
		self.assertEqual(amount(-700), Decimal("-700.00"))
		for value in ("NaN", "Infinity", "invalid"):
			with self.subTest(value=value), self.assertRaisesRegex(frappe.ValidationError, "finite numbers"):
				amount(value)

	def test_get_category_amounts(self):
		"""Derive category amounts and allocated input VAT independently."""
		# Arrange: A purchase has 700 VAT but only 350 claimable.
		entry = frappe._dict(
			vat_details=[frappe._dict(vat_category="Taxable", tax_base=10000, tax_amount=700)]
		)
		# Act and assert: Allocate the filed claim without storing a JSON copy.
		values = get_category_amounts(entry, 350)["Taxable"]
		self.assertEqual(amount(values["tax_base"]), 10000)
		self.assertEqual(amount(values["vat"]), 700)
		self.assertEqual(amount(values["claimable_vat"]), 350)

	def test_get_before(self):
		"""Read the submitted source referenced by the original filing row."""
		# Arrange: The prior filing identifies the original submitted source.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			original_filing="REG",
			company="Company",
			tax_year=2569,
			tax_month="01",
			company_tax_address="Office",
			combined_filing=0,
		)
		prior = frappe.get_doc(
			doctype="PP30 Filing",
			name="REG",
			docstatus=1,
			filing_type="Regular Filing",
			company="Company",
			tax_year=2569,
			tax_month="01",
			company_tax_address="Office",
			combined_filing=0,
			sales_entries=[
				dict(
					name="ROW",
					vat_entry="VAT",
				)
			],
		)
		row = frappe._dict(
			reason="Incorrect Reported Amount",
			direction="Sales",
			prior_filing="REG",
			prior_row_id="ROW",
			source_tax_category="Taxable",
		)
		with (
			patch("frappe.get_doc", return_value=prior),
			patch.object(type(prior), "check_permission"),
			patch("frappe.get_all", return_value=[]),
		):
			# Act and assert: Read the original source; reject another or cancelled entry.
			entry = frappe._dict(
				name="VAT",
				docstatus=1,
				check_permission=lambda permission: None,
				vat_details=[frappe._dict(vat_category="Taxable", tax_base=120000, tax_amount=8400)],
			)
			self.assertEqual(get_before(doc, row, entry)["vat"], 8400)
			entry.name = "REPLACEMENT"
			with self.assertRaisesRegex(frappe.ValidationError, "does not match the selected source"):
				get_before(doc, row, entry)
			entry.name = "VAT"
			entry.docstatus = 2
			with self.assertRaisesRegex(frappe.ValidationError, "must remain submitted"):
				get_before(doc, row, entry)
			entry.docstatus = 1
			row.source_tax_category = "Exempt"
			with self.assertRaisesRegex(frappe.ValidationError, "category is not present"):
				get_before(doc, row, entry)

	def test_validate_row(self):
		"""Derive a negative credit-note delta from an omitted purchase source."""
		# Arrange: Mock source access only; run real category and amount validation.
		doc = frappe.get_doc(doctype="PP30 Filing", company="Company", company_tax_address="Office")
		row = doc.append(
			"purchase_vat_adjustment",
			dict(
				direction="Purchase",
				reason="Omitted Document",
				source_doctype="Purchase VAT Entry",
				source_name="CN",
				source_tax_category="Taxable",
				after_tax_category="Taxable",
				after_tax_base=-10000,
				after_vat=-700,
				after_claimable_vat=-700,
			),
		)
		entry = frappe._dict(
			name="CN",
			doctype="Purchase VAT Entry",
			docstatus=1,
			company="Company",
			company_tax_address="Office",
			company_currency="THB",
			tax_amount=-700,
			vat_details=[frappe._dict(vat_category="Taxable", tax_base=-10000, tax_amount=-700)],
			check_permission=lambda permission: None,
			validate_report_details=lambda: None,
		)
		with (
			patch("frappe.get_doc", return_value=entry),
			patch.object(type(doc), "get_other_return", return_value=None),
			patch("frappe.get_all", return_value=[]),
		):
			# Act and assert: Before is zero and the credit-note sign is preserved.
			validate_row(doc, row, set())
			self.assertEqual(row.before_vat, 0)
			self.assertEqual(row.source_tax_category, "")
			self.assertEqual(row.after_tax_category, "")
			seen = set()
			validate_row(doc, row, seen)
			row.source_tax_category = "Exempt"
			with self.assertRaisesRegex(frappe.ValidationError, "only once per filing"):
				validate_row(doc, row, seen)
			self.assertEqual(row.claimable_vat_delta, -700)
			row.after_vat = -800
			with self.assertRaisesRegex(frappe.ValidationError, "source VAT category and amounts"):
				validate_row(doc, row, set())

	def test_validate_adjustments(self):
		"""Prevent mixing regular selections with additional correction records."""
		# Arrange: A regular selection must not be consumed by additional logic.
		doc = frappe.get_doc(doctype="PP30 Filing", sales_entries=[dict(vat_entry="VAT")])
		# Act and assert: Reject before looking up or locking a filing.
		with self.assertRaisesRegex(frappe.ValidationError, "must use Adjustments"):
			validate_adjustments(doc)

	def test_before_submit(self):
		"""Require manual accounting or an explicit no-entry reason before submission."""
		# Arrange, act and assert: The draft data model is not a tax submission engine.
		doc = frappe.get_doc(doctype="PP30 Filing", filing_type="Additional Filing")
		with self.assertRaisesRegex(frappe.ValidationError, "Select a submitted Adjustment Journal Entry"):
			doc.before_submit()

	def test_correction_chain(self):
		"""Use the last correction's after amounts and reject branching from an old row."""
		# Arrange: A prior additional filing reduced a claim to 350.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			original_filing="REG",
			company="Company",
			tax_year=2569,
			tax_month="01",
			company_tax_address="Office",
			combined_filing=0,
			additional_filing_number=2,
		)
		prior = frappe.get_doc(
			doctype="PP30 Filing",
			name="ADD-1",
			docstatus=1,
			filing_type="Additional Filing",
			original_filing="REG",
			additional_filing_number=1,
			company="Company",
			tax_year=2569,
			tax_month="01",
			company_tax_address="Office",
			combined_filing=0,
			purchase_vat_adjustment=[
				dict(
					name="ADJ",
					source_doctype="Purchase VAT Entry",
					source_name="VAT",
					after_tax_category="Taxable",
					after_tax_base=10000,
					after_vat=700,
					after_claimable_vat=350,
				)
			],
		)
		row = frappe._dict(
			reason="Disallowed Input VAT",
			direction="Purchase",
			prior_filing="ADD-1",
			prior_row_id="ADJ",
			source_doctype="Purchase VAT Entry",
			source_name="VAT",
			source_tax_category="",
		)
		with (
			patch("frappe.get_doc", return_value=prior),
			patch.object(type(prior), "check_permission"),
			patch("frappe.get_all", return_value=[]),
		):
			# Act and assert: A second correction starts from 350, not the original 700.
			self.assertEqual(get_before(doc, row, frappe._dict(name="VAT"))["claimable_vat"], 350)
			with (
				patch("frappe.get_all", return_value=["ADD-2"]),
				patch("frappe.db.exists", return_value="ADD-2"),
			):
				with self.assertRaisesRegex(frappe.ValidationError, "already corrected"):
					get_before(doc, row, frappe._dict(name="VAT"))

	def test_input_entitlement(self):
		"""Disallow a claim without inventing a credit note or changing the purchase base."""
		# Arrange: Isolate source and history access; run the actual entitlement rules.
		doc = frappe.get_doc(doctype="PP30 Filing", company="Company", company_tax_address="Office")
		row = doc.append(
			"purchase_vat_adjustment",
			dict(
				direction="Purchase",
				reason="Disallowed Input VAT",
				source_doctype="Purchase VAT Entry",
				source_name="VAT",
				source_tax_category="Taxable",
				after_tax_category="Taxable",
				after_tax_base=10000,
				after_vat=700,
				after_claimable_vat=0,
			),
		)
		entry = frappe._dict(
			docstatus=1,
			company="Company",
			company_tax_address="Office",
			company_currency="THB",
			check_permission=lambda permission: None,
			validate_report_details=lambda: None,
		)
		module = "erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments"
		with (
			patch("frappe.get_doc", return_value=entry),
			patch(module + ".get_before", return_value={"tax_base": 10000, "vat": 700, "claimable_vat": 700}),
		):
			# Act and assert: Only claimable VAT changes; reducing the base is a separate reason.
			validate_row(doc, row, set())
			self.assertEqual(row.tax_base_delta, 0)
			self.assertEqual(row.vat_delta, 0)
			self.assertEqual(row.claimable_vat_delta, -700)
			row.after_tax_base = 0
			with self.assertRaisesRegex(frappe.ValidationError, "must preserve the document"):
				validate_row(doc, row, set())

	def test_get_prior_adjustment_rows(self):
		"""Offer stable row IDs and categories from submitted source documents."""
		# Arrange: Both filed rows work without stored snapshots.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			company="Company",
			tax_year=2569,
			tax_month="01",
			company_tax_address="Office",
			combined_filing=0,
		)
		prior = frappe.get_doc(
			doctype="PP30 Filing",
			docstatus=1,
			company="Company",
			tax_year=2569,
			tax_month="01",
			company_tax_address="Office",
			combined_filing=0,
			filing_type="Regular Filing",
			sales_entries=[
				dict(name="ROW", vat_entry="VAT"),
				dict(name="LEGACY", vat_entry="OLD"),
			],
		)
		entries = {
			"VAT": frappe._dict(
				name="VAT",
				docstatus=1,
				check_permission=lambda permission: None,
				vat_details=[
					frappe._dict(vat_category="Taxable", tax_base=100, tax_amount=7),
					frappe._dict(vat_category="Exempt", tax_base=50, tax_amount=0),
				],
			),
			"OLD": frappe._dict(
				name="OLD",
				docstatus=1,
				check_permission=lambda permission: None,
				vat_details=[frappe._dict(vat_category="Taxable", tax_base=200, tax_amount=14)],
			),
		}
		with (
			patch(
				"frappe.get_doc",
				side_effect=lambda doctype, name: prior if doctype == "PP30 Filing" else entries[name],
			),
			patch.object(type(doc), "check_permission"),
		):
			# Act and assert: Sources provide categories even for rows with no snapshot.
			self.assertEqual(
				doc.get_prior_adjustment_rows("REG", "Sales"),
				[
					{"id": "ROW", "source": "VAT", "category": "Taxable"},
					{"id": "ROW", "source": "VAT", "category": "Exempt"},
					{"id": "LEGACY", "source": "OLD", "category": "Taxable"},
				],
			)
			# Purchase selection offers the whole entry, not a choice of categories.
			prior.set(
				"purchase_entries",
				[
					dict(name="ROW", vat_entry="VAT", claimable_vat=7),
					dict(name="LEGACY", vat_entry="OLD", claimable_vat=14),
				],
			)
			for entry in entries.values():
				entry.doctype = "Purchase VAT Entry"
			self.assertEqual(
				doc.get_prior_adjustment_rows("REG", "Purchase"),
				[
					{"id": "ROW", "source": "VAT", "category": ""},
					{"id": "LEGACY", "source": "OLD", "category": ""},
				],
			)
			prior.company = "Other Company"
			with self.assertRaisesRegex(frappe.ValidationError, "must be submitted and match"):
				doc.get_prior_adjustment_rows("REG", "Sales")

	def test_get_adjustment_rows(self):
		"""Read both tables and reject a row placed in the wrong direction table."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import (
			get_adjustment_rows,
		)

		# Arrange: New API rows can omit the direction because their table supplies it.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			sales_vat_adjustment=[dict(source_name="SALE")],
			purchase_vat_adjustment=[dict(source_name="PURCHASE")],
		)
		# Act and assert: Both tables participate and retain separate source types.
		rows = get_adjustment_rows(doc)
		self.assertEqual([row.direction for row in rows], ["Sales", "Purchase"])
		self.assertEqual(rows[0].source_doctype, "Sales VAT Entry")
		self.assertEqual(rows[1].source_doctype, "Purchase VAT Entry")
		doc.sales_vat_adjustment[0].direction = "Purchase"
		with self.assertRaisesRegex(frappe.ValidationError, "direction must match"):
			get_adjustment_rows(doc)

	def test_get_filed_category_amounts(self):
		"""Use one purchase total and the filed claim, without category allocation."""
		# Arrange: A mixed-category purchase has a filed claim of 0.05.
		entry = frappe._dict(
			name="VAT",
			doctype="Purchase VAT Entry",
			docstatus=1,
			check_permission=lambda permission: None,
			vat_details=[
				frappe._dict(vat_category="Taxable", tax_base=100, tax_amount=1),
				frappe._dict(vat_category="Zero-rated", tax_base=200, tax_amount=2),
			],
		)
		row = frappe._dict(vat_entry="VAT", claimable_vat=Decimal("0.05"))
		# Act and assert: Combine categories and retain the exact filed claim.
		values = get_filed_category_amounts(entry, row, "Purchase")
		self.assertEqual(values, {"": {"tax_base": 300, "vat": 3, "claimable_vat": Decimal("0.05")}})
		entry.name = "AMENDED"
		with self.assertRaisesRegex(frappe.ValidationError, "match the filed row"):
			get_filed_category_amounts(entry, row, "Purchase")

	def test_validate_sales_categories(self):
		"""Accept two changed sales categories, but reject a repeated category."""
		# Arrange: Isolate source/history reads; validate both rows and their deltas.
		doc = frappe.get_doc(doctype="PP30 Filing", company="Company", company_tax_address="Office")
		entry = frappe._dict(
			docstatus=1,
			company="Company",
			company_tax_address="Office",
			company_currency="THB",
			check_permission=lambda permission: None,
			validate_report_details=lambda: None,
		)
		module = "erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments"
		with patch("frappe.get_doc", return_value=entry), patch(module + ".get_before", return_value={}):
			seen = set()
			for category, base, vat in (("Taxable", 100, 7), ("Exempt", 50, 0)):
				row = doc.append(
					"sales_vat_adjustment",
					dict(
						direction="Sales",
						source_doctype="Sales VAT Entry",
						source_name="VAT",
						source_tax_category=category,
						after_tax_category=category,
						reason="Incorrect Reported Amount",
						after_tax_base=base,
						after_vat=vat,
					),
				)
				validate_row(doc, row, seen)
				self.assertEqual(row.before_tax_category, category)
				self.assertEqual(row.tax_base_delta, base)
				self.assertEqual(row.vat_delta, vat)
			# Act and assert: Different categories coexist; the same one cannot repeat.
			self.assertEqual(len(seen), 2)
			with self.assertRaisesRegex(frappe.ValidationError, "only once per filing"):
				validate_row(doc, row, seen)
