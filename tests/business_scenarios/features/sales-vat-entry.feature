Feature: Create Sales VAT Entry
  Tests regular, zero-rated, and exempt Sales VAT Entry creation from Sales Invoices.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field                                | Value           |
      | default_currency                     | THB             |
      | custom_enable_vat                    | 1               |
      | custom_sales_value_added_tax_account | Output VAT - DM |
    And "Company" "Dunder Mifflin" has one row in "custom_sales_vat_templates" where "tax_template" is "Thai VAT Regular - DM" with field values:
      | Field        | Value                 |
      | tax_template | Thai VAT Regular - DM |
    And "Sales Taxes and Charges Template" "Thai VAT Regular - DM" has one row in "taxes" where "account_head" is "Output VAT - DM" with field values:
      | Field                  | Value        |
      | rate                   | 7            |

  Scenario: Creating Sales VAT Entry Regular Sales VAT
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    And the API confirms the "Sales Invoice" ledger:
      | Account         | Debit   | Credit  | Party Type | Party               |
      | Debtors - DM    | 1070.00 | 0.00    | Customer   | Vance Refrigeration |
      | Sales - DM      | 0.00    | 1000.00 |            |                     |
      | Output VAT - DM | 0.00    | 70.00   |            |                     |
    When I remember this document as "regular-sales-invoice"
    And I click the "Connections" tab
    And I click "Sales VAT Entry" in the connections
    And I open row 1 in the list
    Then the current document is a submitted "Sales VAT Entry"
    And field "Company" is filled with "Dunder Mifflin"
    And field "Customer" [fieldname=party] is filled with "Vance Refrigeration"
    And field "Source Document Type" is filled with "Sales Invoice"
    And field "Source Document" is filled with remembered document "regular-sales-invoice"
    And field "Tax Invoice Number" is filled with remembered document "regular-sales-invoice"
    And field "Tax Invoice Date" is today's date
    And field "Posting Date" [fieldname=report_date] is today's date
    And field "VAT Account" is filled with "Output VAT - DM"
    And table "VAT Details" [fieldname=vat_details] has 1 row
    And field "VAT Category" in row 1 of "VAT Details" [fieldname=vat_details] is filled with "Taxable"
    And field "VAT Base" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 1000
    And field "VAT Rate" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 7
    And field "VAT Amount" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 70
    And field "VAT Base" [fieldname=tax_base] has numeric value 1000
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 70
    And the API confirms no ledger entries for the "Sales VAT Entry"

  Scenario: Creating Sales VAT Entry 0% Sales VAT
    Given "Company" "Dunder Mifflin" has one row in "custom_sales_vat_templates" where "tax_template" is "Thai VAT 0% - DM" with field values:
      | Field        | Value             |
      | tax_template | Thai VAT 0% - DM  |
    And "Sales Taxes and Charges Template" "Thai VAT 0% - DM" has one row in "taxes" where "account_head" is "Output VAT - DM" with field values:
      | Field | Value |
      | rate  | 0     |
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT 0% - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    When I remember this document as "zero-rated-sales-invoice"
    And I click the "Connections" tab
    And I click "Sales VAT Entry" in the connections
    And I open row 1 in the list
    Then the current document is a submitted "Sales VAT Entry"
    And field "Customer" [fieldname=party] is filled with "Vance Refrigeration"
    And field "Source Document Type" is filled with "Sales Invoice"
    And field "Source Document" is filled with remembered document "zero-rated-sales-invoice"
    And field "Tax Invoice Number" is filled with remembered document "zero-rated-sales-invoice"
    And field "VAT Account" is filled with "Output VAT - DM"
    And table "VAT Details" [fieldname=vat_details] has 1 row
    And field "VAT Category" in row 1 of "VAT Details" [fieldname=vat_details] is filled with "Zero Rated"
    And field "VAT Base" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 1000
    And field "VAT Rate" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 0
    And field "VAT Amount" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 0
    And field "VAT Base" [fieldname=tax_base] has numeric value 1000
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 0
    And the API confirms no ledger entries for the "Sales VAT Entry"

  Scenario: Creating Sales VAT Entry Exempt Sales VAT
    Given "Item" "DELIVERY-SERVICE" has one row in "taxes" where "item_tax_template" is "VAT Exempt - DM" with field values:
      | Field             | Value           |
      | item_tax_template | VAT Exempt - DM |
    And "Item Tax Template" "VAT Exempt - DM" has one row in "taxes" where "tax_type" is "Output VAT - DM" with field values:
      | Field          | Value |
      | tax_rate       | 0     |
      | not_applicable | 1     |
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "DELIVERY-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I add a row to "Items" [fieldname=items]
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 2 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 2 in "Items" [fieldname=items]
    And I enter "2000" in field "Rate" [fieldname=rate] of row 2 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    And field "Total Taxes and Charges" [fieldname=total_taxes_and_charges] has numeric value 140
    And field "Grand Total" [fieldname=grand_total] has numeric value 3140
    And the API confirms the "Sales Invoice" ledger:
      | Account         | Debit   | Credit  | Party Type | Party               |
      | Debtors - DM    | 3140.00 | 0.00    | Customer   | Vance Refrigeration |
      | Sales - DM      | 0.00    | 3000.00 |            |                     |
      | Output VAT - DM | 0.00    | 140.00  |            |                     |
    When I remember this document as "exempt-sales-invoice"
    And I click the "Connections" tab
    And I click "Sales VAT Entry" in the connections
    And I open row 1 in the list
    Then the current document is a submitted "Sales VAT Entry"
    And field "Customer" [fieldname=party] is filled with "Vance Refrigeration"
    And field "Source Document Type" is filled with "Sales Invoice"
    And field "Source Document" is filled with remembered document "exempt-sales-invoice"
    And field "Tax Invoice Number" is filled with remembered document "exempt-sales-invoice"
    And field "VAT Account" is filled with "Output VAT - DM"
    And table "VAT Details" [fieldname=vat_details] has 2 rows
    And field "VAT Category" in row 1 of "VAT Details" [fieldname=vat_details] is filled with "Exempt"
    And field "VAT Base" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 1000
    And field "VAT Rate" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 0
    And field "VAT Amount" in row 1 of "VAT Details" [fieldname=vat_details] has numeric value 0
    And field "VAT Category" in row 2 of "VAT Details" [fieldname=vat_details] is filled with "Taxable"
    And field "VAT Base" in row 2 of "VAT Details" [fieldname=vat_details] has numeric value 2000
    And field "VAT Rate" in row 2 of "VAT Details" [fieldname=vat_details] has numeric value 7
    And field "VAT Amount" in row 2 of "VAT Details" [fieldname=vat_details] has numeric value 140
    And field "VAT Base" [fieldname=tax_base] has numeric value 3000
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 140
    And the API confirms no ledger entries for the "Sales VAT Entry"
