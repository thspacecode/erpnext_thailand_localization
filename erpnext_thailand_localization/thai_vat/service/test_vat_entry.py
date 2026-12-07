from unittest import TestCase
from unittest.mock import MagicMock, patch

import frappe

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
		# Arrange: Mock the source table without database or DocType metadata setup.
		source = MagicMock()
		source.meta.get_field.return_value = frappe._dict(fieldtype="Table")
		source.get.return_value = [frappe._dict(name="a")]
		# Act and assert: A valid reference passes, but another row cannot be used.
		validate_source_rows(source, [self.row()])
		with self.assertRaisesRegex(frappe.ValidationError, "belong to the selected source table"):
			validate_source_rows(source, [self.row("other")])
		source.meta.get_field.return_value = frappe._dict(fieldtype="Data")
		with self.assertRaisesRegex(frappe.ValidationError, "child table on the source document"):
			validate_source_rows(source, [self.row()])
		source.meta.get_field.return_value = None
		with self.assertRaisesRegex(frappe.ValidationError, "child table on the source document"):
			validate_source_rows(source, [self.row()])

	def test_create_entries(self):
		"""Retries return the reviewed entry without writing defaults over it."""
		source = MagicMock(doctype="Sales Invoice", company="Company", docstatus=1)
		source.name = "INV-1"
		source.meta.get_field.return_value = frappe._dict(fieldtype="Table")
		source.get.side_effect = lambda field: (
			"Customer" if field == "customer" else [frappe._dict(name=name) for name in ("a", "b", "c", "d")]
		)
		reviewed = MagicMock(tax_invoice_number="CHECKED")
		with (
			patch("frappe.get_cached_doc", return_value=frappe._dict(default_currency="THB")),
			patch("frappe.db.get_value", return_value="VAT-1"),
			patch("frappe.get_doc", side_effect=[source, reviewed]) as get_doc,
			patch("frappe.new_doc") as new_doc,
		):
			self.assertEqual(
				create_entries(
					source.doctype,
					source.name,
					[self.row()],
					direction="Sales",
					party="Customer",
					tax_invoice_number="INV-1",
				),
				[reviewed],
			)
			get_doc.assert_any_call("Sales Invoice", "INV-1", for_update=True)
			source.check_permission.assert_called_once_with("read")
			new_doc.assert_not_called()
			self.assertEqual(reviewed.tax_invoice_number, "CHECKED")

	def test_create_entries_unsubmitted_source(self):
		"""Check the freshly loaded source status before creating any VAT entry."""
		source = MagicMock(docstatus=0)
		with (
			patch("frappe.get_doc", return_value=source) as get_doc,
			patch("frappe.new_doc") as new_doc,
		):
			with self.assertRaisesRegex(frappe.ValidationError, "VAT source must be submitted"):
				create_entries("Sales Invoice", "INV-1", [self.row()], direction="Sales", party="Customer")
			get_doc.assert_called_once_with("Sales Invoice", "INV-1", for_update=True)
			new_doc.assert_not_called()

	def test_create_entries_mixed_categories(self):
		"""Create one parent with grouped rows; mock persistence, not row grouping."""
		source = MagicMock(doctype="Sales Invoice", company="Company", docstatus=1)
		source.name = "INV-1"
		source.meta.get_field.return_value = frappe._dict(fieldtype="Table")
		source.get.side_effect = lambda field: (
			"Customer" if field == "customer" else [frappe._dict(name=name) for name in ("a", "b", "c", "d")]
		)
		entry = frappe.get_doc(doctype="Sales VAT Entry")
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
			patch("frappe.new_doc", return_value=entry),
			patch.object(entry, "insert") as insert,
		):
			self.assertEqual(
				create_entries(
					source.doctype,
					source.name,
					rows,
					direction="Sales",
					party="Customer",
					tax_invoice_number="INV-1",
				),
				[entry],
			)
			insert.assert_called_once()
			self.assertEqual(len(entry.vat_details), 3)
			self.assertEqual(entry.vat_details[0].tax_base, 200)
			self.assertEqual(entry.vat_details[0].tax_amount, 14)
			self.assertEqual(entry.auto_generated, 1)
			self.assertEqual(entry.party, "Customer")
			self.assertEqual(entry.tax_invoice_number, "INV-1")

	def test_create_entries_amendment(self):
		"""Link a new generated entry to the latest cancelled entry for its source."""
		source = MagicMock(doctype="Sales Invoice", company="Company", docstatus=1)
		source.name = "INV-1"
		source.meta.get_field.return_value = frappe._dict(fieldtype="Table")
		source.get.side_effect = lambda field: (
			"Customer" if field == "customer" else [frappe._dict(name=name) for name in ("a", "b", "c", "d")]
		)
		entry = frappe.get_doc(doctype="Sales VAT Entry")
		frappe.get_doc(doctype="VAT Entry Detail")
		with (
			patch("frappe.get_cached_doc", return_value=frappe._dict(default_currency="THB")),
			patch("frappe.db.get_value", side_effect=[None, "OLD"]) as lookup,
			patch("frappe.get_doc", return_value=source),
			patch("frappe.new_doc", return_value=entry),
			patch.object(entry, "insert"),
		):
			self.assertEqual(
				create_entries(
					source.doctype,
					source.name,
					[self.row()],
					direction="Sales",
					party="Customer",
					tax_invoice_number="INV-1",
				),
				[entry],
			)
			self.assertEqual(entry.amended_from, "OLD")
			self.assertEqual(
				lookup.call_args_list[0].args[1],
				{"voucher_type": "Sales Invoice", "voucher_no": "INV-1", "docstatus": ["!=", 2]},
			)
			self.assertEqual(lookup.call_args_list[1].args[1]["docstatus"], 2)

	def test_cancel_entries(self):
		"""A PP30 failure must stop all changes, including draft tombstones."""
		first, second = MagicMock(docstatus=0), MagicMock(docstatus=1)
		second.before_cancel.side_effect = frappe.ValidationError("Cancel the submitted PP30")
		with patch(
			"erpnext_thailand_localization.thai_vat.service.vat_entry.find_entries",
			return_value=[first, second],
		):
			with self.assertRaisesRegex(frappe.ValidationError, "submitted PP30"):
				cancel_entries(MagicMock())
			first.db_set.assert_not_called()
			second.cancel.assert_not_called()
			second.before_cancel.side_effect = None
			cancel_entries(MagicMock())
			first.db_set.assert_called_once_with("docstatus", 2, update_modified=True)
			second.cancel.assert_called_once()
