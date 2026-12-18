Feature: Create Sales WHT Entry from a customer payment
  A customer withholds tax when paying a Sales Invoice.
  Payment submission creates the Sales WHT Entry automatically.
  An accountant fills the certificate number after submission.
  The certificate stays pending until its date and attachment are also supplied.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field                                | Value                                |
      | custom_enable_sales_withholding_tax   | 1                                    |
      | custom_sales_withholding_tax_account | Sales Withholding Tax Receivable - DM |
    And "Item" "WAREHOUSE-RENT" has field values:
      | Field                                  | Value    |
      | custom_thai_withholding_tax_income_type | 5 ค่าเช่า |

  Scenario: Receive payment and fill the sales withholding tax certificate number
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "WAREHOUSE-RENT" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I select "Thai VAT Regular - DM" in link field "Sales Taxes and Charges Template" [fieldname=taxes_and_charges]
    And I save and submit "Sales Invoice"
    And I remember this document as "sales-invoice"
    And I click "Payment" in the "Create" menu
    And I select "Cash - DM" in link field "Account Paid To" [fieldname=paid_to]
    And I save and submit "Payment Entry"
    Then the current document is a submitted "Payment Entry"
    And the API confirms the "Payment Entry" ledger:
      | Account                              | Debit | Credit | Party Type | Party               |
      | Cash - DM                            | 1020  | 0      |            |                     |
      | Sales Withholding Tax Receivable - DM | 50    | 0      |            |                     |
      | Debtors - DM                         | 0     | 1070   | Customer   | Vance Refrigeration |
    When I remember this document as "customer-payment"
    Then the API finds one submitted "Sales WHT Entry" referencing remembered payment "customer-payment" and remembers it as "sales-wht"
    When I open remembered "Sales WHT Entry" document "sales-wht"
    Then the current document is a submitted "Sales WHT Entry"
    And field "Customer" is filled with "Vance Refrigeration"
    And field "Certificate Status" is filled with "Certificate Pending"
    And field "Certificate Number" is empty
    And field "Payment Date" is today's date
    And field "Total Base Amount" has numeric value 1000
    And field "Total Tax Amount" has numeric value 50
    And table "Items" [fieldname=items] has 1 row
    When I enter a unique value in field "Certificate Number" and remember it as "certificate-number"
    And I click "Update"
    And I reload the page
    Then the current document is a submitted "Sales WHT Entry"
    And field "Certificate Number" is filled with remembered document "certificate-number"
    And field "Certificate Number" is read-only
    And field "Certificate Status" is filled with "Certificate Pending"
    And field "Total Tax Amount" has numeric value 50
