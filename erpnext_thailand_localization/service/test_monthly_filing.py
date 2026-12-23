import unittest
from unittest.mock import MagicMock

import frappe

from erpnext_thailand_localization.service.monthly_filing import (
	validate_filing_details,
	validate_filing_reference,
)


class TestMonthlyFiling(unittest.TestCase):
	def test_validate_filing_details(self):
		"""Allow the first saved reference but reject replacement and removal."""
		for doctype, field in (
			("PP30 Filing", "reference_no"),
			("PND3 Filing", "filing_reference"),
			("PND53 Filing", "filing_reference"),
		):
			with self.subTest(doctype=doctype):
				# Arrange: Mock only the saved snapshot; exercise the real validation rule.
				doc = frappe.get_doc({"doctype": doctype, field: "RD-001", "filing_type": "Regular Filing"})
				doc.get_doc_before_save = MagicMock(return_value=frappe._dict({field: None}))
				validate_filing_details(doc)
				doc.get_doc_before_save.return_value = frappe._dict({field: "RD-001"})
				validate_filing_details(doc)
				# Act and assert: Neither replacement nor clearing may lose the saved evidence.
				doc.set(field, "RD-002")
				with self.assertRaisesRegex(frappe.ValidationError, "can only be set once"):
					validate_filing_details(doc)
				doc.set(field, None)
				with self.assertRaisesRegex(frappe.ValidationError, "can only be set once"):
					validate_filing_details(doc)

	def test_validate_filing_reference(self):
		"""Reject missing RD evidence before the completion and payment services run."""
		for doctype, field in (
			("PP30 Filing", "reference_no"),
			("PND3 Filing", "filing_reference"),
			("PND53 Filing", "filing_reference"),
		):
			with self.subTest(doctype=doctype):
				# Arrange and assert: Whitespace is not a filing reference.
				doc = frappe._dict(doctype=doctype)
				with self.assertRaisesRegex(frappe.ValidationError, "Enter Filing Reference No"):
					validate_filing_reference(doc)
				doc[field] = " "
				with self.assertRaisesRegex(frappe.ValidationError, "Enter Filing Reference No"):
					validate_filing_reference(doc)
				doc[field] = "RD-001"
				validate_filing_reference(doc)

	def test_additional_filing_timeliness(self):
		"""Remove regular-only timeliness when a draft changes to Additional Filing."""
		doc = frappe.get_doc(
			{
				"doctype": "PND3 Filing",
				"filing_type": "Additional Filing",
				"filing_timeliness": "After Deadline",
			}
		)
		validate_filing_details(doc)
		self.assertIsNone(doc.filing_timeliness)
