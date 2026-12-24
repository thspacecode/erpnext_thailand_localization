from erpnext_thailand_localization.data.abc import BaseImporter, Report


class SetTaxAdjustmentReason(BaseImporter):
	def make(self) -> Report:
		self.make_from_csv("Tax Adjustment Reason", "tax_adjustment_reason.csv", mode="skip_existing")
		return self.report
