from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

import frappe

from erpnext_thailand_localization.tests.factories import (
	CompanyAddressFactory,
	PurchaseWHTEntryFactory,
)
from erpnext_thailand_localization.tests.utils import ERPNextThaiTestSuite
from erpnext_thailand_localization.thai_wht.service import pnd_adjustment_accounting, pnd_payment

if TYPE_CHECKING:
	from frappe.contacts.doctype.address.address import Address

	from erpnext_thailand_localization.thai_wht.controller.pnd_filing import PNDFiling
	from erpnext_thailand_localization.thai_wht.doctype.purchase_wht_entry.purchase_wht_entry import (
		PurchaseWHTEntry,
	)


class PNDFilingTest:
	class TestCase(ERPNextThaiTestSuite, ABC):
		@abstractmethod
		def get_base_doc(self) -> "PNDFiling":
			"""Return a new document for the concrete PND filing type."""
			pass

		def test_validate_original_filing(self):
			"""Accept only a submitted regular filing in the same filing context."""
			# Arrange: Persist a baseline original without exercising GL posting here.
			original = self.get_base_doc()
			original.update(
				{
					"company": "Dunder Mifflin",
					"company_address": "Original branch",
					"tax_period": "2026-08-01",
					"filing_type": "Regular Filing",
					"docstatus": 1,
				}
			)
			original.db_insert()
			doc = self.get_base_doc()
			doc.update(
				{
					"company": original.company,
					"company_address": original.company_address,
					"tax_period": original.tax_period,
					"filing_type": "Additional Filing",
					"original_filing": original.name,
					"additional_filing_no": 1,
				}
			)

			# Act and assert: Accept the baseline, then change one context value at a time.
			doc.validate_original_filing()
			for field, value in (
				("company", "Other company"),
				("company_address", "Other branch"),
				("tax_period", "2026-09-01"),
			):
				with self.subTest(field=field):
					doc.set(field, value)
					with self.assertRaisesRegex(frappe.ValidationError, "must match"):
						doc.validate_original_filing()
					doc.set(field, original.get(field))

			for status in (0, 2):
				with self.subTest(status=status):
					original.db_set("docstatus", status)
					with self.assertRaisesRegex(frappe.ValidationError, "submitted regular filing"):
						doc.validate_original_filing()
			original.db_set("docstatus", 1)
			original.db_set("filing_type", "Additional Filing")
			with self.assertRaisesRegex(frappe.ValidationError, "submitted regular filing"):
				doc.validate_original_filing()
			doc.original_filing = None
			with self.assertRaisesRegex(frappe.ValidationError, "Select Original Filing"):
				doc.validate_original_filing()
			doc.original_filing = original.name
			doc.filing_type = "Regular Filing"
			doc.validate_original_filing()
			self.assertIsNone(doc.original_filing)

		def test_additional_filing_submission(self):
			"""Persist only new WHT items in the linked additional filing."""
			# Arrange: Submit a regular filing and create a separate omitted WHT item.
			original = self.get_valid_filing(submit_source=True)
			original.insert().submit()
			source = self.create_source(submit=True)
			doc = self.get_filing_for_source(source)
			doc.update(
				{
					"company_address": original.company_address,
					"filing_type": "Additional Filing",
					"additional_filing_no": 1,
					"original_filing": original.name,
				}
			)

			# Act: Let the accountant omit accounting explicitly; do not post filing GL.
			doc.adjustment_without_accounting_entry = 1
			doc.no_accounting_entry_reason = "Accountant confirmed no adjustment is needed."
			doc.insert().submit()
			doc.reload()

			# Assert: Do not carry the original tax or sources into the additional filing.
			self.assertEqual(doc.original_filing, original.name)
			self.assertEqual(doc.docstatus, 1)
			self.assertFalse(
				frappe.db.exists("GL Entry", {"voucher_type": doc.doctype, "voucher_no": doc.name})
			)
			with self.assertRaisesRegex(frappe.ValidationError, "requires a submitted Adjustment"):
				pnd_payment.get_liability_voucher(doc)
			self.assertEqual(doc.total_tax_amount, 30)
			self.assertEqual(len(doc.items), 1)
			self.assertEqual(doc.items[0].withholding_tax_entry_item, source.items[0].name)
			doc.append("items", {"withholding_tax_entry_item": original.items[0].withholding_tax_entry_item})
			with self.assertRaisesRegex(frappe.ValidationError, "already filed"):
				doc.validate_duplicate_sources()

		def test_additional_accounting_flow(self):
			"""Review a draft adjustment, submit the filing, pay it, and reverse in order."""
			# Arrange: Use real submitted WHT sources for each concrete PND form.
			original = self.get_valid_filing(submit_source=True)
			original.insert().submit()
			doc = self.get_filing_for_source(self.create_source(submit=True))
			doc.update(
				{
					"company_address": original.company_address,
					"filing_type": "Additional Filing",
					"additional_filing_no": 1,
					"original_filing": original.name,
					"filing_reference": "RD-ADDITIONAL-TEST",
				}
			)
			doc.insert()
			with self.assertRaisesRegex(frappe.ValidationError, "Select a submitted Adjustment"):
				doc.before_submit()

			# Act: Save one suggested draft and reuse it, without posting GL yet.
			journal = pnd_adjustment_accounting.make_adjustment_journal(doc.doctype, doc.name)
			self.assertEqual(journal.docstatus, 0)
			self.assertEqual(journal.total_debit, 30)
			self.assertEqual(journal.total_credit, 30)
			self.assertEqual(
				pnd_adjustment_accounting.make_adjustment_journal(doc.doctype, doc.name).name, journal.name
			)
			doc.reload()
			with self.assertRaisesRegex(frappe.ValidationError, "must be submitted"):
				doc.before_submit()
			journal.submit()
			# Reject a journal from another company and reuse across the two PND forms.
			other = frappe.new_doc("PND53 Filing" if doc.doctype == "PND3 Filing" else "PND3 Filing")
			other.filing_type = "Additional Filing"
			other.adjustment_journal_entry = journal.name
			other.company = "Other company"
			with self.assertRaisesRegex(frappe.ValidationError, "belong to the PND Company"):
				pnd_adjustment_accounting.validate_accounting(other, require_entry=True)
			other.company = doc.company
			with self.assertRaisesRegex(frappe.ValidationError, "already linked"):
				pnd_adjustment_accounting.validate_accounting(other, require_entry=True)
			doc.submit()
			self.assertFalse(
				frappe.db.exists("GL Entry", {"voucher_type": doc.doctype, "voucher_no": doc.name})
			)
			self.assertEqual(
				pnd_payment.get_liability_voucher(doc),
				{"voucher_type": "Journal Entry", "voucher_no": journal.name},
			)
			with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PND Filing"):
				journal.cancel()

			# Assert: Payment settles the manual liability and controls completion.
			bank = frappe.db.get_value(
				"Account",
				{
					"company": doc.company,
					"account_type": "Bank",
					"is_group": 0,
					"disabled": 0,
					"account_currency": "THB",
				},
			)
			payment = pnd_payment.make_payment(doc.doctype, doc.name, bank, "ADDITIONAL", str(doc.filed_date))
			payment.submit()
			doc.reload()
			self.assertEqual(doc.payment_journal_entry, payment.name)
			self.assertEqual(doc.filing_status, "Complete (Paid)")
			with self.assertRaisesRegex(frappe.ValidationError, "Cancel the submitted PND payment"):
				doc.before_cancel()
			payment.cancel()
			doc.reload().cancel()
			self.assertEqual(journal.reload().docstatus, 2)

		def test_validate_accounting(self):
			"""Reject conflicting choices, unsupported regular choices, and missing reasons."""
			doc = self.get_base_doc()
			doc.filing_type = "Additional Filing"
			doc.adjustment_without_accounting_entry = 1
			with self.assertRaisesRegex(frappe.ValidationError, "Explain why"):
				pnd_adjustment_accounting.validate_accounting(doc, require_entry=True)
			doc.no_accounting_entry_reason = "No accounting needed."
			pnd_adjustment_accounting.validate_accounting(doc, require_entry=True)
			doc.adjustment_journal_entry = "conflicting-journal"
			with self.assertRaisesRegex(frappe.ValidationError, "not both"):
				pnd_adjustment_accounting.validate_accounting(doc)
			doc.adjustment_journal_entry = None
			doc.filing_type = "Regular Filing"
			with self.assertRaisesRegex(frappe.ValidationError, "only available for additional"):
				pnd_adjustment_accounting.validate_accounting(doc)

		def test_set_filing_title(self):
			"""Include the form, company, branch, Buddhist period, and additional number."""
			# Arrange: Use the existing company and an explicit branch and tax period.
			doc = self.get_base_doc()
			doc.update(
				{
					"company": "Dunder Mifflin",
					"company_branch_code": "1",
					"tax_year": 2569,
					"tax_month": "08",
					"filing_type": "Regular Filing",
					"additional_filing_no": 4,
				}
			)
			prefix = doc.pnd_type.replace(" ", "")
			abbr = frappe.get_cached_value("Company", doc.company, "abbr")

			# Act and assert: Normal filings always use zero, even with a stale additional number.
			doc.set_filing_title()
			self.assertEqual(doc.filing_title, f"{prefix}-{abbr}00001-256908-0")

			# Act and assert: Additional filings retain their own filing number.
			doc.filing_type = "Additional Filing"
			doc.set_filing_title()
			self.assertEqual(doc.filing_title, f"{prefix}-{abbr}00001-256908-4")

		def create_company_address(self) -> "Address":
			pnd_type = self.get_base_doc().pnd_type
			return CompanyAddressFactory.create(address_title=f"Dunder Mifflin {pnd_type} Test")

		def get_supplier(self, opposite_pnd: bool = False) -> tuple[str, str]:
			use_individual = (self.get_base_doc().pnd_type == "PND 3") != opposite_pnd
			if use_individual:
				return "Aaron Grandy", "Aaron Grandy-Billing"
			return "Hammermill Paper Company", "Hammermill Paper Company-Billing"

		def create_source(self, submit: bool = False, opposite_pnd: bool = False) -> "PurchaseWHTEntry":
			supplier, supplier_address = self.get_supplier(opposite_pnd=opposite_pnd)
			return PurchaseWHTEntryFactory.create(
				supplier=supplier,
				supplier_address=supplier_address,
				submit=submit,
			)

		def get_filing_for_source(self, source: "PurchaseWHTEntry") -> "PNDFiling":
			doc = self.get_base_doc()
			doc.update(
				{
					"company": "Dunder Mifflin",
					"tax_period": "2026-08-01",
					"filing_type": "Regular Filing",
					"legal_basis": doc.legal_bases[0],
				}
			)
			doc.append(
				"items",
				{
					"purchase_withholding_tax_entry": source.name,
					"withholding_tax_entry_item": source.items[0].name,
					"recipient_title": "นาย",
				},
			)
			return doc

		def get_valid_filing(self, submit_source: bool = False) -> "PNDFiling":
			source = self.create_source(submit=submit_source)
			doc = self.get_filing_for_source(source)
			doc.company_address = self.create_company_address().name
			return doc

		def test_normalize_period(self) -> None:
			doc = self.get_base_doc()
			doc.tax_period = "2026-08-19"

			doc.normalize_period()

			self.assertEqual(str(doc.tax_period), "2026-08-01")

		def test_calculate_totals(self) -> None:
			doc = self.get_base_doc()
			doc.surcharge_amount = 5
			doc.set(
				"items",
				[
					{
						"recipient_tax_id": "1103700000001",
						"recipient_branch_code": "00000",
						"base_amount": 1000,
						"tax_amount": 30,
					},
					{
						"recipient_tax_id": "1103700000001",
						"recipient_branch_code": "00000",
						"base_amount": 500,
						"tax_amount": 15,
					},
				],
			)

			doc.calculate_totals()

			self.assertEqual(doc.recipient_count, 1)
			self.assertEqual(doc.attachment_page_count, 1)
			self.assertEqual(doc.total_base_amount, 1500)
			self.assertEqual(doc.total_tax_amount, 45)
			self.assertEqual(doc.grand_total, 50)

		def test_validate(self) -> None:
			doc = self.get_valid_filing()

			doc.validate()

			self.assertEqual(str(doc.tax_period), "2026-08-01")
			self.assertEqual(doc.company_name, "Dunder Mifflin")
			self.assertEqual(doc.company_tax_id, frappe.get_cached_value("Company", doc.company, "tax_id"))
			self.assertEqual(doc.items[0].base_amount, 1000)
			self.assertEqual(doc.total_tax_amount, 30)

		def test_before_submit(self) -> None:
			"""Accept a valid filing with a blank optional recipient title."""
			doc = self.get_valid_filing(submit_source=True)
			doc.validate()

			doc.items[0].recipient_title = ""
			doc.before_submit()

		def test_validate_filing_details(self) -> None:
			doc = self.get_base_doc()
			doc.legal_basis = doc.legal_bases[0]
			doc.filing_type = "Regular Filing"
			doc.additional_filing_no = 2

			with self.subTest("normal filing resets the additional filing number"):
				doc.validate_filing_details()
				self.assertEqual(doc.additional_filing_no, 0)

			with self.subTest("invalid legal basis"):
				doc.legal_basis = "Invalid"
				with self.assertRaisesRegex(frappe.ValidationError, "Legal Basis"):
					doc.validate_filing_details()

			with self.subTest("invalid additional filing number"):
				doc.legal_basis = doc.legal_bases[0]
				doc.filing_type = "Additional Filing"
				doc.additional_filing_no = 0
				with self.assertRaisesRegex(frappe.ValidationError, "must be greater than zero"):
					doc.validate_filing_details()

			with self.subTest("duplicate filing"):
				existing = self.get_base_doc()
				existing.update(
					{
						"company": "Dunder Mifflin",
						"tax_period": "2026-08-01",
						"filing_type": "Additional Filing",
						"additional_filing_no": 1,
					}
				)
				existing.db_insert()

				doc.company = existing.company
				doc.tax_period = existing.tax_period
				doc.additional_filing_no = existing.additional_filing_no
				with self.assertRaisesRegex(frappe.ValidationError, "filing already exists"):
					doc.validate_filing_details()

		def test_set_company_snapshot(self) -> None:
			doc = self.get_base_doc()
			doc.company = "Dunder Mifflin"
			doc.company_address = self.create_company_address().name
			doc.company_tax_id = "1234567890123"
			doc.company_branch_code = "99999"

			doc.set_company_snapshot()

			self.assertEqual(doc.company_name, "Dunder Mifflin")
			self.assertEqual(doc.currency, "THB")
			self.assertEqual(doc.company_tax_id, frappe.get_cached_value("Company", doc.company, "tax_id"))
			self.assertEqual(doc.company_branch_code, "00000")
			self.assertEqual(doc.company_address_line1, "1725 Slough Avenue")
			self.assertEqual(doc.company_province, "Bangkok")
			address = frappe.get_doc("Address", doc.company_address)
			self.assertEqual(
				doc.company_address_display,
				", ".join(
					str(address.get(field))
					for field in ("address_line1", "address_line2", "city", "state", "pincode", "country")
					if address.get(field)
				),
			)

		def test_set_item_snapshots(self) -> None:
			source = self.create_source()
			doc = self.get_filing_for_source(source)

			doc.set_item_snapshots()

			item = doc.items[0]
			self.assertEqual(str(item.payment_date), source.payment_date)
			self.assertEqual(item.supplier, source.supplier)
			self.assertEqual(
				item.recipient_name, frappe.db.get_value("Supplier", source.supplier, "supplier_name")
			)
			self.assertEqual(
				item.recipient_tax_id, frappe.db.get_value("Supplier", source.supplier, "tax_id")
			)
			self.assertEqual(item.recipient_branch_code, "00000")
			self.assertEqual(item.income_type, source.items[0].income_type)
			self.assertEqual(item.base_amount, 1000)
			self.assertEqual(item.tax_amount, 30)
			self.assertEqual(item.address_line1, "123 Paper Street")
			if doc.pnd_type == "PND 3":
				self.assertEqual(item.recipient_first_name, "Aaron")
				self.assertEqual(item.recipient_last_name, "Grandy")

		def test_validate_required_tax_data(self) -> None:
			doc = self.get_base_doc()
			doc.company_tax_id = "1234567890123"
			doc.company_branch_code = "00000"
			doc.set(
				"items",
				[
					{
						"recipient_tax_id": "1234567890123",
						"recipient_branch_code": "00000",
						"base_amount": 1000,
						"tax_rate": 3,
						"tax_amount": 30,
					}
				],
			)

			with self.subTest("valid tax data"):
				doc.validate_required_tax_data()

			with self.subTest("missing items"):
				doc.set("items", [])
				with self.assertRaisesRegex(frappe.ValidationError, "At least one"):
					doc.validate_required_tax_data()

			with self.subTest("invalid amounts"):
				doc.set(
					"items",
					[
						{
							"recipient_tax_id": "1234567890123",
							"recipient_branch_code": "00000",
							"base_amount": 0,
							"tax_rate": 3,
							"tax_amount": 30,
						}
					],
				)
				with self.assertRaisesRegex(frappe.ValidationError, "must be greater than zero"):
					doc.validate_required_tax_data()

			with self.subTest("invalid rate"):
				doc.items[0].base_amount = 1000
				doc.items[0].tax_rate = 101
				with self.assertRaisesRegex(frappe.ValidationError, "no greater than 100"):
					doc.validate_required_tax_data()

		def test_validate_sources(self) -> None:
			source = self.create_source(submit=True)
			doc = self.get_filing_for_source(source)

			with self.subTest("submitted source"):
				doc.validate_sources()

			with self.subTest("unsubmitted source"):
				draft_source = self.create_source()
				draft_doc = self.get_filing_for_source(draft_source)
				with self.assertRaisesRegex(frappe.ValidationError, "must be submitted"):
					draft_doc.validate_sources()

			with self.subTest("wrong PND mapping"):
				wrong_source = self.create_source(submit=True, opposite_pnd=True)
				wrong_doc = self.get_filing_for_source(wrong_source)
				with self.assertRaisesRegex(frappe.ValidationError, "Income Type"):
					wrong_doc.validate_sources()

		def test_validate_duplicate_sources(self) -> None:
			doc = self.get_base_doc()
			doc.set(
				"items",
				[
					{"withholding_tax_entry_item": "PWHT-ITEM-1"},
					{"withholding_tax_entry_item": "PWHT-ITEM-1"},
				],
			)

			with self.subTest("duplicate source in the current filing"):
				with self.assertRaisesRegex(frappe.ValidationError, "cannot be included more than once"):
					doc.validate_duplicate_sources()

			with self.subTest("unique source not included in another filing"):
				doc.set("items", [{"withholding_tax_entry_item": "PWHT-ITEM-2"}])
				doc.validate_duplicate_sources()

			with self.subTest("source already included in a submitted filing"):
				frappe.get_doc(
					{
						"doctype": doc.item_doctype,
						"parent": "PND-DUPLICATE",
						"parenttype": doc.doctype,
						"parentfield": "items",
						"docstatus": 1,
						"withholding_tax_entry_item": "PWHT-ITEM-2",
					}
				).db_insert()
				with self.assertRaisesRegex(frappe.ValidationError, "already filed"):
					doc.validate_duplicate_sources()

		def test_validate_linked_address(self) -> None:
			address = self.create_company_address()
			doc = self.get_base_doc()

			with self.subTest("linked address"):
				doc.validate_linked_address("Company", "Dunder Mifflin", address.name)

			with self.subTest("unlinked address"):
				with self.assertRaisesRegex(frappe.ValidationError, "is not linked"):
					doc.validate_linked_address(
						"Company", "Dunder Mifflin", "Hammermill Paper Company-Billing"
					)
