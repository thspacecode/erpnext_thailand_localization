const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

function handlers(overrides = {}) {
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
        model: { no_value_type: ["Section Break"], ...overrides.model },
        call: overrides.call,
        show_alert: () => {},
        throw: (message) => {
          throw new Error(message);
        },
      },
      __: (message) => message,
      flt: (value) => Number(value || 0),
      precision: () => 2,
      locals: {
        "Payment Entry Deduction": {
          automatic: { custom_is_payer_borne_tax: 1 },
          wht: { custom_is_withholding_tax_entry: 1 },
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
      recalculate_withholding_tax: events.recalculate_withholding_tax,
      get_withholding_tax_from_references: async (...args) => calls.push(args),
    },
  };
  await events.custom_tax_payment_condition(frm);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], frm);
  assert.equal(calls[0][1], true);
  assert.equal(calls[0][2], false);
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

test("income type and tax rate overrides request recalculation only for WHT rows", async () => {
  const events = handlers()["Payment Entry Deduction"];
  let calls = 0;
  const frm = { events: { recalculate_withholding_tax: async () => calls++ } };
  await events.custom_income_type(frm, "Payment Entry Deduction", "wht");
  await events.custom_tax_rate(frm, "Payment Entry Deduction", "wht");
  assert.equal(calls, 2);
  await events.custom_income_type(frm, "Payment Entry Deduction", "manual");
  await events.custom_tax_rate(frm, "Payment Entry Deduction", "automatic");
  assert.equal(calls, 2);
});

test("recalculation updates cash and preserves unrelated deductions and manual overrides", async () => {
  const old = {
    doctype: "Payment Entry Deduction",
    name: "wht",
    custom_is_withholding_tax_entry: 1,
    amount: -300,
    custom_payer_borne_tax: 0,
    custom_tax_rate: 5,
  };
  const manual = { name: "manual", amount: -20 };
  const doc = {
    docstatus: 0,
    deductions: [old, manual],
    paid_amount: 9700,
    received_amount: 9700,
    source_exchange_rate: 1,
    target_exchange_rate: 1,
  };
  let method;
  const events = handlers({
    call: async (args) => {
      method = args.method;
      return {
        message: [
          { ...old, amount: -525, custom_payer_borne_tax: 500 },
          { custom_is_payer_borne_tax: 1, amount: 500 },
        ],
      };
    },
    model: {
      clear_doc: (doctype, name) => {
        doc.deductions = doc.deductions.filter((row) => row.name !== name);
      },
    },
  })["Payment Entry"];
  const frm = {
    doc,
    events: { ...events, set_total_allocated_amount: () => {} },
    add_child: (field, row) => doc[field].push(row),
    refresh_fields: () => {},
    dirty: () => {},
  };
  await events.recalculate_withholding_tax(frm);
  assert.match(method, /recalculate_withholding_tax$/);
  assert.equal(doc.paid_amount, 9975);
  assert.equal(doc.received_amount, 9975);
  assert.equal(doc.base_paid_amount, 9975);
  assert.equal(doc.deductions[0], old);
  assert.equal(doc.deductions[1], manual);
  assert.equal(old.custom_tax_rate, 5);
  assert.equal(old.amount, -525);
  assert.equal(doc.deductions.length, 3);
});

test("allocation changes refresh source amounts without fetching tax defaults", async () => {
  const events = handlers()["Payment Entry Reference"];
  const calls = [];
  const frm = {
    doc: { deductions: [{ custom_is_withholding_tax_entry: 1 }] },
    events: {
      recalculate_withholding_tax: async (...args) => calls.push(args),
    },
  };
  await events.allocated_amount(frm);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][1], true);
  await events.references_remove(frm);
  assert.equal(calls.length, 2);
});
