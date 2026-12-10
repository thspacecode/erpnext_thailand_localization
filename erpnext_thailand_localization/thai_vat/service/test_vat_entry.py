from unittest import TestCase
from unittest.mock import patch

import frappe

from erpnext_thailand_localization.tests.factories import SalesInvoiceFactory, SalesVATEntryFactory
from erpnext_thailand_localization.thai_vat.service.vat_entry import (
	cancel_entries,
	create_entries,
	group_rows,
	validate_source_rows,
)


class TestVATEntryService(TestCase):
	def row(self, identity="a", **values):
		"""Build explicit source data without linked master setup."""
		return dict(
			field_name="items",
			row_name=identity,
			vat_category="Taxable",
			rate=7,
			tax_base=100,
			tax_amount=7,
			**values,
		)

	def test_group_rows(self):
		"""Group by category and rate; preserve signed actual VAT amounts."""
		rows = [self.row(), self.row("b")]
		rows.append(dict(self.row("c"), vat_category="Zero Rated", tax_amount=0, rate=0))
		rows.append(dict(self.row("d"), vat_category="Exempt", tax_amount=0, rate=0))
		rows.append(dict(self.row("e"), rate=6.99, tax_base=-100, tax_amount=-6.99))
		groups = group_rows(rows)
		self.assertEqual(len(groups), 4)
		self.assertEqual(groups[0].tax_base, 200)
		self.assertEqual(groups[0].tax_amount, 14)
		self.assertEqual(str(groups[-1].tax_amount), "-6.99")
		with self.assertRaisesRegex(frappe.ValidationError, "field name and row name"):
			group_rows([self.row(), self.row()])
		# Act and assert: Equal row names in different source tables are distinct.
		groups = group_rows([self.row(), dict(self.row(), field_name="taxes")])
		self.assertEqual(groups[0].tax_base, 200)
		with self.assertRaisesRegex(frappe.ValidationError, "field name and row name"):
			group_rows([dict(self.row(), field_name="")])
		with self.assertRaisesRegex(frappe.ValidationError, "field name and row name"):
			group_rows([dict(self.row(), row_name="")])
		with self.assertRaisesRegex(frappe.ValidationError, "explicit VAT category"):
			group_rows([dict(self.row(), vat_category=None, tax_amount=0)])

	def test_validate_source_rows(self):
		"""Reject fields and child rows that do not belong to the source table."""
		# Arrange: Use real Sales Invoice metadata and a factory-built child row.
		source = SalesInvoiceFactory.build(items=[{"name": "a", "item_code": "WAREHOUSE-RENT"}])
		# Act and assert: Only a row in a real child-table field can be referenced.
		validate_source_rows(source, [self.row()])
		with self.assertRaisesRegex(frappe.ValidationError, "belong to the selected source table"):
			validate_source_rows(source, [self.row("other")])
		with self.assertRaisesRegex(frappe.ValidationError, "child table on the source document"):
			validate_source_rows(source, [dict(self.row(), field_name="customer")])
		with self.assertRaisesRegex(frappe.ValidationError, "child table on the source document"):
			validate_source_rows(source, [dict(self.row(), field_name="unknown_table")])

	def test_create_entries(self):
		"""Retries return the reviewed entry without writing defaults over it."""
		source = SalesInvoiceFactory.build(
			name="INV-1",
			docstatus=1,
			items=[{"name": name, "item_code": "WAREHOUSE-RENT"} for name in ("a", "b", "c", "d")],
		)
		reviewed = SalesVATEntryFactory.build(name="VAT-1", docstatus=1, tax_invoice_number="CHECKED")
		with (
			patch("frappe.get_cached_doc", return_value=frappe._dict(default_currency="THB")),
			patch("frappe.db.get_value", return_value="VAT-1"),
			patch("frappe.get_doc", side_effect=[source, reviewed]) as get_doc,
			patch.object(source, "check_permission") as check_permission,
			patch("frappe.new_doc") as new_doc,
		):
			self.assertEqual(
				create_entries(
					source.doctype,
					source.name,
					[self.row()],
					direction="Sales",
					party=source.customer,
					tax_invoice_number="INV-1",
				),
				[reviewed],
			)
			get_doc.assert_any_call("Sales Invoice", "INV-1", for_update=True)
			check_permission.assert_called_once_with("read")
			new_doc.assert_not_called()
			self.assertEqual(reviewed.tax_invoice_number, "CHECKED")

	def test_create_entries_existing_draft(self):
		"""Submit an existing generated draft on retry without overwriting its details."""
		source = SalesInvoiceFactory.build(name="INV-1", docstatus=1, items=[dict(name="a")])
		entry = SalesVATEntryFactory.build(name="VAT-1", tax_invoice_number="CHECKED")
		with (
			patch("frappe.get_cached_doc", return_value=frappe._dict(default_currency="THB")),
			patch("frappe.db.get_value", return_value=entry.name),
			patch("frappe.get_doc", side_effect=[source, entry]),
			patch.object(source, "check_permission"),
			patch.object(entry, "submit") as submit,
			patch("frappe.new_doc") as new_doc,
		):
			# Act and assert: Reuse the draft and let normal submission validate it.
			self.assertEqual(
				create_entries(
					source.doctype, source.name, [self.row()], direction="Sales", party=source.customer
				),
				[entry],
			)
			submit.assert_called_once()
			new_doc.assert_not_called()
			self.assertEqual(entry.tax_invoice_number, "CHECKED")

	def test_create_entries_unsubmitted_source(self):
		"""Check the freshly loaded source status before creating any VAT entry."""
		source = SalesInvoiceFactory.build(name="INV-1")
		with (
			patch("frappe.get_doc", return_value=source) as get_doc,
			patch("frappe.new_doc") as new_doc,
		):
			with self.assertRaisesRegex(frappe.ValidationError, "VAT source must be submitted"):
				create_entries(
					"Sales Invoice", "INV-1", [self.row()], direction="Sales", party=source.customer
				)
			get_doc.assert_called_once_with("Sales Invoice", "INV-1", for_update=True)
			new_doc.assert_not_called()

	def test_create_entries_mixed_categories(self):
		"""Create one parent with grouped rows; mock persistence, not row grouping."""
		source = SalesInvoiceFactory.build(
			name="INV-1",
			docstatus=1,
			items=[{"name": name, "item_code": "WAREHOUSE-RENT"} for name in ("a", "b", "c", "d")],
		)
		entry = SalesVATEntryFactory.build(voucher_no=source.name)
		frappe.get_doc(doctype="VAT Entry Detail")
		rows = [
			self.row(),
			self.row("b"),
			dict(self.row("c"), vat_category="Zero Rated", rate=0, tax_amount=0),
			dict(self.row("d"), vat_category="Exempt", rate=0, tax_amount=0),
		]
		with (
			patch("frappe.get_cached_doc", return_value=frappe._dict(default_currency="THB")),
			patch("frappe.db.get_value", return_value=None),
			patch("frappe.get_doc", return_value=source),
			patch.object(source, "check_permission"),
			patch("frappe.new_doc", return_value=entry),
			patch.object(entry, "insert") as insert,
			patch.object(entry, "submit") as submit,
		):
			self.assertEqual(
				create_entries(
					source.doctype,
					source.name,
					rows,
					direction="Sales",
					party=source.customer,
					tax_invoice_number="INV-1",
				),
				[entry],
			)
			insert.assert_called_once()
			submit.assert_called_once()
			self.assertEqual(len(entry.vat_details), 3)
			self.assertEqual(entry.vat_details[0].tax_base, 200)
			self.assertEqual(entry.vat_details[0].tax_amount, 14)
			self.assertEqual(entry.auto_generated, 1)
			self.assertEqual(entry.party, source.customer)
			self.assertEqual(entry.tax_invoice_number, "INV-1")

	def test_create_entries_amendment(self):
		"""Link a new generated entry to the latest cancelled entry for its source."""
		source = SalesInvoiceFactory.build(
			name="INV-1",
			docstatus=1,
			items=[{"name": name, "item_code": "WAREHOUSE-RENT"} for name in ("a", "b", "c", "d")],
		)
		entry = SalesVATEntryFactory.build(voucher_no=source.name)
		frappe.get_doc(doctype="VAT Entry Detail")
		with (
			patch("frappe.get_cached_doc", return_value=frappe._dict(default_currency="THB")),
			patch("frappe.db.get_value", side_effect=[None, "OLD"]) as lookup,
			patch("frappe.get_doc", return_value=source),
			patch.object(source, "check_permission"),
			patch("frappe.new_doc", return_value=entry),
			patch.object(entry, "insert"),
			patch.object(entry, "submit") as submit,
		):
			self.assertEqual(
				create_entries(
					source.doctype,
					source.name,
					[self.row()],
					direction="Sales",
					party=source.customer,
					tax_invoice_number="INV-1",
				),
				[entry],
			)
			submit.assert_called_once()
			self.assertEqual(entry.amended_from, "OLD")
			self.assertEqual(
				lookup.call_args_list[0].args[1],
				{"voucher_type": "Sales Invoice", "voucher_no": "INV-1", "docstatus": ["!=", 2]},
			)
			self.assertEqual(lookup.call_args_list[1].args[1]["docstatus"], 2)

	def test_cancel_entries(self):
		"""A PP30 failure must stop all changes, including draft tombstones."""
		# Arrange: Real documents model a draft and a submitted register entry.
		source = SalesInvoiceFactory.build(name="INV-1", docstatus=1)
		first = SalesVATEntryFactory.build(name="VAT-1", docstatus=0)
		second = SalesVATEntryFactory.build(name="VAT-2", docstatus=1)
		with (
			patch(
				"erpnext_thailand_localization.thai_vat.service.vat_entry.find_entries",
				return_value=[first, second],
			),
			patch.object(first, "before_cancel"),
			patch.object(
				second, "before_cancel", side_effect=frappe.ValidationError("Cancel the submitted PP30")
			) as before_cancel,
			patch.object(first, "db_set") as set_status,
			patch.object(second, "cancel") as cancel,
		):
			# Act and assert: An explicit PP30 failure stops every persistence call.
			with self.assertRaisesRegex(frappe.ValidationError, "submitted PP30"):
				cancel_entries(source)
			set_status.assert_not_called()
			cancel.assert_not_called()
			before_cancel.side_effect = None
			cancel_entries(source)
			set_status.assert_called_once_with("docstatus", 2, update_modified=True)
			cancel.assert_called_once()
