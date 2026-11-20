-- 006：personal_photo 补上 app 列（与 photo 表保持一致，personal 代码按 app='gallery' 过滤）
ALTER TABLE personal_photo
    ADD COLUMN app VARCHAR(32) NOT NULL DEFAULT 'gallery' AFTER owner_id,
    ADD KEY idx_personal_app (owner_id, app, sort_order);
