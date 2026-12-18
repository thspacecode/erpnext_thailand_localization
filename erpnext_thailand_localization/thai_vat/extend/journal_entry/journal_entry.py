from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_vat.service import (
	journal_entry,
	pp30_adjustment_accounting,
	pp30_payment,
	purchase_vat_allocation,
)


class JournalEntryVATMixin(DocumentMixin):
	def validate(self):
		super().validate()
		pp30_payment.validate_payment(self)

	def before_submit(self):
		super().before_submit()
		pp30_payment.validate_payment(self)

	def before_cancel(self):
		super().before_cancel()
		journal_entry.before_cancel(self)
		pp30_adjustment_accounting.before_cancel_journal_entry(self)
		pp30_payment.before_cancel_payment(self)
		purchase_vat_allocation.before_cancel_journal_entry(self)

	def on_trash(self):
		super().on_trash()
		pp30_payment.on_trash_payment(self)
