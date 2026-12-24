from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from erpnext_thailand_localization.tests.utils import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_wht.extend.payment_entry.payment_entry import (
	PaymentEntryWHTMixin,
)
from erpnext_thailand_localization.thai_wht.service.test_payment_entry import (
	TestBuyingPaymentEntry,
	TestSellingPaymentEntry,
)


class TestPaymentEntryWHTMixin(TestCase):
	def test_create_withholding_tax_entry(self):
		"""Map both directions, preserve permissions, and submit only nonempty entries."""
		# Arrange: Mock persistence and mapping; this does not test the real mapper.
		payment = frappe._dict(
			name="PAY-1",
			docstatus=1,
			payment_type="Receive",
			party_type="Customer",
			deductions=[
				frappe._dict(
					custom_is_withholding_tax_entry=1,
					custom_income_type="Rent",
					custom_base_amount=100,
					custom_tax_rate=3,
				)
			],
		)
		with (
			patch("frappe.get_hooks", return_value=[]) as hooks,
			patch(
				"erpnext_thailand_localization.thai_wht.extend.payment_entry.payment_entry.make_withholding_tax_entry"
			) as mapper,
		):
			for payment_type, party_type, target, party_field in (
				("Receive", "Customer", "Sales WHT Entry", "customer"),
				("Pay", "Supplier", "Purchase WHT Entry", "supplier"),
			):
				with self.subTest(direction=target):
					payment.update(payment_type=payment_type, party_type=party_type)
					entry = Mock(items=[Mock()])
					mapper.return_value = entry
					# Act and assert: Save and submit without bypassing permissions.
					PaymentEntryWHTMixin.create_withholding_tax_entry(payment)
					mapper.assert_called_with(
						source_name="PAY-1",
						target_doctype=target,
						payment_type=payment_type,
						party_type=party_type,
						party_field=party_field,
						address_field=f"{party_field}_address",
					)
					entry.insert.assert_called_once_with()
					entry.submit.assert_called_once_with()

			# Act and assert: Claimed deductions produce no new saved entry.
			mapper.return_value = Mock(items=[])
			PaymentEntryWHTMixin.create_withholding_tax_entry(payment)
			mapper.return_value.insert.assert_not_called()

			mapper.reset_mock()
			for values in ([True], [False, True]):
				with self.subTest(hooks=values):
					hooks.return_value = values
					PaymentEntryWHTMixin.create_withholding_tax_entry(payment)
					mapper.assert_not_called()
			hooks.assert_called_with("disable_auto_wht_entry")

			hooks.return_value = [False]
			payment.deductions = []
			PaymentEntryWHTMixin.create_withholding_tax_entry(payment)
			mapper.assert_not_called()
			payment.payment_type = "Internal Transfer"
			PaymentEntryWHTMixin.create_withholding_tax_entry(payment)
			mapper.assert_not_called()
			payment.docstatus = 0
			PaymentEntryWHTMixin.create_withholding_tax_entry(payment)
			mapper.assert_not_called()


class TestAutomaticWHTEntry(ERPNextThaiTestSuite):
	def test_create_withholding_tax_entry(self):
		"""Submit real payments and persist one source-linked submitted entry in each direction."""
		for suite, target, party in (
			(TestSellingPaymentEntry, "Sales WHT Entry", TestSellingPaymentEntry.customer),
			(TestBuyingPaymentEntry, "Purchase WHT Entry", TestBuyingPaymentEntry.supplier),
		):
			with self.subTest(direction=target):
				# Arrange: Use the established invoice factory and payment builder.
				case = suite()
				invoice = case.make_invoice(party, "AUTO-WHT", case.item_code, 12000)
				payment = case.make_payment_entry(invoice, submit=False)
				# Act: Exercise the actual submit extension and real mapper.
				payment.submit()
				rows = frappe.get_all(
					"Withholding Tax Entry Item",
					filters={"reference_doc": payment.name, "parenttype": target},
					fields=["parent", "docstatus", "reference_doc_item"],
				)
				# Assert: The submitted entry claims the deduction once, including on a repeated call.
				self.assertEqual(len(rows), 1)
				self.assertEqual(rows[0].docstatus, 1)
				self.assertIn(rows[0].reference_doc_item, [row.name for row in payment.deductions])
				payment.create_withholding_tax_entry()
				self.assertEqual(
					frappe.db.count(
						"Withholding Tax Entry Item", {"reference_doc": payment.name, "parenttype": target}
					),
					1,
				)
				if target == "Purchase WHT Entry":
					# Simulate a submitted filing; real cancellation must retain its guard.
					original_get_value = frappe.db.get_value

					def filed_return(doctype, *args, **kwargs):
						"""Stub only filing membership, not cancellation or accounting."""
						if doctype == "Thai PND 3 Filing Item":
							return "PND-FILED"
						return original_get_value(doctype, *args, **kwargs)

					with patch.object(frappe.db, "get_value", side_effect=filed_return):
						with self.assertRaisesRegex(frappe.ValidationError, "Cancel submitted PND filing"):
							payment.cancel_withholding_tax_entries()
					self.assertEqual(frappe.db.get_value(target, rows[0].parent, "docstatus"), 1)
				# Assert: Source cancellation also cancels its submitted certificate.
				payment.cancel()
				self.assertEqual(frappe.db.get_value(target, rows[0].parent, "docstatus"), 2)
				frappe.db.rollback()
