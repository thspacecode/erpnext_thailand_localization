# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from erpnext_thailand_localization.service.monthly_filing import validate_filing_details
from erpnext_thailand_localization.thai_vat.service import pp30_payment, pp30_status


class PP30Filing(Document):
	def before_update_after_submit(self):
		validate_filing_details(self)
		pp30_payment.validate_payment_link(self)
		pp30_status.validate_completion_fields(self)

	def before_cancel(self):
		pp30_payment.before_cancel_filing(self)

	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from erpnext_thailand_localization.thai_vat.doctype.pp30_adjustment.pp30_adjustment import (
			PP30Adjustment,
		)
		from erpnext_thailand_localization.thai_vat.doctype.pp30_branch.pp30_branch import PP30Branch
		from erpnext_thailand_localization.thai_vat.doctype.pp30_purchase_entry.pp30_purchase_entry import (
			PP30PurchaseEntry,
		)
		from erpnext_thailand_localization.thai_vat.doctype.pp30_sales_entry.pp30_sales_entry import (
			PP30SalesEntry,
		)

		additional_filing_number: DF.Int
		adjustment_journal_entry: DF.Link | None
		adjustment_summary: DF.SmallText | None
		adjustment_without_accounting_entry: DF.Check
		amended_from: DF.Link | None
		branch_no: DF.Data
		branches: DF.Table[PP30Branch]
		carried_forward_credit: DF.Currency
		combined_approval_date: DF.Date | None
		combined_approval_reference: DF.Data | None
		combined_filing: DF.Check
		company: DF.Link
		company_address_display: DF.SmallText | None
		company_tax_address: DF.Link
		completion_date: DF.Date | None
		completion_note: DF.SmallText | None
		excess_vat: DF.Currency
		excess_vat_before_credit: DF.Currency
		exempt_sales: DF.Currency
		filing_date: DF.Date
		filing_notes: DF.SmallText | None
		filing_status: DF.Literal[
			"Draft", "Submitted", "Complete (Paid)", "Complete (No-Payment)", "Cancelled"
		]
		filing_timeliness: DF.Literal["", "Within Deadline", "After Deadline"]
		filing_title: DF.Data | None
		filing_type: DF.Literal["Regular Filing", "Additional Filing"]
		input_vat: DF.Currency
		no_accounting_entry_reason: DF.SmallText | None
		no_payment_confirmed_by: DF.Link | None
		no_payment_confirmed_on: DF.Datetime | None
		original_filing: DF.Link | None
		output_vat: DF.Currency
		payment_journal_entry: DF.Link | None
		penalty: DF.Currency
		pending_payment_journal_entry: DF.Link | None
		purchase_amount: DF.Currency
		purchase_entries: DF.Table[PP30PurchaseEntry]
		purchase_vat_adjustment: DF.Table[PP30Adjustment]
		purchases_overdeclared_amount: DF.Currency
		purchases_underdeclared_amount: DF.Currency
		reference_no: DF.Data | None
		remarks: DF.SmallText | None
		request_refund: DF.Check
		sales_amount: DF.Currency
		sales_entries: DF.Table[PP30SalesEntry]
		sales_overdeclared_amount: DF.Currency
		sales_underdeclared_amount: DF.Currency
		sales_vat_adjustment: DF.Table[PP30Adjustment]
		surcharge: DF.Currency
		tax_id: DF.Data
		tax_month: DF.Literal["", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"]
		tax_year: DF.Data
		taxable_sales: DF.Currency
		taxpayer_name: DF.Data
		total_excess: DF.Currency
		total_payable: DF.Currency
		use_branch_totals: DF.Check
		vat_payable: DF.Currency
		vat_payable_before_credit: DF.Currency
		zero_rated_sales: DF.Currency
	# end: auto-generated types

	def validate(self):
		pp30_payment.validate_payment_link(self)
		validate_filing_details(self)
		pp30_status.validate_completion_fields(self)
		self.filing_status = pp30_status.get_status(self)
		if self.use_branch_totals:
			frappe.throw(_("Select VAT Entries instead of manual branch totals."))
		from erpnext_thailand_localization.thai_vat.service.pp30_adjustment_accounting import (
			validate_accounting,
		)

		validate_accounting(self)
		self.validate_filing_type()
		self.set_company_details()
		self.validate_establishments()
		self.validate_taxpayer()
		self.set_filing_title()
		if self.filing_type == "Additional Filing":
			self.filing_timeliness = None
			from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
				calculate_additional_form,
			)
			from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import (
				validate_adjustments,
			)

			if self.carried_forward_credit:
				frappe.throw(
					_("Carried-forward VAT credit cannot be used for additional filings (PP30 box 10).")
				)
			validate_adjustments(self)
			from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
				calculate_adjustment_summary,
			)

			calculate_adjustment_summary(self)
			calculate_additional_form(self)
		else:
			if (
				self.get("sales_vat_adjustment")
				or self.get("purchase_vat_adjustment")
				or self.get("original_filing")
			):
				frappe.throw(_("Regular filings cannot contain additional filing adjustments."))
			self.calculate_from_entries()

	def before_submit(self):
		self.validate_duplicate_filing()
		from erpnext_thailand_localization.thai_vat.service.pp30_adjustment_accounting import (
			validate_accounting,
		)

		validate_accounting(self, require_entry=True)
		if self.filing_type == "Additional Filing":
			from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
				calculate_additional_form,
			)

			calculate_additional_form(self, require_complete=True)

	def on_submit(self):
		pp30_status.update_status(self)
		from erpnext_thailand_localization.thai_vat.service.pp30_ledger import post_gl_entries

		if self.filing_type == "Regular Filing":
			post_gl_entries(self)

	def on_cancel(self):
		from erpnext.accounts.general_ledger import make_reverse_gl_entries

		if self.filing_type == "Regular Filing":
			make_reverse_gl_entries(voucher_type=self.doctype, voucher_no=self.name)
		elif self.adjustment_journal_entry:
			journal = frappe.get_doc("Journal Entry", self.adjustment_journal_entry, for_update=True)
			if journal.docstatus == 1:
				journal.cancel()
		self.ignore_linked_doctypes = ("GL Entry", "Payment Ledger Entry")
		pp30_status.update_status(self)

	def set_filing_title(self):
		number = cint(self.additional_filing_number) if self.filing_type == "Additional Filing" else 0
		abbr = frappe.get_cached_value("Company", self.company, "abbr")
		self.filing_title = (
			f"PP30-{abbr}{str(self.branch_no).zfill(5)}-"
			f"{cint(self.tax_year):04d}{cint(self.tax_month):02d}-{number}"
		)

	def validate_duplicate_filing(self):
		company = frappe.qb.DocType("Company")
		frappe.qb.from_(company).select(company.name).where(company.name == self.company).for_update().run()
		filters = {
			"name": ("!=", self.name),
			"docstatus": 1,
			"company": self.company,
			"tax_year": self.tax_year,
			"tax_month": self.tax_month,
			"additional_filing_number": self.additional_filing_number,
			"combined_filing": cint(self.combined_filing),
		}
		if not self.combined_filing:
			filters["company_tax_address"] = self.company_tax_address
		if frappe.db.get_value("PP30 Filing", filters, "name", for_update=True):
			frappe.throw(
				_(
					"A submitted PP30 filing already exists for this taxpayer, scope, period and filing number."
				)
			)

	def validate_filing_type(self):
		if self.filing_type == "Additional Filing":
			if not self.additional_filing_number or self.additional_filing_number < 1:
				frappe.throw(_("Additional Filing Number must be greater than zero."))
		else:
			self.additional_filing_number = 0

	def validate_establishments(self):
		"""Validate selected establishments and the Company's recorded combined-filing approval."""
		if not self.get("combined_filing"):
			return [self.company_tax_address]
		company = frappe.get_doc("Company", self.company)
		company.check_permission("read")
		if not (
			company.get("custom_enable_combined_vat_filing")
			and company.get("custom_combined_vat_approval_reference")
			and company.get("custom_combined_vat_approval_date")
		):
			frappe.throw(_("Record combined VAT filing approval on Company before using combined filing."))
		if self.company_tax_address != company.get("custom_combined_vat_filing_address"):
			frappe.throw(_("Company Tax Address must match the approved combined filing establishment."))
		if frappe.utils.getdate(company.custom_combined_vat_approval_date) > self.get_period()[1]:
			frappe.throw(_("Combined VAT approval date must not be after the reporting period."))
		addresses = [row.company_tax_address for row in self.branches]
		if len(addresses) < 2 or self.company_tax_address not in addresses:
			frappe.throw(_("Select at least two establishments, including the filing establishment."))
		if not all(addresses) or len(set(addresses)) != len(addresses):
			frappe.throw(_("Select each establishment only once."))
		codes = set()
		for name in addresses:
			address = frappe.get_doc("Address", name)
			address.check_permission("read")
			if address.disabled or not any(
				row.link_doctype == "Company" and row.link_name == self.company for row in address.links
			):
				frappe.throw(
					_("Each establishment must be an enabled Address linked to the selected Company.")
				)
			self.validate_branch_number(address.get("custom_branch_code"))
			code = int(address.custom_branch_code)
			if code in codes:
				frappe.throw(_("Branch Number must not repeat."))
			codes.add(code)
		self.combined_approval_reference = company.custom_combined_vat_approval_reference
		self.combined_approval_date = company.custom_combined_vat_approval_date
		return addresses

	def validate_taxpayer(self):
		if (
			not self.tax_id
			or not self.tax_id.isascii()
			or not self.tax_id.isdigit()
			or len(self.tax_id) != 13
		):
			frappe.throw(_("Tax ID must contain exactly 13 digits."))
		if not str(self.tax_year).isdigit() or not 2400 <= cint(self.tax_year) <= 2999:
			frappe.throw(_("Tax Year must be a Buddhist Era year between 2400 and 2999."))
		self.validate_branch_number(self.branch_no)

	def validate_branch_number(self, number):
		if not number or not number.isascii() or not number.isdigit() or len(number) > 5:
			frappe.throw(_("Branch Number must contain 1 to 5 digits."))

	def calculate_amounts(self):
		fields = (
			"sales_amount",
			"zero_rated_sales",
			"exempt_sales",
			"output_vat",
			"purchase_amount",
			"input_vat",
		)
		self.calculate_taxable_sales(self, fields)
		credit = self.money(self.carried_forward_credit)
		self.carried_forward_credit = credit
		difference = self.money(self.output_vat) - self.money(self.input_vat)
		self.vat_payable_before_credit = max(difference, Decimal("0.00"))
		self.excess_vat_before_credit = max(-difference, Decimal("0.00"))
		self.vat_payable = max(difference - credit, Decimal("0.00"))
		self.excess_vat = max(credit - difference, Decimal("0.00"))

	def calculate_taxable_sales(self, target, fields):
		for field in fields:
			target.set(field, self.money(target.get(field)))
		taxable = (
			self.money(target.sales_amount)
			- self.money(target.zero_rated_sales)
			- self.money(target.exempt_sales)
		)
		if taxable < 0:
			frappe.throw(_("Zero-rated and exempt sales must not exceed monthly sales."))
		target.taxable_sales = taxable

	def money(self, value):
		try:
			amount = Decimal(str(value or 0))
			if not amount.is_finite() or amount < 0:
				raise InvalidOperation
			return amount.quantize(Decimal("0.01"))
		except (InvalidOperation, ValueError):
			frappe.throw(_("VAT amounts must be finite, non-negative numbers."))

	def get_period(self):
		from calendar import monthrange
		from datetime import date

		try:
			year, month = int(self.tax_year) - 543, int(self.tax_month)
			return date(year, month, 1), date(year, month, monthrange(year, month)[1])
		except (TypeError, ValueError):
			frappe.throw(_("Select a valid tax year and month."))

	@frappe.whitelist()
	def add_vat_entries(self, direction: str, entries: list[str] | str):
		"""Append selected regular-filing entries and recalculate both tables."""
		self.check_permission("write")
		if self.docstatus != 0 or self.filing_type != "Regular Filing":
			frappe.throw(_("Select entries only for a draft Regular Filing."))
		if direction not in ("purchase", "sales"):
			frappe.throw(_("Select Purchase or Sales VAT Entries."))
		entries = frappe.parse_json(entries)
		if not isinstance(entries, list) or not all(isinstance(name, str) for name in entries):
			frappe.throw(_("Select a list of VAT Entries."))
		self.set_company_details()
		table = f"{direction}_entries"
		selected = {row.vat_entry for row in self.get(table)}
		for name in entries:
			if name not in selected:
				self.append(
					table,
					{
						"vat_entry": name,
						**({"allocation_percentage": 100} if direction == "purchase" else {}),
					},
				)
				selected.add(name)
		self.calculate_from_entries()

	@frappe.whitelist()
	def preview_entry_summary(self):
		"""Refresh draft regular-filing totals without saving the filing."""
		self.check_permission("write")
		if self.docstatus != 0 or self.filing_type != "Regular Filing":
			return
		self.calculate_from_entries()

	@frappe.whitelist()
	def preview_adjustment_summary(self):
		"""Recalculate complete draft rows without saving the filing."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
			calculate_additional_form,
			calculate_adjustment_summary,
		)
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import (
			validate_row,
		)

		self.check_permission("write")
		if self.docstatus != 0 or self.filing_type != "Additional Filing":
			return
		seen = set()
		for field in ("sales_vat_adjustment", "purchase_vat_adjustment"):
			for row in self.get(field) or []:
				if row.source_name and row.action:
					validate_row(self, row, seen)
		calculate_adjustment_summary(self)
		calculate_additional_form(self)

	@frappe.whitelist()
	def get_adjustment_prior_row(self, action: str, source_name: str, parentfield: str):
		"""Resolve the hidden filed row ID when a removal source is selected."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import (
			get_original_entry,
			set_adjustment_source,
		)

		self.check_permission("write")
		row = frappe._dict(action=action, parentfield=parentfield)
		set_adjustment_source(row)
		if not action.startswith("Remove ") or not source_name:
			return ""
		entry = frappe.get_doc(row.source_doctype, source_name)
		entry.check_permission("read")
		_, previous = get_original_entry(self, row.direction, source_name)
		return previous.name

	@frappe.whitelist()
	def get_vat_entries(self):
		self.check_permission("write")
		if self.docstatus != 0:
			frappe.throw(_("VAT entries can only be loaded into a draft PP30."))
		if self.filing_type != "Regular Filing":
			frappe.throw(_("Use Adjustments for additional filings."))
		self.get_period()
		if not self.company or not self.company_tax_address:
			frappe.throw(_("Select Company and Company Tax Address first."))
		self.set_company_details()
		establishments = self.validate_establishments()
		for table, doctype in (
			("purchase_entries", "Purchase VAT Entry"),
			("sales_entries", "Sales VAT Entry"),
		):
			self.set(table, [])
			entries = frappe.get_list(
				doctype,
				filters={
					"company": self.company,
					"company_tax_address": ["in", establishments],
					"docstatus": 1,
					**({"non_deductible": 0} if doctype == "Purchase VAT Entry" else {}),
				},
				fields=["name"],
				order_by="tax_invoice_date, name",
				limit_page_length=0,
			)
			for entry in entries:
				if not self.get_other_return(doctype, entry.name):
					self.append(
						table,
						{
							"vat_entry": entry.name,
							**({"allocation_percentage": 100} if table == "purchase_entries" else {}),
						},
					)
		self.calculate_from_entries()

	def get_other_return(self, doctype, name):
		child = "PP30 Purchase Entry" if doctype == "Purchase VAT Entry" else "PP30 Sales Entry"
		parents = frappe.get_all(
			child, filters={"vat_entry": name, "parenttype": "PP30 Filing"}, pluck="parent"
		)
		parents = [parent for parent in parents if parent != self.name]
		if not parents:
			return None
		returns = frappe.qb.DocType("PP30 Filing")
		matches = (
			frappe.qb.from_(returns)
			.select(returns.name)
			.where((returns.docstatus == 1) & returns.name.isin(parents))
			.for_update()
			.run()
		)
		return matches[0][0] if matches else None

	def calculate_from_entries(self):
		self.get_period()
		establishments = self.validate_establishments()
		branch_amounts = {name: frappe._dict() for name in establishments}
		for field in (
			"sales_amount",
			"zero_rated_sales",
			"exempt_sales",
			"output_vat",
			"purchase_amount",
			"input_vat",
		):
			self.set(field, Decimal("0.00"))
		for table, doctype in (
			("purchase_entries", "Purchase VAT Entry"),
			("sales_entries", "Sales VAT Entry"),
		):
			seen = set()
			for row in sorted(self.get(table) or [], key=lambda r: r.vat_entry or ""):
				if not row.vat_entry or row.vat_entry in seen:
					frappe.throw(_("Select each VAT Entry only once."))
				seen.add(row.vat_entry)
				entry = frappe.get_doc(doctype, row.vat_entry, for_update=True)
				entry.check_permission("read")
				if entry.docstatus != 1:
					frappe.throw(_("Only submitted VAT Entries can be selected."))
				if entry.company != self.company or entry.company_tax_address not in establishments:
					frappe.throw(_("VAT Entry must match the PP30 Company and establishment."))
				entry.validate_report_details()
				if entry.company_currency != "THB":
					frappe.throw(_("VAT Entry must use THB."))
				if self.get_other_return(doctype, entry.name):
					frappe.throw(_("VAT Entry is already used by another submitted PP30."))
				if doctype == "Purchase VAT Entry":
					if entry.get("non_deductible"):
						frappe.throw(_("Non-deductible VAT cannot be selected in PP30."))
					row.pending_allocation = entry.get("allocate_purchase_vat") or 0
					self.set_purchase_allocation(row, entry)
				target = branch_amounts[entry.company_tax_address]
				if doctype == "Purchase VAT Entry":
					target.input_vat = (target.get("input_vat") or Decimal("0.00")) + row.claimable_vat
				for detail in entry.vat_details:
					base, tax = self.signed_money(detail.tax_base), self.signed_money(detail.tax_amount)
					if doctype == "Purchase VAT Entry":
						target.purchase_amount = (target.get("purchase_amount") or Decimal("0.00")) + (
							base * Decimal(str(row.allocation_percentage)) / 100
						).quantize(Decimal("0.01"))
					else:
						target.sales_amount = (target.get("sales_amount") or Decimal("0.00")) + base
						target.output_vat = (target.get("output_vat") or Decimal("0.00")) + tax
						if detail.vat_category == "Zero Rated":
							target.zero_rated_sales = (
								target.get("zero_rated_sales") or Decimal("0.00")
							) + base
						elif detail.vat_category == "Exempt":
							target.exempt_sales = (target.get("exempt_sales") or Decimal("0.00")) + base
		for amounts in branch_amounts.values():
			for field, value in amounts.items():
				self.set(field, self.get(field) + value)
		self.use_branch_totals = 0
		self.calculate_amounts()
		self.set_branch_totals(branch_amounts)

	def set_purchase_allocation(self, row, entry):
		"""Use a changed claim amount to derive its percentage; otherwise use the percentage."""
		from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount, get_claimable_vat

		total = sum((amount(detail.tax_amount) for detail in entry.vat_details), Decimal(0))
		previous = self.get_doc_before_save()
		before = (
			next((item for item in previous.purchase_entries if item.name == row.name), None)
			if previous
			else None
		)
		percentage = amount(100 if row.allocation_percentage is None else row.allocation_percentage)
		claim = amount(row.claimable_vat).quantize(Decimal("0.01"))
		amount_changed = before and claim != amount(before.claimable_vat)
		percentage_changed = before and percentage != amount(before.allocation_percentage)
		if (amount_changed and not percentage_changed) or (not before and claim and percentage == 100):
			if not min(total, 0) <= claim <= max(total, 0):
				frappe.throw(_("Claimable VAT must be between zero and the VAT Entry amount."))
			percentage = claim / total * 100 if total else Decimal(100)
			row.allocation_percentage = percentage
		row.allocation_percentage = percentage
		row.claimable_vat = get_claimable_vat(frappe._dict(tax_amount=total), percentage / 100)

	def set_branch_totals(self, branch_amounts=None):
		"""Build establishment rows from validated VAT Entry totals."""
		branch_amounts = branch_amounts or {
			self.company_tax_address: {
				field: self.get(field)
				for field in (
					"sales_amount",
					"zero_rated_sales",
					"exempt_sales",
					"taxable_sales",
					"output_vat",
					"purchase_amount",
					"input_vat",
				)
			}
		}
		rows = [self.get_branch_values(name, amounts) for name, amounts in branch_amounts.items()]
		self.set("branches", rows)

	def get_branch_values(self, address_name, amounts):
		"""Capture establishment details alongside its entry-derived totals."""
		import json

		address = frappe.get_doc("Address", address_name)
		address.check_permission("read")
		previous = self.get_doc_before_save()
		preserve = self.docstatus == 1 and (not previous or previous.docstatus == 1)
		saved = next((row for row in self.branches if row.company_tax_address == address_name), None)
		snapshot = saved.address_snapshot if preserve and saved else None
		detailed_name = (
			saved.detailed_thai_address if preserve and saved else address.get("custom_detailed_thai_address")
		)
		if not preserve and detailed_name:
			detailed = frappe.get_doc("Detailed Thai Address", detailed_name)
			detailed.check_permission("read")
			snapshot = json.dumps(
				{
					field: detailed.get(field)
					for field in (
						"building",
						"room_number",
						"floor",
						"village",
						"house_number",
						"moo_number",
						"alley",
						"yaek",
						"road",
						"subdistrict",
						"district",
						"province",
						"postal_code",
					)
				},
				ensure_ascii=False,
			)
		values = {
			"company_tax_address": address_name,
			"branch_no": saved.branch_no
			if preserve and saved
			else (self.branch_no if address_name == self.company_tax_address else address.custom_branch_code),
			"detailed_thai_address": detailed_name,
			"address_snapshot": snapshot,
			"address_number": saved.address_number
			if preserve and saved
			else (json.loads(snapshot).get("house_number") if snapshot else ""),
		}
		for field in (
			"sales_amount",
			"zero_rated_sales",
			"exempt_sales",
			"taxable_sales",
			"output_vat",
			"purchase_amount",
			"input_vat",
		):
			values[field] = amounts.get(field) or Decimal("0.00")
		values["taxable_sales"] = values["sales_amount"] - values["zero_rated_sales"] - values["exempt_sales"]
		return values

	def signed_money(self, value):
		try:
			amount = Decimal(str(value or 0))
			if not amount.is_finite():
				raise InvalidOperation
			return amount.quantize(Decimal("0.01"))
		except (InvalidOperation, ValueError):
			frappe.throw(_("VAT amounts must be finite numbers."))

	def set_company_details(self):
		previous = self.get_doc_before_save()
		if self.docstatus == 2 or (self.docstatus == 1 and (not previous or previous.docstatus == 1)):
			return
		company = frappe.get_doc("Company", self.company)
		company.check_permission("read")
		if company.default_currency != "THB":
			frappe.throw(_("PP30 requires Company currency THB."))
		address = frappe.get_doc("Address", self.company_tax_address)
		address.check_permission("read")
		if not any(row.link_doctype == "Company" and row.link_name == self.company for row in address.links):
			frappe.throw(_("Company Tax Address must belong to the selected Company."))
		if not address.get("custom_branch_code"):
			frappe.throw(_("Company Tax Address must have a Branch Code."))
		self.branch_no = address.custom_branch_code
		self.taxpayer_name = company.company_name
		self.tax_id = company.tax_id
		self.company_address_display = ", ".join(
			str(address.get(field))
			for field in ("address_line1", "address_line2", "city", "state", "pincode", "country")
			if address.get(field)
		)
