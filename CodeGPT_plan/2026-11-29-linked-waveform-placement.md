# Dịch cả bài theo lưới Bars cố định

Ngày29-11-2026, CYCLE-PLACEMENT-20261129. Input: yêu cầu kéo waveform kéo theo notes/words/chords/parts, BPM thường cố định, có thể bắt đầu ởbar2. Owner Codex thực thi/tự kiểm; không tuyên bố independent QA. Đây là phần bổ sung vào plan FINAL/ReOnset hiện hành; không thay các task5bài đang mở.

## Quyết định dữ liệu và thao tác

- Giữ BPM/meter và lưới Bars cố định. Đây là di chuyển clip cùng dữ liệu gắn với nó, không time-stretch và không thay file audio. Ví dụbar2 và các mốc2→7→11 do user đặt; không suy diễn rằng tất cả khoảng này có4bars.
- `timelineShiftSamples` là vị trí audio gốc trên timeline, mặc định0, số nguyên không âm. Canonical notes/chords/word targets/parts dùng score samples và được cộng cùngdelta khi dịch. Source hash/sampleRate/duration và raw Whisper không đổi. Audio time = (score sample + scoreAudioOffsetSamples - timelineShiftSamples)/sampleRate. Giá trị scoreAudioOffsetSamples cũ vẫn giữ ý nghĩa trim/anchor; không tái sử dụng nó để giả sửa nguồn.
- Waveform, playhead, mốc vàng/tím, notes/chords/word display cùng đổi tọa độ. Bars và tempo không dịch. Chord durations/gaps, note durations/pitches/IDs, links và khoảng nghỉ giữ nguyên. Bar tags giữ startSample để có thể đi cùng bài khi dịch từng phách; barIndex được tính lại từ vị trí mới.
- Command `place_audio_timeline`: nhận requestedShiftSamples hoặc targetStartBar, snapMode=bar/beat; backend tính snap và validate toàn bộ. Chỉ hỗ trợ một BPM cố định ở bước này; tempo map thay đổi BPM báo rõ thay vì dịch lệch. Không dùng Flowing của note/chord để điều khiển lệnh toàn bài.
- Context menu waveform: bật/tắt “Dịch cả bài”, chọn snap bar/phách, đặt audio bắt đầu tại bar, đưa về vị trí gốc. Khi bật, kéo waveform preview cả lanes liên kết; thả gửi một command/autosave/Undo. Alt+drag vẫn chọn vùng, Ctrl+wheel zoom. Escape/pointercancel hủy preview không lưu.
- Không tự chèn blank giữa bài hoặc kéo riêng đoạn sau con trỏ trong lệnh này. Những thao tác arrangement hiện có vẫn riêng. Không phát/cắt audio mới, không tự final.

## Entry points / kiểm chứng

Backend: module placement + session_store command/validator, melody/chord/group bounds, refined_output timeline, ReOnset đổi score↔audio theo cùng offset. Frontend: helpers chuyển tọa độ, waveform peaks, bar guide/tag, context/drag. Export notes dùng canonical score samples nên leading space được giữ; portable JSON giữ field mới và full assets.

Acceptance: fixture120BPM4/4 dịch audio từbar1→bar2 =2s, tất cảnote/chord/word/part +2s, duration/hash/pitch/links không đổi; gridbar2 vẫn2s. Seek note phát cùng audio sample như trước. Shiftngược về0/Undo/reload/import đúng. Snapbeat(.5s) vàbar(2s), source offset cũ, stale409, invalidnegative/outofbounds, varyingtempo lỗi nguyên tử. Browser kéo thật, cancel, playhead/wave alignment, ảnhPC. TestReOnset sauplacement vẫn tìm đúng attack âm thanh. Verify protected session0writes.

## Checkpoint triển khai

Core đã triển khai: `timeline_placement.py` sở hữu placement/snap theo BPM cố định; command atomic `place_audio_timeline`, `timelineShiftSamples`, validators/bounds/final content hash; `refined_output.py` trả placementGrid và timeline gồm phần trống đầu. `index.html` chuyển score↔audio và pixel theo cùng offset, waveform context menu + drag preview/cancel, start-bar input, tags và parts giữ vị trí. `audio-timing-ui.js` map pixel về sample audio bất biến; chord fill và ReOnset dùng cùng clock mới.

Đã kiểm backend: bar2 dịch2s ở120BPM4/4; note/chord/word/structure/dynamics/PDF sections cùngdelta; raw Whisper/hash/duration/pitch/ID không đổi; snapbeat, legacy source offset/phase; stale/invalid/varyingtempo; portable import; ReOnset sauplacement; decode MIDI export có leadingbar2s. Browser đã qua kéo chuột thật, mốc vàng, gridfixed, Esc cancel, nhậpbar3, reload/reset/Undo và ảnh4PCratios. Browser fixture có parts PDF cũng pass; đã cập nhật runtime chính8769/5174.

Giới hạn: hỗ trợ BPM cố định; source asset không được render thành WAV mới có silence. Transport vẫn phát file audio gốc theo source clock; click khoảng trống trước clip trỏ về đầu clip. Không chèn/cắt đoạn giữa bài hoặc time-stretch. Các phần đó không nằm trong yêu cầu dịch vị trí cả bài hiện tại.


Nghiệm thu core hiện tại:68 Python tests,14lintprobes,ESLint,desktopbuild pass. Browser placement5checks,0pageerrors,0writes phiên thật; đã xem ảnh16:9 và11:10, có ảnh cả4tỷ lệPC. File `evidence/final5-2026-11-29/placement/report.json` và `verification.json` ghi kết quả. Project553notes hash trước/sau không đổi; catalog chỉ phiên được giữ. Core Done trong phạm vi BPM cố định và giới hạn nêu trên. Không tuyên bố độc lập G2/G3.
