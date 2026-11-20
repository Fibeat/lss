-- 002：给 photo / note 补上站点现有的展示字段（幂等靠 migrate.sh 的版本记录）
-- 目的：把现在写死在 service.py / order.json / notes.json 里的元数据落库

ALTER TABLE photo
  ADD COLUMN title      VARCHAR(128) NOT NULL DEFAULT '' AFTER url,
  ADD COLUMN caption    VARCHAR(512) NOT NULL DEFAULT '' AFTER title,
  ADD COLUMN sort_order INT          NOT NULL DEFAULT 0  AFTER caption,
  ADD KEY idx_app_sort (app, sort_order);

ALTER TABLE note
  ADD COLUMN ext_id     CHAR(32)     DEFAULT NULL AFTER id,
  ADD COLUMN note_date  VARCHAR(32)  NOT NULL DEFAULT '' AFTER ext_id,
  ADD COLUMN saved_at   DATETIME     DEFAULT NULL AFTER content,
  ADD COLUMN deleted_at DATETIME     DEFAULT NULL AFTER saved_at,
  ADD UNIQUE KEY uk_ext_id (ext_id);
