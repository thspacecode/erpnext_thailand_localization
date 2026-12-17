from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.service.address import sync_detailed_thai_address
from erpnext_thailand_localization.thai_wht.address import validate_address


class AddressMixin(DocumentMixin):
	def before_validate(self):
		super().before_validate()
		sync_detailed_thai_address(self)

	def validate(self):
		super().validate()
		validate_address(self)
