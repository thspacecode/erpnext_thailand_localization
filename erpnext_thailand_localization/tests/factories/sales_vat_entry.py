from typing import TYPE_CHECKING

from erpnext_thailand_localization.types import Json

from .base import DocTypeFactory

if TYPE_CHECKING:
	from erpnext_thailand_localization.thai_vat.doctype.sales_vat_entry.sales_vat_entry import SalesVATEntry


class SalesVATEntryFactory(DocTypeFactory["SalesVATEntry"]):
	"""Build sales VAT register documents with approved bootstrap parties."""

	doctype = "Sales VAT Entry"

	@classmethod
	def defaults(cls) -> "Json[SalesVATEntry]":
		"""Return fresh header values; callers supply scenario tax rows."""
		return {
			"company": "Dunder Mifflin",
			"party": "Vance Refrigeration",
			"voucher_type": "Sales Invoice",
			"tax_invoice_number": "TEST-VAT-INVOICE",
		}
