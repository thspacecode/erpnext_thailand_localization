from decimal import Decimal
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe


class TestReverseVAT(TestCase):
	def test_get_reverse_vat_gl_entries(self):
		"""Reverse the non-claimable share of input VAT to the source item expenses."""
		from erpnext_thailand_localization.thai_vat.service.reverse_vat import get_reverse_vat_gl_entries

		# Arrange: Two service items have VAT of 70 and 140 in THB.
		# Mock source reads only. The proposed service must calculate the rows itself.
		entry = frappe._dict(
			doctype="Purchase VAT Entry",
			name="PVAT-TEST-001",
			docstatus=1,
			company="Example Company",
			company_currency="THB",
			account="Input VAT - EX",
			voucher_type="Purchase Invoice",
			voucher_no="PINV-TEST-001",
			tax_base=3000,
			tax_amount=210,
		)
		invoice = frappe._dict(
			doctype="Purchase Invoice",
			name=entry.voucher_no,
			docstatus=1,
			company=entry.company,
			currency="THB",
			conversion_rate=1,
			items=[
				frappe._dict(
					name="ITEM-ROW-1",
					item_code="SERVICE-A",
					base_net_amount=1000,
					expense_account="Consulting Expense - EX",
					cost_center="Operations - EX",
					project=None,
				),
				frappe._dict(
					name="ITEM-ROW-2",
					item_code="SERVICE-B",
					base_net_amount=2000,
					expense_account="Maintenance Expense - EX",
					cost_center="Operations - EX",
					project=None,
				),
			],
			taxes=[
				frappe._dict(
					account_head=entry.account,
					name="TAX-ROW-1",
					base_tax_amount_after_discount_amount=210,
					item_wise_tax_detail='{"SERVICE-A": [7, 70], "SERVICE-B": [7, 140]}',
				)
			],
		)

		invoice.check_permission = Mock()
		invoice.item_wise_tax_details = [
			frappe._dict(item_row="ITEM-ROW-1", tax_row="TAX-ROW-1", amount=70),
			frappe._dict(item_row="ITEM-ROW-2", tax_row="TAX-ROW-1", amount=140),
		]

		# The allocation ratio is the claimable share, from 0 to 1.
		# These are row proposals; the caller supplies the posting voucher and date.
		with (
			patch("frappe.get_doc", return_value=invoice) as get_doc,
			patch(
				"erpnext.accounts.doctype.accounting_dimension.accounting_dimension.get_accounting_dimensions",
				return_value=[],
			),
			patch("frappe.model.document.Document.insert") as insert,
			patch("erpnext.accounts.general_ledger.make_gl_entries") as post,
		):
			with self.subTest("prohibited_vat_zero_allocation"):
				# Act: A 0% claimable share reverses all 210 of input VAT.
				rows = get_reverse_vat_gl_entries(entry, allocation_ratio=0)

				# Assert: Restore each item's own expense and credit input VAT.
				self.assertEqual(
					[(row["account"], row["debit"], row["credit"], row.get("cost_center")) for row in rows],
					[
						("Consulting Expense - EX", 70, 0, "Operations - EX"),
						("Input VAT - EX", 0, 70, "Operations - EX"),
						("Maintenance Expense - EX", 140, 0, "Operations - EX"),
						("Input VAT - EX", 0, 140, "Operations - EX"),
					],
				)
				self.assertEqual(sum(row["debit"] for row in rows), sum(row["credit"] for row in rows))

			with self.subTest("partial_allocation"):
				# Act: Claim 60%; return the remaining 40% to expenses.
				rows = get_reverse_vat_gl_entries(entry, allocation_ratio=0.6)

				# Assert: Reverse 28 + 56 = 84; retain 126 as claimable VAT.
				self.assertEqual(
					[(row["account"], row["debit"], row["credit"], row.get("cost_center")) for row in rows],
					[
						("Consulting Expense - EX", 28, 0, "Operations - EX"),
						("Input VAT - EX", 0, 28, "Operations - EX"),
						("Maintenance Expense - EX", 56, 0, "Operations - EX"),
						("Input VAT - EX", 0, 56, "Operations - EX"),
					],
				)
				self.assertEqual(sum(row["debit"] for row in rows), sum(row["credit"] for row in rows))

			with self.subTest("full_allocation"):
				# Act and assert: Claiming 100% requires no reversal rows.
				self.assertEqual(get_reverse_vat_gl_entries(entry, allocation_ratio=1), [])

			with self.subTest("mismatched_item_tax"):
				# Arrange: An incomplete breakdown must not select a guessed expense split.
				invoice.item_wise_tax_details[1].amount = 139
				with self.assertRaisesRegex(frappe.ValidationError, "must match the selected VAT Entry"):
					get_reverse_vat_gl_entries(entry, allocation_ratio=0.6)
				invoice.item_wise_tax_details[1].amount = 140

			with self.subTest("rounding_and_repeated_item_codes"):
				# Arrange: Two distinct rows may share an item code; keep their accounts.
				invoice.get("items")[1].item_code = "SERVICE-A"
				entry.tax_amount = Decimal("0.02")
				invoice.item_wise_tax_details[0].amount = Decimal("0.01")
				invoice.item_wise_tax_details[1].amount = Decimal("0.01")
				# Act and assert: Reverse exactly one satang, not one for each item.
				rows = get_reverse_vat_gl_entries(entry, allocation_ratio=0.5)
				self.assertEqual(sum(row.debit for row in rows), Decimal("0.01"))
				self.assertEqual(sum(row.credit for row in rows), Decimal("0.01"))

		get_doc.assert_any_call("Purchase Invoice", entry.voucher_no)
		insert.assert_not_called()
		post.assert_not_called()

	def test_get_claimable_vat(self):
		"""Reject invalid ratios and round the claimable share per entry."""
		from erpnext_thailand_localization.thai_vat.service.reverse_vat import get_claimable_vat

		# Arrange: A single satang cannot be split into fractional satang.
		entry = frappe._dict(tax_amount="0.01")
		# Act and assert: Round once and reject shares outside the supported range.
		self.assertEqual(get_claimable_vat(entry, "0.6"), Decimal("0.01"))
		with self.assertRaisesRegex(frappe.ValidationError, "between zero and one"):
			get_claimable_vat(entry, "1.01")
		with self.assertRaisesRegex(frappe.ValidationError, "between zero and one"):
			get_claimable_vat(entry, "-0.01")
		with self.assertRaisesRegex(frappe.ValidationError, "finite numbers"):
			get_claimable_vat(entry, "NaN")
