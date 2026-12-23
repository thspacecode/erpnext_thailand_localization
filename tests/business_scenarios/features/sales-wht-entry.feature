Feature: Create Sales WHT Entry from a customer payment
  A customer withholds tax when paying a Sales Invoice.
  Payment submission creates the Sales WHT Entry automatically.
  An accountant supplies the certificate number, date, and attachment after submission.
  The completed certificate changes the status to Certificate Received.

  Background:
    Given I am logged in to Desk
    And "Company" "Dunder Mifflin" has field values:
      | Field                                | Value                                |
      | custom_enable_sales_withholding_tax   | 1                                    |
      | custom_sales_withholding_tax_account | Sales Withholding Tax Receivable - DM |
    And "Item" "WAREHOUSE-RENT" has field values:
      | Field                                  | Value    |
      | custom_thai_withholding_tax_income_type | 5 ค่าเช่า |

  Scenario: Receive payment and add all sales withholding tax certificate details
    When I add "Sales Invoice"
    And I select "Vance Refrigeration" in link field "Customer"
    And I select "WAREHOUSE-RENT" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    When I save and submit "Sales Invoice"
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
    And section "Certificate Details" [fieldname=certificate_section] is hidden
    And field "Payment Date" is today's date
    And field "Total Base Amount" has numeric value 1000
    And field "Total Tax Amount" has numeric value 50
    And table "Items" [fieldname=items] has 1 row
    When I click "Add WHT Detail" in the "Actions" menu
    And I enter a unique value in field "Certificate Number" [fieldname=certificate_number] in the dialog and remember it as "certificate-number"
    And I enter today's date in field "Certificate Date" [fieldname=certificate_date] in the dialog
    And I upload a test certificate to field "Certificate Attachment" [fieldname=certificate_attachment] in the dialog
    And I click "Submit" in the dialog
    Then action "Add WHT Detail" is absent
    When I reload the page
    Then the current document is a submitted "Sales WHT Entry"
    And section "Certificate Details" [fieldname=certificate_section] is visible
    And field "Certificate Number" is filled with remembered document "certificate-number"
    And field "Certificate Number" is read-only
    And field "Certificate Date" is today's date
    And field "Certificate Date" is read-only
    And field "Certificate Attachment" is read-only
    And field "Certificate Status" is filled with "Certificate Received"
    And action "Add WHT Detail" is absent
    And field "Total Tax Amount" has numeric value 50

  Scenario Outline: Do not create sales WHT for an ineligible customer or an item without WHT setup
    Given "Customer" "<Customer>" has field values:
      | Field                                | Value      |
      | custom_thai_withholding_tax_category | <Category> |
    And "Item" "<Item>" has field values:
      | Field                                  | Value         |
      | custom_thai_withholding_tax_income_type | <Income Type> |
    When I add "Sales Invoice"
    And I select "<Customer>" in link field "Customer"
    And I select "<Item>" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I save and submit "Sales Invoice"
    And I click "Payment" in the "Create" menu
    And I select "Cash - DM" in link field "Account Paid To" [fieldname=paid_to]
    And I save and submit "Payment Entry"
    Then the current document is a submitted "Payment Entry"
    When I remember this document as "customer-payment"
    Then the API finds no "Sales WHT Entry" referencing remembered payment "customer-payment"

    Examples:
      | Customer            | Category                   | Item                  | Income Type |
      | Mr. Deckert         | Individual - Domestic      | WAREHOUSE-RENT        | 5 ค่าเช่า   |
      | Vance Refrigeration | Juristic Person - Domestic | DM-PREMIUM-COPY-PAPER |             |
