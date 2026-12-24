Feature: Create PP30 regular and additional filings
  Tests automatic Company and address selection, separate three-months-ago and previous-month bootstrap VAT entries, purchase VAT allocation, and bank payment.
  These scenarios run in order, once per bootstrap dataset.
  The additional filing removes whole entries from the regular filing and adds late-discovered invoices.
  Settlement boxes are mutually exclusive; box 10 is not allowed for additional filings.

  Background:
    Given I am logged in to Desk
    And "Thai Localization Settings" "Thai Localization Settings" has field values:
      | Field              | Value              |
      | revenue_department | Revenue Department |
    And "Company" "Dunder Mifflin" has field values:
      | Field                                     | Value                           |
      | custom_enable_vat                         | 1                               |
      | custom_enable_purchase_vat_pending_allocation | 1                           |
      | custom_purchase_vat_pending_allocation_account | Pending Purchase VAT - DM |
      | custom_sales_value_added_tax_account      | Output VAT - DM                 |
      | custom_purchase_value_added_tax_account   | Input VAT - DM                  |
      | custom_vat_payable_account                | VAT Payable - DM                |
      | custom_vat_credit_carried_forward_account | VAT Credit Carried Forward - DM |


  Scenario: Submit and complete a regular filing when purchase VAT exceeds sales VAT
    Given these unfiled bootstrap VAT invoices exist for the three-months-ago month:
      | Doctype          | Reference | Party             | Base  | VAT  | VAT Entry Alias |
      | Sales Invoice    | EXCESS    | Lackawanna County | 14500 | 1015 | excess-sales    |
      | Purchase Invoice | EXCESS    | Athlead           | 33800 | 2366 | excess-purchase |
    When I add "PP30 Filing"
    And I click the "Details" tab
    And I select "Regular Filing" in select field "Filing Type"
    And I enter the Buddhist year from 3 months ago in field "Tax Year (Buddhist Era)"
    And I select the month from 3 months ago in select field "Tax Month"
    And I click the "Filing Detail" tab
    And I select "Late Filing" in select field "Filing Timeliness"
    And I enter today's date in field "Filing Date"
    And I enter "BDD-PP30-EXCESS" in field "Filing Reference No"
    And I click the "Sales VAT" tab
    And I click "Get Sales VAT Entry"
    And I enter the date range from 3 months ago in field "Tax Invoice Date" [fieldname=invoice_range] in the dialog
    And I select these remembered documents in the entry selector:
      | Alias        |
      | excess-sales |
    And I click "Get Entries" in the dialog
    Then table "Sales VAT Entry" [fieldname=sales_entries] has 1 row
    And field "5. Output VAT" [fieldname=output_vat] has numeric value 1015
    When I click the "Purchase VAT" tab
    And I click "Get Purchase VAT Entry"
    And I enter the date range from 3 months ago in field "Tax Invoice Date" [fieldname=invoice_range] in the dialog
    And I select these remembered documents in the entry selector:
      | Alias           |
      | excess-purchase |
    And I click "Get Entries" in the dialog
    Then table "Purchase VAT Entry" [fieldname=purchase_entries] has 1 row
    And field "6. Monthly Purchases" [fieldname=purchase_amount] has numeric value 33800
    And field "7. Input VAT" [fieldname=input_vat] has numeric value 2366
    When I click the "VAT Summary" tab
    Then field "8. VAT Payable Before Credit" [fieldname=vat_payable_before_credit] has numeric value 0
    And field "9. Excess VAT Before Credit" [fieldname=excess_vat_before_credit] has numeric value 1351
    And field "10. Credit Carried Forward" [fieldname=carried_forward_credit] has numeric value 0
    And field "11. VAT Payable After Credit" [fieldname=vat_payable] has numeric value 0
    And field "12. Excess VAT After Credit" [fieldname=excess_vat] has numeric value 1351
    When I save and submit "PP30 Filing"
    Then the current document is a submitted "PP30 Filing"
    And the API confirms the "PP30 Filing" ledger:
      | Account                         | Debit | Credit | Party Type | Party |
      | Output VAT - DM                  | 1015  | 0      |            |       |
      | Input VAT - DM                   | 0     | 2366   |            |       |
      | VAT Credit Carried Forward - DM  | 1351  | 0      |            |       |
    When I click "Mark Complete"
    And I enter today's date in field "Confirmation Date" [fieldname=confirmation_date] in the dialog
    And I enter "Excess input VAT carried forward. No payment due." in field "Confirmation Reference / Note" in the dialog
    And I click "Mark Complete" in the dialog
    And I click the "Filing Detail" tab
    Then field "Filing Status" [fieldname=filing_status] is filled with "Complete (No-Payment)"


  Scenario: Submit a regular filing with VAT payable
    Given these unfiled bootstrap VAT invoices exist for the previous month:
      | Doctype          | Reference                | Party                    | Base  | VAT   | VAT Entry Alias        |
      | Sales Invoice    | REGULAR                  | Vance Refrigeration      | 70500 | 4935  | sales-regular          |
      | Sales Invoice    | ZERO                     | Dunmore High School      | 13500 | 0     | sales-zero             |
      | Sales Invoice    | EXEMPT                   | Mr. Deckert              | 5400  | 0     | sales-exempt           |
      | Sales Invoice    | OMITTED                  | Lackawanna County        | 14500 | 1015  | sales-omitted          |
      | Sales Invoice    | PAYMENT                  | Vance Refrigeration      | 22500 | 1575  | sales-payment          |
      | Purchase Invoice | REGULAR                  | Athlead                  | 12800 | 896   | purchase-regular       |
      | Purchase Invoice | ADD-ENTRY                | Serenity by Jan          | 21000 | 1470  | purchase-add-entry     |
      | Purchase Invoice | ALLOCATION               | Hammermill Paper Company | 8750  | 612.5 | purchase-allocation    |
      | Purchase Invoice | DISALLOWED-DEDUCTIBLE    | Aaron Grandy             | 5700  | 399   | purchase-deductible    |
      | Purchase Invoice | DISALLOWED-NONDEDUCTIBLE | Athlead                  | 7300  | 511   | purchase-nondeductible |
    When I add "PP30 Filing"
    And I click the "Details" tab
    Then field "Company" is filled with "Dunder Mifflin"
    And field "Company Address" [fieldname=company_tax_address] is filled with "Dunder Mifflin-Billing"
    When I select "Regular Filing" in select field "Filing Type"
    And I click the "Filing Detail" tab
    And I select "On-time Filing" in select field "Filing Timeliness"
    And I enter today's date in field "Filing Date"
    And I enter "BDD-PP30-REGULAR" in field "Filing Reference No"
    And I click the "Sales VAT" tab
    And I click "Get Sales VAT Entry"
    Then the entry selector contains these remembered documents:
      | Alias         |
      | sales-regular |
      | sales-zero    |
      | sales-exempt  |
      | sales-omitted |
      | sales-payment |
    When I select these remembered documents in the entry selector:
      | Alias         |
      | sales-regular |
      | sales-zero    |
      | sales-exempt  |
      | sales-omitted |
      | sales-payment |
    And I click "Get Entries" in the dialog
    Then table "Sales VAT Entry" [fieldname=sales_entries] has 5 rows
    And field "1. Monthly Sales" [fieldname=sales_amount] has numeric value 126400
    And field "4. Taxable Sales" [fieldname=taxable_sales] has numeric value 107500
    And field "5. Output VAT" [fieldname=output_vat] has numeric value 7525
    And field "2. Zero-Rated Sales" [fieldname=zero_rated_sales] has numeric value 13500
    And field "3. Exempt Sales" [fieldname=exempt_sales] has numeric value 5400
    When I click the "Purchase VAT" tab
    And I click "Get Purchase VAT Entry"
    Then the entry selector contains exactly these remembered documents:
      | Alias                  |
      | purchase-regular       |
      | purchase-add-entry     |
      | purchase-allocation    |
      | purchase-deductible    |
      | purchase-nondeductible |
    When I select all entries in the entry selector
    And I click "Get Entries" in the dialog
    Then table "Purchase VAT Entry" [fieldname=purchase_entries] has 5 rows
    When I enter "60" in field "Claimable VAT (%)" [fieldname=allocation_percentage] of the row for remembered document "purchase-allocation" in "Purchase VAT Entry" [fieldname=purchase_entries]
    And I enter "0" in field "Claimable VAT (%)" [fieldname=allocation_percentage] of the row for remembered document "purchase-deductible" in "Purchase VAT Entry" [fieldname=purchase_entries]
    And I enter "0" in field "Claimable VAT (%)" [fieldname=allocation_percentage] of the row for remembered document "purchase-nondeductible" in "Purchase VAT Entry" [fieldname=purchase_entries]
    Then field "6. Monthly Purchases" [fieldname=purchase_amount] has numeric value 39050
    And field "7. Input VAT" [fieldname=input_vat] has numeric value 2733.5
    When I click the "VAT Summary" tab
    Then field "8. VAT Payable Before Credit" [fieldname=vat_payable_before_credit] has numeric value 4791.5
    And field "11. VAT Payable After Credit" [fieldname=vat_payable] has numeric value 4791.5
    And field "12. Excess VAT After Credit" [fieldname=excess_vat] has numeric value 0
    When I save and submit "PP30 Filing"
    Then the current document is a submitted "PP30 Filing"
    And the API confirms the "PP30 Filing" ledger:
      | Account                                       | Debit | Credit | Party Type | Party              |
      | Output VAT - DM                               | 7525  | 0      |            |                    |
      | Input VAT - DM                                | 367.5 | 2733.5 |            |                    |
      | Pending Purchase VAT - DM                     | 0     | 1522.5 |            |                    |
      | Audit Fees - DM                       | 245   | 0      |            |                    |
      | Non-claimable VAT Deductible Expense - DM     | 399   | 0      |            |                    |
      | Non-claimable VAT Non-deductible Expense - DM | 511   | 0      |            |                    |
      | VAT Payable - DM                              | 0     | 4791.5 | Supplier   | Revenue Department |
    When I remember this document as "regular-filing"
    And I click "Make Payment" in the "Actions" menu
    And I select "Development Bank - DM" in link field "Bank Account" [fieldname=bank_account] in the dialog
    And I enter a unique value in field "Payment Reference" [fieldname=reference_no] in the dialog and remember it as "payment-reference"
    And I enter today's date in field "Reference Date" [fieldname=reference_date] in the dialog
    And I click "Make Payment" in the dialog
    And I submit "Journal Entry"
    Then the current document is a submitted "Journal Entry"
    And the API confirms the "Journal Entry" ledger:
      | Account               | Debit  | Credit | Party Type | Party              |
      | VAT Payable - DM      | 4791.5 | 0      | Supplier   | Revenue Department |
      | Development Bank - DM | 0      | 4791.5 |            |                    |
    When I remember this document as "filing-payment"
    And I open remembered "PP30 Filing" document "regular-filing"
    And I click the "Filing Detail" tab
    Then field "Payment Journal Entry" is filled with remembered document "filing-payment"


  Scenario: Submit an additional filing with all six correction types, surcharge, and penalty
    Given a submitted regular filing exists for the previous month and I remember it as "original-filing"
    And these filed bootstrap VAT invoices exist for the previous month:
      | Doctype          | Reference | Party                    | Base  | VAT  | VAT Entry Alias   |
      | Sales Invoice    | REGULAR   | Vance Refrigeration      | 70500 | 4935 | remove-sales      |
      | Sales Invoice    | ZERO      | Dunmore High School      | 13500 | 0    | remove-zero       |
      | Sales Invoice    | EXEMPT    | Mr. Deckert              | 5400  | 0    | remove-exempt     |
      | Purchase Invoice | REGULAR   | Athlead                  | 12800 | 896  | remove-purchase   |
    And these unfiled bootstrap VAT invoices exist for the current month:
      | Doctype          | Reference  | Party                    | Base  | VAT  | VAT Entry Alias |
      | Sales Invoice    | ADDITIONAL | Lackawanna County        | 18000 | 1260 | add-sales       |
      | Purchase Invoice | ADDITIONAL | Hammermill Paper Company | 4000  | 280  | add-purchase    |
    When I add "PP30 Filing"
    And I click the "Details" tab
    And I select "Additional Filing" in select field "Filing Type"
    And I enter "1" in field "Additional Filing Number"
    And I select remembered document "original-filing" in link field "Original Filing"
    And I enter "Report-only correction covering all six official correction types." in field "Adjustment Summary"
    And I click "Save"
    And I click the "Filing Detail" tab
    And I enter today's date in field "Filing Date"
    And I enter "BDD-ADDITIONAL-ALL-REASONS" in field "Filing Reference No"
    And I click the "Sales VAT" tab
    And I add a row to "Sales VAT Adjustment"
    And I select "Add Sales VAT" in select field "Action" of row 1 in "Sales VAT Adjustment"
    And I select remembered document "add-sales" in field "Source Name" of row 1 in "Sales VAT Adjustment"
    And I add a row to "Sales VAT Adjustment"
    And I select "Remove Purchase VAT" in select field "Action" of row 2 in "Sales VAT Adjustment"
    And I select remembered document "remove-purchase" in field "Source Name" of row 2 in "Sales VAT Adjustment"
    Then field "1.1 Underdeclared Sales" [fieldname=sales_underdeclared_amount] has numeric value 18000
    And field "1.2 Overdeclared Purchases" [fieldname=purchases_overdeclared_amount] has numeric value 12800
    When I click the "Purchase VAT" tab
    And I add a row to "Purchase VAT Adjustment"
    And I select "Add Purchase VAT" in select field "Action" of row 1 in "Purchase VAT Adjustment"
    And I select remembered document "add-purchase" in field "Source Name" of row 1 in "Purchase VAT Adjustment"
    And I add a row to "Purchase VAT Adjustment"
    And I select "Remove Sales VAT" in select field "Action" of row 2 in "Purchase VAT Adjustment"
    And I select remembered document "remove-sales" in field "Source Name" of row 2 in "Purchase VAT Adjustment"
    And I add a row to "Purchase VAT Adjustment"
    And I select "Remove Sales VAT" in select field "Action" of row 3 in "Purchase VAT Adjustment"
    And I select remembered document "remove-zero" in field "Source Name" of row 3 in "Purchase VAT Adjustment"
    And I add a row to "Purchase VAT Adjustment"
    And I select "Remove Sales VAT" in select field "Action" of row 4 in "Purchase VAT Adjustment"
    And I select remembered document "remove-exempt" in field "Source Name" of row 4 in "Purchase VAT Adjustment"
    Then field "6.1 Underdeclared Purchases" [fieldname=purchases_underdeclared_amount] has numeric value 4000
    And field "6.2 Overdeclared Sales" [fieldname=sales_overdeclared_amount] has numeric value 70500
    And field "6. Monthly Purchases" [fieldname=purchase_amount] has numeric value 74500
    And field "7. Input VAT" [fieldname=input_vat] has numeric value 5215
    When I click the "Sales VAT" tab
    Then field "1. Monthly Sales" [fieldname=sales_amount] has numeric value 49700
    And field "2. Zero-Rated Sales" [fieldname=zero_rated_sales] has numeric value 13500
    And field "3. Exempt Sales" [fieldname=exempt_sales] has numeric value 5400
    And field "4. Taxable Sales" [fieldname=taxable_sales] has numeric value 30800
    And field "5. Output VAT" [fieldname=output_vat] has numeric value 2156
    When I click the "VAT Summary" tab
    And I enter "100" in field "13. Surcharge" [fieldname=surcharge]
    And I enter "200" in field "14. Penalty" [fieldname=penalty]
    And I click the "More Info" tab
    And I click the "Adjustment Accounting" tab
    And I select the "Adjustment Without Accounting Entry" checkbox
    And I enter "Report-only development example. No accounting entry is requested for this scenario." in field "No Accounting Entry Reason"
    And I click the "More Info" tab
    And I expand the "Notes" section
    And I enter "Late-discovered invoices and reversal of incorrectly reported whole VAT entries." in field "Remarks"
    And I click "Save"
    And I click the "VAT Summary" tab
    Then field "8. VAT Payable Before Credit" [fieldname=vat_payable_before_credit] has numeric value 0
    And field "9. Excess VAT Before Credit" [fieldname=excess_vat_before_credit] has numeric value 3059
    And field "11. VAT Payable After Credit" [fieldname=vat_payable] has numeric value 0
    And field "12. Excess VAT After Credit" [fieldname=excess_vat] has numeric value 3059
    And field "13. Surcharge" [fieldname=surcharge] has numeric value 100
    And field "14. Penalty" [fieldname=penalty] has numeric value 200
    And field "15. Total Payable Including Surcharge and Penalty" [fieldname=total_payable] has numeric value 0
    And field "16. Excess After Surcharge and Penalty" [fieldname=total_excess] has numeric value 2759
    When I submit "PP30 Filing"
    Then the current document is a submitted "PP30 Filing"
    And the API confirms no "GL Entry" linked through "voucher_no" to this document
