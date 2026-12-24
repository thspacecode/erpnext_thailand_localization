import uuid

import frappe
from frappe.utils import getdate

from erpnext_thailand_localization.tests.utils import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_vat.service.journal_entry import (
	before_cancel,
	get_journal_vat,
	make_vat_entry,
	validate_journal_vat,
)


class TestJournalVAT(ERPNextThaiTestSuite):
	def make_source(self, direction="purchase", amount=70):
		"""Persist a submitted source and GL snapshot; this does not test ERPNext posting."""
		company = frappe.get_cached_doc("Company", "Dunder Mifflin")
		account = company.get(f"custom_{direction}_value_added_tax_account")
		source = frappe.get_doc(
			doctype="Journal Entry",
			name=f"TEST-JVAT-{uuid.uuid4().hex[:10]}",
			company=company.name,
			docstatus=1,
			posting_date="2026-09-07",
			accounts=[dict(account=account)],
		)
		source.db_insert()
		for row in source.accounts:
			row.db_insert()
		debit = amount if direction == "purchase" else -amount
		gl = frappe.get_doc(
			doctype="GL Entry",
			name=f"TEST-JVAT-GL-{uuid.uuid4().hex[:10]}",
			company=company.name,
			account=account,
			voucher_type="Journal Entry",
			voucher_no=source.name,
			debit=max(debit, 0),
			credit=max(-debit, 0),
			is_cancelled=0,
		)
		gl.db_insert()
		return source, gl

	def test_get_journal_vat(self):
		"""Require exactly one configured account with live, nonzero GL."""
		# Arrange: Persist a purchase VAT debit in company currency.
		source, gl = self.make_source()
		self.assertEqual(get_journal_vat(source), ("purchase", gl.account, 70))
		# Act and assert: Cancelled GL cannot authorize a VAT entry.
		frappe.db.set_value("GL Entry", gl.name, "is_cancelled", 1)
		with self.assertRaisesRegex(frappe.ValidationError, "non-cancelled VAT ledger"):
			get_journal_vat(source)
		frappe.db.set_value("GL Entry", gl.name, {"is_cancelled": 0, "debit": 0})
		with self.assertRaisesRegex(frappe.ValidationError, "must not be zero"):
			get_journal_vat(source)
		company = frappe.get_cached_doc("Company", source.company)
		source.append("accounts", dict(account=company.custom_sales_value_added_tax_account))
		with self.assertRaisesRegex(frappe.ValidationError, "one configured VAT account"):
			get_journal_vat(source)
		source.set("accounts", [])
		with self.assertRaisesRegex(frappe.ValidationError, "must contain a configured"):
			get_journal_vat(source)
		source.docstatus = 0
		with self.assertRaisesRegex(frappe.ValidationError, "must be submitted"):
			get_journal_vat(source)

	def test_make_vat_entry(self):
		"""Map an unsaved manual document without guessing party, base, or VAT rate."""
		# Arrange and act: Map a purchase source with posted VAT of 70.
		source, gl = self.make_source()
		entry = make_vat_entry(source.name)
		self.assertEqual(entry.doctype, "Purchase VAT Entry")
		self.assertTrue(entry.is_new())
		self.assertEqual(entry.docstatus, 0)
		self.assertEqual(entry.company, source.company)
		self.assertEqual(entry.account, gl.account)
		self.assertEqual(entry.voucher_type, "Journal Entry")
		self.assertEqual(entry.voucher_no, source.name)
		self.assertEqual(getdate(entry.posting_date), getdate(source.posting_date))
		self.assertFalse(entry.auto_generated)
		self.assertFalse(entry.party)
		self.assertFalse(entry.vat_details)

	def test_validate_journal_vat(self):
		"""Check calculated totals on save and enforce the one-active-entry rule."""
		# Arrange: A manual purchase entry uses 35 of the 70 posted VAT.
		source, _gl = self.make_source()
		entry = make_vat_entry(source.name)
		entry.party = "Aaron Grandy"
		entry.append("vat_details", dict(vat_category="Taxable", tax_base=500, tax_rate=7, tax_amount=35))
		entry.insert()
		self.assertEqual(entry.tax_amount, 35)
		entry.vat_details[0].tax_amount = 70
		entry.save()
		self.assertEqual(entry.tax_amount, 70)
		# Act and assert: Recalculate child totals instead of trusting the header.
		entry.vat_details[0].tax_amount = 71
		with self.assertRaisesRegex(frappe.ValidationError, "must not exceed"):
			entry.save()
		entry.reload()
		entry.vat_details[0].tax_base = -500
		entry.vat_details[0].tax_amount = -35
		with self.assertRaisesRegex(frappe.ValidationError, "same sign as the Journal"):
			entry.save()
		with self.assertRaisesRegex(frappe.ValidationError, "active VAT Entry already exists"):
			make_vat_entry(source.name)
		other = frappe.copy_doc(entry)
		other.vat_details[0].tax_base = 500
		other.vat_details[0].tax_amount = 35
		with self.assertRaisesRegex(frappe.ValidationError, "active VAT Entry already exists"):
			other.insert()

	def test_validate_journal_vat_reversal(self):
		"""Permit signed sales reversals and reject a mismatched VAT type."""
		# Arrange: A sales debit represents VAT of -70.
		source, gl = self.make_source("sales", -70)
		entry = make_vat_entry(source.name)
		self.assertEqual(entry.doctype, "Sales VAT Entry")
		entry.party = "Vance Refrigeration"
		entry.append("vat_details", dict(vat_category="Taxable", tax_base=-1000, tax_rate=7, tax_amount=-70))
		entry.insert()
		self.assertEqual(entry.tax_amount, -70)
		# Act and assert: Wrong direction cannot bypass server validation.
		wrong = frappe.get_doc(
			doctype="Purchase VAT Entry",
			company=source.company,
			account=gl.account,
			voucher_type="Journal Entry",
			voucher_no=source.name,
		)
		with self.assertRaisesRegex(frappe.ValidationError, "type and account must match"):
			validate_journal_vat(wrong, source)

	def test_before_cancel(self):
		"""Block source cancellation for active VAT; allow a cancelled entry replacement."""
		# Arrange: Persist a linked draft without invoking unrelated reporting rules.
		source, _gl = self.make_source()
		entry = make_vat_entry(source.name)
		entry.name = f"TEST-JVAT-ENTRY-{uuid.uuid4().hex[:10]}"
		entry.db_insert()
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the linked VAT Entry"):
			source.run_method("before_cancel")
		frappe.db.set_value(entry.doctype, entry.name, "docstatus", 1)
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel the linked VAT Entry"):
			before_cancel(source)
		# Act and assert: A cancellation tombstone no longer blocks the source or mapper.
		frappe.db.set_value(entry.doctype, entry.name, "docstatus", 2)
		before_cancel(source)
		self.assertTrue(make_vat_entry(source.name).is_new())

	def test_make_vat_entry_permissions(self):
		"""Do not let an unreadable source bypass mapper permissions."""
		# Arrange: Persist a source as Administrator, then act as Guest.
		source, _gl = self.make_source()
		with self.set_user("Guest"):
			with self.assertRaisesRegex(frappe.PermissionError, "^$"):
				make_vat_entry(source.name)

	def test_validate_journal_vat_sales(self):
		"""Net sales credits in company currency, not gross credits or foreign values."""
		# Arrange: A posted credit of 70 is reduced by a debit of 20 on the same VAT ledger.
		source, gl = self.make_source("sales", 70)
		offset = frappe.copy_doc(gl)
		offset.name = f"TEST-JVAT-OFFSET-{uuid.uuid4().hex[:10]}"
		offset.debit, offset.credit = 20, 0
		offset.db_insert()
		entry = make_vat_entry(source.name)
		entry.tax_amount = 50
		validate_journal_vat(entry, source)
		entry.tax_amount = 51
		with self.assertRaisesRegex(frappe.ValidationError, "must not exceed"):
			validate_journal_vat(entry, source)

	def test_validate_journal_vat_purchase_reversal(self):
		"""Accept negative purchase VAT only within the signed ledger limit."""
		# Arrange: Purchase credit of 70 permits a VAT reversal of -70.
		source, _gl = self.make_source("purchase", -70)
		entry = make_vat_entry(source.name)
		entry.tax_amount = -70
		validate_journal_vat(entry, source)
		entry.tax_amount = -71
		with self.assertRaisesRegex(frappe.ValidationError, "must not exceed"):
			validate_journal_vat(entry, source)
