-- Lss：T0 统一媒体索引 + 标签 + 相册
-- 说明：media 是「派生索引」，源数据仍在 photo / personal_photo；
-- 由触发器保持同步，可用 tools/media_sync.py 补历史与对账。

CREATE TABLE IF NOT EXISTS media (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  owner_id    BIGINT UNSIGNED NOT NULL DEFAULT 0,
  source      VARCHAR(20)  NOT NULL DEFAULT 'photo',
  source_id   BIGINT UNSIGNED NOT NULL DEFAULT 0,
  kind        VARCHAR(10)  NOT NULL DEFAULT 'photo',
  app         VARCHAR(32)  NOT NULL DEFAULT 'gallery',
  filename    VARCHAR(255) NOT NULL DEFAULT '',
  url         VARCHAR(512) NOT NULL DEFAULT '',
  title       VARCHAR(128) NOT NULL DEFAULT '',
  caption     VARCHAR(512) NOT NULL DEFAULT '',
  captured_at DATETIME DEFAULT NULL,
  duration    DECIMAL(6,1) DEFAULT NULL,
  poster      VARCHAR(512) DEFAULT NULL,
  hls_path    VARCHAR(512) DEFAULT NULL,
  status      VARCHAR(16)  NOT NULL DEFAULT 'ready',
  deleted_at  DATETIME DEFAULT NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_source (source, source_id),
  KEY idx_owner_time (owner_id, captured_at),
  KEY idx_kind (kind),
  KEY idx_deleted (deleted_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS tag (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  owner_id   BIGINT UNSIGNED NOT NULL DEFAULT 0,
  name       VARCHAR(64) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_owner_name (owner_id, name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS media_tag (
  media_id   BIGINT UNSIGNED NOT NULL,
  tag_id     BIGINT UNSIGNED NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (media_id, tag_id),
  KEY idx_tag (tag_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS album (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  owner_id   BIGINT UNSIGNED NOT NULL DEFAULT 0,
  name       VARCHAR(64) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_owner_name (owner_id, name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS album_media (
  album_id   BIGINT UNSIGNED NOT NULL,
  media_id   BIGINT UNSIGNED NOT NULL,
  sort_order INT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (album_id, media_id),
  KEY idx_media (media_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 历史数据回填：Lss 自己的照片（owner_id = 1）
INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
SELECT 1, 'photo', p.id, 'photo', p.app, p.filename, p.url, p.title, p.caption,
       p.uploaded_at, p.deleted_at, COALESCE(p.uploaded_at, NOW())
FROM photo p
ON DUPLICATE KEY UPDATE app = VALUES(app), filename = VALUES(filename), url = VALUES(url),
  title = VALUES(title), caption = VALUES(caption), captured_at = VALUES(captured_at),
  deleted_at = VALUES(deleted_at);

INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
SELECT pp.owner_id, 'personal_photo', pp.id, 'photo', pp.app, pp.filename, pp.url, pp.title, pp.caption,
       pp.uploaded_at, pp.deleted_at, COALESCE(pp.uploaded_at, NOW())
FROM personal_photo pp
ON DUPLICATE KEY UPDATE owner_id = VALUES(owner_id), app = VALUES(app), filename = VALUES(filename),
  url = VALUES(url), title = VALUES(title), caption = VALUES(caption),
  captured_at = VALUES(captured_at), deleted_at = VALUES(deleted_at);

-- 同步触发器：photo
DROP TRIGGER IF EXISTS trg_photo_media_ins;
DROP TRIGGER IF EXISTS trg_photo_media_upd;

DELIMITER $$
CREATE TRIGGER trg_photo_media_ins AFTER INSERT ON photo
FOR EACH ROW
BEGIN
  INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
  VALUES (1, 'photo', NEW.id, 'photo', NEW.app, NEW.filename, NEW.url, NEW.title, NEW.caption,
          NEW.uploaded_at, NEW.deleted_at, COALESCE(NEW.uploaded_at, NOW()))
  ON DUPLICATE KEY UPDATE app = NEW.app, filename = NEW.filename, url = NEW.url, title = NEW.title,
    caption = NEW.caption, captured_at = NEW.uploaded_at, deleted_at = NEW.deleted_at;
END$$

CREATE TRIGGER trg_photo_media_upd AFTER UPDATE ON photo
FOR EACH ROW
BEGIN
  INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
  VALUES (1, 'photo', NEW.id, 'photo', NEW.app, NEW.filename, NEW.url, NEW.title, NEW.caption,
          NEW.uploaded_at, NEW.deleted_at, COALESCE(NEW.uploaded_at, NOW()))
  ON DUPLICATE KEY UPDATE app = NEW.app, filename = NEW.filename, url = NEW.url, title = NEW.title,
    caption = NEW.caption, captured_at = NEW.uploaded_at, deleted_at = NEW.deleted_at;
END$$
DELIMITER ;

-- 同步触发器：personal_photo
DROP TRIGGER IF EXISTS trg_personal_media_ins;
DROP TRIGGER IF EXISTS trg_personal_media_upd;

DELIMITER $$
CREATE TRIGGER trg_personal_media_ins AFTER INSERT ON personal_photo
FOR EACH ROW
BEGIN
  INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
  VALUES (NEW.owner_id, 'personal_photo', NEW.id, 'photo', NEW.app, NEW.filename, NEW.url, NEW.title, NEW.caption,
          NEW.uploaded_at, NEW.deleted_at, COALESCE(NEW.uploaded_at, NOW()))
  ON DUPLICATE KEY UPDATE owner_id = NEW.owner_id, app = NEW.app, filename = NEW.filename, url = NEW.url,
    title = NEW.title, caption = NEW.caption, captured_at = NEW.uploaded_at, deleted_at = NEW.deleted_at;
END$$

CREATE TRIGGER trg_personal_media_upd AFTER UPDATE ON personal_photo
FOR EACH ROW
BEGIN
  INSERT INTO media (owner_id, source, source_id, kind, app, filename, url, title, caption, captured_at, deleted_at, created_at)
  VALUES (NEW.owner_id, 'personal_photo', NEW.id, 'photo', NEW.app, NEW.filename, NEW.url, NEW.title, NEW.caption,
          NEW.uploaded_at, NEW.deleted_at, COALESCE(NEW.uploaded_at, NOW()))
  ON DUPLICATE KEY UPDATE owner_id = NEW.owner_id, app = NEW.app, filename = NEW.filename, url = NEW.url,
    title = NEW.title, caption = NEW.caption, captured_at = NEW.uploaded_at, deleted_at = NEW.deleted_at;
END$$
DELIMITER ;
