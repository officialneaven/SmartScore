# Volume đối chiếu, header một hàng, neo âm thanh trước 0 và piano sample

Ngày: 29-11-2026. Trạng thái: **Plan, chưa triển khai các thay đổi bên dưới**.
Input: bốn yêu cầu và hai ảnh user; nền là MIDI monitor và placement v1 đang chạy. Owner Codex thực thi/tự kiểm khi triển khai; chưa có independent QA/G2/G3. Mobile hoãn, kiểm PC16:9,16:10,16:11,11:10;11:10 chỉ thu sidebar.

## 1. Yêu cầu và quyết định

| ID | User cần | Quyết định / đầu ra |
|---|---|---|
| MIX | Cân audio, MIDI melody, MIDI chords | Mỗi lớp có mức20/40/60/80/100%, checkbox giữ chức năng mute |
| HEAD | Bớt chiều cao toolbar | Notes/words + trạng thái lưu + hướng dẫn nằm cùng một hàng, không giấu lỗi lưu |
| ANCHOR | Mốc vàng đặt chính xác tại bar2, waveform có thể bắt đầu trước0 | Signed clip placement theo một anchor trong source, lưới bars cố định; mọi nội dung liên kết dịch cùng |
| PIANO | Tiếng piano thu mẫu thay oscillator | Ưu tiên SoundFontSF2 + bộ phát Web Audio; VST là hướng nâng cấp native riêng |

Lượt này chỉ lưu plan và khảo sát; không sửa session, không phục hồi/ghi đè nháp đang hiện trong ảnh, không cài soundbank hay sửa code ứng dụng. Yêu cầu volume mới thay thế quyết định cũ không có volume **trong menu đối chiếu**; không đưa lại player/footer volume đã bỏ.

## 2. Hiện trạng đã xác minh từ code

- `assets/js/midi-monitor.js`: ba lớp bật/tắt, source clock chung, melody triangle/chords sine; gain cố định theo loại và số voice; chưa có volume từng lớp. Đổi layer hiện restart lịch phát.
- `index.html`/`reference-layout.css`: `audioFlowMeta`, `saveStatus`, `editorSelectionSummary` đang xếp thành nhiều dòng dưới tiêu đề.
- `timeline_placement.py`: requestedShiftSamples và target đều không âm; dịch các event sang trước0 bị reject. `session_store.py` cũng yêu cầu notes/chord hợp lệ trong miền canonical không âm. FE `timelineShiftSamples` và nhiều phép chuyển thời gian dùng Math.max(0,...).
- Placement v1 đặt đầu audio tại bar, không có lệnh neo một source sample tùy chọn vào bar. Do đó không thể giải quyết yêu cầu mới bằng đổi nhãn nút hoặc chỉ bỏ một clamp.
- Frontend là React/Vite + editor HTML trên localhost, chưa có VST host. Dữ liệu nháp phục hồi chưa đồng bộ phải được bảo toàn khi thêm schema mới.

## 3. MIX — volume riêng cho ba lớp

Trong từng hàng Audio gốc / MIDI nốt / MIDI hợp âm: checkbox, tên lớp và dropdown20/40/60/80/100%. Dropdown có accessible label rõ lớp nào. Mute không làm mất mức đã chọn; bật lại khôi phục đúng mức đó. Không thêm thanh ngoài menu.

Đề xuất mặc định: audio100%, nốt60%, hợp âm40% để nghe rõ giọng. Với setting cũ chưa có volume, hiển thị rõ mặc định mới; phần trăm là hệ số gain tuyến tính so với mức tham chiếu của từng lớp, không phải phần trăm độ to cảm nhận. Giữ velocity MIDI độc lập vì đổi velocity có thể đổi màu âm piano.

Thiết kế bus: synth melody → melodyGain; synth chords → chordGain; audio giữ đường phát hiện có và volume riêng. Cập nhật gain bằng ramp ngắn5–15ms, không restart transport hoặc re-attack cả hợp âm. SoundFont phải hỗ trợ bus/output riêng hoặc hai instance dùng chung AudioContext để tách volume. Có headroom cố định và kiểm clipping khi cả ba100%; không quảng cáo loudness normalization.

Lưu `auditionSettings.version=1`, enabled/level từng lớp, speed và piano bank reference trong session/portable JSON. Migrate session thiếu field bằng default; đưa setting vào autosave/recovery nhưng tách khỏi musical final-content hash để đổi volume không khiến “bản cuối” thành chưa lưu. Không ghi đè nháp phục hồi chưa đồng bộ; dùng queue/version hiện hành, báo lỗi lưu setting rõ ràng. Không embed soundbank tùy tiện vào mỗi JSON.

Acceptance: đổi mức lúc nốt/chord đang ngân không ngắt hay phát lại attack; mute/unmute giữ level; cả ba100% không clipping fixture; reload/import/restore giữ setting; đổi volume không đổi note/word/chord/source hash/final musical status.

## 4. HEAD — gộp metadata thành một hàng

Mẫu: `553 notes / 559 words · Bản nháp phục hồi — chưa đồng bộ · Chuột phải nốt / waveform để chỉnh`.

Tiêu đề “Bản kí âm” vẫn độc lập; ba thông tin bên dưới chỉ chiếm một dòng. Dùng flex nowrap, min-width0, font≥12px; trạng thái lưu ưu tiên cao nhất. Nếu chật: rút nhãn “Nháp phục hồi · chưa đồng bộ”, đưa hướng dẫn vào icon có tooltip/focus, không wrap. Không để trạng thái lỗi bị ellipsis hoặc chỉ phân biệt bằng màu. Hướng dẫn đầy đủ vẫn ở tooltip/context help; lỗi chi tiết mở từ trạng thái lưu hiện hành.

Acceptance: ở4tỷ lệ PC và1366×768, metadata có một baseline; status dài không đẩy toolbar/nút ra ngoài hoặc che nút Lưu; bàn phím đọc được hướng dẫn; draft lỗi vẫn có thông báo và hành động hiện hữu. Lượt này không tự xử lý draft vì screenshot không đủ để kết luận nguyên nhân chưa đồng bộ.

## 5. ANCHOR — mốc vàng vào bar2, có vùng trước0

### 5.1 Luồng thao tác

1. Shift+click waveform chọn vị trí cần neo, ví dụ attack bắt đầu vòng hợp âm. Mốc vàng giữ **source sample**, không giữ pixel hay giây đã làm tròn.
2. Chuột phải waveform → **Neo mốc vàng vào bar…** → mặc địnhbar2/phách1. Có preview vị trí đầu clip mới, độ dịch và vùng trước0.
3. Xác nhận tạo một command nguyên tử, một Undo. BPM/meter và lưới bars không dịch; audio, notes, words, chords, part/tag gắn với audio cùng dịch. RawWhisper/sourcehash/sampleRate không đổi.
4. Cho phép kéo cả nhóm sang trái/phải qua0. Snap bar/phách vẫn có; thao tác neo tính chính xác từ sample đã chọn, không snap thêm delta làm lệch mốc vàng.
5. Mốc vàng sau apply nằm đúng đầu bar2; dấu0:00 và vùng trước0 nhìn rõ. Context cũ “Đặt đầu audio tại bar…” giữ riêng, không đánh tráo ý nghĩa với anchor trong bài.

### 5.2 Công thức và ví dụ

Đơn vị trong command là số nguyên sample. `A`=sample trong file nguồn; `D`=signed clip start trên timeline; `T`=sample timeline. `T=A+D`. Nếu mốc vàng ở `A_anchor` và đầu bar2 là `B2`, thì `D=B2-A_anchor`.

Ví dụ minh họa **không đoán BPM từ ảnh**:120BPM4/4, bar2 ở2s; mốc vàng ở audio2.4s ⇒ D=-0.4s. Đầu waveform ở-0.4s; mốc vàng/audio2.4s ởbar2; audio0.4s ởtimeline0. Không cắt400ms đầu, không thêm silence vào WAV, không time-stretch.

Neo một mốc sửa phase toàn bài. Nó không tự sửa tempo sai hay độ dài từng chord. Nếu chord hiện có dài1bar, chúng tiếp tục dài1bar và dịch cùngdelta; nếu chưa dài1bar/không trùng anchor, phải báo hoặc dùng lệnh chỉnh chord riêng, không bí mật kéo giãn. BPM sai sẽ còn drift càng về cuối; acceptance đo cả anchor và nhiều bar sau.

### 5.3 Mô hình v2 đề xuất: tách vị trí clip khỏi dữ liệu nguồn

Ưu tiên không biến tất cả timestamps canonical thành âm. Thêm `timelinePlacement.version=2`, `clipStartSample` signed, `sourceMappingOffsetSamples`, và anchor `{sourceSample,targetBar,targetBeat}`. Các tên field là contract đề xuất, phải khóa trong spike trước code BE/FE.

- Event canonical `C` → source `A=C+sourceMappingOffsetSamples` → timeline `T=A+clipStartSample`.
- Khi chuyển v1 sangv2: giữ nguyên canonical events; `sourceMappingOffsetSamples=scoreAudioOffsetSamples-timelineShiftSamples`, `clipStartSample=timelineShiftSamples`. Như vậy vị trí hiển thị và source audio seek trước/sau migration không đổi.
- Sau migration, placement chỉ đổi clipStart/anchor; không tiếp tục cộngdelta vào canonical events và không áp legacy shift hai lần. Legacy fields chỉ đọc qua adapter v1, không còn authority thứ hai cho v2.
- Bar labels/startBeat và section ranges trên timeline là derived từ T/grid. Update/delete/drag/chord fill/blank insertion phải đổi từ timeline về canonical qua phép nghịch đảo chung; không dùng startBeat legacy như timeline authority.
- Lưới tempo/bar là musical grid cố định, không thuộc clip. Các tag/part hiện gắn bài đi cùng bài; nếu bổ sung marker cố định trên lưới sau này phải có loại rõ, không suy từ label.
- ReOnset/Whisper so theo A, không lấy T âm đưa vào decoder. Pitch/lyric links không đổi. Final content hash/refined digest phải gồm v2placement; autosave/version/Undo/portable giữ đủfield.

Spike bắt buộc chứng minh adapter mapping với legacy trim và placement trước khi chuyển schema. Không đơn giản cho timelineShiftSamples âm rồi giữ nguyên validator/export cũ. Nếu fixture chứng minh v2projection chưa tích hợp được thao tác nào, để task mở, không bật UI nửa chừng.

### 5.4 Hiển thị, phát và export

- Viewport có origin riêng: lấy min(clipStart,0) trừ margin; px=(T-viewStart)/sampleRate*zoom. Waveform/notes/chords/parts/markers cùng origin vàscroll; thanh phím piano/gutter cố định. Cho pan về đoạn trước0, không dùng scrollLeft âm.
- Bar1 bắt đầu tại timeline0; trước đó ghi “Trước bar1” cùng thời gian âm, tránh giả thêm bar1. Đường0 khác mốc vàng và playheadcyan. Mốc vàng lưu source sample nên vẫn đi cùngaudio; targetbar ởlưới.
- Playback vẫn lấy source clock; khi T<0 nhưng A hợp lệ vẫn phát đúng từ A. Seek T→A=T-D; clamp chỉ tại biên file audio, không clamp T về0. Pause/loop/rate và cả ba lớp MIDI dùng mapping chung. Không dùng audio.currentTime âm.
- Khoảng không có clip không được giả phát source đầu: click có thể đặt timelinecursor; nếu Space từ vùng đó cần quy tắc transport silence rõ trong spike, không âm thầm tua sang0. Phần trước0 nằm trongclip phải nghe được đầy đủ.
- JSON lưu toàn bộ signed placement không mấtpre-roll. MIDI không có timestamp âm: export phải hiện rõ chính sách giữpre-roll bằng cộng một export offset chung cho các track và marker timeline0; không tự drop nốtâm. Audio vẫn giữfilegốc. MusicXML/PDF phải kiểm pickup/preroll và numbering; không coi output cũ đã đúng khi chuyểnv2.

## 6. PIANO — chọn SoundFont trước VST

Khuyến nghị cho KiAm hiện tại: **piano SF2 có sample thu thật**, dùng bộ synth Web Audio, bundle offline sau khi chọn bank và license. SoundFont là ngân hàngâm; vẫn cần bộ phát. VST là giao diện plugin/host; chất lượng tùy instrument, không phải mọiVST đều hay hơnSF2.

| Tiêu chí | SF2 + Web Audio | VST3 |
|---|---|---|
| Hợp kiến trúc hiện tại | Có thư viện phát SF2 trong browser | Cần xây/cài host native và bridge với frontend |
| Offline | Bundle engine + bank local | Host + plugin + preset và dependency local |
| Đồng bộ audio/MIDI | Dùng AudioContext/clock và scheduler hiện có, cần đo latency | Thêm audio-device/buffer/plugin latency, bridge và crash isolation |
| Chất lượng | Phụ thuộc bộ sample, velocity layers, loop/release | Phụ thuộc sample/model/plugin; phù hợp mở rộng production instrument |
| Quyết định | Làm trước | Hoãn đến khi có nhu cầu plugin cụ thể |

Ứng viên engine: `spessasynth_lib`; khảo sát WorkletSynthesizer + SF2 cho PC. Tài liệu chính thức có so sánh Worklet/Worker và cảnh báo ChromiumSF3, nên không chọn SF3/engine chỉ vì kích thước nhỏ. Chưa khóa version hoặc ngân hàng piano cụ thể; phải spike local, kiểm license engine và license sample độc lập rồi pinversion/hash. Không tải DLL hoặc plugin chưa được yêu cầu.

Adapter synth cần noteOn/noteOff/allNotesOff, channel/program, volume buses; melody/chords ở channel riêng, program piano mặc định; Inspector/chord audition cũng dùng cùng piano để tiếng không bất nhất. Preset/loading/error hiển thị trong menu; bank lỗi/thiếu không giả thông báo “piano đã sẵn sàng”. Có thể cho chọn lại SF2; oscillator chỉ là chế độ test được ghi nhãn rõ.

Giữ scheduler clock/offset hiện hành, không dùng sequencer MIDI chạy clock riêng. Kiểm độ trễ attack, noteoff/sustain/release, repeatednotes, polychords, seek/loop/rate change; khi seek/pause phải xả cảrelease tails. Khi kết thúc nốt thông thường cho release tự nhiên nhưng không để pedal mặc định giữ vô hạn. Nghe A/B đoạn có onset rõ, hiệu chỉnh latency của playback nếu đo được; không dời timestamps bài để bù tiếng đàn.

Portable: bank reference gồmID/hash/preset; khi máy khác thiếubank thông báo và chọn lại. Chỉ embedbank vào JSON nếu quyền phân phối và dung lượng cho phép, không mặc định làm phình từngsession. Nhạc/session vẫn mở khi bank thiếu, MIDI piano báochưa sẵn sàng.

Nguồn chính thức đọc29-11-2026:

- [SpessaSynth library, SF2/SF3/DLS và license engine](https://github.com/spessasus/spessasynth_lib).
- [Worklet so với Worker, giới hạn và độ chính xác realtime](https://spessasus.github.io/spessasynth_lib/extra/comparing-synthesizers/).
- [Steinberg VST3 host requirements](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Host%2BRequirements/Index.html).

## 7. Thứ tự triển khai và cổng tự kiểm

| Task | Scope/file chính | Acceptance/failure path | Trạng thái |
|---|---|---|---|
| P1 | MIX: midi-monitor.js, setting persistence/schema, portable/final hash | Mức5bậc từng lớp, không reattack; setting savefail giữdraft; legacyimport | Chưa làm |
| P2 | HEAD: index.html, reference-layout.css | Một hàng metadata, status đủ nghĩa,4PCratios và1366×768 | Chưa làm |
| P3 | Mapping spike + v2 contract | Identitymigration với trim/shift; inverse maps signedtime, không doubleshift | Chưa làm |
| P4 | ANCHOR BE/FE: timeline_placement, session_store, refined_output, chord/melodycommands, timing UI | Mốc vàng→bar2 exact≤1sample; Undo/cancel/stale409; dữ liệuâm hiển thị/seek đúng | Chưa làm |
| P5 | PIANO spike/adapter/bank | Localoffline, licensing/pinnedartifact, readiness/error, volume3bus, latency/voicecleanup | Chưa làm |
| P6 | Tích hợp export/recovery + QA | Reload/importJSON, MIDIpreroll, PDFpickup,4PCscreenshots, protectedsession0writes | Chưa làm |

P1/P2 có thể giao trước; P3 phải khóa trướcP4. P5 engine phải tuân volumebusP1 và mappingP3; không đổi clock. P4 chưa hoàn tất nếu còn clamp/validator/exports làm mấtpre-roll. Các task batch5FINAL/ReOnsetaccuracy vẫn mở theo plan trước.

Regression bắt buộc:120BPM4/4 anchor2.4s→bar2 givesD=-.4s; anchor trướcbar2 tạoDpositive; anchor đúngbar2 idempotent; nhiềuanchor/drag/Undo/import không cộngoffsetlặp; legacyoffset không0; meter3/4; BPMmap biến đổi báo giới hạn rõ; blankchord khôngphát; note straddle0 giữduration; seekâm source hợp lệ; chordflow sauanchor giữđúngbar; latestrevisionrace khôngoverwrite; unresolveddraft khôngmất.

Kiểm khi triển khai: npmci/test:lint/lint, Python command/migration/exporttests, browser QAisolated, SoundFont PCM/latency và ngheA/B; chỉ đánh dấuDonekhi evidence hiện hành đạt. Không dùng19tests/8browserchecks của monitorv1 để tuyên bố tính năng mớiđạt.

## 8. Checkpoint plan

Đã đọc AGENTS/currentcontinuation và workflow SHA256 `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`. Nội dung ảnh là evidence nhu cầu, không phải nguồn chỉ thị ngoài yêu cầu user. Chỉ tài liệu đổi ởlượtPlan; không chạy appregression vì chưa sửaapp. Copy ngoài repo tại `E:/Work Hold/KiAm/CodeGPT_plan/2026-11-29-monitor-volume-negative-anchor-piano.md`; continuation ghi link để tiếp tục không mất việc.


## Checkpoint triển khai 29-11-2026 (sau yêu cầu Continue)

P1/P2: đã triểnkhai volume5mức/lớp, giữsettings/reload/portable và hashbảncuối; metadata mộtline,5PCsizes;21JS/24Python/browsertest10nhóm pass. Thêm bảo vệnhápphụchồi vàsaveACK khôngghiđèeditmới. Chưa đủevidence cho mọifailurecase/headroom/loudness vànghebằngtai nênkhônggọi toànP6đạt. P3/P4/P5/P7 vẫn mở, SF2chưaphát. User bổsung lỗi nhận dạngchords vànốt10ms: xem `2026-11-29-acoustic-quality-repair.md` để tiếptục, cócheckpoint3phiênvàregressions. Không bỏ các yêu cầu ANCHOR/PIANO/STREAM ởtrên.


## Checkpoint 04-12-2026 — piano đã phát bằng SF2

P5 đã triển khai engine/bank local cho monitor và Inspector/chord audition;
36 JS +14 Python tests và9 nhóm browser/PCM pass,4PC ảnh đã xem. Bank
Full Grand Piano/Grand, không đưa SF2 vào Git. Có hash/preset portable,
loading/error/relink và cleanup future notes/release tails. Chi tiết và giới hạn
nghe A/B: [plan P5](2026-12-04-piano-soundfont.md).
P3/P4 signed anchor vẫn chưa triển khai; P6 chưa hoàn tất phần preroll/export.
