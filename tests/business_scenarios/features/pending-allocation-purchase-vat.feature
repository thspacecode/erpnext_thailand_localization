Feature: Create pending-allocation purchase VAT from an expense invoice
  Tests direct recognition with a configured pending-allocation VAT template.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field                                       | Value                |
      | default_currency                            | THB                  |
      | custom_enable_vat                           | 1                    |
      | custom_purchase_value_added_tax_account     | Input VAT - DM       |
      | custom_enable_purchase_vat_pending_allocation | 1                  |
      | custom_purchase_vat_pending_allocation_account | Pending Purchase VAT - DM |
    And "Company" "Dunder Mifflin" has one row in "custom_purchase_vat_pending_allocation_templates" where "tax_template" is "Thai Pending Allocation VAT - DM" with field values:
      | Field        | Value                            |
      | tax_template | Thai Pending Allocation VAT - DM |
    And "Purchase Taxes and Charges Template" "Thai Pending Allocation VAT - DM" has one row in "taxes" where "account_head" is "Pending Purchase VAT - DM" with field values:
      | Field          | Value        |
      | charge_type    | On Net Total |
      | category       | Total        |
      | add_deduct_tax | Add          |
      | rate           | 7            |
    And "Item" "INSTALLATION-SERVICE" has field values:
      | Field         | Value |
      | is_stock_item | 0     |

  Scenario: Submit an expense invoice with a pending allocation VAT template
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai Pending Allocation VAT - DM" in link field "Purchase Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "supplier-tax-invoice"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    And I save and submit "Purchase Invoice"
    Then the current document is a submitted "Purchase Invoice"
    And the API confirms the "Purchase Invoice" ledger:
      | Account            | Debit   | Credit  | Party Type | Party                    |
      | Creditors - DM     | 0.00    | 1070.00 | Supplier   | Hammermill Paper Company |
      | Installation Expense - DM | 1000.00 | 0.00 |          |                          |
      | Pending Purchase VAT - DM | 70.00 | 0.00 |            |                          |
    When I remember this document as "purchase-invoice"
    And I open the document in link field "Purchase VAT Entry" [fieldname=custom_purchase_vat_entry]
    Then the current document is a submitted "Purchase VAT Entry"
    And field "Company" is filled with "Dunder Mifflin"
    And field "Supplier" [fieldname=party] is filled with "Hammermill Paper Company"
    And field "Source Document Type" is filled with "Purchase Invoice"
    And field "Source Document" is filled with remembered document "purchase-invoice"
    And field "Tax Invoice Number" is filled with remembered document "supplier-tax-invoice"
    And field "Tax Invoice Date" is today's date
    And field "Posting Date" is today's date
    And field "VAT Account" is filled with "Pending Purchase VAT - DM"
    And table "VAT Details" [fieldname=vat_details] has 1 row
    And field "VAT Category" in row 1 of "VAT Details" [fieldname=vat_details] is filled with "Taxable"
    And field "VAT Base" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 1000
    And field "VAT Rate" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 7
    And field "VAT Amount" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 70
    And field "VAT Base" [fieldname=tax_base] has numeric value 1000
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 70
    And the API confirms no ledger entries for the "Purchase VAT Entry"
    And field "Allocate Purchase VAT" [fieldname=allocate_purchase_vat] has numeric value 1
    And field "Pending Allocation Account" is filled with "Pending Purchase VAT - DM"
    And the API confirms no "Journal Entry" linked through "custom_adjustment_reference_document" to this document
