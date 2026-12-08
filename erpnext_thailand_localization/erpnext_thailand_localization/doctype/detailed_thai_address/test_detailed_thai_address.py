import frappe

from erpnext_thailand_localization.doc_events.address import get_address_values
from erpnext_thailand_localization.tests.testsuite import ERPNextThaiTestSuite


class TestDetailedThaiAddress(ERPNextThaiTestSuite):
	def create_source(self, **values):
		"""Create the address components used by the synchronization tests."""
		return self.insert_doc(
			{
				"doctype": "Detailed Thai Address",
				"house_number": "001/2",
				"subdistrict": "สีลม",
				"district": "บางรัก",
				"province": "กรุงเทพมหานคร",
				"postal_code": "10500",
				**values,
			}
		)

	def create_address(self, source):
		"""Create a managed Address without manually supplying postal values."""
		return self.insert_doc(
			{
				"doctype": "Address",
				"address_title": frappe.generate_hash(length=10),
				"address_type": "Billing",
				"custom_managed_by_detailed_thai_address": 1,
				"custom_detailed_thai_address": source.name,
			}
		)

	def test_get_address_values(self):
		"""Format all optional components and preserve leading zeros."""
		# Arrange: Include every component in the Thai postal lines.
		source = self.create_source(
			building="A",
			room_number="01",
			floor="2",
			village="B",
			moo_number="03",
			alley="4",
			yaek="5",
			road="เจริญกรุง",
		)
		# Act and assert: The mapping is also the permission-checked form endpoint.
		self.assertEqual(
			get_address_values(source.name),
			{
				"address_line1": "อาคารA ห้องเลขที่01 ชั้นที่2 หมู่บ้านB เลขที่001/2 หมู่ที่03",
				"address_line2": "ซอย4 แยก5 ถนนเจริญกรุง",
				"city": "สีลม",
				"state": "กรุงเทพมหานคร",
				"county": "บางรัก",
				"country": "Thailand",
				"pincode": "10500",
			},
		)

	def test_sync_detailed_thai_address(self):
		"""Replace direct postal edits but keep unrelated Address fields editable."""
		# Arrange: A managed Address receives required postal values on insert.
		source = self.create_source()
		address = self.create_address(source)
		self.assertEqual(address.address_line1, "เลขที่001/2")
		# Act: Simulate direct API edits, with an independent contact change.
		address.update({"city": "Override", "county": "Override", "country": "Japan", "phone": "021234567"})
		address.save()
		# Assert: Only postal fields are controlled by the detailed address.
		address.reload()
		self.assertEqual(address.city, "สีลม")
		self.assertEqual(address.county, "บางรัก")
		self.assertEqual(address.country, "Thailand")
		self.assertEqual(address.phone, "021234567")

	def test_on_update(self):
		"""Update all linked managed Addresses but leave unmanaged records unchanged."""
		# Arrange: Two managed records and one detached record share a source.
		source = self.create_source()
		first = self.create_address(source)
		second = self.create_address(source)
		detached = self.create_address(source)
		detached.custom_managed_by_detailed_thai_address = 0
		detached.save()
		# Act: Change the detailed source once.
		source.house_number = "009/8"
		source.subdistrict = "สุริยวงศ์"
		source.district = "เขตใหม่"
		source.save()
		# Assert: Managed records update, while detachment preserves copied data.
		self.assertEqual(first.reload().address_line1, "เลขที่009/8")
		self.assertEqual(second.reload().address_line1, "เลขที่009/8")
		self.assertEqual(first.city, "สุริยวงศ์")
		self.assertEqual(second.city, "สุริยวงศ์")
		self.assertEqual(first.county, "เขตใหม่")
		self.assertEqual(second.county, "เขตใหม่")
		self.assertEqual(detached.reload().city, "สีลม")
		self.assertEqual(detached.reload().county, "บางรัก")
		self.assertEqual(detached.reload().address_line1, "เลขที่001/2")
		detached.address_line1 = "Manual"
		detached.save()
		self.assertEqual(detached.reload().address_line1, "Manual")

	def test_source_change(self):
		"""Use the newly selected source and do not keep the former postal values."""
		# Arrange: Create two sources with different house numbers.
		first = self.create_source()
		second = self.create_source(house_number="12/3")
		address = self.create_address(first)
		# Act and assert: Relink the Address and persist the new mapping.
		address.custom_detailed_thai_address = second.name
		address.save()
		self.assertEqual(address.reload().address_line1, "เลขที่12/3")

	def test_validate(self):
		"""Reject malformed postal codes and lines that Address cannot store."""
		# Arrange: Start with a valid source before testing custom validation.
		source = self.create_source()
		# Act and assert: Reject a non-digit code, then an oversized postal line.
		source.postal_code = "10A00"
		with self.assertRaisesRegex(frappe.ValidationError, "exactly five digits"):
			source.save()
		source.reload()
		source.postal_code = "10500"
		source.building = "A" * 140
		source.village = "B" * 140
		with self.assertRaisesRegex(frappe.ValidationError, "exceeds 240 characters"):
			source.save()
