from pathlib import Path

from erpnext_thailand_localization.data.abc import BaseImporter, Report


class SetWithholdingTax(BaseImporter):
	"""Set up initial data for ERPNext Thailand Localization DocTypes.

	Fixtures are intentionally not used because this data must remain dynamic and be
	maintained by the company's accounting team.
	"""

	data_csv_path = Path(__file__).parent / "assets"

	def make(self) -> Report:
		self.csv_loader("Thai Withholding Tax Category", mode="skip_existing")
		self.csv_loader("Thai Withholding Tax Income Type", mode="skip_existing")
		return self.report
