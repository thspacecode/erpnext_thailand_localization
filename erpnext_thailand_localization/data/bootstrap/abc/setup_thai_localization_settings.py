from abc import abstractmethod

from erpnext_thailand_localization.data.abc import BaseImporter


class SetupThaiLocalizationSettings(BaseImporter):
	def make(self):
		self.set_thai_localization_settings()
		self.allow_undue_vat_on_item_group()
		return self.report

	@abstractmethod
	def set_thai_localization_settings(self):
		raise NotImplementedError

	@abstractmethod
	def allow_undue_vat_on_item_group(self):
		raise NotImplementedError
