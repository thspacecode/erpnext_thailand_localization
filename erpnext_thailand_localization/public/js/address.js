frappe.ui.form.on("Address", {
	custom_managed_by_detailed_thai_address(frm) {
		frm.trigger("custom_detailed_thai_address");
	},
	async custom_detailed_thai_address(frm) {
		if (
			!frm.doc.custom_managed_by_detailed_thai_address ||
			!frm.doc.custom_detailed_thai_address
		) {
			return;
		}
		const name = frm.doc.custom_detailed_thai_address;
		const { message } = await frappe.call({
			method: "erpnext_thailand_localization.doc_events.address.get_address_values",
			args: { name },
		});
		if (
			frm.doc.custom_managed_by_detailed_thai_address &&
			frm.doc.custom_detailed_thai_address === name
		) {
			await frm.set_value(message);
		}
	},
});
