-- Public version numbers are allocated while holding the owning well lock.
-- Header and reference fields are completed atomically before commit.
SET @numbering_nullable=(SELECT is_nullable FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='drilling_trajectory_version' AND column_name='trajectory_version_no');
SET @numbering_sql=IF(@numbering_nullable='NO','ALTER TABLE drilling_trajectory_version MODIFY COLUMN trajectory_version_no INT NULL','SELECT 1');
PREPARE numbering_stmt FROM @numbering_sql;
EXECUTE numbering_stmt;
DEALLOCATE PREPARE numbering_stmt;
