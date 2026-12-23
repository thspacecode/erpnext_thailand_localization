const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

function handlers() {
  const registered = {};
  vm.runInNewContext(
    fs.readFileSync(
      path.join(
        __dirname,
        "../../erpnext_thailand_localization/public/js/payment_entry.js"
      ),
      "utf8"
    ),
    {
      frappe: {
        ui: {
          form: { on: (doctype, events) => (registered[doctype] = events) },
        },
        model: { no_value_type: ["Section Break"] },
        throw: (message) => {
          throw new Error(message);
        },
      },
      __: (message) => message,
      locals: {
        "Payment Entry Deduction": {
          automatic: { custom_is_payer_borne_tax: 1 },
          manual: {},
        },
      },
    }
  );
  return registered;
}

test("condition changes recalculate draft WHT without changing submitted payments", async () => {
  const events = handlers()["Payment Entry"];
  const calls = [];
  const frm = {
    doc: { docstatus: 0, deductions: [{ custom_is_withholding_tax_entry: 1 }] },
    events: {
      get_withholding_tax_from_references: async (...args) => calls.push(args),
    },
  };
  await events.custom_tax_payment_condition(frm);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], frm);
  assert.equal(calls[0][1], true);
  frm.doc.docstatus = 1;
  await events.custom_tax_payment_condition(frm);
  assert.equal(calls.length, 1);
  frm.doc.docstatus = 0;
  frm.doc.deductions = [];
  await events.custom_tax_payment_condition(frm);
  assert.equal(calls.length, 1);
});

test("only generated payer-borne rows are locked, including expanded row controls", () => {
  const events = handlers()["Payment Entry"];
  const edits = [];
  const row = {
    doc: { custom_is_payer_borne_tax: 1 },
    docfields: [
      { fieldname: "account", fieldtype: "Link" },
      { fieldname: "amount", fieldtype: "Currency" },
    ],
    toggle_editable: (field, editable) => edits.push([field, editable]),
  };
  events.lock_payer_borne_tax_row({}, row);
  assert.deepEqual(edits, [
    ["account", false],
    ["amount", false],
  ]);
  assert.ok(row.docfields.every((field) => field.read_only === 1));
  row.doc = {};
  edits.length = 0;
  events.lock_payer_borne_tax_row({}, row);
  assert.equal(edits.length, 0);
});

test("generated rows cannot be deleted but manual rows can", () => {
  const events = handlers()["Payment Entry Deduction"];
  assert.throws(
    () =>
      events.before_deductions_remove(
        {},
        "Payment Entry Deduction",
        "automatic"
      ),
    /calculated automatically/
  );
  assert.doesNotThrow(() =>
    events.before_deductions_remove({}, "Payment Entry Deduction", "manual")
  );
});
