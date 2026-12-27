# School Management System | 20.0.2.0.0

## Local release checks on 27 December 2026

Odoo 20 Community, Python 3.12, PostgreSQL 16.2 and WeasyPrint 70.0. All records were fictional. The school application was loaded from just one custom add-on folder.

| Check | Observed result |
| --- | --- |
| New installation and single-module update | Odoo reported 110 tests on installation and 108 on update, with zero failures and zero errors on both runs. |
| Odoo registry | One installed school application. The only Odoo dependencies are base, mail, web, portal and account. Six school roles and the dashboard menu resolved. No obsolete school references remained in active views. |
| Existing complete bundle | Converted an empty school and a populated test copy from the previous package. The populated copy included 32 pupils and 33 enrollments. Also tested with the new module already listed as uninstalled, then repeated the update. |
| Record comparison | Matched 1,332 rows in 43 tables before and after conversion. Compared the public school tables and account_move, account_move_line, account_payment and account_partial_reconcile, excluding write_uid and write_date. Also compared 310 distinct name, model and record combinations for non-model external references, plus the school sequence values. |
| Dashboard | Opened Students, Attendance, Fees, Quizzes, Exams, Results, Timetable, School events and Parent portal from a populated school. Tested the empty school and demo under different staff permissions. Checked the sidebar at phone width, chart filters, setup links, four sample CSVs and PDF/XLSX exports. |
| Portal and history | Checked Grade 7-A after promotion to Grade 8-B. Verified ₹30,000 billed, ₹20,000 received, ₹10,000 due, 92% attendance and 440/500 marks. Checked the family view, report card, receipt, announcements, homework and selected recipients. |
| Native test example | Loaded the 32-pupil example in a disposable database with Odoo demo data. A second run detected the completed example and skipped creation. |

## Reproduce the installation tests

Use a new disposable database and the server requirements in README.md. Substitute your configuration file and the name of your disposable database.

```sh
python odoo-bin -c "C:/Odoo/odoo.conf" -d SCHOOL_QA -i all_in_one_school_management --test-tags /all_in_one_school_management --stop-after-init
python odoo-bin -c "C:/Odoo/odoo.conf" -d SCHOOL_QA -u all_in_one_school_management --test-tags /all_in_one_school_management --stop-after-init
```

For a conversion rehearsal, follow the one-time instructions in README.md on a restored staging copy and compare your own records and access permissions. The release checks cover the local Community test system. They do not certify another installation, hosting environment, localized accounting, bespoke extensions, production volume or an Odoo Apps listing.
