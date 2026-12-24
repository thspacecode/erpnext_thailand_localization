from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_vat.service import invoice, tax_adjustment, vat_source


class SalesInvoiceVATMixin(DocumentMixin):
	def before_validate(self):
		super().before_validate()
		tax_adjustment.set_adjustment_flags(self)

	def validate(self):
		super().validate()
		invoice.validate_undue_vat_items(self)
		tax_adjustment.validate_adjustment(self)

	def on_submit(self):
		super().on_submit()
		vat_source.on_submit(self)

	def before_cancel(self):
		super().before_cancel()
		vat_source.before_cancel(self)
