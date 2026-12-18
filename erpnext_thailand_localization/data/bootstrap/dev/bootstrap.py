from erpnext_thailand_localization.data.abc.helper.dev_bootstrap_marker import (
	bootstrap_dev_is_done,
	mark_bootstrap_dev_as_done,
)
from erpnext_thailand_localization.data.abc.helper.report import merge_report
from erpnext_thailand_localization.data.bootstrap.dev.setup_accounting import SetupAccountingDev
from erpnext_thailand_localization.data.bootstrap.dev.setup_master_data import SetupMasterDataDev
from erpnext_thailand_localization.data.bootstrap.dev.setup_site import SetupSiteDev
from erpnext_thailand_localization.data.bootstrap.dev.setup_thai_localization_settings import (
	SetupThaiLocalizationSettingsDev,
)
from erpnext_thailand_localization.data.bootstrap.dev.setup_vat_transaction import SetupVatTransaction
from erpnext_thailand_localization.data.bootstrap.dev.setup_wht_transaction import SetupWhtTransaction


def execute():
	"""Initialize once. Reinstall the disposable site after a partial failure.

	The caller owns the final commit for records and the completion marker.
	"""
	report = {"created": {}, "updated": {}, "skipped": {}}
	if bootstrap_dev_is_done():
		return report

	report = merge_report(
		[
			SetupSiteDev().make(),
			SetupAccountingDev().make(),
			SetupMasterDataDev().make(),
			SetupThaiLocalizationSettingsDev().make(),
			SetupWhtTransaction().make(),
			SetupVatTransaction().make(),
		]
	)
	mark_bootstrap_dev_as_done()
	return report
