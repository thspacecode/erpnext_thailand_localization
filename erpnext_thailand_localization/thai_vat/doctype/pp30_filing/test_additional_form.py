"""Check official form arithmetic from PP30 010968, not adjustment-to-box mapping."""

from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
	calculate_additional_form,
)


class TestPP30AdditionalForm(TestCase):
	def setUp(self):
		"""Isolate form arithmetic from the linked original filing lookup."""
		self.timeliness = patch(
			"erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form.get_original_filing_timeliness",
			return_value="Within Deadline",
		).start()
		self.addCleanup(patch.stopall)

	def test_calculate_additional_form(self):
		"""Calculate boxes 4, 8, 11 and 15 for additional tax and reviewed charges."""
		# Arrange: Underdeclared sales 10,000, VAT 700, surcharge 21, penalty 70.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Additional Filing",
			sales_underdeclared_amount=10000,
			output_vat=700,
			surcharge=21,
			penalty=70,
		)
		# Act and assert: No carried-forward credit reduces the additional tax.
		calculate_additional_form(doc, require_complete=True)
		self.assertEqual(doc.taxable_sales, 10000)
		self.assertEqual(doc.vat_payable_before_credit, 700)
		self.assertEqual(doc.vat_payable, 700)
		self.assertEqual(doc.total_payable, 791)
		self.assertEqual(doc.total_excess, 0)

	def test_excess_after_charges(self):
		"""Offset surcharge and penalty against box 12 before choosing box 15 or 16."""
		# Arrange: Purchases underdeclared produce 700 excess VAT and 100 charges.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Additional Filing",
			purchases_underdeclared_amount=10000,
			input_vat=700,
			surcharge=30,
			penalty=70,
		)
		# Act and assert: Box 16 is 600; charges exceeding excess instead populate box 15.
		calculate_additional_form(doc, require_complete=True)
		self.assertEqual(doc.excess_vat_before_credit, 700)
		self.assertEqual(doc.excess_vat, 700)
		self.assertEqual(doc.total_excess, 600)
		doc.penalty = 800
		calculate_additional_form(doc, require_complete=True)
		self.assertEqual(doc.total_payable, 130)
		self.assertEqual(doc.total_excess, 0)

	def test_form_validation(self):
		"""Reject signed inputs, unsupported credit and missing official declarations."""
		# Arrange: Draft fields can be incomplete; submission requires reviewed choices.
		doc = frappe.get_doc(doctype="PP30 Filing", filing_type="Additional Filing")
		calculate_additional_form(doc)
		self.timeliness.return_value = None
		with self.assertRaisesRegex(frappe.ValidationError, "Set Filing Timeliness"):
			calculate_additional_form(doc, require_complete=True)
		self.timeliness.return_value = "Within Deadline"
		with self.assertRaisesRegex(frappe.ValidationError, "at least one official"):
			calculate_additional_form(doc, require_complete=True)
		doc.sales_underdeclared_amount = 1000
		doc.input_vat = 7
		with self.assertRaisesRegex(frappe.ValidationError, "reason amount for each populated"):
			calculate_additional_form(doc, require_complete=True)
		doc.input_vat = 0
		doc.output_vat = -700
		with self.assertRaisesRegex(frappe.ValidationError, "must be non-negative"):
			calculate_additional_form(doc)
		doc.output_vat = 0
		doc.sales_underdeclared_amount = 0
		doc.zero_rated_sales = 100
		calculate_additional_form(doc)
		self.assertEqual(doc.sales_amount, 100)
		self.assertEqual(doc.taxable_sales, 0)
		doc.zero_rated_sales = 0
		doc.carried_forward_credit = 100
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be used for additional"):
			calculate_additional_form(doc)

	def test_calculate_reason_amounts(self):
		"""Store independent components and sum them without losing opposing reasons."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
			calculate_reason_amounts,
		)

		# Arrange: Each official total contains two independently stored reasons.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			sales_underdeclared_amount=1000,
			purchases_overdeclared_amount=4000,
			purchases_underdeclared_amount=3000,
			sales_overdeclared_amount=2000,
		)
		# Act and assert: The official totals add positive components, not signed deltas.
		calculate_reason_amounts(doc)
		self.assertEqual(doc.sales_amount, 5000)
		self.assertEqual(doc.purchase_amount, 5000)
		doc.sales_underdeclared_amount = -1
		with self.assertRaisesRegex(frappe.ValidationError, "reason amounts must be non-negative"):
			calculate_reason_amounts(doc)


class TestOriginalFilingTimeliness(TestCase):
	def test_get_original_filing_timeliness(self):
		"""Use the linked original and reject an invalid original filing."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
			get_original_filing_timeliness,
		)

		# Arrange: The correction's own value must not override the original's value.
		doc = frappe._dict(original_filing="REG", filing_timeliness="After Deadline")
		original = frappe._dict(
			docstatus=1, filing_type="Regular Filing", filing_timeliness="Within Deadline"
		)
		original.check_permission = lambda permission: None
		with patch("frappe.get_doc", return_value=original) as lookup:
			# Act and assert: Read the linked filing and return blank rather than guessing.
			self.assertEqual(get_original_filing_timeliness(doc), "Within Deadline")
			lookup.assert_called_once_with("PP30 Filing", "REG")
			original.filing_timeliness = None
			self.assertIsNone(get_original_filing_timeliness(doc))
			original.docstatus = 0
			with self.assertRaisesRegex(frappe.ValidationError, "submitted regular filing"):
				get_original_filing_timeliness(doc)


class TestReasonAmounts(TestCase):
	def test_get_reason_amount(self):
		"""Derive all six reason marks from amounts, including a reset to zero."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
			get_reason_amount,
		)

		# Arrange: Official boxes 2 and 3 supply the two non-taxable reason amounts.
		doc = frappe._dict(
			sales_underdeclared_amount=1000,
			purchases_overdeclared_amount=2000,
			zero_rated_sales=3000,
			exempt_sales=4000,
			purchases_underdeclared_amount=5000,
			sales_overdeclared_amount=6000,
		)
		# Act and assert: No stored checkbox can leave a stale reason after clearing an amount.
		self.assertEqual(get_reason_amount(doc, "sales_underdeclared"), 1000)
		self.assertEqual(get_reason_amount(doc, "purchases_overdeclared"), 2000)
		self.assertEqual(get_reason_amount(doc, "zero_rated_sales_overdeclared"), 3000)
		self.assertEqual(get_reason_amount(doc, "exempt_sales_overdeclared"), 4000)
		self.assertEqual(get_reason_amount(doc, "purchases_underdeclared"), 5000)
		self.assertEqual(get_reason_amount(doc, "sales_overdeclared"), 6000)
		doc.sales_underdeclared_amount = 0
		self.assertEqual(get_reason_amount(doc, "sales_underdeclared"), 0)


class TestAdditionalOfficialAmounts(TestCase):
	def test_validate(self):
		"""Replace stale manual summaries with calculated adjustment amounts."""
		# Arrange: Isolate source validation and use its calculated row amounts.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Additional Filing",
			additional_filing_number=1,
			sales_underdeclared_amount=9000,
			purchases_underdeclared_amount=2000,
			output_vat=630,
			input_vat=0,
			sales_vat_adjustment=[
				dict(
					source_name="SALE",
					direction="Sales",
					tax_base_delta=10000,
					taxable_base_delta=10000,
					vat_delta=700,
				)
			],
			purchase_vat_adjustment=[
				dict(
					source_name="PURCHASE", direction="Purchase", tax_base_delta=2000, claimable_vat_delta=140
				)
			],
		)
		with (
			patch.object(type(doc), "set_company_details"),
			patch.object(type(doc), "validate_establishments"),
			patch.object(type(doc), "validate_taxpayer"),
			patch(
				"erpnext_thailand_localization.thai_vat.service.pp30_adjustment_accounting.validate_accounting"
			),
			patch(
				"erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments.validate_adjustments"
			),
		):
			# Act: Repeated validation replaces manual values without accumulating totals.
			doc.validate()
			doc.validate()
		self.assertEqual(doc.sales_underdeclared_amount, 10000)
		self.assertEqual(doc.purchases_underdeclared_amount, 2000)
		self.assertEqual(doc.output_vat, 700)
		self.assertEqual(doc.input_vat, 140)
		self.assertEqual(doc.sales_amount, 10000)
		self.assertEqual(doc.total_payable, 560)


class TestAdjustmentSummary(TestCase):
	def test_calculate_adjustment_summary(self):
		"""Map all four actions, split removed sales categories, and clear stale totals."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
			calculate_adjustment_summary,
		)

		# Arrange: Sources were validated upstream. Mixed removed sales have 1000 taxable,
		# 200 zero rated and 300 exempt. Removed purchase claim is only 35, not 70.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Additional Filing",
			sales_vat_adjustment=[
				dict(
					source_name="ADD-SALE",
					direction="Sales",
					tax_base_delta=2000,
					taxable_base_delta=2000,
					vat_delta=140,
				),
				dict(
					source_name="REMOVE-PURCHASE",
					direction="Purchase",
					tax_base_delta=-1000,
					claimable_vat_delta=-35,
				),
			],
			purchase_vat_adjustment=[
				dict(
					source_name="ADD-PURCHASE",
					direction="Purchase",
					tax_base_delta=3000,
					claimable_vat_delta=210,
				),
				dict(
					source_name="REMOVE-SALE",
					direction="Sales",
					tax_base_delta=-1500,
					taxable_base_delta=-1000,
					zero_rated_base_delta=-200,
					exempt_base_delta=-300,
					vat_delta=-70,
				),
			],
		)
		calculate_adjustment_summary(doc)
		calculate_additional_form(doc)
		self.assertEqual(doc.sales_underdeclared_amount, 2000)
		self.assertEqual(doc.purchases_overdeclared_amount, 1000)
		self.assertEqual((doc.zero_rated_sales, doc.exempt_sales), (200, 300))
		self.assertEqual((doc.sales_amount, doc.taxable_sales, doc.output_vat), (3500, 3000, 175))
		self.assertEqual((doc.purchases_underdeclared_amount, doc.sales_overdeclared_amount), (3000, 1000))
		self.assertEqual((doc.purchase_amount, doc.input_vat), (4000, 280))
		# Act and assert: Deleting every row clears all summary amounts.
		doc.sales_vat_adjustment = []
		doc.purchase_vat_adjustment = []
		calculate_adjustment_summary(doc)
		calculate_additional_form(doc)
		self.assertEqual((doc.sales_amount, doc.purchase_amount, doc.output_vat, doc.input_vat), (0, 0, 0, 0))
		self.assertEqual((doc.zero_rated_sales, doc.exempt_sales), (0, 0))
