from unittest import TestCase
from unittest.mock import patch

import frappe


class VATEntryControllerTest:
	class TestCase(TestCase):
		def make_entry(self):
			"""Build an unsaved register entry without creating linked master records."""
			return frappe.get_doc(
				doctype=self.entry_doctype,
				company="Example",
				party="Party",
				account="VAT",
				vat_details=[dict(vat_category="Taxable", tax_base=100, tax_rate=7, tax_amount=7)],
				voucher_type="Journal Entry",
				voucher_no="JE-1",
			)

		def test_party_type(self):
			"""Derive the party type for the concrete VAT entry direction."""
			# Arrange: Build the concrete entry without inserting business records.
			entry = self.make_entry()

			# Act and assert: The direction selects the matching party type.
			self.assertEqual(
				entry.party_type,
				{"Sales VAT Entry": "Customer", "Purchase VAT Entry": "Supplier"}[entry.doctype],
			)

		def test_validate_amounts(self):
			"""Sum mixed categories and preserve declared rates despite source rounding."""
			entry = self.make_entry()
			entry.vat_details[0].tax_amount = 6.99
			entry.append(
				"vat_details", dict(vat_category="Zero Rated", tax_base=50, tax_rate=0, tax_amount=0)
			)
			entry.append("vat_details", dict(vat_category="Exempt", tax_base=30, tax_rate=0, tax_amount=0))
			entry.validate_amounts()
			self.assertEqual(entry.tax_base, 180)
			self.assertEqual(entry.tax_amount, 6.99)
			self.assertEqual(entry.vat_details[0].tax_rate, 7)
			row = entry.vat_details[0]
			row.tax_base, row.tax_amount = -100, -7
			entry.validate_amounts()
			self.assertEqual(entry.tax_base, -20)
			row.tax_amount = 7
			with self.assertRaisesRegex(frappe.ValidationError, "same sign"):
				entry.validate_amounts()
			row.tax_base = 0
			with self.assertRaisesRegex(frappe.ValidationError, "must not be zero"):
				entry.validate_amounts()
			row.tax_base, row.tax_amount = 100, float("inf")
			with self.assertRaisesRegex(frappe.ValidationError, "finite numbers"):
				entry.validate_amounts()

		def test_validate_generated_details(self):
			"""Reject changed generated rows but allow report detail review."""
			entry = self.make_entry()
			entry.auto_generated = 1
			previous = frappe.get_doc(entry.as_dict())
			entry.report_date = "2026-12-01"
			entry.validate_generated_details(previous)
			entry.vat_details[0].tax_rate = 8
			with self.assertRaisesRegex(frappe.ValidationError, "financial details"):
				entry.validate_generated_details(previous)

		def test_validate_account(self):
			"""Require the configured active Company-currency ledger account."""
			entry = self.make_entry()
			company = frappe._dict(
				default_currency="THB", **{f"custom_{entry.direction}_value_added_tax_account": "VAT"}
			)
			account = frappe._dict(company="Example", is_group=0, disabled=0, account_currency="THB")
			# Arrange: Mock master lookup only; run the actual account validation.
			with patch("frappe.get_cached_doc", side_effect=[company, account] * 5):
				entry.validate_account()
				self.assertEqual(entry.company_currency, "THB")
				account.disabled = 1
				with self.assertRaisesRegex(frappe.ValidationError, "active ledger account"):
					entry.validate_account()
				account.disabled = 0
				account.account_currency = "USD"
				with self.assertRaisesRegex(frappe.ValidationError, "Company currency"):
					entry.validate_account()
				account.account_currency = "THB"
				account.company = "Other"
				with self.assertRaisesRegex(frappe.ValidationError, "active ledger account"):
					entry.validate_account()
				entry.account = "Undue VAT"
				with self.assertRaisesRegex(frappe.ValidationError, "configured Company VAT account"):
					entry.validate_account()

		def test_validate_source(self):
			"""Reject draft sources and company mismatches."""
			entry = self.make_entry()
			source = frappe.get_doc(doctype="Journal Entry", company="Example", docstatus=1)
			# Arrange: Mock lookups and permission checks, not source validation.
			with (
				patch("frappe.get_doc", return_value=source),
				patch.object(type(source), "check_permission"),
				patch("frappe.db.exists", return_value=None),
				patch(
					"erpnext_thailand_localization.thai_vat.controllers.vat_entry_controller.validate_journal_vat"
				),
			):
				entry.validate_source()
				source.docstatus = 0
				with self.assertRaisesRegex(frappe.ValidationError, "must be submitted"):
					entry.validate_source()
				source.docstatus = 1
				source.company = "Other"
				with self.assertRaisesRegex(frappe.ValidationError, "selected Company"):
					entry.validate_source()
				source.company = "Example"

		def test_validate_source_unsupported(self):
			"""Reject Expense Claim before reading a source document."""
			# Arrange: Both concrete VAT types must reject the removed source type.
			entry = self.make_entry()
			entry.voucher_type = "Expense Claim"
			# Act and assert: Source validation must fail without a database lookup.
			with patch("frappe.get_doc") as get_doc:
				with self.assertRaisesRegex(frappe.ValidationError, "Unsupported VAT source document type"):
					entry.validate_source()
				get_doc.assert_not_called()

		def test_validate_source_duplicate(self):
			"""Reject another active VAT Entry for the locked source."""
			entry = self.make_entry()
			source = frappe.get_doc(doctype="Journal Entry", company="Example", docstatus=1)
			with (
				patch("frappe.get_doc", return_value=source),
				patch.object(type(source), "check_permission"),
				patch("frappe.db.exists", return_value="EXISTING-VAT"),
			):
				with self.assertRaisesRegex(frappe.ValidationError, "active VAT Entry already exists"):
					entry.validate_source()

		def test_set_party_details(self):
			"""Keep invoice tax details instead of replacing them with current party data."""
			entry = self.make_entry()
			party = frappe.get_doc(
				doctype=entry.party_type,
				**{f"{entry.party_type.lower()}_name": "Party Name", "tax_id": "123"},
			)
			# Arrange: Mock party lookup; test initial defaults and saved snapshots.
			with patch("frappe.get_doc", return_value=party), patch.object(type(party), "check_permission"):
				entry.set_party_details()
				self.assertEqual(entry.party_name, "Party Name")
				self.assertEqual(entry.tax_id, "123")
				entry.tax_id = "INVOICE-TAX-ID"
				entry.set_party_details()
				self.assertEqual(entry.tax_id, "INVOICE-TAX-ID")
				with patch.object(entry, "get_doc_before_save", return_value=frappe._dict(party="Party")):
					party.tax_id = "CHANGED"
					entry.set_party_details()
					self.assertEqual(entry.tax_id, "INVOICE-TAX-ID")

		def test_validate_report_details(self):
			"""Validate invoice identifiers and zero-VAT classifications before submission."""
			entry = self.make_entry()
			entry.update(
				dict(
					party_name="Invoice Name",
					tax_invoice_number="TAX-1",
					tax_invoice_date="2026-11-01",
					**(
						{"posting_date": "2026-11-01"}
						if self.entry_doctype == "Purchase VAT Entry"
						else {"report_date": "2026-11-01"}
					),
					tax_id="0105551234567",
					branch_code="00000",
					vat_category="Taxable",
				)
			)
			# Act and assert: Preserve a valid taxable entry, then reject one changed value.
			entry.validate_report_details()
			entry.tax_id = "123"
			with self.assertRaisesRegex(frappe.ValidationError, "exactly 13 digits"):
				entry.validate_report_details()
			entry.tax_id = "0105551234567"
			entry.vat_details[0].vat_category = "Zero Rated"
			with self.assertRaisesRegex(frappe.ValidationError, "must have zero VAT"):
				entry.validate_report_details()

		def test_validate_company_details(self):
			"""Validate the establishment link without storing company snapshots."""
			entry = self.make_entry()
			entry.company_tax_address = "Office"
			company = frappe.get_doc(
				doctype="Company", company_name="Company Name", tax_id="0105551234567", default_currency="THB"
			)
			address = frappe.get_doc(
				doctype="Address",
				custom_branch_code="00001",
				address_line1="1 Main Road",
				city="Bangkok",
				links=[dict(link_doctype="Company", link_name="Example")],
			)
			# Arrange: Mock only linked master reads and permissions, not the copy logic.
			with (
				patch("frappe.get_doc", side_effect=[company, address, company, address]),
				patch.object(type(company), "check_permission"),
				patch.object(type(address), "check_permission"),
			):
				entry.validate_company_details()
				address.links[0].link_name = "Other"
				with self.assertRaisesRegex(frappe.ValidationError, "must belong to the selected Company"):
					entry.validate_company_details()

		def test_before_cancel(self):
			"""Require cancellation of a submitted return before its source VAT Entry."""
			entry = self.make_entry()
			# Arrange: Simulate a submitted PP30 reference; this does not test database locking.
			with (
				patch("frappe.get_doc"),
				patch("frappe.get_all", return_value=["PP30-1"]),
				patch("frappe.db.exists", return_value="PP30-1"),
			):
				with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PP30"):
					entry.before_cancel()

		def test_set_tax_adjustment_details(self):
			"""Reset adjustment references when the source is a regular VAT document."""
			# Arrange: Model a credit note, then replace it with a regular source.
			entry = self.make_entry()
			source = frappe.get_doc(
				doctype="Sales Invoice",
				custom_is_tax_adjustment_note=1,
				custom_tax_adjustment_type="Credit Note",
				custom_tax_adjustment_against="ORIGINAL-1",
			)
			# Act and assert: Classification comes from the source, not amount signs.
			entry.set_tax_adjustment_details(source)
			self.assertEqual(entry.vat_entry_type, "Credit Note")
			self.assertEqual(entry.original_document_type, "Sales Invoice")
			self.assertEqual(entry.original_document, "ORIGINAL-1")
			entry.set_tax_adjustment_details(frappe.get_doc(doctype="Journal Entry"))
			self.assertEqual(entry.vat_entry_type, "Tax Invoice")
			self.assertIsNone(entry.original_document_type)
			self.assertIsNone(entry.original_document)
