import frappe
from frappe import _
from frappe.translate import print_language

from erpnext_thailand_localization.data.abc import BaseImporter, Report


class SetTaxAdjustmentReason(BaseImporter):
	def make(self) -> Report:
		with print_language("en"):
			reasons = [
				(_("Goods delivered exceed the agreed quantity."), "Debit Note"),
				(_("Services exceed the agreed scope."), "Debit Note"),
				(_("The original price was calculated too low."), "Debit Note"),
				(
					_("Price reduction for defective, damaged, short, or non-compliant goods or services."),
					"Credit Note",
				),
				(_("The original price was calculated too high."), "Credit Note"),
				(_("Goods returned or exchanged under the stated conditions."), "Credit Note"),
				(_("Compensation required by law."), "Credit Note"),
				(
					_("Refund of advances, deposits, or similar payments under a trade agreement."),
					"Credit Note",
				),
				(
					_(
						"Service contract cancelled because services were defective, non-compliant, or not provided."
					),
					"Credit Note",
				),
			]
		for reason, note_type in reasons:
			if frappe.db.exists("Tax Adjustment Reason", reason):
				self.record_change("skipped", "Tax Adjustment Reason", reason)
			else:
				self.insert_named_record(
					"Tax Adjustment Reason", dict(name=reason, reason=reason, note_type=note_type)
				)
		return self.report
