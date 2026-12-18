# Copyright (c) 2026, SpaceCode Co., Ltd. and Contributors
# See license.txt

from typing import TYPE_CHECKING

from erpnext_thailand_localization.tests.factories import SalesWHTEntryFactory
from erpnext_thailand_localization.thai_wht.controllers.t_wht_entry_controller import (
	WHTEntryControllerTest,
)

if TYPE_CHECKING:
	from erpnext_thailand_localization.thai_wht.doctype.sales_wht_entry.sales_wht_entry import (
		SalesWHTEntry,
	)


class IntegrationTestSalesWHTEntry(WHTEntryControllerTest.TestCase):
	def get_base_doc(self) -> "SalesWHTEntry":
		return SalesWHTEntryFactory.build()
