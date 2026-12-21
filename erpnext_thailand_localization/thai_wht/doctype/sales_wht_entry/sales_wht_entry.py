# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

from collections.abc import Mapping
from typing import Any

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext_thailand_localization.thai_wht.controllers.wht_entry_controller import (
	WHTEntryController,
)
from erpnext_thailand_localization.thai_wht.service.payment_entry import (
	make_withholding_tax_entry,
)


class SalesWHTEntry(WHTEntryController):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from erpnext_thailand_localization.thai_wht.doctype.withholding_tax_entry_item.withholding_tax_entry_item import (
			WithholdingTaxEntryItem,
		)

		amended_from: DF.Link | None
		certificate_attachment: DF.Attach | None
		certificate_date: DF.Date | None
		certificate_number: DF.Data | None
		certificate_status: DF.Literal["Certificate Pending", "Certificate Received"]
		company: DF.Link
		company_currency: DF.Link
		customer: DF.Link
		customer_address: DF.Link
		items: DF.Table[WithholdingTaxEntryItem]
		naming_series: DF.Literal["SWHT-.YYYY.-.#####"]
		payment_date: DF.Date
		total_base_amount: DF.Currency
		total_tax_amount: DF.Currency
	# end: auto-generated types

	direction = "sales"

	def validate(self) -> None:
		if self.certificate_number:
			self.certificate_number = self.certificate_number.strip()
		self.validate_certificate()
		self.set_certificate_status()
		super().validate()

	def before_update_after_submit(self) -> None:
		"""Fill certificate evidence once without changing the confirmed tax amounts."""
		if self.certificate_number:
			self.certificate_number = self.certificate_number.strip()
		previous = self.get_doc_before_save()
		for fieldname in ("certificate_number", "certificate_date", "certificate_attachment"):
			old_value = previous.get(fieldname)
			value = self.get(fieldname)
			if fieldname == "certificate_date" and old_value and value:
				value = getdate(value)
				old_value = getdate(old_value)
			if old_value and old_value != value:
				frappe.throw(
					_(
						"{0} is already set. Cancel and amend this entry to correct certificate details."
					).format(_(self.meta.get_label(fieldname)))
				)
		self.validate_certificate()
		self.set_certificate_status()

	def set_certificate_status(self) -> None:
		"""Keep certificate evidence separate from submission and the payment date."""
		self.certificate_status = (
			"Certificate Received"
			if self.certificate_number and self.certificate_date and self.certificate_attachment
			else "Certificate Pending"
		)

	def validate_certificate(self) -> None:
		if not self.certificate_number:
			return

		duplicate = frappe.db.exists(
			"Sales WHT Entry",
			{
				"company": self.company,
				"customer": self.customer,
				"certificate_number": self.certificate_number,
				"docstatus": ["!=", 2],
				"name": ["!=", self.name],
			},
		)
		if duplicate:
			frappe.throw(
				_("Certificate Number {0} already exists for this Company and Customer in {1}.").format(
					frappe.bold(self.certificate_number), frappe.bold(duplicate)
				)
			)


@frappe.whitelist()
def make_sales_withholding_tax_entry(
	source_name: str,
	target_doc: str | SalesWHTEntry | None = None,
	kwargs: Mapping[str, Any] | None = None,
) -> SalesWHTEntry:
	return make_withholding_tax_entry(
		source_name=source_name,
		target_doctype="Sales WHT Entry",
		payment_type="Receive",
		party_type="Customer",
		party_field="customer",
		address_field="customer_address",
		target_doc=target_doc,
	)
