"""
Team 5 - Employee Attendance and Workforce Reporting
Cleaning + modelling script.

Usage:  python clean.py <raw_dir> <out_dir>
        e.g. python clean.py data/raw data/clean

Reads  : employees.csv, departments.csv, attendance.csv
Writes : dim_department.csv, dim_employee.csv, dim_date.csv,
         fact_attendance.csv, rejects.csv, data_quality_report.md
"""
import sys
from pathlib import Path
import pandas as pd

raw = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
out = Path(sys.argv[2] if len(sys.argv) > 2 else "clean")
out.mkdir(parents=True, exist_ok=True)

VALID_STATUS = {"PRESENT", "LATE", "ABSENT", "LEAVE"}
LATE_CUTOFF = "09:15"      # only used for the consistency check, see report

emp = pd.read_csv(raw / "employees.csv", dtype=str)
dep = pd.read_csv(raw / "departments.csv", dtype=str)
att = pd.read_csv(raw / "attendance.csv", dtype=str)
log = []  # (check, count, treatment)


def note(check, count, treatment):
    log.append((check, int(count), treatment))


# ---------- 1. Standardise text ----------
for df in (emp, dep, att):
    for c in df.columns:
        df[c] = df[c].str.strip()
att["attendance_status"] = att["attendance_status"].str.upper()
emp["employee_name"] = emp["employee_name"].str.title()

# ---------- 2. Types ----------
att["attendance_date"] = pd.to_datetime(att["attendance_date"], errors="coerce")
emp["joining_date"] = pd.to_datetime(emp["joining_date"], errors="coerce")
note("Unparseable attendance dates", att["attendance_date"].isna().sum(), "Rejected to rejects.csv")
note("Unparseable joining dates", emp["joining_date"].isna().sum(), "Flag (none expected)")

# ---------- 3. Reference checks ----------
orph_dept = ~emp["department_id"].isin(dep["department_id"])
orph_emp = ~att["employee_id"].isin(emp["employee_id"])
note("Employees with unknown department_id", orph_dept.sum(), "Reject employee")
note("Attendance rows with unknown employee_id", orph_emp.sum(), "Reject row")
note("Duplicate employee_id in employees", emp["employee_id"].duplicated().sum(), "Keep first")
note("Duplicate department_id in departments", dep["department_id"].duplicated().sum(), "Keep first")

# ---------- 4. Invalid status ----------
bad_status = ~att["attendance_status"].isin(VALID_STATUS)
note("Invalid attendance_status values", bad_status.sum(), "Reject row")

# ---------- 5. Duplicates (employee + date) ----------
dup = att.duplicated(["employee_id", "attendance_date"], keep="last")
note("Duplicate employee+date rows", dup.sum(), "Keep last record per employee+date")

# ---------- 6. Rejects + clean set ----------
reject_mask = att["attendance_date"].isna() | orph_emp | bad_status | dup
rejects = att[reject_mask]
rejects.to_csv(out / "rejects.csv", index=False)
att = att[~reject_mask].copy()
emp = emp[~orph_dept].drop_duplicates("employee_id")
dep = dep.drop_duplicates("department_id")

# ---------- 7. Missing-record rule ----------
# Build full employee x calendar-day grid. Gaps become NO_RECORD (NOT Absent).
# The source data contains every calendar day including Sat/Sun, so every
# calendar day in the observed range is treated as an expected day.
days = pd.date_range(att["attendance_date"].min(), att["attendance_date"].max(), freq="D")
grid = pd.MultiIndex.from_product([emp["employee_id"], days],
                                  names=["employee_id", "attendance_date"]).to_frame(index=False)
# only expect a record from the employee's joining date onwards
grid = grid.merge(emp[["employee_id", "joining_date"]], on="employee_id")
grid = grid[grid["attendance_date"] >= grid["joining_date"]].drop(columns="joining_date")
fact = grid.merge(att, on=["employee_id", "attendance_date"], how="left")
n_missing = fact["attendance_status"].isna().sum()
note("Expected employee-days with no record", n_missing,
     "Status set to NO_RECORD (kept separate from ABSENT); excluded from attendance % denominator")
fact["attendance_status"] = fact["attendance_status"].fillna("NO_RECORD")

# ---------- 8. Derived columns ----------
fact["is_late"] = (fact["attendance_status"] == "LATE").astype(int)
fact["is_present"] = fact["attendance_status"].isin(["PRESENT", "LATE"]).astype(int)
fact["is_leave"] = (fact["attendance_status"] == "LEAVE").astype(int)
fact["is_absent"] = (fact["attendance_status"] == "ABSENT").astype(int)

# check_in_time consistency (informational - status is the source of truth)
ci = fact["check_in_time"]
inc_absent = fact["attendance_status"].isin(["ABSENT", "LEAVE"]) & ci.notna()
inc_present_late = (fact["attendance_status"] == "PRESENT") & (ci > LATE_CUTOFF)
inc_late_early = (fact["attendance_status"] == "LATE") & (ci <= LATE_CUTOFF)
note("ABSENT/LEAVE rows that still have a check_in_time", inc_absent.sum(),
     "Kept; check_in_time nulled for ABSENT/LEAVE in fact table")
note(f"PRESENT rows with check_in_time after {LATE_CUTOFF}", inc_present_late.sum(),
     "Status is source of truth; NOT re-classified as late")
note(f"LATE rows with check_in_time at/before {LATE_CUTOFF}", inc_late_early.sum(),
     "Status is source of truth; kept as late")
fact.loc[fact["attendance_status"].isin(["ABSENT", "LEAVE", "NO_RECORD"]), "check_in_time"] = pd.NA

# ---------- 9. Dimensions ----------
dim_dep = dep.rename(columns={}).copy()
dim_dep.insert(0, "department_key", range(1, len(dim_dep) + 1))
dim_emp = emp.merge(dim_dep[["department_key", "department_id"]], on="department_id")
dim_emp.insert(0, "employee_key", range(1, len(dim_emp) + 1))
dim_emp = dim_emp[["employee_key", "employee_id", "employee_name",
                   "department_key", "department_id", "joining_date"]]

dim_date = pd.DataFrame({"date": days})
dim_date["date_key"] = dim_date["date"].dt.strftime("%Y%m%d").astype(int)
dim_date["year"] = dim_date["date"].dt.year
dim_date["month"] = dim_date["date"].dt.month
dim_date["month_name"] = dim_date["date"].dt.strftime("%B")
dim_date["year_month"] = dim_date["date"].dt.strftime("%Y-%m")
dim_date["day_of_week"] = dim_date["date"].dt.day_name()
dim_date["is_weekend"] = dim_date["date"].dt.dayofweek.ge(5).astype(int)
dim_date = dim_date[["date_key", "date", "year", "month", "month_name",
                     "year_month", "day_of_week", "is_weekend"]]

fact = (fact.merge(dim_emp[["employee_key", "employee_id"]], on="employee_id")
            .assign(date_key=lambda d: d["attendance_date"].dt.strftime("%Y%m%d").astype(int)))
fact = fact[["employee_key", "date_key", "attendance_status", "check_in_time",
             "is_present", "is_late", "is_leave", "is_absent"]].sort_values(["employee_key", "date_key"])

# ---------- 10. Acceptance checks ----------
assert not fact.duplicated(["employee_key", "date_key"]).any(), "duplicate employee-date in fact"
assert set(fact["attendance_status"]) <= VALID_STATUS | {"NO_RECORD"}

# ---------- 11. Write outputs ----------
dim_dep.to_csv(out / "dim_department.csv", index=False)
dim_emp.to_csv(out / "dim_employee.csv", index=False)
dim_date.to_csv(out / "dim_date.csv", index=False, date_format="%Y-%m-%d")
fact.to_csv(out / "fact_attendance.csv", index=False)

counts = fact["attendance_status"].value_counts()
present, late = counts.get("PRESENT", 0), counts.get("LATE", 0)
leave, absent = counts.get("LEAVE", 0), counts.get("ABSENT", 0)
den = len(fact) - leave - counts.get("NO_RECORD", 0)
pct = 100 * (present + late) / den

with open(out / "data_quality_report.md", "w", encoding="utf-8") as f:
    f.write("# Data Quality Report\n\n")
    f.write(f"- employees.csv: {len(emp)} rows | departments.csv: {len(dep)} rows | "
            f"attendance.csv (clean): {len(att)} rows\n")
    f.write(f"- Date range: {days.min().date()} to {days.max().date()} ({len(days)} calendar days, "
            f"incl. weekends)\n- Fact table rows: {len(fact)} (= employees x days)\n\n")
    f.write("| Check | Rows affected | Treatment |\n|---|---|---|\n")
    for c, n, t in log:
        f.write(f"| {c} | {n} | {t} |\n")
    f.write("\n## Status distribution (fact table)\n\n")
    for s, n in counts.items():
        f.write(f"- {s}: {n}\n")
    f.write("\n## Attendance % formula\n\n"
            "`Attendance % = (PRESENT + LATE) / (expected days - LEAVE - NO_RECORD) x 100`\n\n"
            f"Overall for the period: **{pct:.2f}%**\n")

print(open(out / "data_quality_report.md", encoding="utf-8").read())
