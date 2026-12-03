from abc import abstractmethod

from erpnext_thailand_localization.data.bootstrap.abc.bootstrap_step import BootstrapStep


class SetupAccounting(BootstrapStep):
	def make(self):
		self.make_account()
		self.update_company()
		return self.report

	@abstractmethod
	def make_account(self):
		raise NotImplementedError

	@abstractmethod
	def update_company(self):
		raise NotImplementedError
