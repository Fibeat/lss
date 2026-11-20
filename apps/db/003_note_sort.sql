-- 003：笔记加排序字段，使数据库顺序与 notes.json 一致（最新在最前）
ALTER TABLE note
  ADD COLUMN sort_order INT NOT NULL DEFAULT 0 AFTER content,
  ADD KEY idx_note_sort (sort_order);

-- 已有行按 id 顺序编号（id 1 是最新的一条，导入时保持了 notes.json 的顺序）
UPDATE note SET sort_order = id * 10 WHERE sort_order = 0;
