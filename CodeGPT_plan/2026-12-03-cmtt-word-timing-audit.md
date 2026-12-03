# CMTT: rà từ mất trên bản giấy và timing sai

## Phạm vi

Session 1427f09f-c443-4e74-8d92-344ee8b7eecd, bắt đầu revision 6.
User báo mất “lần”, sau đó ảnh bản giấy cho thấy Lần ở bar 3 và đầu/gặp/nhau
ở bar 12. Giữ nguyên tất cả chỉnh tay mới, không áp lại proposal revision 2.

## Thứ tự thực hiện

- [x] Đọc source PDF và so toàn bộ token với lời đang lưu: 366 từ, chỉ khác
  zero-width space trong PDF, không mất từ lexical.
- [x] Xác định Lần có note nhưng sai timing: CTC 5.98–24.22s,
  RMVPE chọn nhầm island 6.385–6.495s.
- [x] Rà emission CTC và tất cả window bất thường; sửa căn theo acoustic token
  support, không lấy intro instrumental làm nốt của từ đầu.
- [x] Regression: weak consonant xa vowel, sustained word, unsupported evidence,
  source order; không xóa từ hoặc tạo pitch đoán để làm đẹp bản giấy.
- [x] Đề xuất thay đổi có evidence; backup phiên hiện tại, apply đúng revision,
  chỉ sửa trường hợp được đo lại, giữ USER_EDIT và chords/offset.
- [x] Xem lại editor và bản giấy/PDF, ghi số từ, timing trước/sau, giới hạn và
  bằng chứng; cập nhật continuation và HTML.

Không được coi đủ số từ là đã đúng timing. Kí âm giấy phải dùng cùng timing với
Piano Roll; phần dạo không có lời không được tự cắt khỏi audio để che lỗi.

## Kết quả timing

Đã áp revision 6 → 7 bằng một replace_project có expectedRevision, backup đầy đủ
tại `local_data/cmtt-timing-audit-2026-12-03/before-portable.json` và project JSON.
Chỉ đổi một note, giữ ID: Lần 6.385–6.495s / C5 → 24.135–24.402s / A3;
đầu bắt đầu 24.505s. Raw CTC nhầm phụ âm l ở intro 5.992s (support .156),
trong khi cụm còn lại ở 24.192–24.212s có support .972. V2 giữ path gốc để
audit, chọn cụm có acoustic support trội; vẫn đánh dấu cần nghe xác nhận.
RMVPE không được lấy bất kỳ island nào trong một window lexical kéo dài vô lý.

Đối chiếu độc lập PDF bỏ metadata trong ngoặc vuông: 366/366 từ đúng thứ tự;
khác biệt duy nhất là zero-width space PDF sau nhau, không phải từ mất.
Ba window phân mảnh nhưng yếu, không đủ để tự di chuyển: ai 70.60–71.40s,
Lá 109.44–111.24s, ai 241.58–242.86s. Giữ nốt nháp và gắn lý do rõ trong dialog.
Hai cụm hmm cuối vẫn một token mỗi cụm, không tự nhân/xóa chữ. Không có note
dưới 100ms trong phiên hiện tại. Không coi phép rà này là nghe xác nhận toàn bài.

35 Python tests liên quan + 35 JS + npm ci/lint qua. Browser kiểm 366 từ/notes,
print timing khớp note samples, 0 page errors và 0 writes khi kiểm; đã render/xem PDF.
[Bằng chứng](../docs/plan/architect/evidence/cmtt-timing-audit-2026-12-03/verification.json).

## Yêu cầu bổ sung: ẩn ô nhịp trống, preview = bản in

- [x] Nút “Ẩn ô nhịp trống”, mặc định bật, lưu lựa chọn ở trình duyệt; tắt để hiện lại.
- [x] Chỉ lọc ranges bố cục, không lọc/xóa bars trong project, không đổi audio,
  notes/words/chords, timestamp hay số nhịp gốc. Cursor giấy ẩn khi đang phát
  đoạn đã ẩn, audio vẫn chạy đúng clock.
- [x] Giữ bar có note, pending lyric có mốc, hợp âm (kể cả kéo dài từ bar trước),
  tempo đổi giữa bài, dynamics hoặc layout override. Hợp âm blank không giữ bar.
- [x] Khi hiện ô nghỉ: gộp rest liên tục nếu đủ bề rộng, thân nghỉ rõ, bỏ vạch
  bar nội bộ của ký hiệu nghỉ gộp; không thay metadata/time.
- [x] In dùng chính SVG đã dàn của preview. So sánh lớp SVG trước beforeprint,
  sau beforeprint và clone in: bằng nhau, chỉ loại IDs/cursor tương tác khỏi phép so.
  Kiểm cả bật và tắt; PDF đã xem từng trang.

CMTT giữ 130 bars, hiển thị 108 khi ẩn 22 bar trống; còn 3 trang thay vì 4.
Tiến giữ 183/183 bars vì các bar nghỉ có hợp âm, không tự ẩn thông tin hòa âm.
366 và 443 note IDs tương ứng được giữ; số glyph nhiều hơn do tie qua vạch nhịp.
Hai phiên không bị ghi bởi thao tác ẩn/in. Kiểm nút trên 4 tỉ lệ PC và reload.
[Preview/print evidence](../docs/plan/architect/evidence/cmtt-timing-audit-2026-12-03/hidden-bars-verification.json).

Codex tự kiểm, không independent QA. Advisory cross-spawn toolchain có sẵn vẫn
chưa xử lý trong task này; model CTC vẫn local evaluation như checkpoint trước.

### Kiểm cuối sau các chỉnh tay mới của người dùng

Không khôi phục proposal cũ. Người dùng tiếp tục sửa: CMTT hiện revision 10,
BPM 80, 366 notes, 97 source bars / 80 visible bars, 3 trang; Tiến revision 82,
448 notes, 187 bars có harmony, 6 trang. Kiểm cuối read-only giữ nguyên cả hai.
Các số revision 7/64 ở trên là kết quả trước khi người dùng sửa tiếp.

Phát hiện thêm hai lỗi preview/in: cache đo chữ bằng fallback font làm ngắt dòng
khác giữa lần mở, và clone in bỏ ID khiến lời từ 16.25px rơi về 13px. Đã preload
font, xóa cache/đo lại khi font sẵn sàng; đóng băng typography của từng SVG text
theo computed style preview vào clone in. View hiển thị màu nốt đen như bản in,
màu rà vẫn ở Edit/Piano Roll. So cả DOM geometry, font-size/family/weight/fill
giữa screen và print media; PDF page count đúng preview. Bản embedded và mở riêng
có cùng system ranges sau font-ready. Đã render/xem 3 + 6 trang PDF mới.

Hệ thống mở lại ở 5174/8769; launcher background backend dừng giữa kiểm, đã chạy
backend bằng exec session đang giữ tiến trình. Không có session rewrite khi mở lại.
