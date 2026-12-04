import calendar
from datetime import date

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate


@frappe.whitelist()
def get(chart_name: str | None = None, filters: str | dict | None = None, **kwargs):
	year = getdate(nowdate()).year
	datasets = []
	for doctype in ("Sales VAT Entry", "Purchase VAT Entry"):
		frappe.has_permission(doctype, "read", throw=True)
		rows = frappe.get_list(
			doctype,
			filters={"docstatus": 1, "report_date": ["between", [date(year, 1, 1), date(year, 12, 31)]]},
			fields=["report_date", {"SUM": "tax_amount", "as": "amount"}],
			group_by="report_date",
			limit_page_length=0,
		)
		values = [0.0] * 12
		for row in rows:
			values[getdate(row.report_date).month - 1] += flt(row.amount)
		datasets.append({"name": _(doctype), "values": values})
	return {"labels": [_(calendar.month_abbr[month]) for month in range(1, 13)], "datasets": datasets}
