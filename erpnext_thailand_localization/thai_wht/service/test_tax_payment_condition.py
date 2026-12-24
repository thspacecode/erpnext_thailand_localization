"""Cover the three fixed-rate conditions and their source-linked accounting."""

from unittest import TestCase

import frappe
from frappe.utils import flt

from erpnext_thailand_localization.tests.factories import PND3FilingFactory
from erpnext_thailand_localization.tests.utils import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_wht.override_whitelist_method.get_payment_entry import (
	get_payment_entry,
)
from erpnext_thailand_localization.thai_wht.service import test_payment_entry, test_rdprep_export
from erpnext_thailand_localization.thai_wht.service.payment_entry import (
	get_withholding_tax_from_references,
	recalculate_withholding_tax,
)
from erpnext_thailand_localization.thai_wht.service.rdprep_export import build_rdprep_text
from erpnext_thailand_localization.thai_wht.service.withholding_tax import (
	calculate_tax_payment,
	get_payer_borne_tax_deductions,
	get_withholding_cash_adjustment,
	get_withholding_tax_account,
)


class TestTaxPaymentCalculation(TestCase):
	def test_calculate_tax_payment(self):
		"""Match 10,000 THB at 3%, including one-time tax on the payer benefit."""
		# Arrange: Each tuple lists taxable income, payer contribution, WHT, and cash.
		for condition, expected in (
			("Withheld", (10000, 0, 300, 9700)),
			("Payer Bears Tax One Time", (10300, 300, 309, 9991)),
			("Payer Bears Tax Continuously", (10309.28, 309.28, 309.28, 10000)),
		):
			with self.subTest(condition=condition):
				# Act and assert: Separate payer expense from the remitted liability.
				result = calculate_tax_payment(10000, 3, condition)
				self.assertEqual(
					(result.taxable_income, result.payer_borne_tax, result.wht_amount, result.net_payment),
					expected,
				)
				self.assertEqual(result.recipient_borne_tax, flt(10000 - result.net_payment, 2))
		# Act and assert: Use half-up currency rounding and support zero tax.
		self.assertEqual(calculate_tax_payment(1, 0.5).wht_amount, 0.01)
		self.assertEqual(calculate_tax_payment(100, 0, "Payer Bears Tax Continuously").net_payment, 100)
		with self.assertRaisesRegex(frappe.ValidationError, "Tax rate is not valid"):
			calculate_tax_payment(100, 100, "Payer Bears Tax Continuously")
		with self.assertRaisesRegex(frappe.ValidationError, "Unsupported tax payment condition"):
			calculate_tax_payment(100, 3, "Other")


class TestTaxPaymentAccounting(ERPNextThaiTestSuite):
	def test_validate_tax_payment_condition(self):
		"""Submit actual payments, check GL and snapshots, and reverse on cancel."""
		for condition, taxable, payer_tax, wht, reduction in (
			("Withheld", 10000, 0, 300, 300),
			("Payer Bears Tax One Time", 10300, 300, 309, 9),
			("Payer Bears Tax Continuously", 10309.28, 309.28, 309.28, 0),
		):
			with self.subTest(condition=condition):
				# Arrange: Use an approved supplier and an actual invoice at 3% WHT.
				case = test_payment_entry.TestBuyingPaymentEntry()
				invoice = case.make_invoice(case.supplier, condition, case.item_code, 10000)
				bank = frappe.get_cached_value("Company", invoice.company, "default_cash_account")
				payment = get_payment_entry(invoice.doctype, invoice.name, bank_account=bank)
				gross_cash = payment.paid_amount + 300
				payment.custom_tax_payment_condition = condition
				frappe.db.set_value(
					"Company",
					invoice.company,
					"custom_payer_borne_wht_expense_account",
					invoice.items[0].expense_account,
				)
				frappe.clear_document_cache("Company", invoice.company)
				payment.set("deductions", [])
				payment.paid_amount = payment.received_amount = gross_cash
				rows = get_withholding_tax_from_references(payment.as_dict())
				for row in rows:
					payment.append("deductions", row)
				payment.paid_amount -= get_withholding_cash_adjustment(rows)
				payment.received_amount = payment.paid_amount
				payment.reference_no = condition
				payment.reference_date = payment.posting_date
				# Act: Real validation, GL posting, and automatic certificate creation.
				payment.insert()
				payment.submit()
				self.assertEqual(payment.paid_amount, gross_cash - reduction)
				self.assertEqual(payment.difference_amount, 0)
				ledger = frappe.get_all(
					"GL Entry",
					filters={"voucher_no": payment.name, "is_cancelled": 0},
					fields=["account", "debit", "credit"],
				)
				self.assertEqual(flt(sum(row.debit - row.credit for row in ledger), 2), 0)
				tax_account = payment.deductions[0].account
				self.assertEqual(
					flt(sum(row.credit - row.debit for row in ledger if row.account == tax_account), 2), wht
				)
				expense_account = invoice.items[0].expense_account
				self.assertEqual(
					flt(sum(row.debit - row.credit for row in ledger if row.account == expense_account), 2),
					payer_tax,
				)
				item = frappe.get_doc(
					"Withholding Tax Entry Item",
					frappe.db.get_value(
						"Withholding Tax Entry Item", {"reference_doc": payment.name}, "name"
					),
				)
				self.assertEqual(
					(item.base_amount, item.tax_amount, item.tax_payment_condition), (taxable, wht, condition)
				)
				# Act and assert: Filing snapshots restore source condition and taxable income.
				filing = PND3FilingFactory.build(
					items=[
						dict(
							purchase_withholding_tax_entry=item.parent,
							withholding_tax_entry_item=item.name,
							tax_payment_condition="Withheld",
						)
					]
				)
				filing.set_item_snapshots()
				self.assertEqual(
					(filing.items[0].base_amount, filing.items[0].tax_payment_condition), (taxable, condition)
				)
				payment.cancel()
				self.assertEqual(frappe.db.get_value("Purchase WHT Entry", item.parent, "docstatus"), 2)

	def test_recalculate_withholding_tax(self):
		"""Preserve payment overrides, aggregate three contributions, and persist a valid payment."""
		# Arrange: Three source-linked deductions share one payment and one expense account.
		case = test_payment_entry.TestBuyingPaymentEntry()
		invoice = case.make_invoice(case.supplier, "OVERRIDE", case.item_code, 10000)
		bank = frappe.get_cached_value("Company", invoice.company, "default_cash_account")
		payment = get_payment_entry(invoice.doctype, invoice.name, bank_account=bank)
		gross_cash = payment.paid_amount + get_withholding_cash_adjustment(payment.deductions)
		frappe.db.set_value(
			"Company",
			invoice.company,
			"custom_payer_borne_wht_expense_account",
			invoice.items[0].expense_account,
		)
		frappe.clear_document_cache("Company", invoice.company)
		original_item_rate = frappe.get_cached_value(
			"Item", case.item_code, "custom_thai_withholding_tax_rate"
		)
		original = payment.deductions[0].as_dict()
		payment.set("deductions", [])
		for agreed in (2000, 3000, 5000):
			row = payment.append("deductions", dict(original, name=None))
			row.custom_agreed_income = agreed
			row.custom_income_type = test_payment_entry.TestSellingPaymentEntry.income_type
			row.custom_tax_rate = 5
		payment.custom_tax_payment_condition = "Payer Bears Tax One Time"
		# Act: Recalculate from the overrides, not from the original 3% source item.
		rows = recalculate_withholding_tax(payment.as_dict())
		self.assertEqual(len(rows), 4)
		self.assertEqual([row["amount"] for row in rows], [-105, -157.5, -262.5, 500])
		self.assertEqual([row["custom_base_amount"] for row in rows[:3]], [2100, 3150, 5250])
		self.assertTrue(rows[3]["custom_is_payer_borne_tax"])
		self.assertTrue(all(row["custom_tax_rate"] == 5 for row in rows[:3]))
		self.assertTrue(
			all(
				row["custom_income_type"] == test_payment_entry.TestSellingPaymentEntry.income_type
				for row in rows[:3]
			)
		)
		# Assert: The new income type selects its PND account and source links remain intact.
		account = get_withholding_tax_account(
			invoice.company,
			invoice.doctype,
			test_payment_entry.TestSellingPaymentEntry.income_type,
			frappe.get_cached_value("Supplier", case.supplier, "custom_thai_withholding_tax_category"),
		)
		self.assertTrue(all(row["account"] == account for row in rows[:3]))
		self.assertTrue(all(row["custom_reference_document"] == invoice.name for row in rows[:3]))
		payment.set("deductions", rows)
		payment.paid_amount = payment.received_amount = gross_cash - get_withholding_cash_adjustment(rows)
		payment.reference_no = "OVERRIDE"
		payment.reference_date = payment.posting_date
		payment.insert()
		self.assertEqual(payment.difference_amount, 0)
		# Act and assert: Changing the condition keeps the manual rate and removes the adjustment.
		payment.custom_tax_payment_condition = "Withheld"
		rows = recalculate_withholding_tax(payment.as_dict())
		self.assertEqual(len(rows), 3)
		self.assertEqual([row["amount"] for row in rows], [-100, -150, -250])
		self.assertTrue(all(row["custom_tax_rate"] == 5 for row in rows))
		self.assertEqual(
			frappe.get_cached_value("Item", case.item_code, "custom_thai_withholding_tax_rate"),
			original_item_rate,
		)

	def test_recalculate_withholding_tax_allocations(self):
		"""Rebuild agreed income from allocation while retaining the payment's rate override."""
		# Arrange: The source defaults to 3%, but the payment explicitly uses 5%.
		case = test_payment_entry.TestBuyingPaymentEntry()
		invoice = case.make_invoice(case.supplier, "ALLOCATION", case.item_code, 10000)
		bank = frappe.get_cached_value("Company", invoice.company, "default_cash_account")
		payment = get_payment_entry(invoice.doctype, invoice.name, bank_account=bank)
		payment.deductions[0].custom_tax_rate = 5
		payment.deductions[0].custom_income_type = test_payment_entry.TestSellingPaymentEntry.income_type
		payment.references[0].allocated_amount = invoice.grand_total / 2
		# Act and assert: Half the invoice settles 5,000 of income, at the manual 5%.
		rows = recalculate_withholding_tax(payment.as_dict(), refresh_allocations=True)
		self.assertEqual(rows[0]["custom_agreed_income"], 5000)
		self.assertEqual(rows[0]["amount"], -250)
		self.assertEqual(rows[0]["custom_tax_rate"], 5)
		self.assertEqual(
			rows[0]["custom_income_type"], test_payment_entry.TestSellingPaymentEntry.income_type
		)
		payment.set("deductions", rows)
		# Act and assert: Zero allocation must retain the row so later allocation can restore it.
		payment.references[0].allocated_amount = 0
		rows = recalculate_withholding_tax(payment.as_dict(), refresh_allocations=True)
		self.assertEqual(rows[0]["custom_agreed_income"], 0)
		self.assertEqual(rows[0]["amount"], 0)
		payment.set("deductions", rows)
		payment.references[0].allocated_amount = invoice.grand_total
		rows = recalculate_withholding_tax(payment.as_dict(), refresh_allocations=True)
		self.assertEqual(rows[0]["custom_agreed_income"], 10000)
		self.assertEqual(rows[0]["amount"], -500)
		payment.set("references", [])
		rows = recalculate_withholding_tax(payment.as_dict(), refresh_allocations=True)
		self.assertEqual(rows[0]["amount"], 0)

	def test_recalculate_withholding_tax_receipt(self):
		"""Use the overridden receipt rate and reject invalid rates and submitted documents."""
		# Arrange: The source rent item defaults to 5%; this receipt uses 3%.
		case = test_payment_entry.TestSellingPaymentEntry()
		invoice = case.make_invoice(case.customer, "OVERRIDE-RECEIPT", case.item_code, 10000)
		bank = frappe.get_cached_value("Company", invoice.company, "default_cash_account")
		payment = get_payment_entry(invoice.doctype, invoice.name, bank_account=bank)
		payment.deductions[0].custom_tax_rate = 3
		# Act and assert: Receipts use a positive WHT deduction, with no payer adjustment.
		rows = recalculate_withholding_tax(payment.as_dict())
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["amount"], 300)
		self.assertEqual(rows[0]["custom_tax_rate"], 3)
		payment.deductions[0].custom_tax_rate = -1
		with self.assertRaisesRegex(frappe.ValidationError, "Tax rate is not valid"):
			recalculate_withholding_tax(payment.as_dict())
		payment.deductions[0].custom_tax_rate = 3
		payment.docstatus = 1
		with self.assertRaisesRegex(frappe.ValidationError, "draft Payment Entry"):
			recalculate_withholding_tax(payment.as_dict())

	def test_get_withholding_tax_from_references(self):
		"""Keep partial payments proportional and reject a stale condition on save."""
		# Arrange: A half allocation gives 5,000 of agreed income, before gross-up.
		case = test_payment_entry.TestBuyingPaymentEntry()
		invoice = case.make_invoice(case.supplier, "PARTIAL-CONDITION", case.item_code, 10000)
		bank = frappe.get_cached_value("Company", invoice.company, "default_cash_account")
		payment = get_payment_entry(invoice.doctype, invoice.name, bank_account=bank)
		payment.references[0].allocated_amount = invoice.grand_total / 2
		payment.custom_tax_payment_condition = "Payer Bears Tax One Time"
		frappe.db.set_value(
			"Company",
			invoice.company,
			"custom_payer_borne_wht_expense_account",
			invoice.items[0].expense_account,
		)
		frappe.clear_document_cache("Company", invoice.company)
		# Act and assert: The tax benefit is 150; remitted tax is 154.50, not 150.
		rows = get_withholding_tax_from_references(payment.as_dict())
		self.assertEqual(
			(rows[0]["custom_agreed_income"], rows[0]["custom_base_amount"], rows[0]["amount"]),
			(5000, 5150, -154.5),
		)
		self.assertEqual(get_withholding_cash_adjustment(rows), 4.5)
		with self.assertRaisesRegex(frappe.ValidationError, "Tax payment condition changed"):
			payment.validate_tax_payment_condition()
		frappe.db.set_value("Company", invoice.company, "custom_payer_borne_wht_expense_account", None)
		frappe.clear_document_cache("Company", invoice.company)
		with self.assertRaisesRegex(
			frappe.ValidationError, "Please set Payer-borne WHT Expense Account in Company"
		):
			get_withholding_tax_from_references(payment.as_dict())

	def test_sales_tax_payment_condition(self):
		"""Post customer-funded gross-up as income, not as a supplier expense."""
		for condition, taxable, contribution, wht, cash_reduction in (
			("Payer Bears Tax One Time", 10500, 500, 525, 25),
			("Payer Bears Tax Continuously", 10526.32, 526.32, 526.32, 0),
		):
			with self.subTest(condition=condition):
				# Arrange: The approved rent item uses a 5% WHT rate for receipts.
				case = test_payment_entry.TestSellingPaymentEntry()
				invoice = case.make_invoice(case.customer, condition, case.item_code, 10000)
				bank = frappe.get_cached_value("Company", invoice.company, "default_cash_account")
				payment = get_payment_entry(invoice.doctype, invoice.name, bank_account=bank)
				gross_cash = payment.paid_amount + 500
				payment.custom_tax_payment_condition = condition
				frappe.db.set_value(
					"Company",
					invoice.company,
					"custom_customer_borne_wht_income_account",
					invoice.items[0].income_account,
				)
				frappe.clear_document_cache("Company", invoice.company)
				payment.set("deductions", [])
				for row in get_withholding_tax_from_references(payment.as_dict()):
					payment.append("deductions", row)
				payment.paid_amount = payment.received_amount = gross_cash - cash_reduction
				payment.reference_no = condition
				payment.reference_date = payment.posting_date
				# Act: Submit the real receipt and inspect the posted income and WHT asset.
				payment.insert()
				payment.submit()
				ledger = frappe.get_all(
					"GL Entry",
					filters={"voucher_no": payment.name, "is_cancelled": 0},
					fields=["account", "debit", "credit"],
				)
				self.assertEqual(flt(sum(row.debit - row.credit for row in ledger), 2), 0)
				self.assertEqual(
					flt(
						sum(
							row.credit - row.debit
							for row in ledger
							if row.account == invoice.items[0].income_account
						),
						2,
					),
					contribution,
				)
				self.assertEqual(
					flt(
						sum(
							row.debit - row.credit
							for row in ledger
							if row.account == payment.deductions[0].account
						),
						2,
					),
					wht,
				)
				item = frappe.get_doc(
					"Withholding Tax Entry Item",
					frappe.db.get_value(
						"Withholding Tax Entry Item", {"reference_doc": payment.name}, "name"
					),
				)
				self.assertEqual((item.base_amount, item.tax_payment_condition), (taxable, condition))
				payment.cancel()

	def test_get_payer_borne_tax_deductions(self):
		"""Require the correct Company account and ignore legacy payment selections."""
		# Arrange: Both settings start empty. A legacy payment value must not bypass them.
		company = "Dunder Mifflin"
		frappe.db.set_value(
			"Company",
			company,
			{
				"custom_payer_borne_wht_expense_account": None,
				"custom_customer_borne_wht_income_account": None,
			},
		)
		frappe.clear_document_cache("Company", company)
		payment = frappe.new_doc("Payment Entry")
		payment.company = company
		payment.custom_payer_borne_tax_account = "Legacy account"
		rows = [dict(custom_payer_borne_tax=300)]
		for direction, label in (
			("Pay", "Payer-borne WHT Expense Account"),
			("Receive", "Customer-borne WHT Income Account"),
		):
			with self.subTest(direction=direction):
				payment.payment_type = direction
				# Act and assert: Zero contribution needs no setting; nonzero contribution does.
				self.assertEqual(get_payer_borne_tax_deductions(payment, []), [])
				with self.assertRaisesRegex(frappe.ValidationError, f"Please set {label} in Company"):
					get_payer_borne_tax_deductions(payment, rows)
		# Arrange: A real liability account is still invalid as a payer-borne expense.
		wrong_account = frappe.get_cached_value(
			"Company", company, "custom_purchase_withholding_tax_pnd3_account"
		)
		frappe.db.set_value("Company", company, "custom_payer_borne_wht_expense_account", wrong_account)
		frappe.clear_document_cache("Company", company)
		payment.payment_type = "Pay"
		# Act and assert: Enforce the accounting side, not only the presence of a Link.
		with self.assertRaisesRegex(frappe.ValidationError, "must be an active Expense account"):
			get_payer_borne_tax_deductions(payment, rows)

	def test_build_rdprep_text(self):
		"""Validate taxable income times rate for all conditions in both import formats."""
		# Arrange: Synthetic export snapshots isolate serialization from payment posting.
		for pnd53 in (False, True):
			for condition in ("Withheld", "Payer Bears Tax One Time", "Payer Bears Tax Continuously"):
				with self.subTest(pnd53=pnd53, condition=condition):
					doc = test_rdprep_export.TestRDPrepExport().build_filing(pnd53)
					result = calculate_tax_payment(10000, 3, condition)
					doc.items[0].update(
						dict(
							base_amount=result.taxable_income,
							tax_amount=result.wht_amount,
							tax_payment_condition=condition,
						)
					)
					# Act and assert: No one-time validation exception is required.
					text = build_rdprep_text(doc)
					self.assertIn(f"|{result.taxable_income:.2f}|{result.wht_amount:.2f}|", text)
