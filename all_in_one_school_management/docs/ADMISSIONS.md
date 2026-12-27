# Admissions and roles | 20.0.2.0.0

## Roles

Open the user access settings for the intended company. Assign at least two distinct internal users. Reload the web client after changing groups.

| Group | Responsibility |
| --- | --- |
| School administrator | Configure years, grades, sections, document types and guardian permissions. Includes Registrar. The default administrator receives this group on initial install. |
| Registrar | Verify applications, select contacts, enroll approved applications and transfer sections. |
| Principal | Approve, return or reject a verified application. The creator and verifier cannot approve the same application, even when they also hold this role. |

Use existing Odoo contacts. Contact creation follows the user's own Odoo Contacts permissions. Only authorized staff should have that additional permission. An emergency contact cannot be granted academic or financial access. Permissions on a guardian link are stored for a future portal and do not issue a login.

School data uses company-based record restrictions. Staff with multiple enabled companies may see records of those enabled schools. Switch to the school's company for admissions. Odoo security groups apply across a user's companies. This version does not implement different school roles per company. Shared contacts remain subject to native Odoo contact rules.

## First admission

1. In **School / Configuration**, create document types, an academic year with dates and required types, grades and class sections. Put the year in **Open** before confirming a seat. Use capacity 40 for Grade 7, section A. Add B to try a transfer. Use a separate section record for each year.
2. In **School / Students / Applications**, select the guardian and billing contact, first day and section. A requested roll of zero picks a free positive roll. Upload the required files in Documents. Save and use **Verify documents** only after inspecting the evidence. File presence is checked. There is no automated identity verification.
3. A second staff member with Principal access uses **Approve**. After verification the details are frozen. Enter a reason and use **Return to draft** before making corrections. Return clears document checks. Rejection and withdrawal also require a reason.
4. The registrar selects **Confirm admission**. A successful confirmation opens the enrollment. Repeating it opens the existing enrollment. A full section moves the application to Waitlisted. Retry when seats are available. A roll already in use must be corrected through return and reapproval.
5. Check Students, Guardians, Enrollments and Decision log. The **Seats at year end** indicator counts placements on the last date of that year. Admission checks capacity across the entire requested date range.
6. From an active enrollment, use **Transfer section** to change sections within the same year and grade. The old interval ends the day before the new one starts. The wizard appends a placement and records the reason. Only the latest interval can be split. No automatic timetable or attendance migration is included.

For a returning pupil, select **Existing student** on the new application. The new year must follow the earlier enrollment. Prior placements remain intact. Same-name, same-birth-date candidates are stopped for manual identity review. For two genuinely distinct pupils, enter a short explanation in **Distinct pupil review** before verification and have the principal check it. Do not copy document numbers into the review note.

The bundled global sequences use APP- and GV- prefixes. Set school-specific sequences using the same codes `school.application` and `school.student` for local numbering. Review the next numbers before importing data. Use a separate test database for automated tests because standard sequence numbers can advance when a test rolls back.
