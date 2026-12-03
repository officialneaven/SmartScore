# Lyrics độc lập với nốt và lý do chưa có cao độ

## Yêu cầu và bằng chứng

Người dùng thấy thiếu lyrics dù đã cung cấp đầy đủ; hỏi vì sao không xác định được cao độ.
GET Bông Hoa Mới FINAL v1: 550 từ, 279 nốt, 271 từ pending. Trong đó 240 từ có
`uncertain_timing`: `cross_check_word_windows` chặn trước `pitch_frames`. 31 từ
chỉ có `missing_pitch`. Không được gọi toàn bộ 271 từ là đo cao độ thất bại.

## Phạm vi / luồng

`lyricsDocument` → thứ tự section/phrase/word → vùng lời luôn hiện → chọn từ →
dialog nghe/rà hiện có. Lời không phụ thuộc attachedNoteIds. Không tạo MIDI,
không thay thời điểm hoặc nội dung phiên thật để lấp chỗ trống.

- [x] Hiện đủ lời theo câu trong vùng cuộn gọn, độc lập với Piano Roll.
- [x] Tách thông tin chưa có mốc, mốc chưa chắc, thiếu cao độ và nốt cần nghe rà.
- [x] Unknown timing không mặc định t=0; giữ candidate là đề xuất, không giả định chắc.
- [x] Kiểm tra source order, count, click rà, zero notes, 4 tỷ lệ PC, dữ liệu thật bất biến.
- [x] npm ci, test:lint, lint; cập nhật checkpoint và render HTML.

INFO-01: đủ lời / nguồn lyricsDocument / bắt buộc / kiểm count+text+order.
INFO-02: lý do chờ / nguồn word.review / bắt buộc / kiểm timing không đánh đồng pitch.
INFO-03: thứ tự câu không phải trục thời gian / nhãn rõ / không vẽ vị trí giả.
UI giữ thiết kế PC hiện tại và font >=12px; không thêm control trên toolbar.
Lỗi lưu vẫn dùng command/dialog hiện có, không thay cơ chế persistence.

## Giới hạn

Đây là sửa hiển thị và chẩn đoán. Chất lượng acoustic alignment/F0 chưa được cải thiện
bởi thay đổi này. Không kết luận echo là nguyên nhân nếu chưa có kiểm âm thanh.
Codex tự kiểm, không gọi là independent QA hoặc gold musical accuracy.

## Kết quả

Bằng chứng F0 Bông FINAL: 240 từ chưa được đo do timing bị chặn; 22 từ không
có frame F0 đạt ngưỡng; 9 từ có cao độ biến động không đạt dominant support.
Giữ nguyên 550 từ. Không kết luận đó là 271 từ không có cao độ trong giọng hát.

Entry points: index.html/renderDraftLyrics, openDraftWordReview;
assets/js/lyric-review.js; assets/css/reference-layout.css. Vùng lời độc lập
luôn hiện với words_draft, theo câu/section, cuộn gọn; chữ vàng phân biệt chờ
mốc và chờ cao độ qua tooltip/dialog. Unknown timing không biến thành t=0.

33 JS tests + npm ci + ESLint pass. Browser kiểm 5 phiên thật: đủ count/text/ID/order,
không đổi project/revision; 4 tỷ lệ PC không tràn, piano cao >=200px; ảnh đã xem.
QA riêng kiểm 0 nốt vẫn đủ lời, timestamp trống, xác nhận cao độ rồi reload giữ lời.
Report: ../docs/plan/architect/evidence/visible-lyrics-2026-12-02/report.json.
Không thay engine acoustic, không chạy lại phiên thật, Mùa vẫn skip.

npm ci thành công nhưng audit báo critical cross-spawn 7.0.x trong toolchain
hiện hữu (GHSA-ghv9-86vm-4v8m). Chưa đổi dependency ngoài phạm vi UI này;
không tuyên bố security audit clean. Không thay package-lock.
