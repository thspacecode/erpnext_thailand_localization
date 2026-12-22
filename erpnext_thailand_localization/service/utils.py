import re

import frappe
from frappe import _


def normalize_digits(value: str | None) -> str:
	return re.sub(r"\D", "", value or "")


def normalize_branch_code(value: str | None) -> str:
	digits = normalize_digits(value)
	return digits.zfill(5) if digits else "00000"


def validate_tax_id(value: str | None, label: str) -> None:
	if len(normalize_digits(value)) != 13:
		frappe.throw(_("{0} must contain exactly 13 digits.").format(label))


def validate_branch_code(value: str | None, label: str) -> None:
	if len(normalize_digits(value)) != 5:
		frappe.throw(_("{0} must contain exactly 5 digits.").format(label))


def validate_tax_id_checksum(value: str, label: str) -> None:
	"""Validate the check digit of a Thai Tax ID, including formatted master values."""
	validate_tax_id(value, label)
	digits = normalize_digits(value)
	checksum = (11 - sum(int(digit) * (13 - index) for index, digit in enumerate(digits[:12])) % 11) % 10
	if checksum != int(digits[-1]):
		frappe.throw(_("{0}: Invalid Tax ID checksum.").format(label))
