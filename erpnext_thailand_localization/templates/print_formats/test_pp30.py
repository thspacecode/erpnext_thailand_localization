import unittest
from pathlib import Path

import frappe
from bs4 import BeautifulSoup


class TestPP30Print(unittest.TestCase):
	def render_form(self, alignment="0", **overrides):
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
		original = frappe.local.form_dict.copy()
		try:
			if alignment is None:
				frappe.local.form_dict.pop("pp30_alignment", None)
			else:
				frappe.local.form_dict["pp30_alignment"] = alignment
			return frappe.render_template(template.read_text(), {"doc": frappe._dict(values)})
		finally:
			frappe.local.form_dict.clear()
			frappe.local.form_dict.update(original)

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
		self.assertIn("pp30.svg?v=4", html)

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

	def test_render_alignment_sample(self):
		"""Fill all official fields by default for the requested alignment review."""
		# Arrange and act: Render without a query flag, as Desk print does.
		soup = BeautifulSoup(self.render_form(alignment=None), "html.parser")
		# Assert: Include 28 checks, 32 money parts, and all text/digit fields.
		self.assertEqual(len(soup.select("[data-review-field]")), 87)
		self.assertEqual(len(soup.select('[data-review-field^="check_"]')), 28)
		self.assertEqual(len(soup.select('[data-review-field^="amount_"]')), 32)
		self.assertIn("NOT FOR FILING", soup.get_text())
		self.assertNotIn("data-review-field", self.render_form())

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
		self.assertEqual(soup.select('g[clip-path="url(#clip_17)"] > path'), [])
