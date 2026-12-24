Feature: Create Sales VAT Entry from an undue VAT payment
  Tests Sales VAT Entry creation and VAT conversion from a Payment Entry
  that settles a Sales Invoice with undue sales VAT.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field                                        | Value                 |
      | custom_enable_vat                            | 1                     |
      | custom_enable_undue_sales_vat                | 1                     |
      | custom_sales_value_added_tax_account         | Output VAT - DM       |
      | custom_undue_sales_value_added_tax_account   | Undue Output VAT - DM |
    And "Company" "Dunder Mifflin" has one row in "custom_undue_sales_value_added_tax_templates" where "tax_template" is "Thai Undue VAT - DM" with field values:
      | Field        | Value               |
      | tax_template | Thai Undue VAT - DM |
    And "Item" "WAREHOUSE-RENT" has field values:
      | Field                                 | Value   |
      | custom_thai_withholding_tax_income_type | 5 ค่าเช่า |
    And "Sales Taxes and Charges Template" "Thai Undue VAT - DM" has one row in "taxes" where "account_head" is "Undue Output VAT - DM" with field values:
      | Field       | Value        |
      | charge_type | On Net Total |
      | rate        | 7            |

  Scenario: Creating Sales VAT Entry from an undue Sales Invoice and Payment Entry
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "WAREHOUSE-RENT" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai Undue VAT - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    And the API confirms the "Sales Invoice" ledger:
      | Account               | Debit   | Credit  | Party Type | Party               |
      | Debtors - DM          | 1070.00 | 0.00    | Customer   | Vance Refrigeration |
      | Sales - DM            | 0.00    | 1000.00 |            |                     |
      | Undue Output VAT - DM | 0.00    | 70.00   |            |                     |
    And the API confirms no "Sales VAT Entry" linked through "voucher_no" to this document
    When I remember this document as "undue-sales-invoice"
    And I click "Payment" in the "Create" menu
    And I select "Cash - DM" in link field "Account Paid To" [fieldname=paid_to]
    And I select the "Is Tax Invoice" [fieldname=custom_is_tax_invoice] checkbox
    And I save and submit "Payment Entry"
    Then the current document is a submitted "Payment Entry"
    And the API confirms the "Payment Entry" ledger:
      | Account      | Debit   | Credit  | Party Type | Party               |
      | Cash - DM    | 1020.00 | 0.00    |            |                     |
      | Sales Withholding Tax Receivable - DM | 50.00 | 0.00 | | |
      | Debtors - DM | 0.00    | 1070.00 | Customer   | Vance Refrigeration |
    When I remember this document as "undue-payment"
    And I open the "Sales VAT Entry" list
    And I filter field "Tax Invoice Number" [fieldname=tax_invoice_number] by remembered document "undue-payment"
    And I open row 1 in the list
    Then the current document is a submitted "Sales VAT Entry"
    And field "Customer" [fieldname=party] is filled with "Vance Refrigeration"
    And field "Source Document Type" is filled with "Payment Entry"
    And field "Source Document" is filled with remembered document "undue-payment"
    And field "Tax Invoice Number" is filled with remembered document "undue-payment"
    And field "Tax Invoice Date" is today's date
    And field "Posting Date" [fieldname=report_date] is today's date
    And field "VAT Account" is filled with "Output VAT - DM"
    And table "VAT Details" [fieldname=vat_details] has 1 row
    And field "VAT Category" in row 1 of "VAT Details" [fieldname=vat_details] is filled with "Taxable"
    And field "VAT Rate" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 7
    And field "VAT Base" [fieldname=tax_base] has numeric value 1000
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 70
    And the API confirms the "Sales VAT Entry" ledger:
      | Account               | Debit | Credit | Party Type | Party |
      | Undue Output VAT - DM | 70.00 | 0.00   |            |       |
      | Output VAT - DM       | 0.00  | 70.00  |            |       |
