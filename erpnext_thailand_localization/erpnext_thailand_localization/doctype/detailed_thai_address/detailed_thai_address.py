# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document


class DetailedThaiAddress(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		alley: DF.Data | None
		building: DF.Data | None
		district: DF.Data
		floor: DF.Data | None
		house_number: DF.Data
		moo_number: DF.Data | None
		postal_code: DF.Data
		province: DF.Data
		road: DF.Data | None
		room_number: DF.Data | None
		subdistrict: DF.Data
		village: DF.Data | None
		yaek: DF.Data | None
	# end: auto-generated types

	def validate(self):
		if not re.fullmatch(r"[0-9]{5}", self.postal_code or ""):
			frappe.throw(_("Postal Code must contain exactly five digits."))
		values = self.get_address_values()
		for fieldname in ("address_line1", "address_line2"):
			if len(values[fieldname]) > 240:
				frappe.throw(_("Generated {0} exceeds 240 characters.").format(fieldname))

	def on_update(self):
		values = self.get_address_values()
		for name in frappe.get_all(
			"Address",
			filters={
				"custom_managed_by_detailed_thai_address": 1,
				"custom_detailed_thai_address": self.name,
			},
			pluck="name",
		):
			address = frappe.get_doc("Address", name)
			address.update(values)
			address.save(ignore_permissions=True)

	def get_address_values(self):
		def line(fields):
			return " ".join(f"{label}{self.get(field)}" for field, label in fields if self.get(field))

		return {
			"address_line1": line(
				[
					("building", "อาคาร"),
					("room_number", "ห้องเลขที่"),
					("floor", "ชั้นที่"),
					("village", "หมู่บ้าน"),
					("house_number", "เลขที่"),
					("moo_number", "หมู่ที่"),
				]
			),
			"address_line2": line(
				[
					("alley", "ซอย"),
					("yaek", "แยก"),
					("road", "ถนน"),
					("subdistrict", "ตำบล/แขวง"),
				]
			),
			"city": self.district,
			"state": self.province,
			"county": "",
			"country": "Thailand",
			"pincode": self.postal_code,
		}
