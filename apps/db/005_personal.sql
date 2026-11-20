-- 005：成员（member）账号独立的相册与日记表
-- 与 Lss 的 photo / note 完全分离，gallery/service.py 一行都不用改。
CREATE TABLE IF NOT EXISTS personal_photo (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    owner_id    BIGINT UNSIGNED NOT NULL,
    filename    VARCHAR(255) NOT NULL,
    rel_path    VARCHAR(512) NOT NULL,
    url         VARCHAR(512) NOT NULL,
    title       VARCHAR(128) NOT NULL DEFAULT '',
    caption     VARCHAR(512) NOT NULL DEFAULT '',
    sort_order  INT NOT NULL DEFAULT 0,
    mime        VARCHAR(100) NOT NULL DEFAULT '',
    size_bytes  INT UNSIGNED NOT NULL DEFAULT 0,
    sha256      CHAR(64) NOT NULL DEFAULT '',
    uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at  DATETIME DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_personal_rel (rel_path),
    KEY idx_personal_owner (owner_id, sort_order),
    KEY idx_personal_deleted (owner_id, deleted_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS personal_note (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    owner_id    BIGINT UNSIGNED NOT NULL,
    ext_id      CHAR(32) NOT NULL,
    note_date   VARCHAR(32) NOT NULL DEFAULT '',
    content     TEXT NOT NULL,
    sort_order  INT NOT NULL DEFAULT 0,
    saved_at    DATETIME DEFAULT NULL,
    deleted_at  DATETIME DEFAULT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_personal_ext (ext_id),
    KEY idx_personal_note (owner_id, sort_order)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
