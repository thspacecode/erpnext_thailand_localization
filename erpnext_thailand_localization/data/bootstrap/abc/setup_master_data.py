from abc import abstractmethod

from erpnext_thailand_localization.data.abc import BaseImporter


class SetupMasterData(BaseImporter):
	def make(self):
		self.make_customer()
		self.make_supplier()
		self.set_thai_localization_settings()
		self.make_item()
		self.make_party_addresses()
		return self.report

	@abstractmethod
	def make_customer(self):
		raise NotImplementedError

	@abstractmethod
	def make_supplier(self):
		raise NotImplementedError

	@abstractmethod
	def set_thai_localization_settings(self):
		raise NotImplementedError

	@abstractmethod
	def make_item(self):
		raise NotImplementedError

	@abstractmethod
	def make_party_addresses(self):
		raise NotImplementedError
