from frappe.model.document import Document


class DocumentMixin(Document):
	"""Provide safe parent calls for optional Frappe lifecycle methods.

	Document dispatches these events but does not define their methods. These
	guards let business mixins use super() without AttributeError, while calling
	later implementations in the method resolution order when they exist.
	"""

	def before_naming(self):
		if parent_method := getattr(super(), "before_naming", None):
			parent_method()

	def autoname(self):
		if parent_method := getattr(super(), "autoname", None):
			parent_method()

	def before_insert(self):
		if parent_method := getattr(super(), "before_insert", None):
			parent_method()

	def after_insert(self):
		if parent_method := getattr(super(), "after_insert", None):
			parent_method()

	def before_validate(self):
		if parent_method := getattr(super(), "before_validate", None):
			parent_method()

	def validate(self):
		if parent_method := getattr(super(), "validate", None):
			parent_method()

	def before_save(self):
		if parent_method := getattr(super(), "before_save", None):
			parent_method()

	def on_update(self):
		if parent_method := getattr(super(), "on_update", None):
			parent_method()

	def before_submit(self):
		if parent_method := getattr(super(), "before_submit", None):
			parent_method()

	def on_submit(self):
		if parent_method := getattr(super(), "on_submit", None):
			parent_method()

	def before_cancel(self):
		if parent_method := getattr(super(), "before_cancel", None):
			parent_method()

	def on_cancel(self):
		if parent_method := getattr(super(), "on_cancel", None):
			parent_method()

	def before_update_after_submit(self):
		if parent_method := getattr(super(), "before_update_after_submit", None):
			parent_method()

	def on_update_after_submit(self):
		if parent_method := getattr(super(), "on_update_after_submit", None):
			parent_method()

	def before_change(self):
		if parent_method := getattr(super(), "before_change", None):
			parent_method()

	def on_change(self):
		if parent_method := getattr(super(), "on_change", None):
			parent_method()

	def onload(self):
		if parent_method := getattr(super(), "onload", None):
			parent_method()

	def on_trash(self):
		if parent_method := getattr(super(), "on_trash", None):
			parent_method()

	def after_delete(self):
		if parent_method := getattr(super(), "after_delete", None):
			parent_method()

	def before_discard(self):
		if parent_method := getattr(super(), "before_discard", None):
			parent_method()

	def on_discard(self):
		if parent_method := getattr(super(), "on_discard", None):
			parent_method()
