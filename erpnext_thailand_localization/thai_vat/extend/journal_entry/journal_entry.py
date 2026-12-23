from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_vat.service import (
	adjustment_reference,
	journal_entry,
	non_deductible_vat,
	pp30_adjustment_accounting,
	pp30_payment,
	pp30_status,
	purchase_vat_allocation,
)


class JournalEntryVATMixin(DocumentMixin):
	def validate(self):
		super().validate()
		non_deductible_vat.validate_journal(self)
		adjustment_reference.validate_reference(self)
		pp30_payment.validate_payment(self)

	def before_submit(self):
		super().before_submit()
		non_deductible_vat.validate_journal(self)
		adjustment_reference.validate_reference(self)
		pp30_payment.validate_payment(self)

	def on_submit(self):
		super().on_submit()
		pp30_payment.update_payment_link(self)
		pp30_status.update_payment_status(self)

	def on_cancel(self):
		super().on_cancel()
		non_deductible_vat.cancel_journal(self)
		purchase_vat_allocation.cancel_conversion(self)
		pp30_status.update_payment_status(self)

	def before_cancel(self):
		super().before_cancel()
		journal_entry.before_cancel(self)
		pp30_adjustment_accounting.before_cancel_journal_entry(self)
		pp30_payment.before_cancel_payment(self)
		purchase_vat_allocation.before_cancel_journal_entry(self)

	def on_trash(self):
		super().on_trash()
		pp30_payment.on_trash_payment(self)
