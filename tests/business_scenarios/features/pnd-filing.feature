Feature: File and pay PND withholding tax
  Use unfiled development bootstrap certificates for the filing month.
  Regular filings use the previous month.
  Additional filings use the paid bootstrap regular filing from two months ago.
  Run on a disposable site after the development bootstrap.
  Each filing consumes its selected WHT items.

  Background:
    Given I am logged in to Desk
    And the site has only Company "Dunder Mifflin"
    And Company "Dunder Mifflin" has only primary address "Dunder Mifflin-Billing"

  Scenario Outline: Regular PND filing from creation to payment
    Given an unfiled "<Doctype>" bootstrap certificate from 1 months ago for "<Supplier>" is remembered as "purchase-wht"
    When I add "<Doctype>"
    And I click the "Details" tab
    And I enter the Buddhist year from 1 months ago in field "Tax Year (Buddhist Era)"
    And I select the month from 1 months ago in select field "Tax Month"
    And I select "Regular Filing" in select field "Filing Type"
    And I select "<Legal Basis>" in select field "Legal Basis"
    And I click "Get Purchase WHT Entry"
    Then the entry selector contains these remembered documents:
      | Alias        |
      | purchase-wht |
    When I select these remembered documents in the entry selector:
      | Alias        |
      | purchase-wht |
    And I click "Get Items" in the dialog
    And I open row 1 in "Items" [fieldname=items]
    Then field "Tax Payment Condition" [fieldname=tax_payment_condition] in the open row displays "Withheld"
    And I close the open row
    And I click the "Filing Detail" tab
    And I select "On-time Filing" in select field "Filing Timeliness"
    And I click "Save"
    And I remember this document as "pnd-filing"
    And I click the "Filing Detail" tab
    And I enter today's date in field "Filed Date"
    And I select "On-time Filing" in select field "Filing Timeliness"
    And I submit "<Doctype>"
    Then the current document is a submitted "<Doctype>"
    And field "Filing Status" is filled with "Submitted"
    And field "Filing Reference No" [fieldname=filing_reference] is empty
    When I enter a unique value in field "Filing Reference No" [fieldname=filing_reference] and remember it as "filing-reference"
    And I click "Update"
    And I click "Make Payment" in the "Actions" menu
    And I select "Development Bank - DM" in link field "Bank Account" [fieldname=bank_account] in the dialog
    And I enter a unique value in field "Payment Reference" [fieldname=reference_no] in the dialog and remember it as "payment-reference"
    And I enter today's date in field "Reference Date" [fieldname=reference_date] in the dialog
    And I click "Make Payment" in the dialog
    And I submit "Journal Entry"
    Then the current document is a submitted "Journal Entry"
    When I remember this document as "filing-payment"
    And I open remembered "<Doctype>" document "pnd-filing"
    And I click the "Filing Detail" tab
    Then field "Payment Journal Entry" is filled with remembered document "filing-payment"
    And field "Filing Status" is filled with "Complete (Paid)"

    Examples:
      | Doctype      | Supplier                 | Legal Basis        |
      | PND3 Filing  | Aaron Grandy             | Section 3 Tredecim |
      | PND53 Filing | Hammermill Paper Company | Section 3 Tredecim |

  Scenario Outline: Additional PND filing from creation to payment
    Given the submitted bootstrap "<Doctype>" regular filing from 2 months ago is remembered as "original-filing"
    When I add "Purchase Invoice"
    And I select "<Supplier>" in link field "Supplier"
    And I select "WAREHOUSE-RENT" in field "Item" [fieldname=item_code] of row 1 in "Items" [fieldname=items]
    And I enter "1" in field "Quantity" [fieldname=qty] of row 1 in "Items" [fieldname=items]
    And I enter "1000" in field "Rate" [fieldname=rate] of row 1 in "Items" [fieldname=items]
    And I enter a unique value in field "Supplier Invoice No" [fieldname=bill_no] and remember it as "supplier-invoice"
    And I enter today's date in field "Supplier Invoice Date" [fieldname=bill_date]
    And I save and submit "Purchase Invoice"
    And I click "Payment" in the "Create" menu
    And I select "Cash - DM" in link field "Account Paid From" [fieldname=paid_from]
    And I enter the first date from 2 months ago in field "Posting Date"
    And I save and submit "Payment Entry"
    And I remember this document as "supplier-payment"
    Then the API finds one submitted "Purchase WHT Entry" referencing remembered payment "supplier-payment" and remembers it as "purchase-wht"
    When I add "<Doctype>"
    And I click the "Details" tab
    And I enter the Buddhist year from 2 months ago in field "Tax Year (Buddhist Era)"
    And I select the month from 2 months ago in select field "Tax Month"
    And I select "Additional Filing" in select field "Filing Type"
    And I enter "1" in field "Additional Filing Number"
    And I select remembered document "original-filing" in link field "Original Filing"
    And I select "<Legal Basis>" in select field "Legal Basis"
    And I click "Get Purchase WHT Entry"
    Then the entry selector contains these remembered documents:
      | Alias        |
      | purchase-wht |
    When I select these remembered documents in the entry selector:
      | Alias        |
      | purchase-wht |
    And I click "Get Items" in the dialog
    And I open row 1 in "Items" [fieldname=items]
    Then field "Tax Payment Condition" [fieldname=tax_payment_condition] in the open row displays "Withheld"
    And I close the open row
    And I click "Save"
    And I remember this document as "pnd-filing"
    And I click "Make Additional Filing Ledger"
    And I submit "Journal Entry"
    Then the current document is a submitted "Journal Entry"
    When I remember this document as "adjustment-journal"
    And I open remembered "<Doctype>" document "pnd-filing"
    And I click the "Filing Detail" tab
    And I enter today's date in field "Filed Date"
    And I submit "<Doctype>"
    Then the current document is a submitted "<Doctype>"
    And field "Filing Status" is filled with "Submitted"
    And field "Filing Reference No" [fieldname=filing_reference] is empty
    When I enter a unique value in field "Filing Reference No" [fieldname=filing_reference] and remember it as "filing-reference"
    And I click "Update"
    And I click "Make Payment" in the "Actions" menu
    And I select "Development Bank - DM" in link field "Bank Account" [fieldname=bank_account] in the dialog
    And I enter a unique value in field "Payment Reference" [fieldname=reference_no] in the dialog and remember it as "payment-reference"
    And I enter today's date in field "Reference Date" [fieldname=reference_date] in the dialog
    And I click "Make Payment" in the dialog
    And I submit "Journal Entry"
    Then the current document is a submitted "Journal Entry"
    When I remember this document as "filing-payment"
    And I open remembered "<Doctype>" document "pnd-filing"
    And I click the "Filing Detail" tab
    Then field "Payment Journal Entry" is filled with remembered document "filing-payment"
    And field "Filing Status" is filled with "Complete (Paid)"

    Examples:
      | Doctype      | Supplier                 | Legal Basis        |
      | PND3 Filing  | Aaron Grandy             | Section 3 Tredecim |
      | PND53 Filing | Hammermill Paper Company | Section 3 Tredecim |

