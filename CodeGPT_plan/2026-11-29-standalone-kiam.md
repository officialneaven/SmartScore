# Kí Âm chạy độc lập trên PC

Ngày 29-11-2026. Input ScoreLocal `c0b2b2ab`, nhánh Kilo. Yêu cầu trực tiếp: copy phần cần thiết của Denoise sang KiAm, không làm chung; thống nhất giao diện quản lý phiên/kí âm và đơn giản hóa pipeline. Bản này là checkpoint triển khai, không thay kế hoạch FIX/REC còn mở.

## Phạm vi và quyết định

- Người dùng chỉnh bản kí âm trên PC; bốn tỷ lệ 16:9, 16:10, 16:11, 11:10. Mobile hoãn.
- Copy chọn lọc từ Denoise `58aabb1`: `PageTitle.tsx`, Tailwind theme, logo192/favicon. Danh mục theo bố cục Quản lý phiên. Mã mới ở `desktop/`; không import, symlink, gọi API hay khởi chạy Denoise. Repo Denoise không có thay đổi trong đợt này.
- Chạy frontend5174/backend8769, dùng backend, audio, session và model trong Kí Âm. Không copy DB/cache/venv/model Denoise. Scaffold cũ được giữ nhưng launcher không dùng.
- Một danh mục, một nguồn session. Có tìm kiếm, lọc trạng thái, sắp xếp, tạo phiên, mở bản nhạc. Bỏ menu quản trị/file/settings, notification/admin giả và hai danh sách Denoise/score trùng nhau khỏi shell mới.
- Tạo phiên → thêm audio → tách vocal nếu full mix (vocal sạch bỏ qua) → kí âm RMVPE → chỉnh nốt/lời/chords → Lưu bản cuối. Denoise tăng cường không là bước bắt buộc; không gọi tách vocal là denoise.

## Đã thực hiện

| Entry point | Input → output | Failure path / kiểm chứng |
|---|---|---|
| `desktop/src/App.tsx`, `api.ts`, `style.css` | Session API → danh mục và preparation → iframe Piano Roll | Upload lỗi giữ phiên đã tạo để retry; GET-only session thật; đủ bốn tỷ lệ, font≥12px, không overflow kể cả bảng, sidebar64px tại11:10 |
| `tools/quickstart.ps1`, `desktop/vite.config.ts` | Runtime trong KiAm → localhost5174 + backend8769 | Port lạ báo lỗi, không tự kill; đã khởi động riêng; launcher ngoài repo tại `E:/Work Hold/KiAm/start-kiam.bat` |
| `chord_arrangement.py`, `session_store.py`, chord UI | Chord legacy thiếu/null isBlank có symbol hợp lệ → boolean + backup migration | Chord mới sai kiểu, symbol lỗi, blank chứa symbol hoặc overlap bị từ chối trước commit; UI giữ input khi lưu lỗi |
| `assets/js/project-drafts.js`, `index.html` | Chỉnh sửa → IndexedDB trước HTTP → ACK đúng token | 422 giữ draft, reload phục hồi, stale revision không tự ghi đè; SHA256; tách clientId; không hứa giữ được event chưa commit khi mất điện |
| `finalize_project` | User xác nhận đã rà soát + snapshot hợp lệ → snapshot bản cuối bất biến | Không có notes/overlap thì từ chối; sửa tiếp thành draft; autosave nội dung không đổi vẫn giữ final; retry không nhân bản |
| `server.py:separator_cmd` | Windows venv → tìm audio-separator.exe | Sửa nhận diện CLI Windows; tách vocal4s synthetic thành công41,45s CPU |

## Bằng chứng và giới hạn

- `npm ci` root đã chạy; `npm run test:lint`10/10; lint pass. Desktop build/typecheck pass; npm audit0 vulnerability ở thời điểm kiểm tra.
- Python chord/final/commands/refined:32 pass; `tests/test_v54.py`:45 pass. Lượt gọi browser test bằng venv thiếu Playwright; chạy lại bằng system Python có Playwright và đã pass.
- `python tools/check_standalone_desktop.py`: bốn tỷ lệ, không chữ<12px/overflow,0page errors/0write vào session thật. Isolated session: upload vocal tổng hợp4s → RMVPE thật1note → chỉnh sửa workspace → lưu final → danh mục trạng thái final.
- `python tools/check_draft_recovery.py`: ACK cũ, nhiều tab,422/reload/save/stale conflict đều pass,0page errors. Browser chord menu/fill/drag/reload đã pass trong session tạm.
- Hình ảnh và JSON ở `docs/plan/architect/evidence/standalone-kiam-2026-11-29/`. Chạy synthetic chỉ chứng minh luồng xử lý, không nghiệm thu độ chính xác bài hát. Máy đang dùng CPU, không tuyên bố GPU hoạt động.
- Đã xem ảnh 11:10 và bản cuối; sửa cột thao tác bị khuất rồi chạy lại browser. Không tự sửa nốt/lời session bài hát thật. Không tuyên bố independent QA/G2/G3.

## Phần còn mở

Lịch sử autosave đầy đủ/retention/restore và import MIDI staging; no-overlap ở mọi edit path và resize snap-grid; Inspector B3/giữ popup/nhóm nút; timing SSOT và đường sửa vàng. Snapshot final và recovery cơ bản chưa thay thế các mục này. Tiếp tục theo hai plan FIX/REC, không mở lại Denoise để sửa tính năng Kí Âm.
