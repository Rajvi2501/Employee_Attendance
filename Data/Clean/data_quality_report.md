# Data Quality Report

- employees.csv: 35 rows | departments.csv: 5 rows | attendance.csv (clean): 525 rows
- Date range: 2026-05-01 to 2026-05-15 (15 calendar days, incl. weekends)
- Fact table rows: 525 (= employees x days)

| Check | Rows affected | Treatment |
|---|---|---|
| Unparseable attendance dates | 0 | Rejected to rejects.csv |
| Unparseable joining dates | 0 | Flag (none expected) |
| Employees with unknown department_id | 0 | Reject employee |
| Attendance rows with unknown employee_id | 0 | Reject row |
| Duplicate employee_id in employees | 0 | Keep first |
| Duplicate department_id in departments | 0 | Keep first |
| Invalid attendance_status values | 0 | Reject row |
| Duplicate employee+date rows | 0 | Keep last record per employee+date |
| Expected employee-days with no record | 0 | Status set to NO_RECORD (kept separate from ABSENT); excluded from attendance % denominator |
| ABSENT/LEAVE rows that still have a check_in_time | 92 | Kept; check_in_time nulled for ABSENT/LEAVE in fact table |
| PRESENT rows with check_in_time after 09:15 | 197 | Status is source of truth; NOT re-classified as late |
| LATE rows with check_in_time at/before 09:15 | 21 | Status is source of truth; kept as late |

## Status distribution (fact table)

- PRESENT: 391
- LEAVE: 52
- LATE: 42
- ABSENT: 40

## Attendance % formula

`Attendance % = (PRESENT + LATE) / (expected days - LEAVE - NO_RECORD) x 100`

Overall for the period: **91.54%**
