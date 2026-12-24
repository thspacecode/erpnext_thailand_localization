@tax-adjustment
Feature: Sales credit and debit notes
  Value-only adjustments keep the original invoice as their tax reference.
  Credit notes reduce value and VAT. Debit notes increase value and VAT.
  Each corrected value compares this adjustment with the original invoice only.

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
      | Field       | Value        |
      | charge_type | On Net Total |
      | rate        | 7            |

  Scenario: Submit a value-only Credit Note and recognize signed VAT
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    When I remember this document as "original-invoice"
    And I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select the "Is Tax Adjustment Note" [fieldname=custom_is_tax_adjustment_note] checkbox
    And I select "Credit Note" in select field "Tax Adjustment Type" [fieldname=custom_tax_adjustment_type]
    And I select remembered document "original-invoice" in link field "Tax Adjustment Against" [fieldname=custom_tax_adjustment_against]
    And I select "The original price was calculated too high." in link field "Tax Adjustment Reason" [fieldname=custom_tax_adjustment_reason]
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "-1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "100" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    And field "Tax Adjustment Against" [fieldname=custom_tax_adjustment_against] is filled with remembered document "original-invoice"
    And the "Update Stock" [fieldname=update_stock] checkbox is cleared
    And field "Is Return" [fieldname=is_return] is hidden
    And document field "is_return" has numeric value 1
    And document field "return_against" is empty
    And field "Original Value" [fieldname=custom_tax_adjustment_original_value] has numeric value 1000
    And field "Corrected Value" [fieldname=custom_tax_adjustment_corrected_value] has numeric value 900
    And field "Value Difference" [fieldname=custom_tax_adjustment_value_difference] has numeric value -100
    And field "VAT Difference" [fieldname=custom_tax_adjustment_vat_difference] has numeric value -7
    And document field "is_debit_note" has numeric value 0
    And the API confirms the "Sales Invoice" ledger:
      | Account         | Debit | Credit | Party Type | Party               |
      | Debtors - DM    | 0     | 107    | Customer   | Vance Refrigeration |
      | Sales - DM      | 100   | 0      |            |                     |
      | Output VAT - DM | 7     | 0      |            |                     |
    When I remember this document as "adjustment-invoice"
    And I click the "Connections" tab
    And I click "Sales VAT Entry" in the connections
    And I open row 1 in the list
    Then the current document is a submitted "Sales VAT Entry"
    And field "VAT Entry Type" is filled with "Credit Note"
    And field "Original Document Type" is filled with "Sales Invoice"
    And field "Original Document" is filled with remembered document "original-invoice"
    And field "Source Document Type" is filled with "Sales Invoice"
    And field "Source Document" is filled with remembered document "adjustment-invoice"
    And field "Tax Invoice Number" is filled with remembered document "adjustment-invoice"
    And field "VAT Base" [fieldname=tax_base] has numeric value -100
    And field "VAT Amount" [fieldname=tax_amount] has numeric value -7
    And the API confirms no ledger entries for the "Sales VAT Entry"

  Scenario: Submit a value-only Debit Note and recognize signed VAT
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    When I remember this document as "original-invoice"
    And I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select the "Is Tax Adjustment Note" [fieldname=custom_is_tax_adjustment_note] checkbox
    And I select "Debit Note" in select field "Tax Adjustment Type" [fieldname=custom_tax_adjustment_type]
    And I select remembered document "original-invoice" in link field "Tax Adjustment Against" [fieldname=custom_tax_adjustment_against]
    And I select "The original price was calculated too low." in link field "Tax Adjustment Reason" [fieldname=custom_tax_adjustment_reason]
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "100" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    Then the current document is a submitted "Sales Invoice"
    And field "Tax Adjustment Against" [fieldname=custom_tax_adjustment_against] is filled with remembered document "original-invoice"
    And the "Update Stock" [fieldname=update_stock] checkbox is cleared
    And field "Is Return" [fieldname=is_return] is hidden
    And document field "is_return" has numeric value 0
    And document field "return_against" is empty
    And field "Original Value" [fieldname=custom_tax_adjustment_original_value] has numeric value 1000
    And field "Corrected Value" [fieldname=custom_tax_adjustment_corrected_value] has numeric value 1100
    And field "Value Difference" [fieldname=custom_tax_adjustment_value_difference] has numeric value 100
    And field "VAT Difference" [fieldname=custom_tax_adjustment_vat_difference] has numeric value 7
    And document field "is_debit_note" has numeric value 0
    And the API confirms the "Sales Invoice" ledger:
      | Account         | Debit | Credit | Party Type | Party               |
      | Debtors - DM    | 107   | 0      | Customer   | Vance Refrigeration |
      | Sales - DM      | 0     | 100    |            |                     |
      | Output VAT - DM | 0     | 7      |            |                     |
    When I remember this document as "adjustment-invoice"
    And I click the "Connections" tab
    And I click "Sales VAT Entry" in the connections
    And I open row 1 in the list
    Then the current document is a submitted "Sales VAT Entry"
    And field "VAT Entry Type" is filled with "Debit Note"
    And field "Original Document Type" is filled with "Sales Invoice"
    And field "Original Document" is filled with remembered document "original-invoice"
    And field "Source Document Type" is filled with "Sales Invoice"
    And field "Source Document" is filled with remembered document "adjustment-invoice"
    And field "Tax Invoice Number" is filled with remembered document "adjustment-invoice"
    And field "VAT Base" [fieldname=tax_base] has numeric value 100
    And field "VAT Amount" [fieldname=tax_amount] has numeric value 7
    And the API confirms no ledger entries for the "Sales VAT Entry"
