Feature: Create Purchase VAT Entry by adding an undue VAT entry
  Tests Purchase VAT Entry creation through the Create menu and conversion from undue input VAT to input VAT.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field                                       | Value                |
      | default_currency                            | THB                  |
      | custom_enable_vat                           | 1                    |
      | custom_enable_undue_purchase_vat             | 1                    |
      | custom_purchase_value_added_tax_account     | Input VAT - DM       |
      | custom_undue_purchase_value_added_tax_account | Undue Input VAT - DM |
    And "Company" "Dunder Mifflin" has one row in "custom_purchase_vat_templates" where "tax_template" is "Thai VAT Regular - DM" with field values:
      | Field        | Value                 |
      | tax_template | Thai VAT Regular - DM |
    And "Company" "Dunder Mifflin" has one row in "custom_undue_purchase_value_added_tax_templates" where "tax_template" is "Thai Undue VAT - DM" with field values:
      | Field        | Value               |
      | tax_template | Thai Undue VAT - DM |
    And "Purchase Taxes and Charges Template" "Thai VAT Regular - DM" has one row in "taxes" where "account_head" is "Input VAT - DM" with field values:
      | Field          | Value        |
      | charge_type    | On Net Total |
      | category       | Total        |
      | add_deduct_tax | Add          |
      | rate           | 7            |
    And "Purchase Taxes and Charges Template" "Thai Undue VAT - DM" has one row in "taxes" where "account_head" is "Undue Input VAT - DM" with field values:
      | Field          | Value        |
      | charge_type    | On Net Total |
      | category       | Total        |
      | add_deduct_tax | Add          |
      | rate           | 7            |

  Scenario: Purchase VAT Entry Create by Adding Entry (Undue VAT)
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai Undue VAT - DM" in link field "Purchase Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Purchase Invoice"
    Then the current document is a submitted "Purchase Invoice"
    And the API confirms the "Purchase Invoice" ledger:
      | Account            | Debit   | Credit  | Party Type | Party                    |
      | Creditors - DM     | 0.00    | 1070.00 | Supplier   | Hammermill Paper Company |
      | Installation Expense - DM | 1000.00 | 0.00 |          |                          |
      | Undue Input VAT - DM | 70.00 | 0.00 |            |                          |
    And the API confirms no "Purchase VAT Entry" linked through "voucher_no" to this document
    When I remember this document as "purchase-invoice"
    And I click "Purchase VAT Entry" in the "Create" menu
    And I enter a unique value in field "Tax Invoice No" [fieldname=tax_invoice_number] in the dialog and remember it as "supplier-tax-invoice"
    And I enter today's date in field "Tax Invoice Date" [fieldname=tax_invoice_date] in the dialog
    And I enter today's date in field "Posting Date" [fieldname=tax_posting_date] in the dialog
    And I click "Submit" in the dialog
    Then field "Supplier Invoice No" [fieldname=bill_no] is filled with remembered document "supplier-tax-invoice"
    And field "Supplier Invoice Date" [fieldname=bill_date] is today's date
    When I open the "Purchase VAT Entry" list
    And I filter field "Tax Invoice Number" [fieldname=tax_invoice_number] by remembered document "supplier-tax-invoice"
    And I open row 1 in the list
    Then the current document is a submitted "Purchase VAT Entry"
    And field "Company" is filled with "Dunder Mifflin"
    And field "Supplier" [fieldname=party] is filled with "Hammermill Paper Company"
    And field "Source Document Type" is filled with "Purchase Invoice"
    And field "Source Document" is filled with remembered document "purchase-invoice"
    And field "Tax Invoice Number" is filled with remembered document "supplier-tax-invoice"
    And field "Tax Invoice Date" is today's date
    And field "Posting Date" is today's date
    And field "VAT Account" is filled with "Input VAT - DM"
    And table "VAT Details" [fieldname=vat_details] has 1 row
    And field "VAT Category" in row 1 of "VAT Details" [fieldname=vat_details] is filled with "Taxable"
    And field "VAT Base" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 1000
    And field "VAT Rate" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 7
    And field "VAT Amount" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 70
    And field "VAT Base" [fieldname=tax_base] has numeric value 1000
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 70
    And field "Undue VAT Account" is filled with "Undue Input VAT - DM"
    And the API confirms the "Purchase VAT Entry" ledger:
      | Account              | Debit | Credit | Party Type | Party |
      | Input VAT - DM       | 70.00 | 0.00   |            |       |
      | Undue Input VAT - DM | 0.00  | 70.00  |            |       |
