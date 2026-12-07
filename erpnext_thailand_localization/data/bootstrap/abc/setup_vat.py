from abc import abstractmethod

from erpnext_thailand_localization.data.abc import BaseImporter


class SetupVAT(BaseImporter):
	def make(self):
		entries = self.make_vat_entries()
		self.make_pp30_filing(entries)
		return self.report

	@abstractmethod
	def make_vat_entries(self):
		raise NotImplementedError

	@abstractmethod
	def make_pp30_filing(self, entries):
		raise NotImplementedError
