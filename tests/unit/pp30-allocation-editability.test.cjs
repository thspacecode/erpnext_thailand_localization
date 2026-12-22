const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(
  path.resolve(
    __dirname,
    "../../erpnext_thailand_localization/thai_vat/doctype/pp30_filing/pp30_filing.js"
  ),
  "utf8"
);

for (const [name, pending, status, expected] of [
  ["regular VAT stays read-only", 0, 0, false],
  ["pending allocation VAT is editable in a draft", 1, 0, true],
  ["submitted pending allocation VAT stays read-only", 1, 1, false],
]) {
  test(name, async () => {
    const context = vm.createContext({
      frappe: {
        ui: { form: { on() {} } },
        db: {
          get_value: async () => ({
            message: { allocate_purchase_vat: pending },
          }),
        },
      },
    });
    vm.runInContext(source, context);
    const properties = {};
    const row = {
      doc: { vat_entry: "PURCHASE-VAT" },
      docfields: [
        { fieldname: "allocation_percentage" },
        { fieldname: "claimable_vat" },
      ],
      refresh_field() {},
      toggle_editable(field, editable) {
        properties[field] = editable;
      },
    };
    await context.update_purchase_allocation_editability(
      { doc: { docstatus: status } },
      row
    );
    assert.equal(row.doc.pending_allocation, pending);
    assert.equal(properties.allocation_percentage, expected);
    assert.equal(properties.claimable_vat, expected);
  });
}
