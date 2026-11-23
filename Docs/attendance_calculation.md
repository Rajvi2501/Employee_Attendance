# Attendance Calculation and Modelling Assumptions

**Project:** Employee Attendance and Workforce Reporting (Team 5)
**Data:** employees.csv (35 employees), departments.csv (5 departments), attendance.csv (525 rows)
**Period covered:** 1 May 2026 to 15 May 2026 (15 calendar days)

## 1. Attendance percentage formula

```
Attendance % = (PRESENT days + LATE days) / (Expected days - LEAVE days - NO_RECORD days) x 100
```

Where:
- **Expected days** = the number of employee-days in the reporting period (one per employee per date, from the employee's joining date onwards).
- **PRESENT + LATE** = days the employee attended work.
- **LEAVE** and **NO_RECORD** days are removed from the denominator.

### Why this formula

- **Leave is approved absence.** An employee on leave was not expected to work, so the day is not counted against their attendance.
- **Late still counts as attended.** The employee came to work, so a late arrival counts as present. Late arrivals are reported separately as a "Late Count".
- **ABSENT counts against the employee.** It stays in the denominator but not in the numerator.
- **NO_RECORD is excluded** because we do not know whether the employee attended (see section 2).

### Worked example (employee E004)

| Status | Days |
|---|---|
| PRESENT | 9 |
| LATE | 1 |
| ABSENT | 3 |
| LEAVE | 2 |
| Total | 15 |

Attendance % = (9 + 1) / (15 - 2) x 100 = 10 / 13 x 100 = **76.92%**

If leave were wrongly counted against the employee, the result would be 10 / 15 = 66.67%.

### Overall result for the period

| Item | Value |
|---|---|
| Employee-days (fact rows) | 525 |
| PRESENT | 391 |
| LATE | 42 |
| LEAVE | 52 |
| ABSENT | 40 |
| NO_RECORD | 0 |
| Working days (525 - 52 - 0) | 473 |
| **Attendance %** | (391 + 42) / 473 = **91.54%** |

By department:

| Department | Attendance % |
|---|---|
| HR | 96.84 |
| Operations | 94.44 |
| Engineering | 89.47 |
| Sales | 88.66 |
| Finance | 87.93 |

## 2. Missing attendance records

- A missing attendance record is **not assumed to be absent**.
- The cleaning script builds a full grid of every employee for every date. Any employee-date with no record in attendance.csv gets the status **NO_RECORD**.
- NO_RECORD is kept as a separate status from ABSENT, so leave, present, absent and missing remain distinguishable.
- NO_RECORD days are excluded from the attendance % denominator.
- **In this dataset there are no missing records**: every one of the 35 employees has 15 records, so the NO_RECORD count is 0. The rule is still in place so the pipeline stays correct if new data has gaps.

## 3. Check-in time versus status

The `check_in_time` column contradicts the `attendance_status` column in many rows, so the two cannot both be correct:

| Contradiction | Rows |
|---|---|
| ABSENT or LEAVE rows that still have a check-in time | 92 |
| PRESENT rows with check-in after 09:15 | 197 |
| LATE rows with check-in at or before 09:15 | 21 |

**Decision:** the **status column is the source of truth**.
- A day is "late" only when the status is LATE. It is not recalculated from the check-in time.
- For ABSENT and LEAVE days, check_in_time is set to empty in the fact table.
- The check-in time is kept for reference, but it does not drive any calculation.

This is a data-quality finding that should be raised with the HR team in a real project.

## 4. Weekends

The source data contains a record for every calendar day from 1 to 15 May, including Saturdays and Sundays. All 15 days are therefore treated as expected working days. The `dim_date` table has an `is_weekend` flag, so the report can be changed to Monday to Friday only if HR confirms that is the working week.

## 5. Other cleaning rules

| Rule | Result in this data |
|---|---|
| Text trimmed, status converted to upper case | No changes needed |
| Dates converted to a proper date type | 0 failures |
| Duplicate employee and date rows: keep the last record | 0 duplicates |
| Attendance rows with an unknown employee: rejected | 0 rows |
| Employees with an unknown department: rejected | 0 rows |
| Invalid status values: rejected | 0 rows |

## 6. Data model

The model is a **star schema** with `fact_attendance` at the centre and three dimensions:
- `dim_employee` (linked to `fact_attendance` on `employee_key`)
- `dim_date` (linked to `fact_attendance` on `date_key`)
- `dim_department` (linked to `dim_employee` on `department_key`)

The grain of the fact table is **one row per employee per date**. Its primary key is (`employee_key`, `date_key`), which guarantees one attendance record per employee per date.

## 7. Where the formula is implemented

**SQL (section 5 of the SQL script):**
```sql
CAST(100.0 * SUM(CAST(is_present AS INT)) /
     NULLIF(SUM(CASE WHEN attendance_status NOT IN ('LEAVE','NO_RECORD') THEN 1 ELSE 0 END), 0)
     AS DECIMAL(5,2)) AS attendance_pct
```

**Power BI (DAX measures):**
```
Present Days = CALCULATE(COUNTROWS(fact_attendance), fact_attendance[attendance_status] IN {"PRESENT","LATE"})
Working Days = CALCULATE(COUNTROWS(fact_attendance), NOT(fact_attendance[attendance_status] IN {"LEAVE","NO_RECORD"}))
Attendance % = DIVIDE([Present Days], [Working Days])
```

SQL and Power BI use the same formula and both give **91.54%** for the full period.
