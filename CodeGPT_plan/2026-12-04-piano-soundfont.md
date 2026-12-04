# Piano SoundFont cho nghe đối chiếu — 04-12-2026

Tiếp tục P5 của `2026-11-29-monitor-volume-negative-anchor-piano.md`.
P3/P4 (neo timeline âm) vẫn là công việc riêng, chưa hoàn tất.

## Phạm vi và dữ liệu

- Dùng SF2 cục bộ cho MIDI nốt, MIDI hợp âm và nghe thử trong Inspector.
- Audio gốc vẫn là clock; không thay nguồn, notes, words, chords hay timing.
- Giữ volume riêng 20/40/60/80/100, lưu tham chiếu bank SHA256 + preset trong auditionSettings.
- Bank hiện có: `../soundfont/Full Grand Piano.sf2`; chỉ dùng tại máy người dùng,
  không đưa file âm thanh vào Git hoặc gói JSON session.
- Cho chọn lại SF2 khi thiếu bank trên máy khác. Không tự quay về oscillator.

## Thiết kế

1. API catalogue/import/file chỉ truy cập thư mục soundfont được chỉ định;
   giới hạn kích thước, kiểm RIFF/SF2, tên truy cập là SHA256.
2. AudioWorklet dùng SpessaSynth core đã khóa dependency. Queue do ứng dụng quản lý,
   chia block ở thời điểm note-on/off. Không đụng private queue của thư viện.
3. Ba lane nốt/hợp âm/nghe thử, dùng chung sample bank; gain riêng ngoài worklet.
   Stop/seek/loop/rate change xóa cả event tương lai và release tails.
   Note-off bình thường giữ release của piano. Token bảo vệ nốt lặp khỏi note-off cũ.
4. Trạng thái tải/sẵn sàng/lỗi và chọn SF2/preset nằm trong Nghe đối chiếu.
   Lỗi bank không làm mất audio gốc và không giả báo đã phát piano.

## Checklist

- [x] Bank API và kiểm thử đường lỗi.
- [x] Worklet, scheduler, cleanup và PCM thực.
- [x] Monitor + Inspector/chord audition dùng cùng engine.
- [x] Persist/reload/import tham chiếu bank; thiếu bank có đường chọn lại.
- [x] Browser bốn tỉ lệ PC; kiểm ảnh, không ghi phiên thật trong QA.
- [x] npm ci, test:lint, lint; kiểm thử Python liên quan; render_plan/check/diff.

## Tiêu chí nghiệm thu

Nghe được PCM từ SF2 với notes/chords đồng thời; volume thay đổi không re-attack;
pause/seek/rate và mute không để nốt tương lai bật lại; note lặp không bị note-off
cũ cắt; lỗi/thiếu bank hiển thị rõ. QA dùng session giả hoặc tạm, không đánh giá
đúng sai âm nhạc chỉ bằng test kỹ thuật. Preview/PDF không thay đổi trong task này.

Framework đã đọc: CHU-TRINH-XAY-DUNG.md, SHA256
`8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`.

## Kết quả triển khai và bằng chứng

- `assets/js/piano-engine.js` tải SF2 theo SHA256, kiểm hash, hiển thị trạng thái,
  chọn bank/preset, nghe thử và chọn lại file khi thiếu bank.
- `assets/js/piano-processor.mjs` dùng public API `spessasynth_core@4.4.13`;
  bundle bằng `esbuild@0.25.12`, chạy offline, kèm license của core/fflate/stb-vorbis.
  Ba lane dùng chung bank nhưng có synth/gain riêng; queue ứng dụng có token nốt lặp.
- `midi-monitor.js`, `playTone`, `auditionChord`, `auditionTogether` cùng phát SF2.
  Nghe gốc/đối chiếu kết thúc theo source clock, không bị timeout cắt sớm ở 0.5×.
- CSP thêm đúng `wasm-unsafe-eval` cho decoder; không mở JavaScript `unsafe-eval`.
- API `/api/piano/banks` GET/POST và `/api/piano/banks/{sha256}` GET;
  import giới hạn 64 MB, kiểm RIFF/list, parser kiểm đầy đủ khi tải tiếng đàn.
- Bank sử dụng: Full Grand Piano / Grand (program0, MSB0, LSB0), 17,092,052 bytes;
  SHA256 `c397abd7bf434073fe7ccc3619eeceaa0e42c3aa1d8c935afd02da554b19fe4f`.
  Bank riêng của người dùng, chưa xác minh quyền phân phối, không đưa vào Git.
- Bundle SHA256 `272235a285df49c53a02c9e8e4a6f1b8c32b558d7b65d32332c5a276324e8cd6`.

Kiểm tra: npm ci; build:piano; **36 JS tests**, lint; **14 Python tests**
(bank và portable/final hash), py_compile. Browser Edge: **9 nhóm kiểm tra**, PCM
nốt A4 ~441.43 Hz (độ phân giải FFT), scheduling attack +0.023 ms bên trong graph
(không phải latency tổng của loa/thiết bị), layer volume/mute, repeat, pause/seek,
rate0.5, lỗi bank/thiếu bank/relink, Inspector Together. 4 ảnh PC đã xem;
0 browser errors, 0 ghi/ý định ghi session thật, project CMTT v13 giữ nguyên.

[Verification và screenshot](../docs/plan/architect/evidence/piano-soundfont-2026-12-04/verification.json).
Các phép đo xác nhận engine phát và đồng bộ kỹ thuật; chưa có đánh giá nghe A/B
của nhạc sĩ về chất lượng bank hoặc độ đúng của bản kí âm. Không thay thuật toán
nhận dạng, không chạy lại sessions, không xác nhận bản cuối. PDF không kiểm lại
vì không đổi render/print. npm vẫn báo 1 advisory critical đã tồn tại ở cross-spawn;
không tự nâng dependency ngoài task. Chưa commit/push lượt này.

## Công việc kế tiếp

P3/P4 của plan gốc: mapping có vị trí trước 0:00, mốc vàng neo bar2 và migration
không mất preroll. P6 chỉ đạt phần piano/portable; MIDI preroll/PDF pickup của
signed placement và nghe A/B vẫn mở. Không coi toàn bộ backlog đã hoàn tất.
