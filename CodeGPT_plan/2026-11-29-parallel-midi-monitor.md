# Nghe đối chiếu audio / melody MIDI / chord MIDI

## Hợp đồng 29-11-2026

Người dùng PC cần nghe cao độ và thời điểm nốt/hợp âm cùng giọng hát để phát hiện lệch. Entry point: một nút **Nghe đối chiếu** trong toolbar, ba checkbox Audio gốc / MIDI nốt / MIDI hợp âm. Space vẫn điều khiển một transport. Không thêm player hay thanh volume. Audio gốc là file audio của session hiện hành (có thể là vocal stem).

SSOT: notes và chords canonical, sampleRate và audioTimeAtScoreSample hiện hành, gồm timeline placement và legacy offset. Không ghi đè notes, lyrics, audio hoặc revision. Blank không phát. Symbol không hỗ trợ được báo và bỏ qua, không đoán thành major. Mặc định chỉ audio; bật cả ba để so sánh. MIDI ở đây là tổng hợp âm từ cao độ MIDI qua Web Audio, không cần thiết bị MIDI ngoài.

Thiết kế: source media clock làm chủ, scheduler lookahead ngắn; seek vào giữa một nốt/chord phát phần còn lại. Pause/end/wait/seek/source-change hủy voice. Rate change, loop, project edit và bật/tắt lớp phải xây lịch lại. Melody/chord có màu âm khác nhau và gain cố định vừa phải; tốc độ nghe giữ cao độ MIDI. Browser suspend/error thông báo, không sửa timeline để bù lỗi phát.

## Thực thi / kiểm chứng

- [x] Module scheduler và parser chord với test thời gian, blank/slash/extension, seek giữa nốt, pause, đổi tốc độ, placement, cleanup.
- [x] Menu phù hợp theme hiện có, font tối thiểu12px, keyboard/Escape/outside click; không tràn ở4tỷ lệ PC.
- [x] Browser dùng session QA riêng: phát đồng thời3lớp, toggle/seek/rate/loop, live edit, không write session thật. Kiểm tín hiệu synth được tạo; không coi test máy là đánh giá chính xác cao độ bài hát thật.
- [x] npm ci, test:lint, lint; cập nhật continuation và bằng chứng, giữ việc batch5FINAL còn mở.

Owner Codex thực thi/tự kiểm. Đã đọc AGENTS, workflow CHU-TRINH-XAY-DUNG và FE framework v1.0; dùng frontend-design theo theme hiện hành. Thay đổi FE local, không migration/endpoint/network mới, không independent QA/G2/G3.

## Kết quả tự kiểm

- npm ci: pass, audit0. npm run test:lint:19/19; ESLint pass; git diff --check pass. Bộ test đầu tiên có expected third sai trong fixture minor chord; sửa expected về minor third đúng rồi chạy lại toàn bộ19test đạt. Không sửa parser theo expected sai.
- tools/check_midi_monitor.py:8 nhóm pass,0 pageerrors,0 writes phiên thật. Test tự tạo phiên trên8768, gồm 3lớp, seek/gap/blank, rate0.5, loop nốt, live revision, stop/end và placement2s.
- OfflineAudioContext render cùng voice generator: RMS0.046110656, tail0. Đây là kiểm tín hiệu tổng hợp, chưa phải nghe nghiệm thu loa/tai nghe hay kết luận notes bài thật đã đúng.
- Đã xem ảnh16:9 và11:10; có screenshots cả16:10/16:11, bounds panel/font đạt. Resize khi chụp lần đầu có race của test, đã chờ layout ổn định và chạy lại đạt.
- Runtime5174 trả index và midi-monitor.js mới (HTTP200, nội dung khớp disk); không cần restart BE vì thay đổi static FE. Protected session553notes/112chords chỉ đọc, dữ liệu trước/sau bất biến. C#m7/F#/D#m7/G#m7 đều được hỗ trợ.
- Evidence: docs/plan/architect/evidence/final5-2026-11-29/midi-monitor/. Tính năng không lưu setting nghe vào JSON phiên; không phát MIDI thiết bị ngoài. Giới hạn ký hiệu hỗ trợ có thông báo ngay menu, không âm thầm đổi chất hợp âm. Batch5FINAL vẫn chưa chạy.
