-- Engineering policies are shared; source coordinate/tool budgets stay in immutable versions.
CREATE TABLE IF NOT EXISTS drilling_engineering_config (
 config_version BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
 algorithm_defaults_json JSON NOT NULL,
 create_by VARCHAR(64) NOT NULL,
 create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS drilling_engineering_config_digest (
 config_version BIGINT NOT NULL,
 stage VARCHAR(32) CHARACTER SET ascii NOT NULL,
 digest CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 PRIMARY KEY(config_version,stage)
) ENGINE=InnoDB;
UPDATE sys_menu SET menu_name='工程参数管理',remark='系统工程统一参数' WHERE url='/drilling/basic/config';
UPDATE sys_menu SET menu_name='工程项目管理',remark='区块、井组、井、井眼及其业务资料' WHERE url='/drilling/basic/catalog';
