# Chạy lại các session hiện tại với CTC local-core v2

User yêu cầu chạy lại toàn bộ session. Dùng snapshot hiện tại, không chạy lại
batch lịch sử 02-12. Mùa Muốn Yêu vẫn skip theo yêu cầu trước (thiếu lyrics chuẩn).

## Thực hiện

- [x] Inventory và portable backup tất cả 5 phiên đích trước khi áp kết quả.
- [x] Kiểm audio hash/stem/source clock; căn lại CTC từ lyrics đang lưu bằng v2.
- [x] RMVPE đo word-owned timing/pitch, dùng contour cache đúng hash nếu có.
- [x] Giữ word IDs/chữ/thứ tự, BPM/meter, title, chords, tags, offsets, layout.
  Giữ USER_EDIT/MIDI_IMPORT/confirmed notes. Không có bằng chứng hoặc xung đột
  mốc sửa tay → pending, không thêm chữ, không gán MIDI đoán.
- [x] Validate 1 word = 1 slot, không overlap, không orphan; expectedRevision
  và snapshot/input guards, apply mỗi phiên một command; ghi manifest để resume.
- [x] Read-back + browser đủ lời, slots, audio, preview/in; phiên skip bất biến.
- [x] Ghi checkpoint và bằng chứng. Không tự final hay claim đã nghe đúng toàn bài.

Nếu có chỉnh tay mới trong lúc xử lý: giữ phiên mới, không áp snapshot cũ.
Evidence/source audit và backup trong local_data/rerun-current-2026-12-03/.

## Kết quả 03-12-2026

| Phiên | Revision mới | Words/slots | Có cao độ | Chờ rà | Giữ sửa tay |
|---|---:|---:|---:|---:|---:|
| Chiều Buông FINAL | 13 | 270 | 263 | 7 | 0 |
| Tiến Lên Nào, Việt Nam FINAL | 83 | 449 | 447 | 2 | 342 |
| Cứ Mãi Thế Thôi FINAL | 11 | 366 | 363 | 3 | 2 |
| Bông Hoa Mới FINAL | 3 | 550 | 539 | 11 | 0 |
| Bông Hoa Mới Acapella | 655 | 559 | 546 | 13 | 0 |
| Tổng | | 2194 | 2158 | 36 | 344 |

Cả năm dùng fresh CTC local-core v2, RMVPE contour cache đúng source/stem/model hash.
Giữ đủ lời và placeholder nguồn (placeholder không tính words/notes), không đổi
BPM, chords, tags, offsets, layout hoặc nốt sửa tay. Mùa Muốn Yêu revision 3 bất biến.
Ba từ ai/Lá/ai ở CMTT còn acoustic anchor mơ hồ, giữ lời ở ô chờ; Lần vẫn ở đúng
mốc đã sửa. Tín hiệu chưa chắc không được dùng để tạo MIDI đoán.

Entry points: tools/rerun_current_sessions.py (--phase backup/analyze/apply),
tools/rerun_words_merge.py. Inputs: snapshots/portable exports hiện tại, audio đã
xác minh, lyrics SSOT, vocal stems/cache có provenance. Output: mỗi phiên một
replace_project với expectedRevision, manifest và proposal/evidence để tiếp tục.
Failure path: revision/input/hash khác → dừng trước ghi, không overwrite sửa mới;
manual anchor conflict → giữ word pending. Backend đã dừng trước lần apply đầu;
khởi động lại 8769 rồi chạy tiếp thành công, không có partial write lần lỗi đó.

23 Python tests pass (bao gồm 7 tests được discovery lặp), read-back/backend
validation, browser 5 phiên: đủ word slots, không notes overlap, giữ sửa tay,
waveform decode + audio clock tiến, noteFragments giữ nguyên timing, preview mở
được, không page errors và không ghi session khi QA. Không thay print code trong
lượt rerun này; không xuất lại PDF hay khẳng định đã nghe duyệt toàn bộ bài.

[Verification](../docs/plan/architect/evidence/rerun-current-2026-12-03/verification.json).
Full backup + alignment evidence: local_data/rerun-current-2026-12-03/ (local only).
Không commit/push trong task này. Kết quả là bản nháp có đánh dấu cần rà.
