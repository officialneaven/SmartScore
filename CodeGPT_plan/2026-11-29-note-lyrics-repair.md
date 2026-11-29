# Sửa lời trực tiếp trên nốt — 29-11-2026

Input: commit 9e24116c; ảnh người dùng Tiến Lên Nào Việt Nam, revision 3.
Đọc GET: 681 nốt, 451 từ, 282 nốt chưa có liên kết, 37 từ chưa gắn nốt,
không có liên kết luyến nhiều nốt. Không suy ra lời đúng bằng số lượng nốt.

## Phạm vi và thứ tự

1. Mở sửa lời từ Inspector, chuột phải và F2 ngay cả nốt trống.
2. Gắn từ đang chờ (giữ ID/thứ tự nguồn); nối nốt liền kề vào một từ
   đang gắn nốt (hợp đồng hiện tại tối đa hai nốt/từ); thêm một từ bị thiếu;
   sửa chữ hoặc gỡ liên kết riêng nốt này để gắn lại.
3. Không tự lấy từ của nốt khác khi selection cũ còn tồn tại. Dialog giữ
   noteId đích, kiểm tra lại dữ liệu trước áp dụng. Lỗi giữ dialog và bản nháp.
4. Phân biệt nốt chưa gắn lời và nốt tiếp tục cùng từ. Không tự đoán lời,
   không kéo dài/gộp/xóa MIDI để ép đủ số lượng từ.
5. Dùng lịch sử/Undo và autosave snapshot có kiểm tra revision hiện hữu;
   cập nhật đồng bộ lyricsDocument, syllables và liên kết trên note.

## Kiểm chứng

- Unit: attach/extend/create/edit/detach, giới hạn khung, stale ID,
  từ nhiều âm tiết, bảo toàn ID, thứ tự nguồn và thời gian/cao độ.
- Browser session QA: nốt trống mở được, từ đang chờ gắn được, luyến,
  thêm/sửa lời, reload/Undo, lỗi lưu vẫn còn bản nháp, bàn phím và hình ảnh.
- npm ci; npm run test:lint; npm run lint; render_plan.py --check.
- Phiên thật chỉ đọc. Chưa nghiệm thu độ chính xác hát/Whisper/F0;
  AL-02 vẫn mở. Framework workflow/FE đã đọc theo checkpoint trước.

## Kết quả

Entry: `index.html`, `assets/js/note-lyrics.js`, `assets/css/reference-layout.css`.
Đã mở F2/Inspector/context menu cho nốt trống; bỏ fallback lấy từ từ selection
cũ. Có attach/extend/create/edit/detach; cập nhật singingParts khi đổi chữ,
giữ source lyric order và ID. Từ mới được chèn theo câu gần mốc nốt.
Danh sách dưới waveform hiện cả số từ chờ và nốt thiếu lời, có nút tới nốt
chưa gắn. Nốt luyến hiện ↳, nốt trống ghi rõ chưa gắn lời.

Kiểm chứng: npm ci; 26 Node tests và ESLint pass; browser 13 nhóm kiểm tra,
5 kích thước PC, không page error. HTTP503 giữ bản nháp và retry không
nhân đôi từ; detach → Undo → reload giữ khung lời. Nốt và source không đổi.
GET phiên thật revision3: 282 nốt chưa gắn, 37 từ chờ, dialog F4 có đủ37
lựa chọn; không có write attempt, project trước/sau bằng nhau.

Evidence: `docs/plan/architect/evidence/note-lyrics-2026-11-29/`.
Owner triển khai/tự kiểm: Codex; không independent QA/G2/G3.
Framework workflow SHA256 đã đọc:
`8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`.

Giới hạn: đây là sửa công cụ chỉnh lời, không phải nghiệm thu căn tự động
toàn bộ bài. Thuật toán còn bỏ qua nốt không khớp và không tự tạo khung
luyến trong phiên này. 37 từ chưa gắn gồm các từ được giữ lại khi loại mảnh
F0 khỏi MIDI. Cần nghe và xác minh timing/F0/Whisper trước khi áp liên kết
tự động; không tự suy diễn 282 từ mới. Hợp đồng hiện tại tối đa2nốt/từ.

NEXT: AL-02 đối chiếu vocal/Whisper/F0 để đề xuất khung lời và timing,
giữ quyền chỉnh tay vừa bổ sung. Các mục anchor âm/SoundFont/stream theo
plan riêng vẫn mở.
