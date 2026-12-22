"""Exercise pending VAT recognition, conversion, PP30 allocation and cancellation."""

from decimal import Decimal

import frappe
from frappe.utils import add_days, today

from erpnext_thailand_localization.tests.factories import PurchaseInvoiceFactory
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import (
	convert_to_pending_allocation,
	get_allocation_gl_entries,
	get_conversion_journal,
	get_pending_account,
	is_filed,
	preview_pending_allocation,
	validate_expense_source,
)


class TestPurchaseVATAllocation(ERPNextThaiTestSuite):
	def setUp(self):
		"""Create temporary pending and settlement accounts using bootstrap masters."""
		self.company = frappe.get_doc("Company", "Dunder Mifflin")
		self.pending = self.make_account("Pending Allocation Test", "Asset", "Tax")
		self.credit = self.make_account("Pending Credit Test", "Asset", "Tax")
		self.payable = self.make_account("Pending Payable Test", "Liability", "Payable")
		self.template = frappe.get_doc(
			doctype="Purchase Taxes and Charges Template",
			title="Pending Allocation Test",
			company=self.company.name,
			taxes=[
				dict(
					charge_type="On Net Total",
					account_head=self.pending,
					rate=7,
					description="Pending purchase VAT",
					cost_center=self.company.cost_center,
				)
			],
		).insert()
		self.company.update(
			dict(
				custom_enable_purchase_vat_pending_allocation=1,
				custom_purchase_vat_pending_allocation_account=self.pending,
				custom_purchase_vat_pending_allocation_templates=[dict(tax_template=self.template.name)],
				custom_vat_payable_account=self.payable,
				custom_vat_credit_carried_forward_account=self.credit,
			)
		)
		self.company.save()
		frappe.db.set_value("Address", "Hammermill Paper Company-Billing", "custom_branch_code", "00000")
		frappe.clear_document_cache("Address", "Hammermill Paper Company-Billing")

	def make_account(self, label, root, kind):
		"""Create one temporary THB account beneath a bootstrap group."""
		parent = frappe.db.get_value(
			"Account", {"company": self.company.name, "root_type": root, "is_group": 1}
		)
		return (
			frappe.get_doc(
				doctype="Account",
				account_name=label,
				company=self.company.name,
				parent_account=parent,
				account_type=kind,
			)
			.insert()
			.name
		)

	def make_invoice(self, template):
		"""Submit a 1,000 THB expense invoice with VAT of 70 and real reporting details."""
		template = frappe.get_doc("Purchase Taxes and Charges Template", template)
		return PurchaseInvoiceFactory.create(
			submit=True,
			bill_no=frappe.generate_hash(length=20),
			supplier="Hammermill Paper Company",
			supplier_address="Hammermill Paper Company-Billing",
			billing_address="Dunder Mifflin-Billing",
			taxes_and_charges=template.name,
			taxes=[row.as_dict() for row in template.taxes],
			items=[dict(item_code="LEGAL-CONSULTING-SERVICE", qty=1, rate=1000, price_list_rate=1000)],
		)

	def test_supplier_tax_invoice_uniqueness(self):
		"""Use the stored supplier address to reject duplicate invoices across companies."""
		# Arrange: A real submitted invoice creates the address snapshot automatically.
		invoice = self.make_invoice(self.template.name)
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		self.assertEqual(entry.supplier_tax_address, invoice.supplier_address)
		candidate = frappe.get_doc(entry.as_dict())
		candidate.name = "NEW-CANDIDATE"
		candidate.company = "Other Company"
		# Act and assert: This method checks persisted duplicates, not Company links.
		with self.assertRaisesRegex(frappe.ValidationError, "already exists for this Supplier"):
			candidate.validate_unique_tax_invoice()
		candidate.supplier_tax_address = "Other Address"
		candidate.validate_unique_tax_invoice()
		candidate.supplier_tax_address = entry.supplier_tax_address
		candidate.tax_invoice_number = "Other Number"
		candidate.validate_unique_tax_invoice()
		candidate.tax_invoice_number = entry.tax_invoice_number
		entry.cancel()
		candidate.validate_unique_tax_invoice()

	def test_pending_template(self):
		"""Recognize pending VAT directly from the configured invoice tax template."""
		# Arrange and act: Invoice accounting already debits the pending account.
		invoice = self.make_invoice(self.template.name)
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		# Assert: The VAT register must not post a second invoice tax amount.
		self.assertEqual(entry.docstatus, 1)
		self.assertTrue(entry.allocate_purchase_vat)
		self.assertEqual(entry.account, self.pending)
		self.assertEqual(entry.pending_allocation_account, self.pending)
		self.assertIsNone(get_conversion_journal(entry))
		self.assertFalse(
			frappe.db.exists("GL Entry", {"voucher_type": entry.doctype, "voucher_no": entry.name})
		)

	def test_undue_recognition(self):
		"""Move undue VAT directly into pending VAT through the tax invoice action."""
		# Arrange: Undue invoice submission does not yet create a VAT register.
		invoice = self.make_invoice("Thai Undue VAT - DM")
		# Act: The dialog flag changes the destination of the normal recognition GL.
		names = invoice.create_purchase_vat_entry(invoice.bill_no, invoice.bill_date, today(), True)
		entry = frappe.get_doc("Purchase VAT Entry", names[0])
		# Assert: Pending VAT is debited 70; undue VAT is credited 70.
		self.assertTrue(entry.allocate_purchase_vat)
		self.assertEqual(entry.account, self.pending)
		rows = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": entry.doctype, "voucher_no": entry.name, "is_cancelled": 0},
			fields=["account", "debit", "credit"],
		)
		self.assertEqual(sum(row.debit for row in rows if row.account == self.pending), 70)
		self.assertEqual(sum(row.credit for row in rows if row.account == entry.undue_vat_account), 70)

	def test_convert_to_pending_allocation(self):
		"""Cancel the referenced conversion first, restoring regular VAT before source cancellation."""
		# Arrange: Normal VAT is already posted on the invoice date.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		# Act: A later date belongs to the conversion journal, not the VAT register.
		date = add_days(today(), 1)
		count = frappe.db.count("Journal Entry")
		preview = preview_pending_allocation(entry.name, date)
		self.assertEqual(frappe.db.count("Journal Entry"), count)
		self.assertEqual(preview["accounts"][0]["account"], self.pending)
		self.assertEqual(preview["accounts"][0]["debit"], 70)
		self.assertEqual(preview["accounts"][1]["credit"], 70)
		name = convert_to_pending_allocation(entry.name, date)
		entry.reload()
		journal = frappe.get_doc("Journal Entry", name)
		# Assert: Normal input VAT moved to pending without changing its original date.
		self.assertEqual(journal.docstatus, 1)
		self.assertEqual(str(journal.posting_date), date)
		self.assertEqual(str(entry.posting_date), today())
		self.assertEqual(get_conversion_journal(entry).name, name)
		self.assertEqual(journal.custom_adjustment_reference_document, entry.name)
		self.assertEqual(journal.accounts[0].account, self.pending)
		self.assertEqual(journal.accounts[0].debit_in_account_currency, 70)
		with self.assertRaisesRegex(frappe.ValidationError, "already pending allocation"):
			convert_to_pending_allocation(entry.name)
		frappe.db.savepoint("blocked_source_cancel")
		with self.assertRaisesRegex(frappe.LinkExistsError, "linked with"):
			entry.cancel()
		frappe.db.rollback(save_point="blocked_source_cancel")
		entry.reload()
		with self.assertRaisesRegex(frappe.ValidationError, "must not be before"):
			get_allocation_gl_entries(entry, Decimal("0.8"), today())
		journal.cancel()
		entry.reload()
		self.assertEqual(entry.docstatus, 1)
		self.assertFalse(entry.allocate_purchase_vat)
		self.assertFalse(entry.pending_allocation_account)
		entry.cancel()
		self.assertEqual(journal.docstatus, 2)

	def test_is_filed(self):
		"""Hide conversion and reject the API for VAT selected in a submitted PP30."""
		# Arrange: A real expense invoice and a draft filing selecting its VAT.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=self.company.name,
			company_tax_address=entry.company_tax_address,
			filing_type="Regular Filing",
			filing_date=today(),
			tax_year=frappe.utils.getdate().year + 543,
			tax_month=f"{frappe.utils.getdate().month:02}",
			purchase_entries=[dict(vat_entry=entry.name, allocation_percentage=100)],
		).insert()
		# Act and assert: Drafts do not block; submitted filings hide and block conversion.
		self.assertFalse(is_filed(entry.name))
		filing.submit()
		self.assertTrue(is_filed(entry.name))
		entry.onload()
		self.assertTrue(entry.get_onload("is_filed"))
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30"):
			convert_to_pending_allocation(entry.name)
		entry.reload()
		self.assertIsNone(get_conversion_journal(entry))
		# Act and assert: Cancelling the filing restores the conversion option.
		filing.cancel()
		self.assertFalse(is_filed(entry.name))
		entry.onload()
		self.assertFalse(entry.get_onload("is_filed"))
		self.assertTrue(convert_to_pending_allocation(entry.name))

	def test_cancel_conversion(self):
		"""Keep conversion accounting while a submitted filing allocates its pending VAT."""
		# Arrange: Convert normal VAT and file the pending amount in a real PP30.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		journal = frappe.get_doc("Journal Entry", convert_to_pending_allocation(entry.name))
		entry.reload()
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=self.company.name,
			company_tax_address=entry.company_tax_address,
			filing_type="Regular Filing",
			filing_date=today(),
			tax_year=frappe.utils.getdate().year + 543,
			tax_month=f"{frappe.utils.getdate().month:02}",
			purchase_entries=[dict(vat_entry=entry.name, allocation_percentage=80)],
		).insert()
		filing.submit()
		# Act and assert: Cancel the filing before reversing its conversion journal.
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30"):
			journal.cancel()
		journal.reload()
		filing.cancel()
		journal.cancel()
		entry.reload()
		self.assertEqual(entry.docstatus, 1)
		self.assertFalse(entry.allocate_purchase_vat)

	def test_adjustment_references(self):
		"""Keep multiple linked adjustments independent and block source cancellation."""
		# Arrange: Two ordinary adjustments reference one regular VAT Entry.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		journals = []
		for value in (5, 10):
			journal = frappe.get_doc(
				doctype="Journal Entry",
				company=self.company.name,
				posting_date=today(),
				custom_adjustment_reference_doctype=entry.doctype,
				custom_adjustment_reference_document=entry.name,
				accounts=[
					dict(account=self.pending, debit_in_account_currency=value),
					dict(account=entry.account, credit_in_account_currency=value),
				],
			).insert()
			journal.submit()
			journals.append(journal)
		# Act and assert: Every submitted adjustment must be cancelled first.
		for journal in journals:
			frappe.db.savepoint("linked_adjustment")
			with self.assertRaisesRegex(frappe.LinkExistsError, "linked with"):
				entry.cancel()
			frappe.db.rollback(save_point="linked_adjustment")
			entry.reload()
			journal.cancel()
		entry.reload()
		self.assertFalse(entry.allocate_purchase_vat)
		entry.cancel()

	def test_get_allocation_gl_entries(self):
		"""Allocate 56 to input VAT and 14 to the source expense from pending VAT of 70."""
		# Arrange: Use real invoice item tax details and a pending register.
		invoice = self.make_invoice(self.template.name)
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		# Act: Build the allocation before PP30 settlement.
		rows, regular = get_allocation_gl_entries(entry, Decimal("0.8"), today())
		balances = {}
		for row in rows:
			balances[row.account] = balances.get(row.account, 0) + row.debit - row.credit
		# Assert: The exact requested accounting uses the original item expense.
		self.assertEqual(balances[regular], 56)
		self.assertEqual(len(rows), 3)
		self.assertFalse(any(row.debit and row.credit for row in rows))
		self.assertEqual(balances[self.pending], -70)
		self.assertEqual(balances[invoice.items[0].expense_account], 14)
		self.assertEqual(sum(balances.values()), 0)

	def test_pp30_lifecycle(self):
		"""Post allocation and settlement once, then reverse both through PP30 cancellation."""
		# Arrange: Pending invoice with the normal PP30 claim fields set to 80%.
		invoice = self.make_invoice(self.template.name)
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=self.company.name,
			company_tax_address=entry.company_tax_address,
			filing_type="Regular Filing",
			filing_date=today(),
			tax_year=frappe.utils.getdate().year + 543,
			tax_month=f"{frappe.utils.getdate().month:02}",
			purchase_entries=[dict(vat_entry=entry.name, allocation_percentage=80)],
		)
		filing.insert()
		filing.submit()
		# Assert: Only claimable VAT becomes a credit; pending is fully cleared.
		self.assertEqual(filing.input_vat, 56)
		rows = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "PP30 Filing", "voucher_no": filing.name, "is_cancelled": 0},
			fields=["account", "debit", "credit", "remarks"],
		)
		allocation = [row for row in rows if row.remarks == "1. Pending purchase VAT allocation"]
		settlement = [row for row in rows if row.remarks == "2. VAT settlement"]
		self.assertEqual(len(allocation), 3)
		self.assertEqual(len(settlement), 2)
		self.assertEqual(sum(row.debit - row.credit for row in allocation), 0)
		self.assertEqual(sum(row.debit - row.credit for row in settlement), 0)
		self.assertEqual(sum(row.credit - row.debit for row in rows if row.account == self.pending), 70)
		self.assertEqual(sum(row.debit - row.credit for row in rows if row.account == self.credit), 56)
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30"):
			entry.cancel()
		# Act: Reverse the filing only; the invoice and its pending flag remain.
		filing.cancel()
		entry.reload()
		self.assertEqual(entry.docstatus, 1)
		self.assertTrue(entry.allocate_purchase_vat)
		self.assertFalse(
			frappe.db.exists(
				"GL Entry", {"voucher_type": "PP30 Filing", "voucher_no": filing.name, "is_cancelled": 0}
			)
		)

	def test_validate_expense_source(self):
		"""Reject stock, asset and deferred expense allocation before posting."""
		# Arrange and assert: Each source is independently unsupported.
		invoice = PurchaseInvoiceFactory.build(update_stock=1)
		with self.assertRaisesRegex(frappe.ValidationError, "expense Purchase Invoices only"):
			validate_expense_source(invoice)
		invoice.update_stock = 0
		invoice.items[0].is_fixed_asset = 1
		with self.assertRaisesRegex(frappe.ValidationError, "expense Purchase Invoices only"):
			validate_expense_source(invoice)
		invoice.items[0].is_fixed_asset = 0
		invoice.items[0].enable_deferred_expense = 1
		with self.assertRaisesRegex(frappe.ValidationError, "expense Purchase Invoices only"):
			validate_expense_source(invoice)

	def test_get_pending_account(self):
		"""Reject disabled allocation and the normal input VAT account as pending."""
		# Arrange and assert: A valid Company setting passes before invalid variants.
		self.assertEqual(get_pending_account(self.company), self.pending)
		self.company.custom_enable_purchase_vat_pending_allocation = 0
		with self.assertRaisesRegex(frappe.ValidationError, "Enable Purchase VAT Pending Allocation"):
			get_pending_account(self.company)
		self.company.custom_enable_purchase_vat_pending_allocation = 1
		self.company.custom_purchase_vat_pending_allocation_account = (
			self.company.custom_purchase_value_added_tax_account
		)
		with self.assertRaisesRegex(frappe.ValidationError, "Set a separate"):
			get_pending_account(self.company)

	def test_get_pending_account_sales_conflict(self):
		"""Keep pending purchase VAT separate from both sales VAT ledgers."""
		# Arrange: The pending account is a valid Tax asset ledger.
		self.assertEqual(get_pending_account(self.company), self.pending)
		sales_account = self.company.custom_sales_value_added_tax_account
		# Act and assert: Account type checks alone cannot detect a shared ledger.
		self.company.custom_sales_value_added_tax_account = self.pending
		with self.assertRaisesRegex(frappe.ValidationError, "Set a separate"):
			get_pending_account(self.company)
		self.company.custom_sales_value_added_tax_account = sales_account
		self.company.custom_undue_sales_value_added_tax_account = self.pending
		with self.assertRaisesRegex(frappe.ValidationError, "Set a separate"):
			get_pending_account(self.company)

	def test_allocation_boundaries(self):
		"""Keep 100% claimable by default and permit a zero claim without losing expense VAT."""
		# Arrange: An expense pending invoice has VAT of 70.
		invoice = self.make_invoice(self.template.name)
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		# Act and assert: Default PP30 selection claims all 70.
		filing = frappe.get_doc(doctype="PP30 Filing", purchase_entries=[])
		row = frappe._dict(name="NEW", allocation_percentage=100, claimable_vat=0)
		filing.set_purchase_allocation(row, entry)
		self.assertEqual(row.claimable_vat, 70)
		rows, regular = get_allocation_gl_entries(entry, Decimal(1), today())
		self.assertEqual(sum(row.debit - row.credit for row in rows if row.account == regular), 70)
		# Act and assert: A zero claim sends all 70 to the source item expense.
		rows, regular = get_allocation_gl_entries(entry, Decimal(0), today())
		self.assertEqual(sum(row.debit - row.credit for row in rows if row.account == regular), 0)
		self.assertEqual(
			sum(row.debit - row.credit for row in rows if row.account == invoice.items[0].expense_account), 70
		)

	def test_conversion_guards(self):
		"""Reject early dates, duplicate VAT registers and API changes to the audit fields."""
		from erpnext_thailand_localization.thai_vat.service.journal_entry import get_journal_vat

		# Arrange: Normal VAT is available for a dated pending conversion.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		entry = frappe.get_doc("Purchase VAT Entry", invoice.custom_purchase_vat_entry)
		with self.assertRaisesRegex(frappe.ValidationError, "on or after"):
			convert_to_pending_allocation(entry.name, add_days(today(), -1))
		# Act: Link the conversion, then try to duplicate its VAT recognition.
		name = convert_to_pending_allocation(entry.name)
		with self.assertRaisesRegex(frappe.ValidationError, "cannot create another VAT Entry"):
			get_journal_vat(frappe.get_doc("Journal Entry", name))
		entry.reload()
		entry.allocate_purchase_vat = 0
		with self.assertRaisesRegex(frappe.ValidationError, "Use the VAT actions"):
			entry.save()

	def test_conversion_permissions(self):
		"""Deny a user without VAT write permission before any conversion journal is created."""
		# Arrange: Guest cannot mutate a submitted purchase VAT register.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.reload()
		with self.set_user("Guest"):
			# Act and assert: The endpoint uses normal document permissions.
			with self.assertRaisesRegex(frappe.PermissionError, "^$"):
				convert_to_pending_allocation(invoice.custom_purchase_vat_entry)

	def test_pending_credit_note(self):
		"""Preserve signed tax and expense allocation for a supplier return."""
		# Arrange: A submitted pending invoice provides a valid return source.
		invoice = self.make_invoice(self.template.name)
		from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import make_debit_note

		credit = make_debit_note(invoice.name)
		credit.bill_no = "PENDING-RETURN"
		credit.bill_date = today()
		credit.insert()
		credit.submit()
		credit.reload()
		entry = frappe.get_doc("Purchase VAT Entry", credit.custom_purchase_vat_entry)
		# Act and assert: Reverse 56 of claimable VAT and 14 of expense, restoring pending 70.
		rows, regular = get_allocation_gl_entries(entry, Decimal("0.8"), today())
		self.assertEqual(sum(row.debit - row.credit for row in rows if row.account == regular), -56)
		self.assertEqual(sum(row.debit - row.credit for row in rows if row.account == self.pending), 70)
		self.assertEqual(
			sum(row.debit - row.credit for row in rows if row.account == credit.items[0].expense_account), -14
		)

	def test_validate_invoice(self):
		"""Reject pending templates that still post normal VAT before invoice submission."""
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import validate_invoice

		# Arrange: Use a submitted normal invoice only to exercise custom template validation.
		invoice = self.make_invoice("Thai VAT Regular - DM")
		invoice.taxes_and_charges = self.template.name
		# Act and assert: Pending template identity alone cannot redirect the invoice ledger.
		with self.assertRaisesRegex(frappe.ValidationError, "must post VAT only"):
			validate_invoice(invoice)
		invoice.taxes[0].account_head = self.pending
		validate_invoice(invoice)
		self.company.append("custom_purchase_vat_templates", dict(tax_template=self.template.name))
		self.company.save()
		with self.assertRaisesRegex(frappe.ValidationError, "must differ from normal and undue"):
			validate_invoice(invoice)

	def test_pending_additional_filing(self):
		"""Do not silently skip pending allocation in the manual additional-filing path."""
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.adjustments import validate_row

		# Arrange: Pending VAT needs a regular PP30 because additional filings post no automatic GL.
		invoice = self.make_invoice(self.template.name)
		invoice.reload()
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=self.company.name,
			company_tax_address="Dunder Mifflin-Billing",
			combined_filing=0,
		)
		row = frappe.get_doc(
			doctype="PP30 Adjustment",
			action="Add Purchase VAT",
			parentfield="purchase_vat_adjustment",
			source_name=invoice.custom_purchase_vat_entry,
			purchase_vat_entry=invoice.custom_purchase_vat_entry,
		)
		# Act and assert: Reject an addition before creating an unbacked claim.
		with self.assertRaisesRegex(frappe.ValidationError, "regular PP30 Filing first"):
			validate_row(filing, row, set())
