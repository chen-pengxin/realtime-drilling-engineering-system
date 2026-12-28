CREATE TABLE IF NOT EXISTS drilling_connector_mdb_table (
    table_id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    connector_id BIGINT NOT NULL,
    wellbore_id BIGINT NOT NULL,
    file_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    file_name VARCHAR(512) NOT NULL,
    table_name VARCHAR(64) COLLATE utf8mb4_bin NOT NULL,
    columns_json JSON NOT NULL,
    source_row_count INT NOT NULL,
    read_row_count INT NOT NULL,
    observed_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    UNIQUE KEY uk_mdb_source_table (connector_id, wellbore_id, file_key, table_name),
    CONSTRAINT fk_mdb_catalog_connector FOREIGN KEY (connector_id) REFERENCES drilling_realtime_connector(connector_id) ON DELETE CASCADE,
    CONSTRAINT fk_mdb_catalog_bore FOREIGN KEY (wellbore_id) REFERENCES drilling_wellbore(wellbore_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS drilling_connector_mdb_row (
    raw_id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    table_id BIGINT NOT NULL,
    source_row INT NOT NULL,
    row_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    values_json JSON NOT NULL,
    projection_status VARCHAR(32) NOT NULL,
    observed_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    UNIQUE KEY uk_mdb_row_revision (table_id, source_row, row_hash),
    KEY idx_mdb_raw_page (table_id, raw_id),
    CONSTRAINT fk_mdb_raw_table FOREIGN KEY (table_id) REFERENCES drilling_connector_mdb_table(table_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
