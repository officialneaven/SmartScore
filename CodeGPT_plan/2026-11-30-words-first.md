# Lời trước, nốt theo sau

Yêu cầu: words xác định mốc hát; notes phải theo mốc hát, không dùng nốt
cũ làm chuẩn đặt lời. Input a886f18d. Workspace đã chuyển sang E:/WorkHold/KiAm.

## Hợp đồng

- Thứ tự: lời chuẩn → đối chiếu Whisper với vocal → mốc từ độc lập → F0/
  nốt thuộc khung từ → MIDI. Một từ có thể có nhiều cao độ; không ép 1:1.
- Whisper chỉ là vùng tìm ứng viên. Mốc bằng0, đảo thứ tự, thiếu chứng cứ
  waveform hoặc nhiều attack cạnh tranh phải báo chưa xác định.
- Không suy mốc từ từ vị trí nốt, không dịch chữ để che lệch. Khi thay đổi
  MIDI, mốc hát đã duyệt vẫn ở nguyên vị trí trên audio gốc.
- USER_EDIT/MIDI_IMPORT được bảo vệ. Xung đột overlap/end cần sửa riêng;
  không tự xóa/trim nốt hay xóa sửa tay để làm đề xuất trông hợp lệ.

## Triển khai theo thứ tự

1. ReOnset v2: duyệt từ trước, tìm attack trong vùng Whisper độc lập với
   nốt. Sau đó mới kiểm tra liên kết/nốt/xung đột. Lưu vocalTiming theo
   sample nguồn và hash, không lấy targetSample ngược từ nốt.
2. Hiển thị rõ mốc lời/Whisper/nốt cũ trong review; từ thiếu nốt vẫn có
   hàng riêng, không tự lấy nốt gần nhất để thay thế chữ.
3. Kiểm chứng invariant: di chuyển nốt cũ không thay đổi candidate mốc từ;
   missing/zero/reversed Whisper không được fallback sang nốt; nguồn bất biến;
   stale proposal/audio và Undo/portable bảo toàn mốc độc lập.
4. Giai đoạn sau: thay alignment cũ ở batch/import bằng word windows đã
   xác minh + F0; duyệt cả onset/offset/melisma và audition. Không gọi batch
   hiện tại đã căn đúng chỉ vì ReOnset v2 đã có.

Entry: reonset.py, panel ReOnset và marker trong index.html. Test bằng
session QA riêng. Phiên thật chỉ đọc; không ghi đè các sửa tay revision62+.
Owner: Codex thực thi/tự kiểm; chưa independent QA hoặc gold listening.
## Checkpoint triển khai bước1–3

- ReOnset `words-first-vocal-onset/v2`: frame từ kiểm start/end với raw
  Whisper, loại0duration/đảo thứ tự/signature cũ. Vùng tìm attack không còn
  phụ thuộc vị trí/độ dài nốt. So năng lượng với toàn khung từ để tránh
  khuếch đại tương đối phần dư rất nhỏ trong cửa sổ con.
- Sau bước tìm mốc mới kiểm tra note association, overlap, duration và
  USER_EDIT/MIDI_IMPORT. Từ chưa gắn vẫn có evidence riêng; không bịa nốt.
- Apply lưu `word.vocalTiming.onsetSample` theo sample audio gốc + hash,
  sampleRate, text và trạng thái người dùng xác nhận. Nốt lấy start từ mốc
  này. Sửa MIDI về sau không đổi mốc hát. Marker phân biệt confirmed/Whisper.
- Panel hiện riêng mốc hát, nốt cũ, Whisper. Không có ứng viên thì không
  dựng vạch vàng ở vị trí nốt cũ. Đề xuất v1 bị từ chối, phải chạy lại.

Kiểm chứng: npm ci;26JS tests+ESLint;46Python tests (17 ReOnset);
browser4nhóm gồm read-only preview, atomic apply + vocalTiming persisted,
Undo, waveform range; đã xem screenshot16:9/11:10,0pageerror.
Test invariant di chuyển nốt đi xa vẫn cùng mốc hát; quiet residual,
zero/reversed/missing word timestamps, ambiguity, manual edit protection,
stale revision/audio và MIDI sửa sau không đổi anchor.

Audit read-only Tiến Lên Nào revision62:451từ/670nốt,297khung Whisper
hợp lệ,7đề xuất review. “Muôn”: Whisper0.900–2.960s → ứng viênvocal2.680s;
nốt cũ2.665s chỉ được so sau khi tìm mốc. Đây chưa là gold timestamp.
Không có session write; giữ bản chỉnh tay. Main5174/8769 đã mở,GETrevision62.
Evidence: `docs/plan/architect/evidence/words-first-2026-11-30/`.

Framework workflow đọc tại thư mục đã di chuyển `E:/WorkHold/.instruction/`;
SHA256 `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`.
Codex tự kiểm; không independent QA/G2/G3, chưa nghe/gold toàn bài.

**Bước4 chưa hoàn tất:** batch/import và alignLyricsToNotes legacy vẫn cần
thay bằng dựng pitch events trong word windows; không gọi toàn bộ pipeline
đã chuyển xong hoặc đã sửa hết cao độ. Không tự áp7đề xuất lên phiên thật.
