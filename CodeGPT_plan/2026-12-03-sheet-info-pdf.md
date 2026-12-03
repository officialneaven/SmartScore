# Chỉnh thông tin bản nhạc và xuất PDF

## Phạm vi

Người dùng PC cần nút rõ ràng trên sheet để sửa tên bài, tiêu đề phụ, nhạc sĩ,
người viết lời, BPM, số chỉ nhịp và giọng. Lưu cùng session; reload vẫn giữ.
Hai tác giả trùng nhau hiển thị “Nhạc và lời: …”. Không mặc định gán tác giả.
Đổi BPM/meter chia lại bars; không co giãn audio hoặc di chuyển nốt/lời.

Luồng: Sheet → Thông tin bản nhạc → nhập → validate → command/save → render.
Xuất PDF → đợi font → cùng preview/page geometry → trình in → Save as PDF.
Giữ chế độ ẩn ô trống; không dựng bản nhạc thứ hai khi xuất.

- [x] Thêm dialog và hai nút theo theme PC hiện tại, font >=12px.
- [x] Sửa ưu tiên tiêu đề và credits; lưu/undo/reload, báo lỗi không mất nhập.
- [x] Gắn nút PDF với luồng in hiện có, bảo toàn typography/header/pages.
- [x] Kiểm bằng session QA riêng: đổi metadata/BPM, không đổi note/word/audio;
  invalid BPM, cancel, lỗi lưu/retry; 4 tỉ lệ PC; PDF render và đối chiếu preview.
- [x] npm ci, test:lint, lint; checkpoint và render plan.

Không sửa metadata trên các bài thật khi kiểm thử. Không thay model/kết quả căn lời.
Framework đã đọc: CHU-TRINH-XAY-DUNG.md, SHA256
8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.


## Kết quả

Thêm assets/js/sheet-info.js: native dialog có tên bài, subtitle, composer,
lyricist, BPM 40–300, meter và key. Tích hợp pushCommand/saveProject, giữ nội dung
khi save lỗi, retry command cũ qua queue; Cancel không ghi. Dùng project.title
làm tiêu đề sheet trước title trong lyricsDocument; không sửa lyrics nguồn.
Credits trùng tên gộp “Nhạc và lời”. Title/credits double-click cũng mở dialog.
Nút Thông tin bản nhạc và Xuất PDF nằm trên toolbar của tab sheet.
PDF dùng hộp thoại in của trình duyệt, chọn Save as PDF; không phải download
PDF trực tiếp từ server. Render đủ fonts và dùng đúng preview/page layers.

Fix phát hiện khi QA: label tempo và bpmAtSample lấy raw tempoMap nên vẫn hiện
80 khi manual BPM đã đổi 100. Nay dùng scoreTempoSegments cùng luật của grid
và backend: manual override segment đầu, giữ các tempo sau. Sửa BPM đầu bằng
double-click mở dialog; các mốc tempo sau vẫn sửa/drag theo chức năng hiện có.
Credits/subtitle dùng cùng font và ink ở preview/print.

Verification: tools/check_sheet_info.py tạo disposable copy, xóa khi xong.
4 PC ratios 16:9,16:10,16:11,11:10; Cancel không ghi; invalid BPM bị chặn;
503 giữ form, retry lưu thành công; reload; cùng/khác author; source/audio,
word document và notes không đổi. Sheet label 100 đúng với manual BPM100;
metadata/key/meter đã lưu. Undo dùng pushCommand hiện có, chưa chạy lại UI undo
riêng trong task này. Không claim kiểm chứng độc lập hay production release.

35 JS tests và lint pass, npm ci pass. Advisory cross-spawn critical có sẵn
vẫn còn (không nâng dependencies trong task UI này). Một lần lint phát hiện
reference dư ở dynamics handler đã sửa; lần lint cuối không lỗi.
PDF 4 trang được render và xem đủ trang; page layer geometry/typography
normalized bằng preview, headers/credits có đủ Unicode, không page errors.
[Evidence](../docs/plan/architect/evidence/sheet-info-2026-12-03/verification.json).
Không ghi vào session thật; không commit/push.


## Follow-up: tiêu đề liền trang giấy, double-click — 03-12-2026

Bỏ card nền/viền/shadow riêng ở paper-head; A4 surface đầu bao trọn header,
chiều ngang theo padding thực của giấy. Giữ header trong flow để pagination
trừ đúng chiều cao. Không đổi dữ liệu hay nội dung nhạc.
Double-click tên bài/subtitle/credits/BPM focus đúng input, Enter hỗ trợ keyboard.
QA phát hiện View-mode capture handler chặn mọi dblclick trên paper; đã miễn
header và tempo, vẫn bảo vệ note edits trong View mode.

npm ci + 35 JS tests + lint pass; fixture save/reload/failure retry và 4 PC ratios
pass. Header nằm trong biên giấy, border0/shadownone; double-click thật và Enter
pass. PDF 4 trang đã render/xem, normalized preview/print layers bằng nhau,
không lỗi JS, không ghi session thật. Evidence mới:
../docs/plan/architect/evidence/sheet-heading-2026-12-03/verification.json.

User hỏi thêm chords và hóa biểu: xác minh automatic_score tạo chords rỗng và
worker mới chưa gọi nhận dạng hợp âm; route SheetSage2 legacy tồn tại nhưng không
được nối vào luồng words-first. Rerun chỉ giữ chords hiện có. CMTT key=null ở
project và analysis (BPM80), renderer fallback C/không hóa biểu; đây chưa phải
kết quả xác định giọng. Đã giải thích, chưa tự gán key hay chạy chord inference.


## Follow-up: canh lề — 03-12-2026

Căn giữa vùng engraving theo hai đầu khuông, thay vì scale neo bên trái gây lề
phải rộng hơn. Header title centered; credits right edge theo cùng mép khuông.
Shared tokens: paper padding24px horizontal,28px top/bottom, heading bottom8px;
preview và print dùng cùng giá trị. Khoảng cách trang tính thêm padding; A4
surface bao trọn lề trên/dưới từng trang. Không đổi nốt, lời hoặc session.

npm ci,35 JS tests,lint pass; disposable browser flow vẫn pass. Đo preview:
left/right staff margins92.129px/92.130px; credit right vs staff right sai lệch
0.005px. PDF4 trang đã render/xem, không cắt chữ/nốt, page-layer parity pass.
4 PC ratio dialog checks và double-click/save/reload vẫn pass,0 real writes.
Evidence: ../docs/plan/architect/evidence/sheet-margins-2026-12-03/verification.json.
