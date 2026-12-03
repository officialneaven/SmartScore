# Word là đơn vị gốc của bản kí âm

## Yêu cầu đã chốt với người dùng

- Lyrics người dùng là SSOT cho chữ, số từ lời chính và thứ tự. Tách word giữ ID/chữ.
- Mỗi word đi cùng timing bắt đầu/kết thúc, cao độ và trường độ; nốt được dựng từ
  kết quả đó, không dùng nốt cũ làm mốc để nhét lời.
- Timing gần đúng được phép trong bản nháp nếu có bằng chứng vocal; đánh dấu rà.
- Bộ cũ được người dùng đánh giá cao về cao độ; lỗi cũ là timing cả nốt lẫn lời.
  Giữ RMVPE, không dùng autocorrelation đơn giản thay thế và không phục hồi mốc cũ.
- Hmmm/ad-lib có thể thiếu trong input: giữ lời chính; vocal ngoài lời là đề xuất
  cần xác nhận, không tự đoán chữ hoặc đẻ word. Humming đã nhập giữ nguyên token,
  lưu contour luyến, không nhân từ để chạy theo số nốt.

## Luồng và hợp đồng

Audio → vocal → RMVPE contour toàn bài độc lập với độ tin cậy CTC.
Lyrics → word IDs → CTC acoustic anchors → vùng vocal gần anchor có giới hạn
theo từ trước/sau → đo cao độ/độ dài → một nốt nháp cho mỗi word có evidence.
Mốc cũ không là đầu vào. Chords không phụ thuộc liên kết word.

Hai điều kiện khác nhau: (a) chưa chắc CTC nhưng window hợp lệ có F0 → cho nghe
nốt nháp vàng; (b) không có timing/F0/không thể tránh overlap → giữ word pending.
Không hạ ngưỡng xác nhận thành final. Không lấy completion ratio làm accuracy.
Trường độ không chỉ lấy độ rộng peak token CTC; dùng đoạn voiced được đo gần đó,
có giới hạn để không chiếm từ kế bên hoặc kéo qua khoảng im lặng.

## Triển khai / kiểm chứng

- [x] Service RMVPE toàn vocal theo source clock, giữ model/hash/contour cache.
- [x] Map word → measured pitch/timing; giữ approximate flags và contour luyến.
- [x] Luồng upload dùng RMVPE, giữ lexical SSOT và pending thật.
- [x] Pilot trên bản dữ liệu sao lưu và vocal thật, đối chiếu số lượng và khoảng
  dịch thời gian, không lấy pitch/timing của notes cũ làm ground truth.
- [x] Test noise/silence/weak-CTC/short-window/overlap/source offsets/word order;
  UI hiển thị đúng gần đúng so với chưa đo. Bản giấy tiêu thụ cùng note timings.
- [x] Ghi checkpoint/evidence, chạy check cần thiết. Chỉ áp phiên thật sau khi
  proposal được kiểm, có backup và expectedRevision; Mùa vẫn skip.

Vocal dư ngoài lyrics: giữ evidence không có text, không thêm vào số words chính.
Không coi mọi vocal island là ad-lib (có thể là echo/tách stem sót); phải nghe rà.
Chưa khẳng định 90% bằng benchmark; đây là đánh giá nghe của người dùng.

## Kết quả ngày 03-12-2026

Chốt rõ: **599 từ chuẩn = 599 ô nốt**, mỗi từ sở hữu đúng một ô. Ô chưa có
cao độ không phát MIDI giả; vẫn hiện trong lời đầy đủ và lane CHỜ NỐT khi có
mốc ứng viên. Nếu chưa có mốc, không tự đặt ở 0. Bản giấy ghi từ kèm [?].
Test 599 từ gồm 590 nốt đo được và 9 ô pending đã qua.

| Session | Revision | Words = ô nốt | Có cao độ | Chờ rà để tạo nốt |
| --- | ---: | ---: | ---: | ---: |
| Bông Hoa Mới Acapella | 654 | 559 | 550 | 9 |
| Cứ Mãi Thế Thôi FINAL | 2 | 366 | 365 | 1 |
| Bông Hoa Mới FINAL | 2 | 550 | 542 | 8 |
| Chiều Buông FINAL | 7 | 270 | 267 | 3 |
| Tiến Lên Nào, Việt Nam FINAL | 64 | 449 | 443 | 6 |

Tổng 2194 từ/ô, 2167 nốt có cao độ đo, 27 pending. Tiến còn hai token dấu câu
được bảo toàn nhưng không tính là từ hát. Mùa Muốn Yêu giữ nguyên theo yêu cầu skip.
Số có cao độ không phải tỷ lệ chính xác; mốc gần đúng/cao độ biến thiên vẫn vàng.

Vocal ngoài lời chỉ là ứng viên không nhãn: người dùng nghe, nhập rõ một từ/hmm,
chọn vị trí nguồn và xác nhận timing/cao độ hoặc bỏ qua. Không tự tăng số từ.
Lưu nguyên lyrics gốc và lịch sử bổ sung. Không coi echo/đuôi tiếng là ad-lib thật.

Backup portable đầy đủ + project trước thay đổi nằm tại
`local_data/word-performance-2026-12-02/backups-before-apply/`; manifest áp dụng
`local_data/word-performance-2026-12-02/applied.json`. Mỗi session một command,
expectedRevision + snapshot/hash guards. Giữ source, IDs/chữ/thứ tự, chords,
bar tags, tempo và timeline placement. Đã sửa lỗi Windows CRLF làm mirror lyrics
lệch hash khi export JSON; kiểm chứng thêm từ rồi export/import đầy đủ.

### Kiểm chứng

- 34 JS tests, npm ci, ESLint qua; 51 Python tests vòng cuối qua, cùng các vòng
  automatic upload/CTC/ReOnset và batch trước đó. Toolchain còn advisory
  cross-spawn đã ghi ở checkpoint trước; không tuyên bố audit bảo mật sạch.
- Upload vocal thật 17s + 24 từ qua browser → 21 nốt/3 pending, tự mở editor.
  Không chạy lại full MIX upload trong vòng này; nhánh separation giữ nguyên.
- QA độc lập dữ liệu thật: thêm hmm/bỏ qua ứng viên, reload, portable JSON,
  4 tỉ lệ PC, PDF một trang đã render và xem; pending hiện [?].
- Năm session thật đã đọc lại/browser nghe audio, kiểm đủ slot, không overlap,
  timing bản giấy khớp notes; 0 page errors, 0 session writes trong kiểm cuối.
- [Kết quả 5 session](../docs/plan/architect/evidence/word-performance-2026-12-03/applied-verification.json)
- [Browser và portable](../docs/plan/architect/evidence/word-performance-2026-12-03/browser-report.json)
- [Upload thật](../docs/plan/architect/evidence/word-performance-2026-12-03/real-vocal-result.json)

Đã hoàn tất triển khai và áp 5 phiên. Còn giới hạn chất lượng: chưa có bộ gold
nghe xác nhận toàn bài; model CTC local evaluation CC-BY-NC như checkpoint trước.
Không tự đánh dấu final. Script `rerun_all_sessions.py` là batch lịch sử 02-12
đã hoàn tất; không chạy lại để thay kết quả RMVPE này. Luồng upload mới dùng
`automatic_worker.py`; proposal/apply của vòng này có manifest riêng để phục hồi.
