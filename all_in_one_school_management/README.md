# School Management System | Odoo 20.0.2.0.0

One Odoo 20 Community application. The single technical directory is `all_in_one_school_management`. It contains admissions and student histories, guardian profiles, classes, teachers, timetable, quizzes, exams, results, attendance, fees, transport, promotion, events, communications, certificates, reports and the parent portal. No other school add-on is needed.

**ગુજરાતી માર્ગદર્શન** — [ઇન્સ્ટોલેશન અને જૂના ડેટા સાથે અપગ્રેડ](docs/Green-Valley-GU.md) · [ચિત્રો સાથે શરૂઆત](docs/Smart-School-Setup-GU.pdf)

## Choose the correct starting point

| School database | Procedure |
| --- | --- |
| No existing school modules | Install once using the fresh installation steps. |
| Old package with all eight school modules installed | Use the one-time conversion below on a restored copy first. Do not use Install or Uninstall. |
| Already running all_in_one_school_management | Use the ordinary update command for this module. |

## Server requirements

Use a host that supports custom Python add-ons, with Odoo 20 Community, PostgreSQL and the built-in modules base, mail, web, portal and account. The tested environment used Python 3.12, PostgreSQL 16.2 and WeasyPrint 70.0. Provide Pango and fonts for the school's languages and currency symbols. From the parent of the module directory, using Odoo's Python environment, run

```sh
python -m pip install -r all_in_one_school_management/requirements.txt
python -c "import xlsxwriter; from weasyprint import HTML; assert HTML(string='School').write_pdf().startswith(b'%PDF')"
```

## Fresh installation

1. Extract the ZIP into a custom add-ons directory so that the file is at `custom_addons/all_in_one_school_management/__manifest__.py`. Include the parent `custom_addons` in the server's addons_path and keep the standard Odoo paths. Avoid a second outer folder.
2. Install the requirements above. Restart Odoo, turn on developer mode, select **Apps → Update Apps List** and install **School Management System**. The alternative command below assumes a stopped service, the folder containing odoo-bin and a configured test database. Change the paths and database name for your server.

```sh
python odoo-bin -c "C:/Odoo/odoo.conf" -d SCHOOL_NEW -i all_in_one_school_management --stop-after-init
```

3. Start Odoo normally. Assign the School administrator role to the person configuring the selected company. Open **School → Configuration → School setup**. Leave Odoo demo records off for a real school. The preview on **School → Dashboard** works without Odoo demo records.

## One-time conversion of a complete eight-module installation

Use this procedure for an existing installation of the previous bundle. The converter checks that all eight add-ons are installed with version numbers from 20.0.1.2.0, 20.0.1.2.1, 20.0.1.3.0 or 20.0.1.3.1. A complete 20.0.1.3.1 package uses a mix of component versions. See [QA](QA.md) for tested cases. A partial installation, a modified schema, outstanding module operations or other dependent custom code requires a separate review first.

1. Back up the database, matching filestore, configuration and previous code together. Restore a separate staging copy with its own add-ons directory and configuration. Record counts, balances, access roles, admission numbers, receipts and published reports for comparison. Keep production separate from staging.
2. **Do not uninstall the school applications.** Stop Odoo for the copy. Move these eight old code folders outside every staging add-ons path. Keep the backups.

   `smart_school_core`, `smart_school_academics`, `smart_school_services`, `smart_school_fees`, `smart_school_operations`, `smart_school_portal`, `smart_school`, `smart_school_communications`.

3. Place only the new school folder in the staging custom add-ons directory as described above and check the requirements. Preserve unrelated add-ons. Adapt any local integrations that rely on old Python imports, external identifiers, views, asset URLs or module dependencies. The new namespace is `all_in_one_school_management`.
4. From the folder containing odoo-bin, use the Odoo Python environment. Substitute your test configuration, restored database name and absolute script path. Run this as a single command **before starting the staging server**.

```sh
python odoo-bin -c "C:/Odoo/odoo.conf" -d SCHOOL_COPY -u all_in_one_school_management --pre-upgrade-scripts="C:/Odoo/custom_addons/all_in_one_school_management/upgrade/merge_legacy.py" --stop-after-init
```

5. Check the log for a successful upgrade. The script transfers external identifiers, views and model ownership. Retired technical records may remain marked unavailable in the Apps catalogue. The new app is the only active school module. Restart, press Ctrl+F5, and compare the same students, both academic years, fees, receipts, attendance, results and guardian permissions with your backup. Verify custom integrations before repeating the procedure in a maintenance window on the backed-up live instance. If a check fails, keep the original service on its matching code and data. Restore the matching database, filestore, configuration and code before retrying.

## Later updates of the single module

After backing up and testing on a copy, stop the service, replace the one directory, run the command below with your own paths and database name, then restart the service. The one-time conversion script is unnecessary for subsequent single-module updates.

```sh
python odoo-bin -c "C:/Odoo/odoo.conf" -d SCHOOL_COPY -u all_in_one_school_management --stop-after-init
```

## Guidance

[First setup and CSV imports](docs/OPERATIONS.md) · [Admissions](docs/ADMISSIONS.md) · [Class operations and fees](docs/CLASSES.md) · [Guardian access](docs/FAMILY.md) · [Reports](docs/DASHBOARD.md) · [Release checks](QA.md)

Support — patelyash.gokul@gmail.com. Share the version and steps with fictional data. Keep passwords, student records and financial documents private.

## Try Green Valley in your current database

Open **School → Dashboard → View demo** as a School administrator or Principal. You can use the preview in a school with no academic year and in a database without Odoo demo records. It reads the two included sample registers. There is no import step. Click **View 602 students** or select **AY 2025-26** to view the larger example. Return to **AY 2026-27** for the 32-student example. **Exit demo** returns to your school's selection.

Inside the demo, the dashboard sidebar and cards open fictional reports. In AY 2025-26 choose All classes and Parent portal for Aarav Patel's Grade 7 example. The selected day controls the daily roll and chart. Fee balances are for the entire demo year. The date button returns to the last recorded day in that sample. Receipts, downloads and form edits stay outside the demo. Odoo's top application menus always open your company's real records.

The two examples are independent school snapshots. Only the featured pupil's history is linked across both examples by admission number. No extra students are promoted or posted into the company. The optional native test fixture is documented at the end.

## Live workspace navigation

The sidebar opens the staff lists directly even when the selected company has no academic year. Use **Parent portal** to manage guardian access and **View demo → Parent portal** for the sample family page. Choose **Quizzes** for a short assessment, **Exams** for regular examinations or **Results** for published report cards. Quiz marks follow the existing assessment workflow. Reporting and new entries that require a year become available after setup.

## First visit to School → Dashboard

Select the intended company. A Principal and a School administrator can both see the overview before setup. No invoices or attendance entries are created. Only a School administrator can select **Create academic year**. Enter Name, Date Start and Date End. Choose **Open** when the school is ready, then **Save**. The dashboard reloads and offers **Set up classes** if there are no sections yet. A Principal with the original view open can click **Refresh dashboard**.

## Staff workflow

| Function under School → Communications | Who can use it | What it does |
| --- | --- | --- |
| Homework | Assigned teacher, principal or school administrator | Choose a class teaching assignment, class date, due date, title and instructions. Publish to the class roll. Teachers only see their own assignments and a recipient count. |
| Notice board | Principal or school administrator | Choose Class notice for a section or Individual notice for a single enrollment. Set Show through for an optional inclusive end date. |
| School announcements | Principal or school administrator | Publish a message to the selected school year across every section with a placement on the class date. |
| Certificates | Principal or school administrator | Prepare a draft using the exact annual enrollment. Only a principal can issue or revoke. Both roles can inspect and print issued documents. |

Use the class date to define the intended audience. It must be within the open school year. Future class rolls cannot be published. Publishing immediately stores the set of enrolled students active on that date. Later transfers, promotions and admissions do not rewrite the list. Check Recipient count after publication. The roster is available to management only. Withdraw removes an item from the portal and keeps the staff audit record. Publish a fresh draft for corrections. Notices without an end date stay in the corresponding year. Homework stays available after the due date. The date does not imply that an assignment was submitted or graded.

## Certificates

Select the student's enrollment for the year being certified. Supported titles are Enrollment certificate, Certificate of achievement, Certificate of participation and Conduct certificate. Add a precise statement of up to 450 characters and six lines. Only the enrollment certificate can omit the statement. Review spelling and placement before issue. The class comes from the latest placement that had started by the issue date. Staff can issue a retrospective document for a completed enrollment.

Issue assigns a permanent number from the shared school.certificate sequence, with default prefix CERT-. The issuing school, student, enrollment year, class, roll, statement, principal and issue date are captured at issue. The PDF uses the stored values. It includes space for a signature and school seal. No electronic signature is added. Check print layout, local fonts and school-specific wording before use.

The Certificates tab in the student form lists records across years. A principal can revoke an issued document with an internal reason. Guardians retain the number and revoked status in the original year. The download stops working immediately. Files already downloaded or printed cannot be withdrawn. Create a fresh certificate for a replacement. The original remains in the history.

## Family workflow and limits

Use the existing authenticated portal contact. Enable Academic access on the valid guardian link. Select My School, choose the child and year, then open School updates. Family accounts can read classwork, notices and announcements and download the selected enrollment's issued certificates. A finance-only contact does not receive these features. The portal checks the guardian relationship again on every page and download. Each notice is stored once per enrollment audience, so both eligible guardians of the same child see it.

This release uses in-portal publication. It sends no external messages, accepts no homework file uploads and provides no public certificate lookup. The UI and certificate templates are in English. The operator guide is in Gujarati.

## Optional native test database

Skip this section when using **View demo**. For developers who need editable Odoo records, this optional fixture builds the operational example with 32 students in Grade 8-B and Aarav's earlier Grade 7 history. The 602-student register stays in the preview. The native fixture uses the existing school workflows, actual accounting and a fixed reference date. The two examples differ in enrollment identifiers, optional reports, school name and receipt sequences.

Use a new disposable Odoo Community 20 database named with the prefix `ss5_demo_gv`. Never use a live database, a production clone or an existing school. This requires the bundled demo records, the standard demo chart with an income account, a manual incoming bank method and the application dependencies. It creates users, changes the demo bank configuration, posts financial transactions and commits in stages. Run it with a server date of 27 December 2026 or later to avoid creating future attendance. No login secrets or invitations are supplied.

From your custom add-ons directory, use the appropriate configuration and Odoo launcher for the test server. These commands use shell input redirection as supported in Command Prompt or Bash.

```sh
odoo -c "path/to/odoo.conf" -d ss5_demo_gv14sample -i all_in_one_school_management --with-demo --stop-after-init
odoo shell -c "path/to/odoo.conf" -d ss5_demo_gv14sample < all_in_one_school_management/qa/green_valley.py
```

Wait for the Green Valley ready message before starting the test server. Open **School → Dashboard**, select 2026-27 and set **27 December 2026** in the date filter. The local administrator can set a temporary password for the fictional school manager `ss5.demo.admin@example.invalid` for the detailed receipt view. The portal test partner uses `raj.patel@example.invalid`. A completed run records a marker so running the script again skips creation. If a stage fails, discard that test database and use a fresh one.
