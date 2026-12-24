from frappe import _

from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.service.utils import validate_tax_id_checksum


class SupplierMixin(DocumentMixin):
	def validate(self):
		super().validate()
		if self.get("custom_thai_withholding_tax_category") and self.tax_id:
			validate_tax_id_checksum(self.tax_id, _("Tax ID"))
