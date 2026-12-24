from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch

import frappe


class TestPP30Filing(TestCase):
	@patch("frappe.get_cached_value", return_value="XX")
	def test_set_filing_title(self, get_cached_value):
		"""Include company, padded branch and tax period without changing the ID."""
		# Arrange: A draft uses a stable internal ID and a Buddhist Era tax year.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			name="random-id",
			company="Example",
			branch_no="0",
			tax_year=2569,
			tax_month="01",
			filing_type="Regular Filing",
			additional_filing_number=9,
		)
		# Act and assert: Regular filings always display zero.
		doc.set_filing_title()
		self.assertEqual(doc.filing_title, "PP30-XX00000-256901-0")
		get_cached_value.assert_called_with("Company", "Example", "abbr")
		self.assertEqual(doc.name, "random-id")
		# Act and assert: Editing the draft updates its title, not its ID.
		doc.filing_type = "Additional Filing"
		doc.additional_filing_number = 1
		doc.tax_month = "02"
		doc.branch_no = "12"
		doc.set_filing_title()
		self.assertEqual(doc.filing_title, "PP30-XX00012-256902-1")
		self.assertEqual(doc.name, "random-id")

	def test_validate_duplicate_filing(self):
		"""Scope the submission check by taxpayer, period, number and branch mode."""
		# Arrange: Mock persistence only; this does not test concurrent transactions.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			name="draft-id",
			company="Example",
			company_tax_address="Branch A",
			tax_year=2569,
			tax_month="01",
			additional_filing_number=0,
			combined_filing=0,
		)
		with patch("frappe.qb.from_") as query, patch("frappe.db.get_value", return_value=None) as exists:
			# Act and assert: A branch filing checks submitted records only.
			doc.validate_duplicate_filing()
			filters = exists.call_args.args[1]
			self.assertEqual(
				filters,
				dict(
					name=("!=", "draft-id"),
					docstatus=1,
					company="Example",
					company_tax_address="Branch A",
					tax_year=2569,
					tax_month="01",
					additional_filing_number=0,
					combined_filing=0,
				),
			)
			query.return_value.select.return_value.where.return_value.for_update.assert_called_once()
			# Combined filings check the company, regardless of address.
			doc.combined_filing = 1
			doc.validate_duplicate_filing()
			self.assertNotIn("company_tax_address", exists.call_args.args[1])
			self.assertEqual(exists.call_args.args[1]["combined_filing"], 1)
			exists.return_value = True
			with self.assertRaisesRegex(frappe.ValidationError, "submitted PP30 filing already exists"):
				doc.validate_duplicate_filing()

	def test_validate_filing_type(self):
		"""Require a positive additional number and clear it for regular filings."""
		# Arrange: Additional filings identify their sequence with a positive integer.
		doc = frappe.get_doc(
			doctype="PP30 Filing", filing_type="Additional Filing", additional_filing_number=2
		)
		# Act and assert: Accept the sequence, but reject zero and negative numbers.
		doc.validate_filing_type()
		self.assertEqual(doc.additional_filing_number, 2)
		for number in (None, 0, -1):
			with self.subTest(number=number):
				doc.additional_filing_number = number
				with self.assertRaisesRegex(frappe.ValidationError, "must be greater than zero"):
					doc.validate_filing_type()
		# Regular filings must not retain an old additional sequence.
		doc.filing_type = "Regular Filing"
		doc.additional_filing_number = 2
		doc.validate_filing_type()
		self.assertEqual(doc.additional_filing_number, 0)

	def test_calculate_amounts(self):
		"""Calculate normal-filing VAT and apply prior-period credit without a fixed tax rate."""
		# Arrange: Sales contain 200 zero-rated and 100 exempt; credit is 10.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			sales_amount=1000,
			zero_rated_sales=200,
			exempt_sales=100,
			output_vat=49,
			input_vat=20,
			carried_forward_credit=10,
		)
		# Act and assert: Taxable sales are 700; net payable is 49 - 20 - 10.
		doc.calculate_amounts()
		self.assertEqual(doc.taxable_sales, Decimal("700.00"))
		self.assertEqual(doc.vat_payable, Decimal("19.00"))
		self.assertEqual(doc.excess_vat, 0)
		doc.input_vat = 60
		doc.calculate_amounts()
		self.assertEqual(doc.excess_vat_before_credit, Decimal("11.00"))
		self.assertEqual(doc.excess_vat, Decimal("21.00"))
		self.assertEqual(doc.vat_payable, 0)

	def test_set_branch_totals(self):
		"""Replace stale manual rows with one calculated row and preserve its filed address."""
		from unittest.mock import patch

		# Arrange: A single establishment has calculated VAT and a detailed address.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			company_tax_address="Office",
			branch_no="00001",
			sales_amount=100,
			output_vat=7,
			input_vat=2,
			branches=[dict(branch_no="99999", sales_amount=999)],
		)
		address = frappe.get_doc(doctype="Address", pincode="10500", custom_detailed_thai_address="DTA-1")
		detailed = frappe.get_doc(
			doctype="Detailed Thai Address", house_number="001/2", subdistrict="สีลม", postal_code="10500"
		)
		with (
			patch("frappe.get_doc", side_effect=lambda dt, name: address if dt == "Address" else detailed),
			patch.object(type(address), "check_permission"),
			patch.object(type(detailed), "check_permission"),
		):
			# Act and assert: Rebuild instead of accepting manually supplied row totals.
			doc.calculate_amounts()
			doc.set_branch_totals()
			self.assertEqual(len(doc.branches), 1)
			row = doc.branches[0]
			self.assertEqual(row.company_tax_address, "Office")
			self.assertEqual(row.branch_no, "00001")
			self.assertEqual(row.sales_amount, Decimal("100.00"))
			self.assertEqual(row.output_vat, Decimal("7.00"))
			self.assertEqual(row.address_number, "001/2")
			snapshot = row.address_snapshot
			# Submitted snapshots must not follow later master address changes.
			doc.docstatus = 1
			detailed.house_number = "Changed"
			detailed.postal_code = "99999"
			doc.set_branch_totals()
			self.assertEqual(doc.branches[0].address_snapshot, snapshot)
			self.assertEqual(frappe.parse_json(doc.branches[0].address_snapshot).postal_code, "10500")

	def test_invalid_amounts(self):
		"""Reject non-finite signed totals and negative carried-forward credit."""
		# Arrange: Credit notes may make source totals negative, but not prior credit.
		doc = frappe.get_doc(doctype="PP30 Filing", sales_amount=-100, output_vat=-7)
		doc.calculate_amounts()
		self.assertEqual(doc.excess_vat, Decimal("7.00"))
		# Act and assert: Reject non-finite inputs rather than propagating them.
		for field in (
			"sales_amount",
			"zero_rated_sales",
			"exempt_sales",
			"output_vat",
			"purchase_amount",
			"input_vat",
		):
			for value in (float("nan"), float("inf"), float("-inf")):
				with self.subTest(field=field, value=value):
					before = doc.get(field)
					doc.set(field, value)
					with self.assertRaisesRegex(frappe.ValidationError, "finite numbers"):
						doc.calculate_amounts()
					doc.set(field, before)
		doc.carried_forward_credit = -1
		with self.assertRaisesRegex(frappe.ValidationError, "finite, non-negative"):
			doc.calculate_amounts()

	def test_calculate_taxable_sales(self):
		"""Preserve negative taxable, zero-rated and exempt credit-note bases."""
		# Arrange: Three credit-note categories reduce monthly sales by 600.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			sales_amount=-600,
			zero_rated_sales=-200,
			exempt_sales=-300,
			output_vat=-7,
		)
		# Act and assert: Only the taxable credit base contributes to box 4.
		doc.calculate_amounts()
		self.assertEqual(doc.sales_amount, Decimal("-600.00"))
		self.assertEqual(doc.zero_rated_sales, Decimal("-200.00"))
		self.assertEqual(doc.exempt_sales, Decimal("-300.00"))
		self.assertEqual(doc.taxable_sales, Decimal("-100.00"))
		self.assertEqual(doc.excess_vat, Decimal("7.00"))

	def test_validate_taxpayer(self):
		"""Require an explicit Buddhist Era year and numeric taxpayer identifiers."""
		# Arrange: Validate identifiers without creating Company master data.
		doc = frappe.get_doc(doctype="PP30 Filing", tax_id="0105551234567", tax_year=2569, branch_no="00000")
		doc.validate_taxpayer()
		# Act and assert: A Gregorian year must not be silently reinterpreted.
		doc.tax_year = 2026
		with self.assertRaisesRegex(frappe.ValidationError, "Buddhist Era"):
			doc.validate_taxpayer()

	def test_calculate_from_entries(self):
		"""Use submitted entry values, including credit notes, rather than manual totals."""
		from unittest.mock import patch

		doc = frappe.get_doc(
			doctype="PP30 Filing",
			company="Example",
			company_tax_address="Office",
			tax_id="0105551234567",
			branch_no="00000",
			tax_year=2569,
			tax_month="01",
			purchase_entries=[dict(vat_entry="P1")],
			sales_entries=[dict(vat_entry="S1"), dict(vat_entry="S2")],
		)

		def entry(doctype, name, **kwargs):
			"""Build source entries in memory; database lookup and permissions are mocked."""
			return frappe.get_doc(
				doctype=doctype,
				name=name,
				docstatus=1,
				company="Example",
				company_tax_address="Office",
				company_currency="THB",
				party_name="Invoice Party",
				tax_invoice_number=name,
				tax_invoice_date="2026-01-15",
				tax_id="0105557654321",
				branch_code="00000",
				posting_date="2026-01-15",
				report_date="2026-01-15",
				vat_details=[dict(vat_category="Taxable", tax_rate=7, **kwargs)],
			)

		purchase = entry("Purchase VAT Entry", "P1", tax_base=500, tax_amount=35)
		sale = entry("Sales VAT Entry", "S1", tax_base=1000, tax_amount=70)
		credit = entry("Sales VAT Entry", "S2", tax_base=-100, tax_amount=-7)
		sale.append("vat_details", dict(vat_category="Zero Rated", tax_rate=0, tax_base=200, tax_amount=0))
		sale.append("vat_details", dict(vat_category="Exempt", tax_rate=0, tax_base=100, tax_amount=0))
		entries = {"P1": purchase, "S1": sale, "S2": credit}
		# Act and assert: Run real selection validation and arithmetic with mocked source reads.
		with (
			patch("frappe.get_doc", side_effect=lambda dt, name, **kw: entries[name]),
			patch.object(type(purchase), "check_permission"),
			patch.object(type(sale), "check_permission"),
			patch.object(doc, "get_other_return", return_value=None),
			patch.object(doc, "set_branch_totals") as set_branch_totals,
		):
			doc.calculate_from_entries()
			self.assertEqual(doc.sales_amount, Decimal("1200.00"))
			self.assertEqual(doc.zero_rated_sales, Decimal("200.00"))
			self.assertEqual(doc.exempt_sales, Decimal("100.00"))
			self.assertEqual(doc.input_vat, Decimal("35.00"))
			self.assertEqual(doc.purchase_amount, Decimal("500.00"))
			self.assertEqual(doc.vat_payable, Decimal("28.00"))
			# Allocate each purchase separately: only 60% of 35 is claimable.
			doc.purchase_entries[0].allocation_percentage = 60
			doc.calculate_from_entries()
			self.assertEqual(doc.input_vat, Decimal("21.00"))
			self.assertEqual(doc.purchase_amount, Decimal("300.00"))
			self.assertEqual(doc.vat_payable, Decimal("42.00"))
			doc.purchase_entries[0].allocation_percentage = 0
			doc.calculate_from_entries()
			self.assertEqual(doc.input_vat, 0)
			self.assertEqual(doc.purchase_amount, 0)
			self.assertEqual(doc.vat_payable, Decimal("63.00"))
			self.assertEqual(set_branch_totals.call_args.args[0]["Office"].sales_amount, Decimal("1200.00"))
			# A 50% claim scales both the purchase base and VAT before save.
			purchase.vat_details[0].tax_base = 1800
			purchase.vat_details[0].tax_amount = 70
			doc.purchase_entries[0].allocation_percentage = 50
			doc.filing_type = "Regular Filing"
			with patch.object(doc, "check_permission"):
				doc.preview_entry_summary()
			self.assertEqual(doc.purchase_amount, Decimal("900.00"))
			self.assertEqual(doc.input_vat, Decimal("35.00"))
			self.assertEqual(doc.purchase_entries[0].claimable_vat, Decimal("35.00"))
			self.assertEqual(set_branch_totals.call_args.args[0]["Office"].purchase_amount, Decimal("900.00"))
			sale.company_tax_address = "Other Office"
			with self.assertRaisesRegex(frappe.ValidationError, "match the PP30 Company and establishment"):
				doc.calculate_from_entries()
			sale.company_tax_address = "Office"
			sale.company_currency = "USD"
			with self.assertRaisesRegex(frappe.ValidationError, "must use THB"):
				doc.calculate_from_entries()
			sale.company_currency = "THB"
			sale.docstatus = 0
			with self.assertRaisesRegex(frappe.ValidationError, "Only submitted VAT Entries"):
				doc.calculate_from_entries()
			sale.docstatus = 1
			sale.report_date = "2026-02-01"
			# Explicit selection can include entries outside the filing month.
			doc.calculate_from_entries()
			sale.report_date = "2026-01-15"
			doc.append("sales_entries", dict(vat_entry="S1"))
			with self.assertRaisesRegex(frappe.ValidationError, "only once"):
				doc.calculate_from_entries()

	def test_combined_entry_totals(self):
		"""Group two establishments by source address without double counting parent totals."""
		from unittest.mock import patch

		# Arrange: Two submitted sales entries use different approved establishments.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			company="Example",
			company_tax_address="Office",
			combined_filing=1,
			tax_year=2569,
			tax_month="01",
			sales_entries=[dict(vat_entry="S1"), dict(vat_entry="S2")],
		)
		entries = {
			name: frappe.get_doc(
				doctype="Sales VAT Entry",
				name=name,
				docstatus=1,
				company="Example",
				company_tax_address=address,
				company_currency="THB",
				posting_date="2026-01-15",
				report_date="2026-01-15",
				vat_details=[dict(tax_base=base, tax_amount=tax, vat_category="Taxable")],
			)
			for name, address, base, tax in [("S1", "Office", 100, 7), ("S2", "Branch", 200, 14)]
		}
		with (
			patch.object(doc, "validate_establishments", return_value=["Office", "Branch"]),
			patch("frappe.get_doc", side_effect=lambda dt, name, **kw: entries[name]),
			patch.object(type(entries["S1"]), "check_permission"),
			patch.object(type(entries["S1"]), "validate_report_details"),
			patch.object(doc, "get_other_return", return_value=None),
			patch.object(doc, "set_branch_totals") as branches,
		):
			# Act and assert: The parent reconciles to the two address groups.
			doc.calculate_from_entries()
			self.assertEqual(doc.sales_amount, Decimal("300.00"))
			self.assertEqual(doc.output_vat, Decimal("21.00"))
			groups = branches.call_args.args[0]
			self.assertEqual(groups["Office"].sales_amount, Decimal("100.00"))
			self.assertEqual(groups["Branch"].sales_amount, Decimal("200.00"))

	def test_validate_establishments(self):
		"""Require recorded approval and unique Company establishments for combined filing."""
		from unittest.mock import Mock, patch

		# Arrange: Approval covers the period and identifies the filing address.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			company="Example",
			company_tax_address="Office",
			combined_filing=1,
			tax_year=2569,
			tax_month="01",
			branches=[dict(company_tax_address="Office"), dict(company_tax_address="Branch")],
		)
		company = frappe._dict(
			custom_enable_combined_vat_filing=1,
			custom_combined_vat_approval_reference="APP-1",
			custom_combined_vat_approval_date="2025-01-01",
			custom_combined_vat_filing_address="Office",
			check_permission=Mock(),
		)
		addresses = {
			name: frappe._dict(
				disabled=0,
				custom_branch_code=code,
				links=[frappe._dict(link_doctype="Company", link_name="Example")],
				check_permission=Mock(),
			)
			for name, code in [("Office", "00000"), ("Branch", "00001")]
		}
		with patch(
			"frappe.get_doc", side_effect=lambda dt, name: company if dt == "Company" else addresses[name]
		):
			# Act and assert: Accept the baseline; reject approval and scope violations.
			self.assertEqual(doc.validate_establishments(), ["Office", "Branch"])
			self.assertEqual(doc.combined_approval_reference, "APP-1")
			company.custom_enable_combined_vat_filing = 0
			with self.assertRaisesRegex(frappe.ValidationError, "Record combined VAT filing approval"):
				doc.validate_establishments()
			company.custom_enable_combined_vat_filing = 1
			addresses["Branch"].custom_branch_code = "0"
			with self.assertRaisesRegex(frappe.ValidationError, "Branch Number must not repeat"):
				doc.validate_establishments()
			addresses["Branch"].custom_branch_code = "00001"
			doc.branches[1].company_tax_address = "Office"
			with self.assertRaisesRegex(frappe.ValidationError, "only once"):
				doc.validate_establishments()

	def test_get_other_return(self):
		"""Ignore the current return when checking submitted allocations."""
		from unittest.mock import patch

		doc = frappe.get_doc(doctype="PP30 Filing", name="PP30-1")
		# Arrange and assert: The current parent alone is not a conflicting return.
		with patch("frappe.get_all", return_value=["PP30-1"]), patch("frappe.db.exists") as exists:
			self.assertIsNone(doc.get_other_return("Purchase VAT Entry", "P1"))
			exists.assert_not_called()

	def test_get_vat_entries(self):
		"""Replace draft selection with permitted period entries not already filed."""
		from unittest.mock import patch

		doc = frappe.get_doc(
			doctype="PP30 Filing",
			company="Example",
			company_tax_address="Office",
			tax_year=2569,
			tax_month="01",
			filing_type="Regular Filing",
			purchase_entries=[dict(vat_entry="OLD")],
		)
		# Arrange: Mock source search and arithmetic to isolate the selection method.
		with (
			patch.object(doc, "check_permission"),
			patch.object(doc, "set_company_details"),
			patch.object(doc, "calculate_from_entries"),
			patch.object(doc, "get_other_return", side_effect=[None, "OTHER"]),
			patch("frappe.get_list", side_effect=[[frappe._dict(name="P1"), frappe._dict(name="P2")], []]),
		):
			doc.get_vat_entries()
			self.assertEqual([row.vat_entry for row in doc.purchase_entries], ["P1"])
			self.assertEqual(doc.sales_entries, [])
			doc.docstatus = 1
			with self.assertRaisesRegex(frappe.ValidationError, "only be loaded into a draft"):
				doc.get_vat_entries()

	def test_set_company_details(self):
		"""Capture taxpayer details on draft and submission; preserve submitted snapshots."""
		from unittest.mock import patch

		# Arrange: Mock master reads only; exercise the real snapshot method.
		doc = frappe.get_doc(doctype="PP30 Filing", company="Example", company_tax_address="Office")
		company = frappe.get_doc(
			doctype="Company", company_name="Original Company", tax_id="0105551234567", default_currency="THB"
		)
		address = frappe.get_doc(
			doctype="Address",
			custom_branch_code="00001",
			address_line1="Original Road",
			links=[dict(link_doctype="Company", link_name="Example")],
		)
		with (
			patch("frappe.get_doc", side_effect=lambda dt, name: company if dt == "Company" else address),
			patch.object(type(company), "check_permission"),
			patch.object(type(address), "check_permission"),
		):
			# Act and assert: Drafts refresh, including the final validation before submission.
			doc.set_company_details()
			self.assertEqual(doc.taxpayer_name, "Original Company")
			self.assertEqual(doc.tax_id, "0105551234567")
			self.assertEqual(doc.branch_no, "00001")
			self.assertEqual(doc.company_address_display, "Original Road")
			company.company_name = "Updated Company"
			doc.docstatus = 1
			with patch.object(doc, "get_doc_before_save", return_value=frappe._dict(docstatus=0)):
				doc.set_company_details()
			self.assertEqual(doc.taxpayer_name, "Updated Company")
			# Submitted reports keep the saved header without reading changed master records.
			company.company_name = "Later Company"
			address.address_line1 = "Later Road"
			with patch.object(doc, "get_doc_before_save", return_value=frappe._dict(docstatus=1)):
				doc.set_company_details()
			self.assertEqual(doc.taxpayer_name, "Updated Company")
			self.assertEqual(doc.company_address_display, "Original Road")

	def test_preview_entry_summary(self):
		"""Recalculate only editable regular filings without saving them."""
		from unittest.mock import patch

		# Arrange: Preview uses the same calculation as validation.
		doc = frappe.get_doc(doctype="PP30 Filing", filing_type="Regular Filing")
		with (
			patch.object(doc, "check_permission") as permission,
			patch.object(doc, "calculate_from_entries") as calculate,
			patch.object(doc, "save") as save,
		):
			# Act and assert: Drafts refresh, but submitted and additional filings do not.
			doc.preview_entry_summary()
			permission.assert_called_once_with("write")
			calculate.assert_called_once_with()
			save.assert_not_called()
			calculate.reset_mock()
			doc.docstatus = 1
			doc.preview_entry_summary()
			calculate.assert_not_called()
			doc.docstatus = 0
			doc.filing_type = "Additional Filing"
			doc.preview_entry_summary()
			calculate.assert_not_called()

	def test_set_purchase_allocation(self):
		"""Keep a user-edited claim amount and percentage linked on save."""
		from unittest.mock import patch

		# Arrange: The saved row claimed all 70 of input VAT.
		doc = frappe.get_doc(doctype="PP30 Filing")
		before = frappe._dict(
			purchase_entries=[frappe._dict(name="ROW", allocation_percentage=100, claimable_vat=70)]
		)
		row = frappe._dict(name="ROW", allocation_percentage=100, claimable_vat=21)
		entry = frappe._dict(vat_details=[frappe._dict(tax_amount=70)])
		with patch.object(doc, "get_doc_before_save", return_value=before):
			# Act and assert: Editing the amount derives 30%, not the old 100%.
			doc.set_purchase_allocation(row, entry)
			self.assertEqual(row.allocation_percentage, 30)
			self.assertEqual(row.claimable_vat, 21)
			# Editing the percentage recalculates the amount.
			row.allocation_percentage = 60
			row.claimable_vat = 70
			doc.set_purchase_allocation(row, entry)
			self.assertEqual(row.claimable_vat, 42)
			# Zero is a valid amount and means no claimable VAT.
			row.allocation_percentage = 100
			row.claimable_vat = 0
			doc.set_purchase_allocation(row, entry)
			self.assertEqual(row.allocation_percentage, 0)
			row.allocation_percentage = 100
			row.claimable_vat = 71
			with self.assertRaisesRegex(frappe.ValidationError, "between zero and the VAT Entry amount"):
				doc.set_purchase_allocation(row, entry)
