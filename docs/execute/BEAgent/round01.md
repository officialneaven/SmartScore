# BE AGENT ROUND 01 — Triển khai Backend (Khối B + C)

## 1. File đã sửa
- `server.py`:
  - Import thêm `transcribe_with_chunking` từ `sheetsage2_adapter`.
  - Import thêm schema timestamp-linked (TimestampAnchor, ChordLink, NoteLink, WordLink, TimestampLinkGroup + request/response types).
  - Thêm job store in-memory (`_sheetsage2_jobs`, `JobStatus`, `_SheetSage2Job`, `_run_sheetsage2_job`).
  - Thêm timestamp-links store (`_timestamp_links`, `_timestamp_links_by_audio`, `_timestamp_links_lock`).
  - Endpoints mới:
    - POST /api/analyze/sheetsage2/async → job_id
    - GET /api/analyze/sheetsage2/status/{job_id} → polling
    - DELETE /api/analyze/sheetsage2/{job_id} → hủy job
    - GET /api/timestamp-links → danh sách nhóm
    - POST /api/timestamp-links → tạo nhóm
    - PUT /api/timestamp-links/{id} → cập nhật
    - DELETE /api/timestamp-links/{id} → xóa
    - POST /api/timestamp-links/{id}/swap → hoán đổi 2 nhóm
    - POST /api/timestamp-links/vocal-melody → đánh dấu nốt vocal
- `sheetsage2_adapter.py`:
  - Thêm `_merge_melody_notes()`: gộp nốt từ nhiều chunk, loại trùng ranh giới < 0.05s.
  - Thêm `transcribe_with_chunking()`: chia audio 15s/chunk overlap 2s, retry 7.5s khi token-limit, ghép kết quả.

## 2. Data Agent — Chuyển store sang SQLite/DB (ĐÃ THỰC HIỆN)
- Tạo `db_store.py`:
  - `DatabaseStore` class với `threading.Lock` guard + WAL mode.
  - Bảng: `timestamp_anchors`, `chord_links`, `note_links`, `word_links`, `timestamp_link_groups`, `group_note_links` (nhiều-nhiều note↔group), `sheetsage2_jobs`.
  - CRUD methods: `create/get/update/delete/list` cho mỗi entity + `db_store` singleton.
- `server.py`:
  - Xóa in-memory stores (được thay bằng `db_store`).
  - `_run_sheetsage2_job()` dùng `db_store.get_job/job_id → update_job_status`.
  - All timestamp-links endpoints (GET/POST/PUT/DELETE/swap/vocal-melody) dành cho `db_store`.
- Cú pháp cả 4 file (`schemas.py`, `sheetsage2_adapter.py`, `server.py`, `db_store.py`) verify bằng `ast.parse` (ALL OK).
- NOTE: `.bin` của frontend chưa được tạo (shell limitation) — build sẽ OK khi chạy trong VS Code.
