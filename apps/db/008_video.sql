-- Lss：T1 视频表（原始文件 + HLS 转码产物）
CREATE TABLE IF NOT EXISTS video (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  owner_id    BIGINT UNSIGNED NOT NULL DEFAULT 0,
  filename    VARCHAR(255) NOT NULL DEFAULT '',
  rel_path    VARCHAR(512) NOT NULL DEFAULT '',
  url         VARCHAR(512) NOT NULL DEFAULT '',
  title       VARCHAR(128) NOT NULL DEFAULT '',
  size_bytes  BIGINT UNSIGNED NOT NULL DEFAULT 0,
  duration    DECIMAL(8,2) DEFAULT NULL,
  width       INT UNSIGNED DEFAULT NULL,
  height      INT UNSIGNED DEFAULT NULL,
  poster      VARCHAR(512) DEFAULT NULL,
  hls_path    VARCHAR(512) DEFAULT NULL,
  status      VARCHAR(16) NOT NULL DEFAULT 'processing',
  error       VARCHAR(255) DEFAULT NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  deleted_at  DATETIME DEFAULT NULL,
  PRIMARY KEY (id),
  KEY idx_owner_time (owner_id, created_at),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 上传中的临时分片目录由应用创建：uploads/video/.tmp
