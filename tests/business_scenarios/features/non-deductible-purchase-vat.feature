Feature: Non-deductible purchase VAT
  Record prohibited purchase VAT on invoice submission or after creating a regular VAT entry.
  Expense Allowed selects source item expenses instead of the company non-deductible account.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field                                      | Value                                         |
      | default_currency                           | THB                                           |
      | custom_enable_vat                          | 1                                             |
      | custom_purchase_value_added_tax_account    | Input VAT - DM                                |
      | custom_non_deductible_purchase_vat_account | Non-claimable VAT Non-deductible Expense - DM |
    And "Company" "Dunder Mifflin" has one row in "custom_purchase_vat_templates" where "tax_template" is "Thai VAT Regular - DM" with field values:
      | Field        | Value                 |
      | tax_template | Thai VAT Regular - DM |
    And "Purchase Taxes and Charges Template" "Thai VAT Regular - DM" has one row in "taxes" where "account_head" is "Input VAT - DM" with field values:
      | Field          | Value        |
      | charge_type    | On Net Total |
      | category       | Total        |
      | add_deduct_tax | Add          |
      | rate           | 7            |
    And "Item" "LEGAL-CONSULTING-SERVICE" has field values:
      | Field         | Value |
      | is_stock_item | 0     |
    And "Item" "LEGAL-CONSULTING-SERVICE" has one row in "item_defaults" where "company" is "Dunder Mifflin" with field values:
      | Field           | Value           |
      | expense_account | Legal Fees - DM |

  Scenario: Record purchase tax as prohibited tax on Purchase Invoice submission
    Given "Purchase Taxes and Charges Template" "Thai Non-Deductible VAT - DM" has one row in "taxes" where "account_head" is "Non-claimable VAT Non-deductible Expense - DM" with field values:
      | Field | Value |
      | rate  | 7     |
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select "LEGAL-CONSULTING-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai Non-Deductible VAT - DM" in link field "Purchase Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "supplier-tax-invoice"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    Then table "Purchase Taxes and Charges" [fieldname=taxes] has 1 rows
    When I save and submit "Purchase Invoice"
    Then the current document is a submitted "Purchase Invoice"
    And the API confirms no "Purchase VAT Entry" linked through "voucher_no" to this document
    And the API confirms the "Purchase Invoice" ledger:
      | Account                                       | Debit   | Credit  | Party Type | Party                    |
      | Creditors - DM                                | 0.00    | 1070.00 | Supplier   | Hammermill Paper Company |
      | Legal Fees - DM                               | 1000.00 | 0.00    |            |                          |
      | Non-claimable VAT Non-deductible Expense - DM | 70.00   | 0.00    |            |                          |

  Scenario: Record purchase tax as expense with no VAT on Purchase Invoice submission
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select "LEGAL-CONSULTING-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1070" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai Non-VAT - DM" in link field "Purchase Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "supplier-tax-invoice"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    Then table "Purchase Taxes and Charges" [fieldname=taxes] has 0 rows
    When I save and submit "Purchase Invoice"
    Then the current document is a submitted "Purchase Invoice"
    And the API confirms no "Purchase VAT Entry" linked through "voucher_no" to this document
    And the API confirms the "Purchase Invoice" ledger:
      | Account         | Debit   | Credit  | Party Type | Party                    |
      | Creditors - DM  | 0.00    | 1070.00 | Supplier   | Hammermill Paper Company |
      | Legal Fees - DM | 1070.00 | 0.00    |            |                          |

  Scenario Outline: Record prohibited purchase VAT after creating a regular Purchase VAT Entry
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select "LEGAL-CONSULTING-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Purchase Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "supplier-tax-invoice"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    Then action "Mark as Non-Deductible" is absent
    When I save and submit "Purchase Invoice"
    Then the current document is a submitted "Purchase Invoice"
    And the API confirms the "Purchase Invoice" ledger:
      | Account         | Debit   | Credit  | Party Type | Party                    |
      | Creditors - DM  | 0.00    | 1070.00 | Supplier   | Hammermill Paper Company |
      | Legal Fees - DM | 1000.00 | 0.00    |            |                          |
      | Input VAT - DM  | 70.00   | 0.00    |            |                          |
    And action "Mark as Non-Deductible" is absent
    When I remember this document as "purchase-invoice"
    And I open the document in link field "Purchase VAT Entry" [fieldname=custom_purchase_vat_entry]
    Then the current document is a submitted "Purchase VAT Entry"
    And field "VAT Account" is filled with "Input VAT - DM"
    And the API confirms this document has field values:
      | Field                 | Value |
      | non_deductible        | 0     |
      | expense_allowed       | 0     |
      | allocate_purchase_vat | 0     |
    When I remember this document as "purchase-vat-entry"
    And I click "Mark as Non-Deductible" in the "Actions" menu
    And I enter today's date in field "Posting Date" [fieldname=posting_date] in the dialog
    And I set the "Expense Allowed" [fieldname=expense_allowed] checkbox in the dialog to "<Expense Allowed>"
    And I click "Confirm" in the dialog
    Then the current document is a submitted "Purchase VAT Entry"
    And field "Non-Deductible" [fieldname=non_deductible] has numeric value 1
    And the API confirms this document has field values:
      | Field           | Value           |
      | expense_allowed | <Allowed Value> |
    And field "Source Document" is filled with remembered document "purchase-invoice"
    And field "VAT Base" [fieldname=tax_base] has numeric value 1000
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 70
    And action "Mark as Non-Deductible" is absent
    And the API confirms no ledger entries for the "Purchase VAT Entry"
    And the API confirms one submitted "Journal Entry" linked through "custom_adjustment_reference_document" to this document and remembers it as "non-deductible-journal"
    When I open remembered "Journal Entry" document "non-deductible-journal"
    Then the current document is a submitted "Journal Entry"
    And the API confirms this document has field values:
      | Field                               | Value              |
      | custom_non_deductible_purchase_vat  | 1                  |
      | custom_adjustment_reference_doctype | Purchase VAT Entry |
    And field "Posting Date" is today's date
    And the API confirms the "Journal Entry" ledger:
      | Account           | Debit | Credit | Party Type | Party |
      | <Expense Account> | 70.00 | 0.00   |            |       |
      | Input VAT - DM    | 0.00  | 70.00  |            |       |

    Examples:
      | Expense Allowed | Allowed Value | Expense Account                               |
      | cleared         | 0             | Non-claimable VAT Non-deductible Expense - DM |
      | selected        | 1             | Legal Fees - DM                               |
