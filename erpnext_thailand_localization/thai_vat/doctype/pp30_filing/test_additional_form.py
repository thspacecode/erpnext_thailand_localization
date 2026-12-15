"""Check official form arithmetic from PP30 010968, not adjustment-to-box mapping."""

from unittest import TestCase

import frappe

from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
	calculate_additional_form,
)


class TestPP30AdditionalForm(TestCase):
	def test_calculate_additional_form(self):
		"""Calculate boxes 4, 8, 11 and 15 for additional tax and reviewed charges."""
		# Arrange: Underdeclared sales 10,000, VAT 700, surcharge 21, penalty 70.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Additional Filing",
			original_filing_timeliness="Within Deadline",
			additional_sales_underdeclared=1,
			additional_form_sales_amount=10000,
			additional_form_output_vat=700,
			additional_form_surcharge=21,
			additional_form_penalty=70,
		)
		# Act and assert: No carried-forward credit reduces the additional tax.
		calculate_additional_form(doc, require_complete=True)
		self.assertEqual(doc.additional_form_taxable_sales, 10000)
		self.assertEqual(doc.additional_form_vat_payable, 700)
		self.assertEqual(doc.additional_form_net_vat_payable, 700)
		self.assertEqual(doc.additional_form_total_payable, 791)
		self.assertEqual(doc.additional_form_total_excess, 0)

	def test_excess_after_charges(self):
		"""Offset surcharge and penalty against box 12 before choosing box 15 or 16."""
		# Arrange: Purchases underdeclared produce 700 excess VAT and 100 charges.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			filing_type="Additional Filing",
			original_filing_timeliness="After Deadline",
			additional_purchases_underdeclared=1,
			additional_form_purchase_amount=10000,
			additional_form_input_vat=700,
			additional_form_surcharge=30,
			additional_form_penalty=70,
		)
		# Act and assert: Box 16 is 600; charges exceeding excess instead populate box 15.
		calculate_additional_form(doc, require_complete=True)
		self.assertEqual(doc.additional_form_excess_vat, 700)
		self.assertEqual(doc.additional_form_net_excess_vat, 700)
		self.assertEqual(doc.additional_form_total_excess, 600)
		doc.additional_form_penalty = 800
		calculate_additional_form(doc, require_complete=True)
		self.assertEqual(doc.additional_form_total_payable, 130)
		self.assertEqual(doc.additional_form_total_excess, 0)

	def test_form_validation(self):
		"""Reject signed inputs, unsupported credit and missing official declarations."""
		# Arrange: Draft fields can be incomplete; submission requires reviewed choices.
		doc = frappe.get_doc(doctype="PP30 Filing", filing_type="Additional Filing")
		calculate_additional_form(doc)
		with self.assertRaisesRegex(frappe.ValidationError, "original filing was within"):
			calculate_additional_form(doc, require_complete=True)
		doc.original_filing_timeliness = "Within Deadline"
		with self.assertRaisesRegex(frappe.ValidationError, "at least one official"):
			calculate_additional_form(doc, require_complete=True)
		doc.additional_sales_underdeclared = 1
		doc.additional_form_purchase_amount = 100
		with self.assertRaisesRegex(frappe.ValidationError, "reason for each populated"):
			calculate_additional_form(doc, require_complete=True)
		doc.additional_form_purchase_amount = 0
		doc.additional_form_output_vat = -700
		with self.assertRaisesRegex(frappe.ValidationError, "must be non-negative"):
			calculate_additional_form(doc)
		doc.additional_form_output_vat = 0
		doc.additional_form_zero_rated_sales = 100
		with self.assertRaisesRegex(frappe.ValidationError, "must not exceed box 1"):
			calculate_additional_form(doc)
		doc.additional_form_zero_rated_sales = 0
		doc.carried_forward_credit = 100
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be used for additional"):
			calculate_additional_form(doc)

	def test_map_adjustments(self):
		"""Route purchase reductions to output boxes, not negative input boxes."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import map_adjustments

		# Arrange: An omitted purchase credit note decreases claimable VAT by 700.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			adjustments=[
				dict(
					direction="Purchase",
					before_tax_category="Taxable",
					after_tax_category="Taxable",
					tax_base_delta=-10000,
					claimable_vat_delta=-700,
				)
			],
		)
		# Act and assert: The official form treats overdeclared purchases as boxes 1/5.
		map_adjustments(doc)
		self.assertEqual(doc.additional_form_sales_amount, 10000)
		self.assertEqual(doc.additional_form_output_vat, 700)
		self.assertEqual(doc.additional_purchases_overdeclared, 1)
		self.assertEqual(doc.additional_form_input_vat, 0)
		# A disallowed claim needs explicit review of the official purchase base.
		doc.adjustments[0].tax_base_delta = 0
		doc.adjustments[0].before_tax_base = 10000
		doc.adjustments[0].before_claimable_vat = 700
		with self.assertRaisesRegex(frappe.ValidationError, "Claim-only input VAT corrections"):
			map_adjustments(doc)

	def test_manual_mapping(self):
		"""Do not guess official boxes for category transfers."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import map_adjustments

		# Arrange: Moving zero-rated sales to taxable affects multiple form reasons.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			adjustments=[
				dict(direction="Sales", before_tax_category="Zero Rated", after_tax_category="Taxable")
			],
		)
		# Act and assert: Require an explicit reviewed manual mapping and explanation.
		with self.assertRaisesRegex(frappe.ValidationError, "requires manual form mapping"):
			map_adjustments(doc)
		doc.additional_form_manual_mapping = 1
		with self.assertRaisesRegex(frappe.ValidationError, "Explain the manual"):
			map_adjustments(doc)
		doc.additional_form_mapping_reason = "Accountant reviewed the category transfer."
		doc.additional_form_sales_amount = 100
		map_adjustments(doc)
		self.assertEqual(doc.additional_form_sales_amount, 100)

	def test_mapping_directions(self):
		"""Map all four taxable correction directions without netting opposite reasons."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import map_adjustments

		# Arrange: Independent corrections include both increasing and decreasing VAT.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			adjustments=[
				dict(
					direction="Sales",
					before_tax_category="Taxable",
					after_tax_category="Taxable",
					tax_base_delta=1000,
					vat_delta=70,
				),
				dict(
					direction="Sales",
					before_tax_category="Taxable",
					after_tax_category="Taxable",
					tax_base_delta=-2000,
					vat_delta=-140,
				),
				dict(
					direction="Purchase",
					before_tax_category="Taxable",
					after_tax_category="Taxable",
					tax_base_delta=3000,
					claimable_vat_delta=210,
				),
				dict(
					direction="Purchase",
					before_tax_category="Taxable",
					after_tax_category="Taxable",
					tax_base_delta=-4000,
					claimable_vat_delta=-280,
				),
			],
		)
		# Act and assert: Boxes 1/5 increase liability; 6/7 reduce it. Keep both reasons.
		map_adjustments(doc)
		self.assertEqual(doc.additional_form_sales_amount, 5000)
		self.assertEqual(doc.additional_form_output_vat, 350)
		self.assertEqual(doc.additional_form_purchase_amount, 5000)
		self.assertEqual(doc.additional_form_input_vat, 350)
		self.assertEqual(doc.additional_sales_underdeclared, 1)
		self.assertEqual(doc.additional_sales_overdeclared, 1)
		self.assertEqual(doc.additional_purchases_underdeclared, 1)
		self.assertEqual(doc.additional_purchases_overdeclared, 1)
