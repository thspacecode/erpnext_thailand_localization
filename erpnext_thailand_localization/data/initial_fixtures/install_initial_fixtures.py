from erpnext_thailand_localization.data.initial_fixtures.set_tax_adjustment_reason import (
	SetTaxAdjustmentReason,
)
from erpnext_thailand_localization.data.initial_fixtures.set_withholding_tax import SetWithholdingTax


def execute():
	SetTaxAdjustmentReason().make()
	SetWithholdingTax().make()
	return
