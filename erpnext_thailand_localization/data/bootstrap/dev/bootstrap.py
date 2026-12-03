from erpnext_thailand_localization.data.abc.helper.dev_bootstrap_marker import (
	bootstrap_dev_is_done,
	mark_bootstrap_dev_as_done,
)
from erpnext_thailand_localization.data.bootstrap.dev.setup_accounting import SetupAccountingDev
from erpnext_thailand_localization.data.bootstrap.dev.setup_master_data import SetupMasterDataDev
from erpnext_thailand_localization.data.bootstrap.dev.setup_site import SetupSiteDev
from erpnext_thailand_localization.data.bootstrap.dev.setup_transactions import SetupTransactionsDev


def execute():
	"""Initialize once. Reinstall the disposable site after a partial failure.

	The caller owns the final commit for records and the completion marker.
	"""
	report = {"created": {}, "updated": {}, "skipped": {}}
	if bootstrap_dev_is_done():
		return report

	for step in (SetupSiteDev(), SetupAccountingDev(), SetupMasterDataDev(), SetupTransactionsDev()):
		for action, changes in step.make().items():
			for doctype, names in changes.items():
				report[action].setdefault(doctype, []).extend(names)
	mark_bootstrap_dev_as_done()
	return report
