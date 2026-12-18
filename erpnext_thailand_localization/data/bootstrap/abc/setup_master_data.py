from abc import abstractmethod

from erpnext_thailand_localization.data.abc import BaseImporter


class SetupMasterData(BaseImporter):
	def make(self):
		self.make_customer()
		self.make_supplier()
		self.make_item()
		self.make_party_addresses()
		self.set_company_detailed_address()
		self.set_item_tax_exempt()
		return self.report

	@abstractmethod
	def make_customer(self):
		raise NotImplementedError

	@abstractmethod
	def make_supplier(self):
		raise NotImplementedError

	@abstractmethod
	def make_item(self):
		raise NotImplementedError

	@abstractmethod
	def make_party_addresses(self):
		raise NotImplementedError

	@abstractmethod
	def set_company_detailed_address(self):
		raise NotImplementedError
