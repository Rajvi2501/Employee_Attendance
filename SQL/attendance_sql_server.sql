/* =====================================================================
   Team 5 - Employee Attendance and Workforce Reporting  (T-SQL / SQL Server)
   Run top to bottom in SSMS. Edit the folder path in section 2 first.
   Attendance % = (PRESENT + LATE) / (expected days - LEAVE - NO_RECORD) * 100
   ===================================================================== */

-- 1. DATABASE AND SCHEMA ------------------------------------------------
IF DB_ID('AttendanceDW') IS NULL CREATE DATABASE AttendanceDW;
GO
USE AttendanceDW;
GO

DROP TABLE IF EXISTS fact_attendance;
DROP TABLE IF EXISTS dim_employee;
DROP TABLE IF EXISTS dim_department;
DROP TABLE IF EXISTS dim_date;

CREATE TABLE dim_department (
    department_key   INT          NOT NULL PRIMARY KEY,
    department_id    VARCHAR(10)  NOT NULL UNIQUE,
    department_name  VARCHAR(50)  NOT NULL
);

CREATE TABLE dim_employee (
    employee_key   INT          NOT NULL PRIMARY KEY,
    employee_id    VARCHAR(10)  NOT NULL UNIQUE,
    employee_name  VARCHAR(100) NOT NULL,
    department_key INT          NOT NULL REFERENCES dim_department(department_key),
    department_id  VARCHAR(10)  NOT NULL,
    joining_date   DATE         NOT NULL
);

CREATE TABLE dim_date (
    date_key    INT         NOT NULL PRIMARY KEY,   -- yyyymmdd
    [date]      DATE        NOT NULL UNIQUE,
    [year]      INT         NOT NULL,
    [month]     INT         NOT NULL,
    month_name  VARCHAR(20) NOT NULL,
    year_month  CHAR(7)     NOT NULL,
    day_of_week VARCHAR(10) NOT NULL,
    is_weekend  BIT         NOT NULL
);

CREATE TABLE fact_attendance (
    employee_key      INT         NOT NULL REFERENCES dim_employee(employee_key),
    date_key          INT         NOT NULL REFERENCES dim_date(date_key),
    attendance_status VARCHAR(10) NOT NULL
        CHECK (attendance_status IN ('PRESENT','LATE','ABSENT','LEAVE','NO_RECORD')),
    check_in_time     TIME        NULL,
    is_present        BIT         NOT NULL,
    is_late           BIT         NOT NULL,
    is_leave          BIT         NOT NULL,
    is_absent         BIT         NOT NULL,
    -- enforces "one attendance record per employee per date"
    CONSTRAINT PK_fact_attendance PRIMARY KEY (employee_key, date_key)
);
GO

-- 2. LOAD (change the path to where data/clean lives) -----------------------
BULK INSERT dim_department  FROM 'C:\team5\data\clean\dim_department.csv'
    WITH (FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', CODEPAGE = '65001');
BULK INSERT dim_employee    FROM 'C:\team5\data\clean\dim_employee.csv'
    WITH (FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', CODEPAGE = '65001');
BULK INSERT dim_date        FROM 'C:\team5\data\clean\dim_date.csv'
    WITH (FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', CODEPAGE = '65001');
BULK INSERT fact_attendance FROM 'C:\team5\data\clean\fact_attendance.csv'
    WITH (FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', CODEPAGE = '65001');
-- If BULK INSERT is blocked, use SSMS: right-click DB > Tasks > Import Flat File.
GO

-- 3. VALIDATION ---------------------------------------------------------------
SELECT COUNT(*) AS fact_rows FROM fact_attendance;                 -- expect 525
SELECT employee_key, date_key, COUNT(*) c
FROM fact_attendance GROUP BY employee_key, date_key HAVING COUNT(*) > 1;  -- expect 0 rows
SELECT attendance_status, COUNT(*) n FROM fact_attendance
GROUP BY attendance_status;  -- PRESENT 391, LATE 42, LEAVE 52, ABSENT 40
GO

-- 4. REPORTING VIEW (CASE + date functions to derive attributes) ---------------
CREATE OR ALTER VIEW vw_attendance_detail AS
SELECT  e.employee_id,
        e.employee_name,
        dp.department_name,
        d.[date],
        d.year_month,
        DATENAME(WEEKDAY, d.[date])                       AS weekday_name,
        DATEPART(WEEK, d.[date])                          AS week_no,
        EOMONTH(d.[date])                                 AS month_end,
        DATEDIFF(MONTH, e.joining_date, d.[date])         AS tenure_months,
        CASE WHEN DATEDIFF(MONTH, e.joining_date, d.[date]) < 12 THEN 'Under 1 year'
             WHEN DATEDIFF(MONTH, e.joining_date, d.[date]) < 24 THEN '1-2 years'
             ELSE '2+ years' END                          AS tenure_band,
        f.attendance_status,
        CASE f.attendance_status
             WHEN 'PRESENT'   THEN 'Present'
             WHEN 'LATE'      THEN 'Present (Late)'
             WHEN 'LEAVE'     THEN 'On Leave'
             WHEN 'ABSENT'    THEN 'Absent'
             ELSE 'No Record' END                         AS status_label,
        f.is_present, f.is_late, f.is_leave, f.is_absent
FROM fact_attendance f
JOIN dim_employee   e  ON e.employee_key   = f.employee_key
JOIN dim_department dp ON dp.department_key = e.department_key
JOIN dim_date       d  ON d.date_key       = f.date_key;
GO

-- 5. REPORT QUERIES ------------------------------------------------------------

-- 5a. Monthly attendance percentage (overall)
SELECT  year_month,
        SUM(CAST(is_present AS INT))                        AS present_days,
        SUM(CAST(is_leave   AS INT))                        AS leave_days,
        SUM(CAST(is_absent  AS INT))                        AS absent_days,
        CAST(100.0 * SUM(CAST(is_present AS INT)) /
             NULLIF(SUM(CASE WHEN attendance_status NOT IN ('LEAVE','NO_RECORD') THEN 1 ELSE 0 END),0)
             AS DECIMAL(5,2))                               AS attendance_pct
FROM vw_attendance_detail
GROUP BY year_month
ORDER BY year_month;

-- 5b. Monthly attendance percentage by department
SELECT  department_name, year_month,
        CAST(100.0 * SUM(CAST(is_present AS INT)) /
             NULLIF(SUM(CASE WHEN attendance_status NOT IN ('LEAVE','NO_RECORD') THEN 1 ELSE 0 END),0)
             AS DECIMAL(5,2)) AS attendance_pct
FROM vw_attendance_detail
GROUP BY department_name, year_month
ORDER BY year_month, department_name;

-- 5c. Department-wise leave
SELECT  department_name, year_month,
        SUM(CAST(is_leave AS INT)) AS leave_days
FROM vw_attendance_detail
GROUP BY department_name, year_month
ORDER BY year_month, leave_days DESC;

-- 5d. Late-arrival counts by department and month
SELECT  department_name, year_month,
        SUM(CAST(is_late AS INT)) AS late_count
FROM vw_attendance_detail
GROUP BY department_name, year_month
ORDER BY year_month, late_count DESC;

-- 5e. Employee-level summary with performance band (CASE)
WITH s AS (
    SELECT  employee_id, employee_name, department_name,
            SUM(CASE WHEN attendance_status = 'PRESENT' THEN 1 ELSE 0 END) AS present_days,
            SUM(CAST(is_late   AS INT)) AS late_days,
            SUM(CAST(is_leave  AS INT)) AS leave_days,
            SUM(CAST(is_absent AS INT)) AS absent_days,
            SUM(CASE WHEN attendance_status NOT IN ('LEAVE','NO_RECORD') THEN 1 ELSE 0 END) AS working_days
    FROM vw_attendance_detail
    GROUP BY employee_id, employee_name, department_name
)
SELECT  *,
        CAST(100.0 * (present_days + late_days) / NULLIF(working_days,0) AS DECIMAL(5,2)) AS attendance_pct,
        CASE WHEN 100.0 * (present_days + late_days) / NULLIF(working_days,0) >= 95 THEN 'Excellent'
             WHEN 100.0 * (present_days + late_days) / NULLIF(working_days,0) >= 85 THEN 'Good'
             ELSE 'Needs Attention' END AS attendance_band
FROM s
ORDER BY attendance_pct DESC, employee_id;
