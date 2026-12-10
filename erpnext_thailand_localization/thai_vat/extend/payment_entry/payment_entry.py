import frappe
from erpnext.accounts.utils import get_currency_precision
from frappe import _
from frappe.utils import flt

from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_vat.service.vat_conversion import get_undue_vat_conversion_entry


class PaymentEntryVATMixin(DocumentMixin):
	def validate(self):
		super().validate()
		self.validate_tax_invoice()

	def before_submit(self):
		super().before_submit()
		self.prepare_vat_conversion()

	def validate_tax_invoice(self):
		"""Check sales tax-invoice payments before calculating any conversion."""
		if not self.get("custom_is_tax_invoice"):
			return
		if self.payment_type != "Receive" or self.party_type != "Customer":
			frappe.throw(_("Is Tax Invoice requires a customer Receive payment."))
		if not self.references:
			frappe.throw(_("Is Tax Invoice requires a Sales Invoice reference."))
		for reference in self.references:
			if reference.reference_doctype != "Sales Invoice":
				frappe.throw(_("Is Tax Invoice only allows Sales Invoice references."))
			invoice = frappe.get_doc("Sales Invoice", reference.reference_name)
			validate_tax_invoice_reference(self, invoice)

	def prepare_vat_conversion(self):
		"""Save the payment's VAT share, including rounding from earlier submitted payments."""
		self.set("custom_vat_conversions", [])
		if not self.get("custom_is_tax_invoice"):
			return
		self.validate_tax_invoice()
		precision = get_currency_precision()
		references = sorted(self.references, key=lambda row: (row.reference_doctype, row.reference_name))
		for reference in references:
			frappe.db.get_value(
				reference.reference_doctype, reference.reference_name, "name", for_update=True
			)
		for reference in references:
			if flt(reference.allocated_amount) <= 0:
				continue
			invoice = frappe.get_doc(reference.reference_doctype, reference.reference_name)
			validate_tax_invoice_reference(self, invoice)
			total = flt(invoice.rounded_total or invoice.grand_total)
			if total <= 0:
				frappe.throw(_("VAT conversion requires a positive invoice total."))
			allocated, posted = self.get_previous_conversions(
				reference.reference_doctype, reference.reference_name
			)
			previous_allocated = allocated
			allocated += flt(reference.allocated_amount)
			payload = get_undue_vat_conversion_entry(invoice, precision=precision)
			targets = {}
			for account in payload["accounts"]:
				key = (account["account"], account.get("cost_center"))
				targets[key] = targets.get(key, 0) + (
					account["debit_in_account_currency"] - account["credit_in_account_currency"]
				)
			bases = self.get_conversion_bases(
				invoice, targets, allocated, previous_allocated, total, precision
			)
			for (account, cost_center), amount in targets.items():
				target = flt(amount * min(allocated / total, 1), precision)
				amount = flt(target - posted.get((account, cost_center), 0), precision)
				self.append(
					"custom_vat_conversions",
					dict(
						reference_doctype=invoice.doctype,
						reference_name=invoice.name,
						account=account,
						debit=max(amount, 0),
						credit=max(-amount, 0),
						cost_center=cost_center,
						tax_base=bases.get((account, cost_center), 0),
						tax_rate=self.get_source_vat_rate(invoice),
					),
				)

	def get_conversion_bases(self, invoice, targets, allocated, previous_allocated, total, precision):
		"""Snapshot the paid THB base with cumulative rounding across cost centers."""
		direction = "sales" if invoice.doctype == "Sales Invoice" else "purchase"
		account = frappe.get_cached_value(
			"Company", self.company, f"custom_{direction}_value_added_tax_account"
		)
		weights = {key: abs(value) for key, value in targets.items() if key[0] == account and value}
		weight_total = sum(weights.values())
		base = flt(invoice.base_net_total * min(allocated / total, 1), precision) - flt(
			invoice.base_net_total * min(previous_allocated / total, 1), precision
		)
		bases = {}
		cumulative = previous = 0
		for key, weight in weights.items():
			cumulative += weight
			target = flt(base * cumulative / weight_total, precision)
			bases[key] = flt(target - previous, precision)
			previous = target
		return bases

	def get_previous_conversions(self, doctype, name):
		"""Use submitted child rows and their Payment Entry allocations, never cancelled rows."""
		rows = frappe.get_all(
			"Payment Entry VAT Conversion",
			filters=dict(
				reference_doctype=doctype,
				reference_name=name,
				docstatus=1,
				parenttype="Payment Entry",
				parentfield="custom_vat_conversions",
			),
			fields=["parent", "account", "cost_center", "debit", "credit"],
		)
		if not rows:
			return 0, {}
		parents = {row.parent for row in rows}
		allocated = sum(
			frappe.get_all(
				"Payment Entry Reference",
				filters=dict(
					parent=["in", list(parents)],
					reference_doctype=doctype,
					reference_name=name,
					docstatus=1,
				),
				pluck="allocated_amount",
			)
		)
		posted = {}
		for row in rows:
			key = (row.account, row.cost_center)
			posted[key] = posted.get(key, 0) + row.debit - row.credit
		return allocated, posted

	def get_source_vat_rate(self, invoice):
		"""Require one declared undue VAT rate, matching the register grouping."""
		account = frappe.get_cached_value(
			"Company", self.company, "custom_undue_sales_value_added_tax_account"
		)
		rates = {flt(row.rate) for row in invoice.taxes if row.account_head == account}
		if len(rates) != 1:
			frappe.throw(_("Tax invoice payments require one source VAT rate."))
		return rates.pop()

	def build_gl_map(self):
		"""Extend PaymentEntry.build_gl_map with the saved VAT conversion rows."""
		gl_entries = super().build_gl_map()
		for row in self.get("custom_vat_conversions") or []:
			if not row.debit and not row.credit:
				continue
			gl_entries.append(
				self.get_gl_dict(
					dict(
						account=row.account,
						account_currency=self.company_currency,
						debit=row.debit,
						credit=row.credit,
						debit_in_account_currency=row.debit,
						credit_in_account_currency=row.credit,
						debit_in_transaction_currency=row.debit / self.transaction_exchange_rate,
						credit_in_transaction_currency=row.credit / self.transaction_exchange_rate,
						cost_center=row.cost_center,
						against=row.reference_name,
					),
					item=row,
				)
			)
		return gl_entries


def validate_tax_invoice_reference(payment, invoice):
	"""Require a submitted eligible undue sales invoice for a checked payment."""
	company = frappe.get_cached_doc("Company", payment.company)
	templates = {
		row.tax_template for row in company.get("custom_undue_sales_value_added_tax_templates") or []
	}
	if (
		invoice.doctype != "Sales Invoice"
		or invoice.docstatus != 1
		or invoice.company != payment.company
		or invoice.customer != payment.party
		or invoice.is_return
		or invoice.taxes_and_charges not in templates
	):
		frappe.throw(
			_("Is Tax Invoice requires a submitted customer invoice with a configured undue VAT template.")
		)
	if invoice.currency != invoice.party_account_currency:
		frappe.throw(_("Tax invoice payments require matching invoice and receivable currencies."))
	get_undue_vat_conversion_entry(invoice)
