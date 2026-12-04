from erpnext_thailand_localization.data.abc import BaseImporter, Report


class SetWithholdingTax(BaseImporter):
	"""Set up initial data for ERPNext Thailand Localization DocTypes.

	Fixtures are intentionally not used because this data must remain dynamic and be
	maintained by the company's accounting team.
	"""

	def make(self) -> Report:
		self.make_from_csv(
			"Thai Withholding Tax Category", "Thai Withholding Tax Category.csv", mode="skip_existing"
		)
		self.make_from_csv(
			"Thai Withholding Tax Income Type", "Thai Withholding Tax Income Type.csv", mode="skip_existing"
		)
		return self.report
