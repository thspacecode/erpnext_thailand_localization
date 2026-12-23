from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_wht.service import pnd_adjustment_accounting, pnd_payment, pnd_status


class JournalEntryWHTMixin(DocumentMixin):
	def validate(self):
		super().validate()
		pnd_payment.validate_payment(self)

	def before_submit(self):
		super().before_submit()
		pnd_payment.validate_payment(self)

	def on_submit(self):
		super().on_submit()
		pnd_payment.update_payment_link(self)
		pnd_payment.update_payment_status(self)
		pnd_status.update_payment_status(self)

	def on_cancel(self):
		super().on_cancel()
		pnd_payment.update_payment_status(self)
		pnd_status.update_payment_status(self)

	def before_cancel(self):
		super().before_cancel()
		pnd_adjustment_accounting.before_cancel_journal_entry(self)
		pnd_payment.before_cancel_liability(self)
		pnd_payment.before_cancel_payment(self)

	def on_trash(self):
		super().on_trash()
		pnd_payment.on_trash_payment(self)
