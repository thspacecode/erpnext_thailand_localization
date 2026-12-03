from abc import abstractmethod

from erpnext_thailand_localization.data.bootstrap.abc.bootstrap_step import BootstrapStep


class SetupSite(BootstrapStep):
	def make(self):
		self.hotfix_standard_price()
		self.complete_setup_wizard()
		self.complete_module_onboarding()
		return self.report

	@abstractmethod
	def hotfix_standard_price(self):
		raise NotImplementedError

	@abstractmethod
	def complete_setup_wizard(self):
		raise NotImplementedError

	@abstractmethod
	def complete_module_onboarding(self):
		raise NotImplementedError
