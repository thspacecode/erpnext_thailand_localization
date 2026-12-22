from typing import TYPE_CHECKING

import frappe
from erpnext.controllers.accounts_controller import get_taxes_and_charges
from frappe.utils import add_days, add_months, flt, get_first_day, getdate
from frappe.utils.file_manager import save_file

from erpnext_thailand_localization.data.abc import Report
from erpnext_thailand_localization.data.bootstrap.abc.setup_transaction import InvoiceItem, SetupTransaction
from erpnext_thailand_localization.tests.factories import (
	PurchaseInvoiceFactory,
	SalesInvoiceFactory,
)
from erpnext_thailand_localization.thai_wht.service.journal_entry import (
	add_pnd_filing_to_journal_entry,
)
from erpnext_thailand_localization.thai_wht.service.pnd_filing import (
	add_purchase_withholding_tax_entry_to_filing,
)
from erpnext_thailand_localization.thai_wht.service.withholding_tax import (
	is_withholding_tax_payer_eligible,
)

if TYPE_CHECKING:
	from erpnext.accounts.doctype.payment_entry.payment_entry import PaymentEntry
	from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import PurchaseInvoice
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice
	from frappe.utils import DateTimeLikeObject

	from erpnext_thailand_localization.thai_wht.controller.pnd_filing import PNDFiling
	from erpnext_thailand_localization.thai_wht.doctype.purchase_wht_entry.purchase_wht_entry import (
		PurchaseWHTEntry,
	)
	from erpnext_thailand_localization.thai_wht.doctype.sales_wht_entry.sales_wht_entry import (
		SalesWHTEntry,
	)


class SetupWhtTransaction(SetupTransaction):
	"""Create development WHT transactions once on a fresh site."""

	def __init__(self):
		super().__init__(company="Dunder Mifflin")

	def make(self) -> Report:
		sales_invoices = self.make_sales_invoice()
		for invoice in sales_invoices:
			# Keep Vance Refrigeration as an unpaid sales invoice scenario.
			if invoice.po_no == "DM-MOCK-VANCE-WAREHOUSE-RENT":
				continue
			payment_entry = self.make_payment_entry(invoice, invoice.posting_date)
			self.make_sales_withholding_tax_entry(invoice, payment_entry)

		purchase_invoices = self.make_purchase_invoice()
		purchase_entries = {}
		for invoice in purchase_invoices:
			# Keep an unpaid invoice for each PND form for payment practice.
			if "-UNPAID-" in invoice.bill_no:
				continue
			payment_entry = self.make_payment_entry(invoice, invoice.posting_date)
			purchase_entries[invoice.bill_no] = self.make_purchase_withholding_tax_entry(payment_entry)

		two_months_ago = self.get_month_date(-2)
		period_key = getdate(two_months_ago).strftime("%Y-%m")
		self.make_pnd_filing(
			"PND3 Filing",
			two_months_ago,
			[
				purchase_entries[f"AG-LEGAL-CONSULTING-{period_key}"],
				purchase_entries[f"AG-AUDIT-FEE-{period_key}"],
			],
		)
		self.make_pnd_filing(
			"PND53 Filing",
			two_months_ago,
			[
				purchase_entries[f"HPC-DELIVERY-SERVICE-{period_key}"],
				purchase_entries[f"SBJ-WAREHOUSE-RENT-{period_key}"],
			],
		)

		return self.report

	def make_sales_invoice(self) -> list["SalesInvoice"]:
		two_months_ago = self.get_month_date(-2)
		previous_month = self.get_month_date(-1)
		current_month = getdate(self.now)
		return [
			self.make_sales_invoice_record(
				customer="Dunmore High School",
				po_no="DM-MOCK-DUNMORE-PAPER-DELIVERY",
				posting_date=current_month,
				items=[
					self.invoice_item("DM-PREMIUM-COPY-PAPER", 10000),
					self.invoice_item("DELIVERY-SERVICE", 12000),
				],
			),
			self.make_sales_invoice_record(
				customer="Vance Refrigeration",
				po_no="DM-MOCK-VANCE-WAREHOUSE-RENT",
				posting_date=current_month,
				items=[self.invoice_item("WAREHOUSE-RENT", 12000)],
			),
			self.make_sales_invoice_record(
				customer="Vance Refrigeration",
				po_no="DM-MOCK-VANCE-RENT-CERTIFICATE-PENDING",
				posting_date=current_month,
				items=[self.invoice_item("WAREHOUSE-RENT", 16000)],
			),
			self.make_sales_invoice_record(
				customer="Lackawanna County",
				po_no=f"DM-MOCK-LACKAWANNA-DELIVERY-{two_months_ago:%Y-%m}",
				posting_date=two_months_ago,
				items=[self.invoice_item("DELIVERY-SERVICE", 18000)],
			),
			self.make_sales_invoice_record(
				customer="Mr. Deckert",
				po_no=f"DM-MOCK-DECKERT-WAREHOUSE-RENT-{previous_month:%Y-%m}",
				posting_date=previous_month,
				items=[self.invoice_item("WAREHOUSE-RENT", 14000)],
			),
			self.make_sales_invoice_record(
				customer="Phil Maguire",
				po_no=f"DM-MOCK-MAGUIRE-AUDIT-{current_month:%Y-%m}",
				posting_date=current_month,
				items=[self.invoice_item("AUDIT-FEE", 9000)],
			),
		]

	def make_purchase_invoice(self) -> list["PurchaseInvoice"]:
		two_months_ago = self.get_month_date(-2)
		previous_month = self.get_month_date(-1)
		current_month = getdate(self.now)
		return [
			self.make_purchase_invoice_record(
				supplier="Aaron Grandy",
				bill_no="AG-LEGAL-CONSULTING-UNPAID-001",
				posting_date=current_month,
				items=[self.invoice_item("LEGAL-CONSULTING-SERVICE", 5000)],
			),
			self.make_purchase_invoice_record(
				supplier="Aaron Grandy",
				bill_no="AG-LEGAL-CONSULTING-PAID-001",
				posting_date=current_month,
				items=[self.invoice_item("LEGAL-CONSULTING-SERVICE", 5000)],
			),
			self.make_purchase_invoice_record(
				supplier="Aaron Grandy",
				bill_no=f"AG-LEGAL-CONSULTING-{two_months_ago:%Y-%m}",
				posting_date=two_months_ago,
				items=[self.invoice_item("LEGAL-CONSULTING-SERVICE", 7500)],
			),
			self.make_purchase_invoice_record(
				supplier="Hammermill Paper Company",
				bill_no=f"HPC-DELIVERY-SERVICE-{two_months_ago:%Y-%m}",
				posting_date=two_months_ago,
				items=[self.invoice_item("DELIVERY-SERVICE", 18000)],
			),
			self.make_purchase_invoice_record(
				supplier="Aaron Grandy",
				bill_no=f"AG-AUDIT-FEE-{previous_month:%Y-%m}",
				posting_date=previous_month,
				items=[self.invoice_item("AUDIT-FEE", 9000)],
			),
			self.make_purchase_invoice_record(
				supplier="Serenity by Jan",
				bill_no=f"SBJ-WAREHOUSE-RENT-{previous_month:%Y-%m}",
				posting_date=previous_month,
				items=[self.invoice_item("WAREHOUSE-RENT", 24000)],
			),
			self.make_purchase_invoice_record(
				supplier="Aaron Grandy",
				bill_no=f"AG-AUDIT-FEE-{two_months_ago:%Y-%m}",
				posting_date=two_months_ago,
				items=[self.invoice_item("AUDIT-FEE", 9000)],
			),
			self.make_purchase_invoice_record(
				supplier="Serenity by Jan",
				bill_no=f"SBJ-WAREHOUSE-RENT-{two_months_ago:%Y-%m}",
				posting_date=two_months_ago,
				items=[self.invoice_item("WAREHOUSE-RENT", 24000)],
			),
			self.make_purchase_invoice_record(
				supplier="Aaron Grandy",
				bill_no=f"AG-LEGAL-CONSULTING-{previous_month:%Y-%m}",
				posting_date=previous_month,
				items=[self.invoice_item("LEGAL-CONSULTING-SERVICE", 7500)],
			),
			self.make_purchase_invoice_record(
				supplier="Hammermill Paper Company",
				bill_no=f"HPC-DELIVERY-SERVICE-{previous_month:%Y-%m}",
				posting_date=previous_month,
				items=[self.invoice_item("DELIVERY-SERVICE", 18000)],
			),
			self.make_purchase_invoice_record(
				supplier="Athlead",
				bill_no="ATHLEAD-INSTALLATION-UNPAID-001",
				posting_date=current_month,
				items=[self.invoice_item("INSTALLATION-SERVICE", 15000)],
			),
			self.make_purchase_invoice_record(
				supplier="Athlead",
				bill_no=f"ATHLEAD-INSTALLATION-{current_month:%Y-%m}",
				posting_date=current_month,
				items=[self.invoice_item("INSTALLATION-SERVICE", 30000)],
			),
		]

	def make_sales_invoice_record(
		self,
		customer: str,
		po_no: str,
		posting_date: "DateTimeLikeObject",
		items: list[InvoiceItem],
	) -> "SalesInvoice":
		invoice = SalesInvoiceFactory.create(
			taxes_and_charges="Thai VAT Regular - DM",
			taxes=get_taxes_and_charges("Sales Taxes and Charges Template", "Thai VAT Regular - DM"),
			customer=customer,
			po_no=po_no,
			set_posting_time=1,
			posting_date=posting_date,
			due_date=add_days(posting_date, 30),
			remarks=f"Dunder Mifflin mock invoice: {po_no}",
			items=items,
			submit=True,
		)
		self.record_change("created", invoice.doctype, invoice.name)
		return invoice

	def make_purchase_invoice_record(
		self,
		supplier: str,
		bill_no: str,
		posting_date: "DateTimeLikeObject",
		items: list[InvoiceItem],
	) -> "PurchaseInvoice":
		invoice = PurchaseInvoiceFactory.create(
			supplier=supplier,
			bill_no=bill_no,
			set_posting_time=1,
			bill_date=posting_date,
			posting_date=posting_date,
			due_date=add_days(posting_date, 30),
			remarks=f"Dunder Mifflin mock purchase: {bill_no}",
			items=items,
			submit=True,
		)
		self.record_change("created", invoice.doctype, invoice.name)
		return invoice

	def make_purchase_withholding_tax_entry(self, payment_entry: "PaymentEntry") -> "PurchaseWHTEntry":
		"""Use the submitted certificate created by the payment submit hook."""
		doc = self.get_payment_withholding_tax_entry(payment_entry, "Purchase WHT Entry")
		self.record_change("created", doc.doctype, doc.name)
		return doc

	def make_sales_withholding_tax_entry(
		self,
		invoice: "SalesInvoice",
		payment_entry: "PaymentEntry",
	) -> "SalesWHTEntry | None":
		"""Keep one paid WHT example pending and attach mock evidence to the others."""
		if not is_withholding_tax_payer_eligible("Customer", invoice.customer, invoice.company):
			return None
		certificate_number = f"SWHT-{invoice.po_no}"
		doc = self.get_payment_withholding_tax_entry(payment_entry, "Sales WHT Entry")
		self.record_change("created", doc.doctype, doc.name)
		if invoice.po_no.endswith("-CERTIFICATE-PENDING"):
			return doc
		doc.certificate_number = certificate_number
		doc.certificate_date = payment_entry.posting_date

		certificate_content = (
			"MOCK THAI WITHHOLDING TAX CERTIFICATE\n"
			f"Certificate Number: {certificate_number}\n"
			f"Customer: {invoice.customer}\n"
			f"Payment Entry: {payment_entry.name}\n"
			f"Withholding Tax Base: THB {flt(doc.total_base_amount):,.2f}\n"
			f"Withholding Tax Amount: THB {flt(doc.total_tax_amount):,.2f}\n"
		).encode()
		certificate_file = save_file(
			f"{certificate_number}.txt",
			certificate_content,
			doc.doctype,
			doc.name,
			is_private=1,
		)
		doc.certificate_attachment = certificate_file.file_url
		doc.save()
		return doc

	@staticmethod
	def get_payment_withholding_tax_entry(payment_entry: "PaymentEntry", doctype: str):
		"""Resolve the automatic certificate instead of mapping already claimed deductions."""
		name = frappe.db.get_value(
			"Withholding Tax Entry Item",
			{
				"reference_doc_doctype": "Payment Entry",
				"reference_doc": payment_entry.name,
				"parenttype": doctype,
				"docstatus": 1,
			},
			"parent",
		)
		if not name:
			frappe.throw(f"No submitted {doctype} was created for Payment Entry {payment_entry.name}.")
		return frappe.get_doc(doctype, name)

	def make_pnd_filing(
		self,
		doctype: str,
		tax_period: "DateTimeLikeObject",
		sources: list["PurchaseWHTEntry"],
	) -> "PNDFiling":
		tax_period = get_first_day(getdate(tax_period))
		filing = frappe.new_doc(doctype)
		filing.update(
			{
				"company": self.company,
				"company_address": self.company_address,
				"tax_period": tax_period,
				"filing_type": "Regular Filing",
				"legal_basis": "Section 3 Tredecim",
				"filing_status": "Filed",
				"filed_date": add_days(add_months(tax_period, 1), 6),
				"filing_reference": f"MOCK-{doctype}-{tax_period:%Y-%m}",
				"filing_notes": "Development filing generated by bootstrap_dev_data.",
			}
		)
		for source in sources:
			filing = add_purchase_withholding_tax_entry_to_filing(source.name, filing)
		filing.insert()
		filing.submit()
		self.record_change("created", filing.doctype, filing.name)
		self.pay_pnd_filing(filing)
		return filing

	def pay_pnd_filing(self, filing: "PNDFiling") -> None:
		"""Post the mapped Revenue Department payable, then settle it through bank."""
		journal = add_pnd_filing_to_journal_entry(filing.doctype, filing.name)
		journal.insert().submit()
		self.record_change("created", journal.doctype, journal.name)
		payable = journal.accounts[-1]
		payment = frappe.new_doc("Payment Entry")
		payment.update(
			{
				"company": filing.company,
				"payment_type": "Pay",
				"party_type": payable.party_type,
				"party": payable.party,
				"set_posting_time": 1,
				"posting_date": filing.filed_date,
				"paid_from": "Development Bank - DM",
				"paid_to": payable.account,
				"paid_amount": filing.grand_total,
				"received_amount": filing.grand_total,
				"source_exchange_rate": 1,
				"target_exchange_rate": 1,
				"reference_no": f"MOCK-PAY-{filing.name}",
				"reference_date": filing.filed_date,
				"references": [
					{
						"reference_doctype": journal.doctype,
						"reference_name": journal.name,
						"allocated_amount": filing.grand_total,
					}
				],
			}
		)
		payment.insert().submit()
		self.record_change("created", payment.doctype, payment.name)
