from erpnext_thailand_localization.data.initial_fixtures.install_initial_fixtures import execute


def after_install():
	from erpnext_thailand_localization.sidebar import setup_accounts_sidebar

	report = execute()
	setup_accounts_sidebar()
	return report
