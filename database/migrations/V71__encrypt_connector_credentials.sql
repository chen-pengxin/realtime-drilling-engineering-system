-- Store submitted connector credentials as AES-GCM ciphertext.  The key is
-- supplied to the application process and is never written to this schema.
SET @connector_credential_ddl = IF(
 (SELECT character_maximum_length FROM information_schema.columns
   WHERE table_schema=DATABASE() AND table_name='drilling_realtime_connector'
     AND column_name='credential_ref') < 4096,
 'ALTER TABLE drilling_realtime_connector MODIFY COLUMN credential_ref VARCHAR(4096) NULL',
 'SELECT 1');
PREPARE connector_credential_stmt FROM @connector_credential_ddl;
EXECUTE connector_credential_stmt;
DEALLOCATE PREPARE connector_credential_stmt;

INSERT IGNORE INTO drilling_schema_version(version_code,script_name,status,applied_by,notes)
VALUES('V71','V71__encrypt_connector_credentials.sql','APPLIED','application','连接器凭据使用AES-GCM密文保存');
