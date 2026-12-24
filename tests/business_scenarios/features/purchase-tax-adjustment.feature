@tax-adjustment
Feature: Purchase credit and debit notes
  Value-only adjustments keep the original invoice as their tax reference.
  Credit notes reduce value and VAT. Debit notes increase value and VAT.
  Each corrected value compares this adjustment with the original invoice only.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field | Value |
      | default_currency | THB |
      | custom_enable_vat | 1 |
      | custom_purchase_value_added_tax_account | Input VAT - DM |
    And "Company" "Dunder Mifflin" has one row in "custom_purchase_vat_templates" where "tax_template" is "Thai VAT Regular - DM" with field values:
      | Field | Value |
      | tax_template | Thai VAT Regular - DM |
    And "Purchase Taxes and Charges Template" "Thai VAT Regular - DM" has one row in "taxes" where "account_head" is "Input VAT - DM" with field values:
      | Field | Value |
      | charge_type | On Net Total |
      | rate | 7 |
      | category | Total |
      | add_deduct_tax | Add |

  Scenario Outline: Submit a value-only <Note> and recognize signed VAT
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Purchase Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "original-bill"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    And I save and submit "Purchase Invoice"
    Then the current document is a submitted "Purchase Invoice"
    When I remember this document as "original-invoice"
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select the "Is Tax Adjustment Note" [fieldname=custom_is_tax_adjustment_note] checkbox
    And I select "<Note>" in select field "Tax Adjustment Type" [fieldname=custom_tax_adjustment_type]
    And I select remembered document "original-invoice" in link field "Tax Adjustment Against" [fieldname=custom_tax_adjustment_against]
    And I select "<Reason>" in link field "Tax Adjustment Reason" [fieldname=custom_tax_adjustment_reason]
    And I select "INSTALLATION-SERVICE" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "<Quantity>" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "100" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Purchase Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "adjustment-bill"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    And I save and submit "Purchase Invoice"
    Then the current document is a submitted "Purchase Invoice"
    And field "Tax Adjustment Against" [fieldname=custom_tax_adjustment_against] is filled with remembered document "original-invoice"
    And the "Update Stock" [fieldname=update_stock] checkbox is cleared
    And the "Is Return" [fieldname=is_return] checkbox is <Return>
    And document field "return_against" is empty
    And field "Original Value" [fieldname=custom_tax_adjustment_original_value] has numeric value 1000
    And field "Corrected Value" [fieldname=custom_tax_adjustment_corrected_value] has numeric value <Corrected>
    And field "Value Difference" [fieldname=custom_tax_adjustment_value_difference] has numeric value <Difference>
    And field "VAT Difference" [fieldname=custom_tax_adjustment_vat_difference] has numeric value <VAT>
    And the API confirms the "Purchase Invoice" ledger:
      | Account | Debit | Credit | Party Type | Party |
      | Creditors - DM | <Party Debit> | <Party Credit> | Supplier | Hammermill Paper Company |
      | Installation Expense - DM | <Net Debit> | <Net Credit> | | |
      | Input VAT - DM | <VAT Debit> | <VAT Credit> | | |
    When I remember this document as "adjustment-invoice"
    And I open the document in link field "Purchase VAT Entry" [fieldname=custom_purchase_vat_entry]
    Then the current document is a submitted "Purchase VAT Entry"
    And field "Source Document Type" is filled with "Purchase Invoice"
    And field "Source Document" is filled with remembered document "adjustment-invoice"
    And field "Tax Invoice Number" is filled with remembered document "adjustment-bill"
    And field "VAT Base" [fieldname=tax_base] has numeric value <Difference>
    And field "VAT Amount" [fieldname=tax_amount] has numeric value <VAT>
    And the API confirms no ledger entries for the "Purchase VAT Entry"

    Examples:
      | Note | Reason | Quantity | Return | Corrected | Difference | VAT | Party Debit | Party Credit | Net Debit | Net Credit | VAT Debit | VAT Credit |
      | Credit Note | The original price was calculated too high. | -1 | selected | 900 | -100 | -7 | 107 | 0 | 0 | 100 | 0 | 7 |
      | Debit Note | The original price was calculated too low. | 1 | cleared | 1100 | 100 | 7 | 0 | 107 | 100 | 0 | 7 | 0 |
