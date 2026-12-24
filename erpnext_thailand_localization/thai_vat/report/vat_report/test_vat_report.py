from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.thai_vat.report.vat_report.vat_report import execute, validate_filters


class TestVATReport(TestCase):
	def setUp(self):
		"""Set the report period without running app bootstrap hooks."""
		self.filters = frappe._dict(
			company="Dunder Mifflin", vat_type="Purchase", from_date="2026-01-01", to_date="2026-01-31"
		)

	def tearDown(self):
		"""Remove report-only records created in each test transaction."""
		frappe.db.rollback()

	def make_entry(self, name, **overrides):
		"""Insert a report snapshot; this bypasses source posting, not report selection."""
		values = dict(
			doctype="Purchase VAT Entry",
			name=name,
			company=self.filters.company,
			docstatus=1,
			posting_date="2026-02-15",
			tax_invoice_date="2026-01-15",
			tax_invoice_number=name,
			party_name="Supplier Snapshot",
			tax_id="1234567890123",
			branch_code="00000",
			tax_base=100,
			tax_amount=7,
			company_currency="THB",
		)
		values.update(overrides)
		doc = frappe.get_doc(values)
		doc.db_insert()
		if not doc.vat_details:
			doc.append(
				"vat_details",
				dict(vat_category="Taxable", tax_base=doc.tax_base, tax_rate=7, tax_amount=doc.tax_amount),
			)
		for row in doc.vat_details:
			row.db_insert()
		return doc

	def test_validate_filters(self):
		"""Accept a valid period and reject reversed dates and unsafe VAT types."""
		# Arrange, act and assert: Validate baseline before changing each condition.
		validate_filters(self.filters)
		self.filters.to_date = "2025-12-31"
		with self.assertRaisesRegex(frappe.ValidationError, "From Date must not be after"):
			validate_filters(self.filters)
		self.filters.to_date = "2026-01-31"
		self.filters.vat_type = "Journal"
		with self.assertRaisesRegex(frappe.ValidationError, "VAT Type must be Purchase or Sales"):
			validate_filters(self.filters)

	def test_execute(self):
		"""Select submitted snapshots by tax invoice date, preserve credits and separate directions."""
		# Arrange: Tax invoice date, not posting date, controls the purchase period.
		self.make_entry("VAT-REPORT-TEST-A")
		self.make_entry("VAT-REPORT-TEST-B", tax_base=-20, tax_amount=-1.4, branch_code="00001")
		self.make_entry("VAT-REPORT-TEST-DRAFT", docstatus=0)
		self.make_entry("VAT-REPORT-TEST-CANCELLED", docstatus=2)
		self.make_entry("VAT-REPORT-TEST-OUTSIDE", tax_invoice_date="2026-02-01")
		self.make_entry("VAT-REPORT-TEST-OTHER", company="Other Company")
		self.make_entry("VAT-REPORT-TEST-SALES", doctype="Sales VAT Entry", report_date="2026-01-15")
		# Mock only Company lookup; execute the real permission-aware database query.
		company = frappe._dict(
			name=self.filters.company,
			company_name=self.filters.company,
			default_currency="THB",
			tax_id="1234567890123",
			check_permission=lambda *args: None,
		)
		with patch("frappe.get_doc", return_value=company):
			columns, rows, _, _, _ = execute(self.filters)
			# Assert: Drafts, cancellations, other periods and companies do not leak in.
			self.assertEqual([row.name for row in rows], ["VAT-REPORT-TEST-A", "VAT-REPORT-TEST-B"])
			self.assertAlmostEqual(sum(row.tax_base for row in rows), 80)
			self.assertAlmostEqual(sum(row.tax_amount for row in rows), 5.6)
			self.assertEqual(rows[0].head_office, "✓")
			self.assertEqual(rows[1].branch, "00001")
			self.assertEqual(rows[0].party_name, "Supplier Snapshot")
			self.assertEqual(columns[3]["label"], "Supplier")
			self.filters.vat_type = "Sales"
			columns, rows, _, _, _ = execute(self.filters)
			self.assertEqual([row.name for row in rows], ["VAT-REPORT-TEST-SALES"])
			self.assertEqual(columns[3]["label"], "Customer")

	def test_execute_address(self):
		"""Limit rows to one company establishment and reject an unrelated address."""
		# Arrange: Insert snapshots at two establishments without posting sources.
		self.make_entry("VAT-REPORT-TEST-BRANCH", company_tax_address="Report Branch")
		self.make_entry("VAT-REPORT-TEST-HQ", company_tax_address="Report HQ")
		self.filters.company_tax_address = "Report Branch"
		company = frappe._dict(
			name=self.filters.company,
			company_name=self.filters.company,
			default_currency="THB",
			tax_id="1234567890123",
			check_permission=lambda *args: None,
		)
		address = frappe._dict(
			name="Report Branch",
			address_title="Branch",
			custom_branch_code="00001",
			links=[frappe._dict(link_doctype="Company", link_name=self.filters.company)],
			check_permission=lambda *args: None,
		)
		# Act and assert: Use the actual query, but mock master document lookups.
		with patch("frappe.get_doc", side_effect=[company, address]):
			_, rows, _, _, summary = execute(self.filters)
		self.assertEqual([row.name for row in rows], ["VAT-REPORT-TEST-BRANCH"])
		self.assertEqual(summary[3]["value"], "00001")
		address.links[0].link_name = "Other Company"
		with patch("frappe.get_doc", side_effect=[company, address]):
			with self.assertRaisesRegex(frappe.ValidationError, "must belong to the selected Company"):
				execute(self.filters)

	def test_execute_categories(self):
		"""Split mixed-category bases and signed credits without multiplying parent totals."""
		# Arrange: One mixed invoice and one credit, with two regular detail rows.
		self.make_entry(
			"VAT-REPORT-MIXED",
			tax_base=180,
			vat_details=[
				dict(vat_category="Taxable", tax_base=60, tax_amount=4.2),
				dict(vat_category="Taxable", tax_base=40, tax_amount=2.8),
				dict(vat_category="Zero Rated", tax_base=50, tax_amount=0),
				dict(vat_category="Exempt", tax_base=30, tax_amount=0),
			],
		)
		self.make_entry("VAT-REPORT-CREDIT", tax_base=-20, tax_amount=-1.4)
		company = frappe._dict(
			name=self.filters.company,
			company_name=self.filters.company,
			default_currency="THB",
			tax_id="1234567890123",
			check_permission=lambda *args: None,
		)
		# Act: Run the real parent and child queries; mock only Company lookup.
		with patch("frappe.get_doc", return_value=company):
			_, rows, _, _, summary = execute(self.filters)
		# Assert: Category bases reconcile to each parent; credits retain their sign.
		self.assertEqual(len(rows), 2)
		mixed = next(row for row in rows if row.name == "VAT-REPORT-MIXED")
		self.assertEqual((mixed.vat_regular, mixed.vat_zero, mixed.vat_exempt), (100, 50, 30))
		credit = next(row for row in rows if row.name == "VAT-REPORT-CREDIT")
		self.assertEqual((credit.vat_regular, credit.vat_zero, credit.vat_exempt), (-20, 0, 0))
		for row in rows:
			self.assertEqual(row.tax_base, row.vat_regular + row.vat_zero + row.vat_exempt)
		self.assertEqual(summary[-2]["label"], "VAT Base")
		self.assertEqual(summary[-2]["value"], 160)
		self.assertAlmostEqual(summary[-1]["value"], 5.6)

	def test_execute_pp30(self):
		"""Use only the saved PP30 selection and its period, company and establishment."""
		# Arrange: Both entries match the period; only one belongs to this filing.
		self.make_entry("VAT-REPORT-SELECTED", company_tax_address="Report Branch")
		self.make_entry("VAT-REPORT-UNSELECTED", company_tax_address="Report Branch")
		filing = frappe.get_doc(
			doctype="PP30 Filing",
			company=self.filters.company,
			company_tax_address="Report Branch",
			tax_year="2569",
			tax_month="01",
			purchase_entries=[dict(vat_entry="VAT-REPORT-SELECTED")],
		)
		company = frappe._dict(
			name=self.filters.company,
			company_name=self.filters.company,
			default_currency="THB",
			tax_id="1234567890123",
			check_permission=lambda *args: None,
		)
		address = frappe._dict(
			name="Report Branch",
			address_title="Branch",
			custom_branch_code="00001",
			links=[frappe._dict(link_doctype="Company", link_name=self.filters.company)],
			check_permission=lambda *args: None,
		)
		self.filters.update(pp30_filing="PP30-TEST", company="Other", from_date="2025-01-01")
		# Act: Mock master reads and PP30 permission only; run the real selection query.
		with (
			patch.object(filing, "check_permission"),
			patch("frappe.get_doc", side_effect=[filing, company, address]),
		):
			_, rows, _, _, _ = execute(self.filters)
		self.assertEqual([row.name for row in rows], ["VAT-REPORT-SELECTED"])
		# Assert: An empty selection must not fall back to all matching entries.
		filing.set("purchase_entries", [])
		with (
			patch.object(filing, "check_permission"),
			patch("frappe.get_doc", side_effect=[filing, company, address]),
		):
			_, rows, _, _, _ = execute(self.filters)
		self.assertEqual(rows, [])
		# Assert: Deny access to the filing before reading its selection.
		with (
			patch("frappe.get_doc", return_value=filing),
			patch.object(
				filing, "check_permission", side_effect=frappe.PermissionError("PP30 access denied")
			),
		):
			with self.assertRaisesRegex(frappe.PermissionError, "PP30 access denied"):
				execute(self.filters)

	def test_execute_permissions(self):
		"""Deny report access to a user without VAT entry read permission."""
		# Arrange: Guest has no VAT entry read permission.
		user = frappe.session.user
		try:
			frappe.set_user("Guest")
			# Act and assert: Fail before fetching any company or entry data.
			with self.assertRaisesRegex(frappe.PermissionError, "not permitted"):
				execute(self.filters)
		finally:
			frappe.set_user(user)
