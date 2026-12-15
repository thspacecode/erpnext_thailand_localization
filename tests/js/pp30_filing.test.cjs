const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

function refreshFiling(docstatus, isNew = false) {
  const handlers = {};
  const buttons = [];
  const routes = [];
  const frappe = {
    ui: { form: { on: (doctype, events) => (handlers[doctype] = events) } },
    set_route: (...route) => routes.push(route),
  };
  vm.runInNewContext(
    readFileSync(
      path.join(
        __dirname,
        "../../erpnext_thailand_localization/thai_vat/doctype/pp30_filing/pp30_filing.js"
      ),
      "utf8"
    ),
    { frappe, __: (text) => text }
  );
  const doc = {
    docstatus,
    name: "PP30-TEST",
    company: "Dunder Mifflin",
    filing_date: "2026-11-15",
    filing_type: "Regular Filing",
  };
  handlers["PP30 Filing"].refresh({
    doc,
    is_new: () => isNew,
    add_custom_button: (label, action, group) =>
      buttons.push({ label, action, group }),
  });
  return { frappe, buttons, routes, doc };
}

for (const [name, status, isNew] of [
  ["new", 0, true],
  ["saved draft", 0, false],
]) {
  test(`Accounting Ledger is hidden for a ${name} filing`, () => {
    const { buttons } = refreshFiling(status, isNew);
    assert.equal(
      buttons.some((button) => button.label === "Accounting Ledger"),
      false
    );
  });
}

for (const [name, status] of [
  ["submitted", 1],
  ["cancelled", 2],
]) {
  test(`Accounting Ledger opens the ${name} filing voucher`, () => {
    const { frappe, buttons, routes, doc } = refreshFiling(status);
    const button = buttons.find(
      (button) => button.label === "Accounting Ledger"
    );
    assert.ok(button);
    assert.equal(button.group, "View");
    button.action();
    assert.deepEqual(routes, [["query-report", "General Ledger"]]);
    assert.deepEqual(JSON.parse(JSON.stringify(frappe.route_options)), {
      company: doc.company,
      voucher_no: doc.name,
      from_date: doc.filing_date,
      to_date: doc.filing_date,
      categorize_by: "",
      show_cancelled_entries: status === 2,
    });
  });
}
