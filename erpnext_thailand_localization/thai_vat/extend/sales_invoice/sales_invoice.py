from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_vat.service import invoice, vat_source


class SalesInvoiceVATMixin(DocumentMixin):
	def validate(self):
		super().validate()
		invoice.validate_undue_vat_items(self)

	def on_submit(self):
		super().on_submit()
		vat_source.on_submit(self)

	def before_cancel(self):
		super().before_cancel()
		vat_source.before_cancel(self)
