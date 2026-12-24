import frappe

from erpnext_thailand_localization.data.bootstrap.abc.setup_thai_localization_settings import (
	SetupThaiLocalizationSettings,
)


class SetupThaiLocalizationSettingsDev(SetupThaiLocalizationSettings):
	def set_thai_localization_settings(self) -> None:
		settings = frappe.get_doc("Thai Localization Settings")
		settings.revenue_department = "Revenue Department"
		settings.save()

	def allow_undue_vat_on_item_group(self):
		group = frappe.get_doc("Item Group", "Services")
		group.custom_allow_undue_sales_value_added_tax = "Allow"
		group.save()
