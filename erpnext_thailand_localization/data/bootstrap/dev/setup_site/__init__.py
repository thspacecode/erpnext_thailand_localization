import frappe
from frappe.utils import now_datetime

from erpnext_thailand_localization.data.bootstrap.abc.setup_site import SetupSite


class SetupSiteDev(SetupSite):
	def hotfix_standard_price(self) -> None:
		"""Pre-seed ERPNext defaults required before its setup wizard runs."""
		self.make_from_csv("Price List", "Price List.csv", mode="upsert")

	def complete_setup_wizard(self) -> None:
		from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

		current_year = now_datetime().year
		setup_complete(
			{
				"currency": "THB",
				"country": "Thailand",
				"timezone": "Asia/Bangkok",
				"language": "English",
				"company_name": "Dunder Mifflin",
				"company_abbr": "DM",
				"chart_of_accounts": "Standard",
				"fy_start_date": f"{current_year}-01-01",
				"fy_end_date": f"{current_year}-12-31",
				"setup_demo": 0,
			}
		)

	def complete_module_onboarding(self) -> None:
		for name in frappe.get_all(
			"Module Onboarding",
			filters={"is_complete": 0, "module": ["not in", ["ERPNext Thailand Localization", "Thai Setup"]]},
			pluck="name",
		):
			doc = frappe.get_doc("Module Onboarding", name)
			for step in doc.get_steps():
				step.db_set("is_complete", 1)
			doc.db_set("is_complete", 1)
