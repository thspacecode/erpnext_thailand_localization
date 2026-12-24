import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import frappe
from bs4 import BeautifulSoup

from erpnext_thailand_localization.templates.print_formats.pp30 import pp30_address


class TestPP30Print(unittest.TestCase):
	def render_form(self, **overrides):
		"""Render the real template without inserting a filing or reading master records."""
		values = dict(
			doctype="PP30 Filing",
			taxpayer_name="บริษัท <ทดสอบ>",
			tax_id="1234567890123",
			branch_no="00000",
			tax_month="12",
			tax_year=2569,
			company_address_display="123 ถนนทดสอบ กรุงเทพฯ 10110",
			sales_amount=1234567.89,
			vat_payable=432.10,
			excess_vat=0,
		)
		values.update(overrides)
		template = Path(__file__).parent / "documents" / "pp30_form.html.jinja"
		address = frappe._dict(
			building="อาคารทดสอบ",
			room_number="01",
			floor="2",
			village="หมู่บ้านทดสอบ",
			house_number="001/2",
			moo_number="3",
			alley="4",
			yaek="5",
			road="เจริญกรุง",
			subdistrict="สีลม",
			district="บางรัก",
			province="กรุงเทพมหานคร",
			postal_code="10500",
		)
		return frappe.render_template(
			template.read_text(),
			{
				"doc": frappe._dict(values),
				"pp30_address": lambda doc: address,
				"get_original_filing_timeliness": lambda doc: doc.filing_timeliness,
			},
		)

	def test_render_negative_amounts(self):
		"""Keep negative base and VAT signs, including credits below one baht."""
		# Arrange and act: Render regular-filing credit amounts in the real template.
		soup = BeautifulSoup(
			self.render_form(
				filing_type="Regular Filing",
				sales_amount=-10000,
				taxable_sales=-10000,
				output_vat=-700,
				purchase_amount=-10000,
				input_vat=-0.70,
			),
			"html.parser",
		)
		# Assert: No absolute-value conversion; the fractional credit retains -0 baht.
		for field in ("sales_amount", "taxable_sales", "purchase_amount"):
			self.assertEqual(
				[text.get_text() for text in soup.select(f'g[data-field="{field}"] text')], ["-10,000", "00"]
			)
		self.assertEqual(
			[text.get_text() for text in soup.select('g[data-field="output_vat"] text')], ["-700", "00"]
		)
		self.assertEqual(
			[text.get_text() for text in soup.select('g[data-field="input_vat"] text')], ["-0", "70"]
		)

	def test_render_filing_type(self):
		"""Mark only the selected filing type and show the additional sequence."""
		# Arrange and act: Render both filing types from their saved values.
		regular = BeautifulSoup(
			self.render_form(filing_type="Regular Filing", additional_filing_number=2), "html.parser"
		)
		additional = BeautifulSoup(
			self.render_form(filing_type="Additional Filing", additional_filing_number=2), "html.parser"
		)
		# Assert: Use the official boxes and print the sequence only for additional filings.
		self.assertIn("M 340.44 151.88", str(regular.select_one('[data-check="regular_filing"]')))
		self.assertIsNone(regular.select_one('[data-check="additional_filing"]'))
		self.assertIsNone(regular.select_one('[data-filing="additional_filing_number"]'))
		self.assertIn("M 379.63 151.88", str(additional.select_one('[data-check="additional_filing"]')))
		self.assertIsNone(additional.select_one('[data-check="regular_filing"]'))
		number = additional.select_one('[data-filing="additional_filing_number"] text')
		self.assertEqual(number.get_text(), "2")
		self.assertEqual((number["x"], number["y"]), ("441", "154"))

	def test_render_additional_amounts(self):
		"""Print official positive boxes, reasons and charges instead of signed deltas."""
		# Arrange and act: Official amounts use the shared PP30 fields.
		soup = BeautifulSoup(
			self.render_form(
				filing_type="Additional Filing",
				filing_timeliness="Late Filing",
				sales_amount=10000,
				purchases_overdeclared_amount=10000,
				output_vat=700,
				vat_payable=700,
				total_payable=791,
				surcharge=21,
				penalty=70,
			),
			"html.parser",
		)
		# Assert: No regular totals or prohibited box-10 credit leak into the print.
		self.assertEqual(
			soup.select_one('[data-field="sales_amount"]').get_text(" ", strip=True), "10,000 00"
		)
		self.assertIsNone(soup.select_one('[data-field="carried_forward_credit"]'))
		self.assertEqual(
			soup.select_one('[data-field="total_payable"]').get_text(" ", strip=True),
			"791 00",
		)
		self.assertIsNotNone(soup.select_one('[data-check="purchases_overdeclared"]'))
		self.assertIsNotNone(soup.select_one('[data-check="original_after_deadline"]'))
		self.assertEqual(len(soup.select("[data-field]")), 19)

	def test_render_amounts(self):
		"""Place saved totals in rows 1-12 without calculating unrecorded penalties."""
		# Arrange and act: Render stored totals, including a nonzero satang value.
		html = self.render_form()
		soup = BeautifulSoup(html, "html.parser")
		# Assert: Keep baht and satang separate in the official amount columns.
		self.assertEqual(
			soup.select_one('[data-field="sales_amount"]').get_text(" ", strip=True), "1,234,567 89"
		)
		self.assertEqual(soup.select_one('[data-field="vat_payable"]').get_text(" ", strip=True), "432 10")
		self.assertEqual(len(soup.select("[data-field]")), 12)
		self.assertIn("บริษัท &lt;ทดสอบ&gt;", html)
		self.assertIn("pp30.svg?v=5", html)
		self.assertIn("อาคารทดสอบ", html)
		self.assertIn("001/2", html)
		self.assertIn("สีลม", html)
		self.assertIn("บางรัก", html)
		self.assertNotIn("123 ถนนทดสอบ", html)
		self.assertNotIn("<foreignObject", html)

	def test_render_address_alignment(self):
		"""Center postal digits in five boxes and lift names above their dotted lines."""
		# Arrange and act: Render the real form with a five-digit postal code.
		soup = BeautifulSoup(self.render_form(), "html.parser")
		digits = soup.select('[data-address="postal_code"] text')
		# Assert: Each digit has its own center within the original postal box.
		self.assertEqual([digit.get_text() for digit in digits], list("10500"))
		self.assertEqual([float(digit["x"]) for digit in digits], [82.887, 95.125, 107.364, 119.602, 131.841])
		self.assertTrue(all(digit["text-anchor"] == "middle" and digit["y"] == "249" for digit in digits))
		names = [text for text in soup.select("text") if text.get_text() == "บริษัท <ทดสอบ>"]
		self.assertEqual([(text["x"], text["y"]) for text in names], [("97", "134"), ("113", "167")])

	def test_render_additional_reason_amounts(self):
		"""Keep the four reason amounts inside the narrow baht and satang cells."""
		# Arrange and act: Render the additional-filing reason amounts.
		soup = BeautifulSoup(self.render_form(filing_type="Additional Filing"), "html.parser")
		# Assert: Leave space before the PDF divider at 309.236 and border at 322.815.
		for field, y in [
			("sales_underdeclared_amount", "312"),
			("purchases_overdeclared_amount", "325"),
			("purchases_underdeclared_amount", "414"),
			("sales_overdeclared_amount", "428"),
		]:
			with self.subTest(field=field):
				baht, satang = soup.select(f'[data-field="{field}"] text')
				self.assertEqual((baht["x"], satang["x"]), ("307", "321"))
				self.assertEqual((baht["y"], satang["y"]), (y, y))

	def test_render_uniform_text_size(self):
		"""Use fixed 9 px text for all filled values without automatic shrinking."""
		# Arrange and act: Include address text that previously triggered shrinking.
		soup = BeautifulSoup(self.render_form(), "html.parser")
		# Assert: Text inherits 9 px or explicitly sets the same size.
		self.assertIn("font-size: 9px;", soup.style.string)
		for text in soup.select(".pp30-form > svg text"):
			self.assertEqual(text.get("font-size", "9"), "9")
		for group in soup.select("[data-field]"):
			self.assertEqual(group["font-size"], "9")

	def test_render_pdf_margins(self):
		"""Pass explicit zero margins to Frappe's PDF option extractor."""
		from frappe.utils.pdf import get_print_format_styles

		# Arrange and act: Use the same CSS extraction as the PDF generator.
		soup = BeautifulSoup(self.render_form(), "html.parser")
		styles = {prop.name: prop.value for prop in get_print_format_styles(soup)}
		# Assert: Unit-bearing values prevent the generator's default 15 mm margin.
		for side in ("top", "right", "bottom", "left"):
			self.assertEqual(styles[f"margin-{side}"], "0")
			self.assertIn(f"margin-{side}: 0mm;", soup.style.string)

	def test_render_address_lines(self):
		"""Keep road and yaek in their separate printed address blanks."""
		# Arrange and act: Render the detailed address with both alley and yaek.
		soup = BeautifulSoup(self.render_form(), "html.parser")
		# Assert: Each value starts after its own official label.
		for field, value, x in [
			("alley", "4", "274"),
			("yaek", "5", "45"),
			("road", "เจริญกรุง", "111"),
			("subdistrict", "สีลม", "229"),
		]:
			with self.subTest(field=field):
				text = soup.select_one(f'[data-address="{field}"] text')
				self.assertEqual(text.get_text(), value)
				self.assertEqual(text["x"], x)

	def test_render_establishment_and_period(self):
		"""Mark the selected month and establishment without assuming refund or filing type."""
		# Arrange and act: Headquarters and branch use different establishment boxes.
		head_office = self.render_form()
		branch = self.render_form(branch_no="12", tax_month="01")
		# Assert: December uses column four, row three. January uses column one, row one.
		self.assertIn("M 515.69 205.88", head_office)
		self.assertIn("M 340.44 181.88", branch)
		self.assertIn("M 366.44 104.8", head_office)
		self.assertIn("M 453.46 104.8", branch)
		self.assertNotIn("M 340.44 151.88", head_office)
		self.assertIn("2569", head_office)

	def test_render_amount_columns(self):
		"""Keep amount anchors inside the original PDF's baht and satang columns."""
		# Arrange: Use the original PDF divider and right border coordinates.
		dividers = [420.11] * 4 + [538.31, 421.31] + [538.31] * 4 + [421.31] * 2
		right_borders = [437.4] * 4 + [555.1, 438.6, 555.1] + [555.6] * 3 + [437.8] * 2
		# Act: Render the actual amount elements.
		soup = BeautifulSoup(self.render_form(), "html.parser")
		# Assert: Leave space before each divider and the right border.
		for group, divider, right in zip(soup.select("[data-field]"), dividers, right_borders, strict=True):
			with self.subTest(field=group["data-field"]):
				baht, satang = group.select("text")
				self.assertLess(float(baht["x"]), divider - 1)
				self.assertGreater(float(satang["x"]), divider)
				self.assertLess(float(satang["x"]), right - 1)

	def test_render_net_vat_checkboxes(self):
		"""Select the net VAT outcome from saved totals; leave zero totals unchecked."""
		# Arrange and act: Render payable, excess, zero, and missing saved totals.
		payable = BeautifulSoup(self.render_form(vat_payable=432.10, excess_vat=0), "html.parser")
		excess = BeautifulSoup(self.render_form(vat_payable=0, excess_vat=900), "html.parser")
		zero = BeautifulSoup(self.render_form(vat_payable=0, excess_vat=0), "html.parser")
		missing = BeautifulSoup(self.render_form(vat_payable=None, excess_vat=None), "html.parser")
		# Assert: Only the positive net outcome receives a tick.
		self.assertEqual([g["data-check"] for g in payable.select("[data-check]")], ["vat_payable"])
		self.assertEqual([g["data-check"] for g in excess.select("[data-check]")], ["excess_vat"])
		self.assertEqual(zero.select("[data-check]"), [])
		self.assertEqual(missing.select("[data-check]"), [])

	def test_background_title(self):
		"""Preserve the original title glyphs while removing the red PDF reset control."""
		# Arrange and act: Read the app-owned background used by the print template.
		background = Path(__file__).parents[2] / "public" / "print_formats" / "pp30.svg"
		soup = BeautifulSoup(background.read_text(), "xml")
		# Assert: The title is not removed with the overlapping red reset button.
		title = []
		for glyph in soup.select("use[data-text]"):
			transform = glyph["transform"].removeprefix("matrix(").removesuffix(")")
			values = [float(value) for value in transform.split(",")]
			if values[4] > 450 and values[5] < 80:
				title.append(glyph["data-text"])
		self.assertEqual("".join(title), "ภ.พ.30")
		self.assertNotIn("#ff0000", str(soup))
		self.assertNotIn("ล้างข้อมูล", "".join(glyph["data-text"] for glyph in soup.select("use[data-text]")))


class TestPP30Address(unittest.TestCase):
	def test_combined_print_guard(self):
		"""Do not render combined totals on the single-establishment official form."""
		with self.assertRaisesRegex(
			frappe.ValidationError, "Official combined PP30 printing is not supported"
		):
			pp30_address(frappe._dict(combined_filing=1))

	def test_additional_print_address(self):
		"""Permit additional printing with validated form amounts and a saved address."""
		# Arrange: A submitted additional filing has a reviewed amount and address snapshot.
		doc = frappe.get_doc(
			doctype="PP30 Filing",
			docstatus=1,
			filing_type="Additional Filing",
			filing_timeliness="On-time Filing",
			sales_amount=10000,
			sales_underdeclared_amount=10000,
			output_vat=700,
			company_tax_address="Office",
			branches=[
				dict(
					company_tax_address="Office",
					address_snapshot='{"house_number":"10","postal_code":"10500"}',
				)
			],
		)
		# Act and assert: The old blanket block is gone; incomplete declarations still fail.
		original = frappe._dict(
			docstatus=1,
			filing_type="Regular Filing",
			filing_timeliness="On-time Filing",
			check_permission=lambda permission: None,
		)
		doc.original_filing = "ORIGINAL"
		lookup = patch("frappe.get_doc", return_value=original)
		lookup.start()
		self.addCleanup(lookup.stop)
		self.assertEqual(pp30_address(doc).house_number, "10")
		self.assertEqual(doc.total_payable, 700)
		original.filing_timeliness = ""
		with self.assertRaisesRegex(frappe.ValidationError, "Set Filing Timeliness"):
			pp30_address(doc)

	def test_pp30_address_snapshot(self):
		"""Print submitted branch components without reading changed address masters."""
		# Arrange: Model a submitted filing with the captured postal components.
		doc = frappe._dict(
			docstatus=1,
			company_tax_address="Office",
			branches=[
				frappe._dict(
					company_tax_address="Office",
					address_snapshot='{"house_number": "001/2", "postal_code": "10500"}',
				)
			],
		)
		# Act and assert: The filed address is independent of current master data.
		with patch("frappe.get_doc") as get_doc:
			self.assertEqual(pp30_address(doc).house_number, "001/2")
			self.assertEqual(pp30_address(doc).postal_code, "10500")
			get_doc.assert_not_called()

	def test_pp30_address(self):
		"""Read the linked components with permissions and reject missing address links."""
		# Arrange: Model the tax address and its detailed source without master writes.
		address = frappe._dict(name="Tax Address", custom_detailed_thai_address="DTA-00001")
		detailed = frappe._dict(house_number="001/2")
		address.check_permission = Mock()
		detailed.check_permission = Mock()
		with patch("frappe.get_doc", side_effect=[address, detailed]) as get_doc:
			# Act and assert: Use the exact source linked from the selected tax address.
			self.assertIs(pp30_address(frappe._dict(company_tax_address="Tax Address")), detailed)
			self.assertEqual(get_doc.call_args_list[1].args, ("Detailed Thai Address", "DTA-00001"))
			address.check_permission.assert_called_once_with("read")
			detailed.check_permission.assert_called_once_with("read")
		with self.assertRaisesRegex(frappe.ValidationError, "Select a Company Tax Address"):
			pp30_address(frappe._dict())
		address.custom_detailed_thai_address = None
		with patch("frappe.get_doc", return_value=address):
			with self.assertRaisesRegex(frappe.ValidationError, "Set Detailed Thai Address"):
				pp30_address(frappe._dict(company_tax_address="Tax Address"))
