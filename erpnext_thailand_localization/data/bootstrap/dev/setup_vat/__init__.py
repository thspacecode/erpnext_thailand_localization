import frappe
from frappe import _
from frappe.utils import getdate

from erpnext_thailand_localization.data.bootstrap.abc.setup_vat import SetupVAT
from erpnext_thailand_localization.thai_vat.service.vat_entry import create_entries


class SetupVATDev(SetupVAT):
	"""Create mixed-category register examples from posted journal sources, once per fresh site."""

	def make_vat_entries(self):
		company = frappe.get_doc("Company", "Dunder Mifflin")
		address = frappe.get_all(
			"Dynamic Link",
			filters={"link_doctype": "Company", "link_name": company.name, "parenttype": "Address"},
			pluck="parent",
			order_by="creation asc",
			limit=1,
		)[0]
		bank = frappe.db.get_value(
			"Account",
			{
				"company": company.name,
				"account_type": "Bank",
				"is_group": 0,
				"disabled": 0,
			},
			"name",
			order_by="lft asc",
		)
		if not bank:
			frappe.throw(_("VAT bootstrap requires an active bank account for Dunder Mifflin."))
		posting_date = getdate()
		entries = []
		for direction, party, base, tax in (
			("Sales", "Lackawanna County", 3000, 210),
			("Purchase", "Hammermill Paper Company", 1000, 70),
		):
			account = company.get(f"custom_{direction.lower()}_value_added_tax_account")
			journal = frappe.new_doc("Journal Entry")
			journal.update(
				dict(
					company=company.name,
					posting_date=posting_date,
					user_remark=f"Development mixed VAT register source: {direction}",
				)
			)
			net_account = (
				company.default_expense_account if direction == "Purchase" else company.default_income_account
			)
			net = base + 500 + 300
			signed_net = net if direction == "Purchase" else -net
			journal.append(
				"accounts",
				dict(
					account=net_account,
					cost_center=company.cost_center,
					debit_in_account_currency=max(signed_net, 0),
					credit_in_account_currency=max(-signed_net, 0),
				),
			)
			amount = tax if direction == "Purchase" else -tax
			journal.append(
				"accounts",
				dict(
					account=account,
					debit_in_account_currency=max(amount, 0),
					credit_in_account_currency=max(-amount, 0),
				),
			)
			journal.append(
				"accounts",
				dict(
					account=bank,
					debit_in_account_currency=max(-amount - signed_net, 0),
					credit_in_account_currency=max(amount + signed_net, 0),
				),
			)
			journal.insert()
			journal.submit()
			self.record_change("created", journal.doctype, journal.name)
			rows = []
			for source_row, (category, rate, row_base, row_tax) in zip(
				journal.accounts,
				(
					("Taxable", 7, base, tax),
					("Zero Rated", 0, 500, 0),
					("Exempt", 0, 300, 0),
				),
				strict=True,
			):
				rows.append(
					dict(
						field_name="accounts",
						row_name=source_row.name,
						vat_category=category,
						rate=rate,
						tax_base=row_base,
						tax_amount=row_tax,
					)
				)
			entry = create_entries(
				journal.doctype,
				journal.name,
				rows,
				direction=direction,
				party=party,
				company_tax_address=address,
				custom_branch_code="00000",
				tax_invoice_number=journal.name,
				tax_invoice_date=posting_date,
				report_date=posting_date,
			)[0]
			entry.submit()
			self.record_change("created", entry.doctype, entry.name)
			entries.append(entry)
		return entries

	def make_pp30_filing(self, entries):
		posting_date = getdate(entries[0].report_date)
		filing = frappe.new_doc("PP30 Filing")
		filing.update(
			dict(
				company="Dunder Mifflin",
				company_tax_address=entries[0].company_tax_address,
				tax_year=posting_date.year + 543,
				tax_month=f"{posting_date.month:02d}",
				remarks="Development mixed-category VAT example.",
			)
		)
		filing.append("sales_entries", dict(vat_entry=entries[0].name))
		filing.append("purchase_entries", dict(vat_entry=entries[1].name))
		filing.insert()
		self.record_change("created", filing.doctype, filing.name)
