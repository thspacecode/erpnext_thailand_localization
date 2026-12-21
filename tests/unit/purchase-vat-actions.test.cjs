const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const source = fs.readFileSync(
  path.resolve(
    __dirname,
    "../../erpnext_thailand_localization/thai_vat/doctype/purchase_vat_entry/purchase_vat_entry.js"
  ),
  "utf8"
);

async function getActions(pending) {
  // Run the real refresh handler with a small Desk stub. This does not test rendering.
  let handlers;
  const actions = new Map();
  const context = vm.createContext({
    __: (text) => text,
    frappe: {
      ui: { form: { on: (doctype, events) => (handlers = events) } },
      db: {
        get_value: async () => ({
          message: { custom_enable_purchase_vat_pending_allocation: 1 },
        }),
      },
      model: {
        can_write: () => true,
        can_create: () => true,
        can_submit: () => true,
      },
    },
  });
  vm.runInContext(source, context);
  vm.runInContext(
    "show_vat_adjustment_dialog = (frm, allocation = false) => { selectedAllocation = allocation; };",
    context
  );
  await handlers.refresh({
    doc: {
      company: "Test Company",
      docstatus: 1,
      allocate_purchase_vat: pending,
      non_deductible: 0,
      voucher_type: "Purchase Invoice",
    },
    set_df_property() {},
    remove_custom_button() {},
    toggle_display() {},
    is_new: () => false,
    is_dirty: () => false,
    add_custom_button: (label, action) => actions.set(label, action),
  });
  return { actions, context };
}

test("regular VAT buttons select their own service", async () => {
  const { actions, context } = await getActions(0);
  await actions.get("Convert to Pending Allocation")();
  assert.equal(context.selectedAllocation, true);
  actions.get("Mark as Non-Deductible")();
  assert.equal(context.selectedAllocation, false);
});

test("pending VAT exposes only the non-deductible conversion", async () => {
  const { actions, context } = await getActions(1);
  assert.equal(actions.has("Convert to Pending Allocation"), false);
  assert.equal(actions.has("Mark as Non-Deductible"), true);
  actions.get("Mark as Non-Deductible")();
  assert.equal(context.selectedAllocation, false);
});
