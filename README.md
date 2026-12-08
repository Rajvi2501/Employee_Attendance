# Employee Attendance & Workforce Reporting

Attendance reporting for 35 employees in 5 departments, 1-15 May 2026.

**Tools:** Python (pandas), SQL Server, Power BI

## Process
1. Clean and validate raw CSV files (`Python/clean.py`)
2. Model as a star schema: 1 fact table, 3 dimension tables
3. Analyse with SQL (`SQL/attendance_sql_server.sql`)
4. Report in Power BI

## Key findings
- Overall attendance: 91.54%
- Highest: HR (96.84%). Lowest: Finance (87.93%)
- Most late arrivals: Sales (13)
- Check-in times often conflict with attendance status, so status was used

## Details
See `Docs/` for the formula, assumptions and data quality report.
