# SailPoint ISC Access Certification Automation

A Python script that pulls access certification campaigns from SailPoint
Identity Security Cloud (ISC), flags overdue and pending certification
items, and exports a summary CSV report for reviewers and auditors.

## What it does

1. Authenticates to the SailPoint ISC REST API using OAuth2 client
   credentials.
2. Lists all certification campaigns and all certifications.
3. For each certification, records the campaign, reviewer, status, due
   date, and item counts.
4. Flags any certification whose due date has passed while it is still
   open, and calculates how many days overdue it is.
5. Writes a summary CSV report and prints a short summary to the
   console, including a list of overdue certifications.

## Prerequisites

- Python 3.9 or newer
- The `requests` library (see `requirements.txt`)
- A SailPoint ISC tenant with API access
- An ISC API client (created in ISC under Admin, API Clients) with a
  client ID and client secret. The client needs read access to
  certifications and certification campaigns (the `sp:scopes:all`
  scope, or at minimum certification read scopes).

## How to run

```bash
pip install -r requirements.txt

export ISC_BASE_URL="https://YOUR-TENANT.api.identitynow.com"
export ISC_CLIENT_ID="your-client-id"
export ISC_CLIENT_SECRET="your-client-secret"

python3 certification_automation.py
```

To write the report to a different file, use the `--output` option:

```bash
python3 certification_automation.py --output q4_certifications.csv
```

Replace `YOUR-TENANT` with your own ISC tenant name. Keep the client
secret private. Do not commit real credentials to source control.

## Sample output

Console summary:

```text
Certification summary
  Total certifications: 12
  Overdue: 2
  Pending (still open, not yet due): 5
  Completed or closed: 5

Overdue certifications:
  - Q4 Access Certification - Finance (Jane Doe), due 2026-11-15, 17 days overdue
  - Q4 Access Certification - IT Admins (John Smith), due 2026-11-20, 12 days overdue

Report written to certification_summary.csv
```

CSV report (`certification_summary.csv`):

```csv
campaign_name,certification_id,certification_name,reviewer,status,due_date,days_overdue,is_overdue,total_items,pending_items,completed_items
Q4 Access Certification,abc123,Q4 Access Certification - Finance,Jane Doe,PENDING,2026-11-15,17,Yes,45,12,33
Q4 Access Certification,def456,Q4 Access Certification - IT Admins,John Smith,PENDING,2026-11-20,12,Yes,60,20,40
Q4 Access Certification,ghi789,Q4 Access Certification - Sales,Jane Doe,PENDING,2026-12-20,0,No,30,30,0
Q4 Access Certification,jkl012,Q4 Access Certification - HR,John Smith,COMPLETED,2026-11-30,0,No,25,0,25
```

## Files

- `certification_automation.py` - the main script
- `requirements.txt` - Python dependencies
- `sample_output.csv` - example report output
- `description.txt` - short LinkedIn project description

## Notes

- The script handles paged API responses automatically.
- Due dates and reviewer names are read defensively, so the report
  still works if your tenant returns slightly different field names.
- Run the script on a schedule (for example weekly) to keep
  certification campaigns on track and give reviewers a repeatable
  report.
