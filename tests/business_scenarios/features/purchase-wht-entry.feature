Feature: Create Purchase WHT Entry from a supplier payment
  Payment submission creates a submitted purchase withholding tax certificate.

  Background:
    Given I am logged in to Desk
    And "Supplier" "Hammermill Paper Company" has field values:
      | Field                                | Value                      |
      | custom_thai_withholding_tax_category | Juristic Person - Domestic |
    And "Item" "WAREHOUSE-RENT" has field values:
      | Field                                  | Value     |
      | custom_thai_withholding_tax_income_type | 5 ค่าเช่า |

  Scenario: Pay a Purchase Invoice and create Purchase WHT Entry
    When I add "Purchase Invoice"
    And I select "Hammermill Paper Company" in link field "Supplier"
    And I select "WAREHOUSE-RENT" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "supplier-invoice"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    And I save and submit "Purchase Invoice"
    And I click "Payment" in the "Create" menu
    And I select "Cash - DM" in link field "Account Paid From" [fieldname=paid_from]
    And I save and submit "Payment Entry"
    Then the current document is a submitted "Payment Entry"
    When I remember this document as "supplier-payment"
    Then the API finds one submitted "Purchase WHT Entry" referencing remembered payment "supplier-payment" and remembers it as "purchase-wht"
    When I open remembered "Purchase WHT Entry" document "purchase-wht"
    Then the current document is a submitted "Purchase WHT Entry"
    And field "Supplier" is filled with "Hammermill Paper Company"
    And field "Payment Date" is today's date
    And field "PND" is filled with "PND 53"
    And field "Total Base Amount" has numeric value 1000
    And field "Total Tax Amount" has numeric value 50
