# Copyright (c) 2026, SpaceCode Co., Ltd. and Contributors
# See license.txt

from typing import TYPE_CHECKING

import frappe

from erpnext_thailand_localization.tests.factories import SalesWHTEntryFactory
from erpnext_thailand_localization.tests.utils import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_wht.controllers.t_wht_entry_controller import (
	WHTEntryControllerTest,
)

if TYPE_CHECKING:
	from erpnext_thailand_localization.thai_wht.doctype.sales_wht_entry.sales_wht_entry import (
		SalesWHTEntry,
	)


class IntegrationTestSalesWHTEntry(WHTEntryControllerTest.TestCase):
	def get_base_doc(self) -> "SalesWHTEntry":
		return SalesWHTEntryFactory.build()


class TestSalesCertificateEvidence(ERPNextThaiTestSuite):
	def test_before_update_after_submit(self):
		"""Receive evidence once and reject changes to locked certificate details."""
		from erpnext_thailand_localization.thai_wht.service.test_payment_entry import (
			TestSellingPaymentEntry,
		)

		# Arrange: Submit a real payment before the customer supplies evidence.
		case = TestSellingPaymentEntry()
		invoice = case.make_invoice(case.customer, "CERTIFICATE-PENDING", case.item_code, 12000)
		payment = case.make_payment_entry(invoice, submit=False)
		payment.submit()
		name = frappe.db.get_value(
			"Withholding Tax Entry Item",
			{"reference_doc": payment.name, "parenttype": "Sales WHT Entry"},
			"parent",
		)
		entry = frappe.get_doc("Sales WHT Entry", name)
		self.assertEqual(entry.docstatus, 1)
		self.assertEqual(entry.certificate_status, "Certificate Pending")
		payment_date = entry.payment_date
		tax_amount = entry.total_tax_amount

		# Act: Certificate evidence arrives later; it does not repost accounting.
		entry.certificate_number = "RECEIVED-CERTIFICATE-001"
		entry.certificate_date = "2026-01-01"
		entry.certificate_attachment = "/private/files/certificate-evidence.pdf"
		entry.save()
		entry.reload()
		self.assertEqual(entry.certificate_status, "Certificate Received")
		self.assertEqual(entry.payment_date, payment_date)
		self.assertEqual(entry.total_tax_amount, tax_amount)

		# Assert: Both replacement and clearing are rejected by server validation.
		for fieldname, value in (
			("certificate_number", "REPLACEMENT"),
			("certificate_date", "2026-02-01"),
			("certificate_attachment", None),
		):
			with self.subTest(field=fieldname):
				entry.reload()
				entry.set(fieldname, value)
				with self.assertRaisesRegex(frappe.ValidationError, "already set"):
					entry.save()

		entry.reload()
		entry.certificate_status = "Certificate Pending"
		entry.save()
		self.assertEqual(entry.certificate_status, "Certificate Received")

		# Assert: Receiving evidence does not unlock financial fields.
		entry.reload()
		entry.payment_date = "2026-02-02"
		with self.assertRaisesRegex(frappe.UpdateAfterSubmitError, "Not allowed to change"):
			entry.save()
		entry.reload()

		# Assert: Duplicate numbers are rejected when evidence is added after submission.
		second_invoice = case.make_invoice(case.customer, "CERTIFICATE-DUPLICATE", case.item_code, 12000)
		second_payment = case.make_payment_entry(second_invoice, submit=False)
		second_payment.submit()
		second_name = frappe.db.get_value(
			"Withholding Tax Entry Item",
			{"reference_doc": second_payment.name, "parenttype": "Sales WHT Entry"},
			"parent",
		)
		second = frappe.get_doc("Sales WHT Entry", second_name)
		second.certificate_number = entry.certificate_number
		with self.assertRaisesRegex(frappe.ValidationError, "already exists for this Company and Customer"):
			second.save()
