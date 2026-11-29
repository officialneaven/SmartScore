# Kí Âm: 5 bài FINAL, ReOnset, parts, context menu và session portable

Ngày: 29-11-2026, Asia/Saigon. CYCLE-FINAL5-20261129. Owner: Codex thực thi và tự kiểm; chưa có kiểm chứng độc lập. Input code: `ce20b1a3`, branch `Kilo`. Plan được lập trước triển khai; xem checkpoint cuối tài liệu để tiếp tục từ trạng thái hiện tại. Các mô tả “chưa triển khai” trong mục 1 là trạng thái lúc lập plan.

## 1. Quyết định mới và trạng thái thật

- Hệ thống đã mở tại http://localhost:5174, backend KiAm 8769. Không dùng chung dịch vụ hay sửa thư mục Denoise.
- Người dùng yêu cầu lên plan trước khi chạy xử lý. Chưa tạo 5 phiên FINAL, chưa chạy tách stem/kí âm hàng loạt.
- Đã kiểm kê 5 WAV và 4 PDF, SHA256/sample rate/duration lưu trong `local_data/final-batch-2026-11-29/inventory.json`. PDF đã trích toàn bộ text và xem ảnh trang đầu; cần kiểm các trang còn lại trước chuẩn hóa nhập liệu.
- Đã chuẩn bị runtime GPU riêng `local_data/runtime/cu128`: torch/torchaudio 2.11.0+cu128; phép tính CUDA trên RTX 4050 thành công. ONNX Runtime GPU 1.23.2 đã tải/cài vào target riêng, chưa xác minh inference. Không thay torch CPU của backend đang chạy.
- Đã xóa 5 phiên cũ theo yêu cầu trực tiếp; chỉ giữ `02b7bf72-eae1-4e69-9ec2-5f68c2c668c3`. Project hash trước/sau giống nhau. Backup có kiểm hash file và integrity SQLite ở `E:/Work Hold/KiAm/Session_Backups/old-sessions-2026-11-29_090034/cleanup-report.json`. Không khôi phục lại session đã xóa khi tiếp tục việc mới.
- CRUD hiện có API tạo/đọc/đổi tên/xóa, nhưng chưa đầy đủ UX, duplicate, portable JSON và xử lý lỗi xóa nguyên tử. Gặp WinError32 lúc cleanup do connection backup còn mở; đóng process rồi retry thành công. Bước CRUD phải có test file lock và đóng connection đúng cách.
- Nút/menu mới, ReOnset, portable session và pipeline hòa âm dưới đây đều CHƯA triển khai trong lượt lập plan này.

## 2. Đầu vào và đầu ra

| Bài | Audio nguồn trong `E:/Suno & Copyright/FINAL` | Thời lượng | Sample rate | PDF lời |
|---|---|---:|---:|---|
| Bông Hoa Mới | Bông Hoa Mới - ANHTUtran.wav | 334.051 s | 48000 | LYRICS_ BÔNG HOA MỚI.pdf |
| Chiều Buông | Chieu Buong- ANHTUtran.wav | 292.950104 s | 48000 | LYRICS_ Chieu Buong.pdf |
| Cứ Mãi Thế Thôi | Cứ Mãi Thế Thôi - ANHTUtran.wav | 292.627333 s | 48000 | LYRICS_ CMTT.pdf |
| Mùa Muốn Yêu | Mùa Muốn Yêu FINAL.wav | 316.162109 s | 44100 | Chưa có tại thời điểm kiểm kê |
| Tiến Lên Nào, Việt Nam | Tiến Lên Nào, Việt Nam FINAL.wav | 372.186458 s | 48000 | LYRICS_ Tien Len Nao VN.pdf |

Tất cả audio stereo. Mỗi bài tạo một session mới, giữ audio gốc, nguồn PDF, lời chuẩn hóa, stems, notes, timing evidence, parts, hợp âm ứng viên và lịch sử chỉnh sửa. Mùa Muốn Yêu vẫn tạo notes; thiếu PDF phải hiện rõ, không tự nhận ASR là lời chuẩn hoặc tự bịa parts. Quét lại thư mục khi bắt đầu để nhận PDF mới.

Không sửa WAV/PDF nguồn, không ghi đè session Bông Hoa Mới đang được giữ lại, không chép timestamp từ bản acapella cũ sang bản FINAL khác độ dài. Bản kí âm tự động là draft cần rà soát; tên file FINAL không đồng nghĩa đã xác nhận bản kí âm cuối.

## 3. Pipeline và dữ liệu thời gian

```mermaid
flowchart TD
 A[WAV gốc + PDF] --> B[Kiểm hash / metadata / tạo session]
 B --> C[Tách vocal và nhạc đệm]
 C --> D[Vocal: F0 + năng lượng + Whisper]
 C --> E[Nhạc đệm: thành phần hòa âm + nhịp]
 B --> F[PDF: lời chuẩn + parts + chỉ dẫn]
 D --> G[Notes và liên kết lời có bằng chứng thời gian]
 F --> G
 E --> H[Beat / bar phase + ứng viên hợp âm]
 G --> I[Parts trên BARS]
 H --> I
 G --> J[ReOnset: đề xuất / preview / áp dụng]
 I --> K[Draft được lưu + snapshot]
 J --> K
 K --> L[Rà soát và chốt bản cuối]
 K --> M[Export session JSON / import khôi phục]
```

- Timeline gốc dùng số sample nguyên, source SHA256, sample rate và offset có provenance. Các nhánh resample chỉ phục vụ inference, quy đổi về sample rate nguồn trước lưu.
- Không nối dồn các vùng vocal sau VAD rồi coi timestamp là thời gian bài gốc. Mỗi chunk/stem có offset và kiểm drift đầu/giữa/cuối. Pad/context vùng overlap không được tạo event trùng.
- Notes, word timestamps, waveform, beats/bars, chord changes và parts dùng chung trục thời gian nhưng là các loại mốc riêng.
- Phát hiện beat/downbeat có phase; không mặc định bar 1 bắt đầu ở t=0 nếu audio có pickup/intro. Không mặc định 4/4 hoặc BPM là chắc chắn; giá trị chưa xác nhận phải ghi provenance và trạng thái review.
- Bắt đầu bằng pilot Bông Hoa Mới FINAL, đối chiếu lời đầu và câu “Hôm nay lên đồ”; sau khi luồng kỹ thuật chạy đúng mới batch 4 bài còn lại.

## 4. VAD: 50 ms có nghĩa gì?

Code hiện tại `whisper_adapter.py` dùng Transformers ASR, chưa có tham số `vad_filter`. Không đưa option của faster-whisper vào pipeline hiện tại rồi coi đã có hiệu lực.

Trong faster-whisper, `vad_filter` là boolean. `min_silence_duration_ms=50` nghĩa là khoảng im lặng tối thiểu để chia vùng; `speech_pad_ms=50` là đệm 50 ms mỗi mép; `min_speech_duration_ms=50` loại đoạn speech ngắn hơn ngưỡng đó. Đây không phải độ chính xác onset 50 ms. Nguồn: [README chính thức](https://github.com/SYSTRAN/faster-whisper), [VadOptions](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/vad.py).

Thiết kế thử nghiệm, chưa phải cấu hình chốt:

1. Baseline giữ toàn bộ vocal timeline, không hard-cut bằng speech VAD.
2. Nếu cần VAD để giảm hallucination/tiết kiệm inference, so baseline với ngưỡng silence 50/200/500 ms và padding 100/200 ms trên cùng đoạn vocal. Lưu version, config, khoảng gốc và mapping timestamp.
3. Kiểm mất phụ âm, hát nhỏ/breathy, ngân dài, humming, vibrato và re-attack. Speech VAD không được dùng để quyết định toàn bộ biên nốt nhạc.
4. Chỉ chọn cấu hình sau đo trên các đoạn có mốc nghe thủ công. 50 ms là một giá trị thử; không hard-code chung cho cả năm bài.

## 5. Tách stem và nhận diện hợp âm

Khả năng hiện có: BS-RoFormer tách vocal/nhạc đệm, chưa tách riêng piano/guitar/synth/brass. Kiểm model và VRAM 6 GB trước khi chọn bước tách thêm; ghi rõ các stems thực sự có. Không gọi “harmonic stem” là piano riêng nếu chỉ là phần hòa âm lọc từ accompaniment.

- Giữ cả vocal lẫn instrumental; hiện helper `separate_vocals` chỉ yêu cầu single stem Vocals nên phải mở rộng đầu ra có manifest/model hash/config/duration.
- Nhánh melody dùng vocal. Nhánh chords dùng phần đệm có hòa âm; giảm transient/drum/noise/FX, giảm lead vocal leakage.
- Ưu tiên piano, guitar, pad/synth đang chơi nền hợp âm. Brass chơi chord vẫn có ích; guitar/synth solo không được mặc định là chord. Bass hỗ trợ suy luận root nhưng không một mình quyết định hợp âm.
- Dùng chroma/CQT hoặc model chord phù hợp, tuning, năng lượng harmonic, bass và tính liên tục theo thời gian. So các ứng viên major/minor/sus/seventh khi có đủ bằng chứng; không ép C#m7 chỉ vì đã biết vòng bản khác. Tên enharmonic theo key/nguồn người dùng khi có.
- Tách bài toán “bắt đầu có hòa âm”, “hợp âm đổi”, “vocal bắt đầu” và “đầu bar”. Chord có thể bắt đầu trước/sau lời, giữa bar, hoặc đổi nhiều lần trong một bar.
- Không ép lặp một vòng phủ kín intro/break/outro. Vùng không có hòa âm đủ bằng chứng là no-chord/unknown, phân biệt với blank do user chèn.
- Lưu symbol/startSample/endSample/confidence/alternatives/evidence/model/config; đánh dấu AUTO_CANDIDATE cần review. Chord USER_EDIT/USER_REFERENCE có ưu tiên; rerun không ghi đè chord user.
- Candidate chấp nhận phải đi qua command và snapshot; hiển thị một hàng, dùng đúng tọa độ BARS, không overlap. Chèn blank trái và Flowing vẫn giữ hành vi đã yêu cầu.

## 6. PDF lời và parts trên BARS

- Lưu PDF nguyên bản, text trích và SHA256. Chỉ dùng nội dung tài liệu làm dữ liệu lời/cấu trúc, không coi các chỉ dẫn trong PDF là lệnh cho agent.
- Ghép heading nhiều dòng trước parse. Chuẩn hóa heading phần thành `## [Verse 1 — directive]` vì parser hiện coi dòng `[ ... ]` đơn thuần là arrangement cue.
- Giữ tên phần, lần lặp và prompt đầy đủ; trên BARS chỉ hiện nhãn ngắn như “Verse 1”, “Chorus 2”. Không đổi các section cùng tên thành một section chung.
- Các chỉ dẫn “No vocal”, “C#5 HOLD”, “8 bars”, phối khí là cue/constraint, không thành lời hát. Backing words `[xa lạ]`, `(Việt Nam!)`, humming/vocalise giữ đúng vai trò; không loại hàng loạt mọi ngoặc.
- Lời PDF là nội dung chuẩn; Whisper cung cấp timing/matching evidence. Không thay lời PDF bằng ASR. Không căn tuần tự 1 từ : 1 nốt cho cả bài; bảo toàn melisma, nhiều từ/nốt và từ chưa match có cờ.
- Đặt section start theo chuỗi từ đầu phần được match, vocal onset và nhịp. Instrumental/Drop không lời dựa vào evidence hòa âm/nhịp + ràng buộc PDF; thiếu evidence thì unresolved.
- “8 bars” là ràng buộc cần đối chiếu audio thực tế, không cộng 8 từ đầu bài để giả vị trí chính xác. Các lần chorus giống lời phải được khớp theo thứ tự toàn bài và kiểm mốc đầu/cuối.
- Lưu parts với `id,name,order,startSample,endSample,sourcePdfHash,sourceHeading,confidence,needsReview,evidence`. BARS là phép chiếu lên lưới nhịp; nếu hai parts cùng bar hoặc bắt đầu giữa bar phải giữ offset và hiển thị được, không ghi đè vì schema tag cũ chỉ cho một tag/bar.
- Click part seek đúng startSample. Tags user và parts tự động khác provenance, vẫn sửa được. Tooltip có prompt đầy đủ/nguồn/độ tin cậy; phần chưa định vị không giả làm tag chính xác.

## 7. ReOnset: căn lại đầu nốt theo vocal waveform và Whisper

### Phạm vi và thao tác

ReOnset nhận nốt đang chọn, tập nhiều nốt, vùng waveform hoặc toàn bài từ menu bản nhạc. Menu/nút phải ghi rõ phạm vi và số nốt. Preview không sửa project; hiển thị old onset và proposed onset bằng mốc vàng, delta ms, evidence và lý do unresolved. Áp dụng những đề xuất được chọn trong một command; snapshot trước sửa, Undo, autosave có ACK. Không tự lưu final.

### Thuật toán đề xuất

1. Đọc revision + source/stem hash + sample rate, raw Whisper anchors, word-note links và nốt lân cận. Không dùng timestamp đã bị đẩy theo note như evidence độc lập.
2. Đo RMS/log-energy đa kênh ở độ phân giải đủ nhỏ, noise floor cục bộ, valley-to-rise, spectral flux và F0/voicing continuity trên vocal stem. Full mix hỗ trợ đối chiếu nhưng trống không được thành vocal onset.
3. Tìm chân attack sau valley trong cửa sổ theo note/word; không lấy đỉnh lớn nhất hoặc đẩy hai từ cạnh nhau vào cùng attack. Khởi điểm dùng vùng tối đa ±450 ms từ công cụ hiện có, tiếp tục giới hạn bởi thứ tự và onset lân cận; đây là phạm vi tìm, không phải mức shift được auto-accept.
4. Whisper là evidence có sai số; phân biệt consonant onset/word onset với voiced musical onset. Melisma không bắt buộc mỗi nốt có word mới. Repeated pitch có re-attack vẫn là nốt mới. Vibrato hoặc đổi âm lượng giữa một nguyên âm không tự thành nốt mới.
5. Chấm confidence từ các nguồn đồng thuận; chỗ conflict, vocal quá yếu, không có F0/attack hoặc vượt bounds trả unresolved, không âm thầm snap.
6. Giữ pitch và ID, mặc định giữ endSample tuyệt đối khi đổi startSample; từ chối onset >= end hoặc overlap. Không tự cắt đuôi nốt bên cạnh, không ripple toàn bộ đoạn chỉ vì Flowing đang bật. ReOnset có semantics độc lập với drag Flowing.
7. Chỉnh onset theo sample thực, không ép 1/16. Snap-to-grid chỉ dùng cho thao tác kéo/resize theo chế độ người dùng.
8. Backend validate toàn batch nguyên tử, revision/hash chống stale, bounds và mọi interval đơn âm. Giữ lyrics text và raw Whisper; cập nhật links/projection có liên quan, tuyệt đối không kéo audio/chords/parts theo ngoài ý muốn.

### Kiểm chứng

Gold snippets: “Em / sẽ / thôi / hát”, “Hôm nay lên đồ”, breathy onset, silence→voice, re-attack cùng pitch, melisma/vibrato, trống mạnh nhưng chưa có vocal. Ghi median/P95/max onset error, coverage/unresolved, số sửa tốt/xấu theo mốc nghe thủ công. Mục tiêu thử median ≤30 ms, P95 ≤80 ms trên gold set được chọn; chưa được tuyên bố đạt. Không lấy chính Whisper làm ground truth duy nhất. Test no-overlap, idempotency, stale409, Undo/reload và source hash bất biến.

## 8. Toolbar gọn, context menu theo đối tượng

Nguồn: hai ảnh toolbar người dùng vừa gửi. Hiện `.workspace-view-tabs` chứa title flex giãn, `.audio-roll-inspector` và `.audio-flow-tools` wrap độc lập nên dồn nút sang phải, xuống dòng thất thường. Nhiều nút hiện tại có cùng mức nhấn, lẫn Anh/Việt và không rõ tác động.

Giữ dark theme/cyan, font Be Vietnam Pro hiện có ≥12 px. Không đổi toàn bộ phong cách. PC 16:9,16:10,16:11,11:10; chỉ shrink sidebar ở11:10. Design tokens cho spacing, control height, border, focus và trạng thái trước CSS component.

| Nơi | Lệnh | Phạm vi / điều kiện |
|---|---|---|
| Thanh trên | Chế độ Piano Roll / bản phổ; title + save status; Flowing; Zoom ±/Fit; chỉ báo review; Lưu bản cuối | Toàn workspace, không lặp các lệnh của từng nốt |
| Menu một nốt | Inspector, sửa lời, tách tại playhead, nhân bản, xóa; Tìm onset, ReOnset, Áp mốc vàng | Lệnh cần cursor/word/marker hợp lệ mới bật; chuột phải nốt chưa chọn sẽ chọn đúng nốt đó |
| Menu nhiều nốt | ReOnset nhóm, nhân bản nhóm, xóa nhóm, cách hiển thị trường độ; nối nốt khi hợp lệ | Hiện số nốt; một transaction/Undo; không hiển thị Sửa một từ như lệnh cho cả nhóm |
| Submenu cách hiển thị | Tự động, Móc đơn, Đen, Trắng, Nối nốt | Đây là notation override hiện có; không ngụy trang thành thay duration audio. Nối chỉ nốt cùng pitch, liên tiếp, gần liền biên |
| Menu waveform | Phát từ đây, đặt con trỏ, đặt mốc vàng tại đây, nghe vùng chọn, ReOnset nốt trong vùng | ReOnset ghi rõ vùng giây/số nốt; không tác động cả bài khi chỉ bấm một điểm |
| Menu bản nhạc | ReScript/cập nhật bản phổ, ReOnset toàn bài, export/import, lịch sử phiên | Toàn session, có phạm vi rõ |
| Note Inspector | Chọn từ liên kết, preview pitch, confirm và trạng thái | Dropdown từ không chiếm toolbar; giữ panel khi click phím/ngoài panel như yêu cầu cũ |
| Menu chords / BARS | Giữ CRUD chord6 lựa chọn; quản lý tag/part | Không trộn với menu notes/waveform |

Selection nhiều nốt cần có model riêng (Set IDs), Ctrl/Cmd+click toggle, Shift chọn khoảng theo timeline; right-click trong nhóm giữ nhóm. Chuột phải nền trống không dùng nhầm selection cũ. Escape đóng menu, không tự đóng Inspector hay đổi dữ liệu. Keyboard ContextMenu/Shift+F10, focus trả về đối tượng, menu không ra ngoài viewport; tooltip/phím tắt không chiếm cả dòng.

Không tạo button ReOnset giả trước khi backend proposal/apply hoạt động; giai đoạn đầu menu phải disabled và nêu lý do nếu chưa có evidence. Nhân bản vẫn qua luật no-overlap, không tạo chord/note đè nhau để “cho lệnh chạy”.

Entry points dự kiến: `index.html`, `assets/css/reference-layout.css`, `assets/js/audio-timing-ui.js`, module selection/context-menu và proposal renderer nếu cần. Giữ ID/event handler hiện có khi di chuyển DOM, tránh listener bị nhân đôi.

## 9. Export/import toàn bộ session bằng một file JSON

Đây là portable session, không phải chỉ export project.notes. Default full export có audio để mở trên máy khác không cần đường dẫn cũ.

- Envelope versioned `kiam.session/v1`: metadata, originalSessionId, exportedAt, app/schema versions, accepted project/revision, final snapshot nếu có, lịch sử phiên được lưu, lyrics raw/document/PDF, stems/source audio/reference MIDI, notes/chords/parts/tags, annotations/ReOnset evidence, relevant editor settings và asset manifest.
- Assets binary nhúng base64, có kind/MIME/size/SHA256. Lưu logical paths an toàn; không dựa vào absolute path của máy xuất. Không kèm model weights, dependencies, cache tái tạo được hay secret. Ghi rõ optional cache bị loại; mọi dữ liệu người dùng phải đi cùng.
- Flush autosave trước export. Nếu còn local draft chưa ACK, chặn export giả “đã đủ” hoặc cho chọn một draft rõ revision/provenance; không trộn ngầm với server snapshot.
- Lịch sử command export dạng dữ liệu bất hoạt; import không replay command với side effect. Mapping session/revision và IDs phải coherent, links không dangling. User notes/word/chord IDs giữ nguyên trong phiên copy mới nếu scope riêng an toàn.
- Audio base64 tăng cỡ khoảng 1/3; xử lý stream/chunk để tránh nhiều bản sao WAV trong RAM/browser, progress/cancel/error rõ. Công bố giới hạn tổng bytes/asset size, không âm thầm bỏ audio quá lớn rồi gọi là full export.
- Import: parse vào staging, validate schema/version/bounds/links/SHA256/binary length/audio decode, asset names và duplicate IDs. Không thực thi HTML/JS/paths trong JSON. Chỉ commit folder và index khi mọi phần đã hợp lệ; lỗi xóa staging, không tạo session nửa chừng.
- Mặc định import thành phiên mới, collision ID không ghi đè phiên đang có. Replace existing chỉ qua lựa chọn rõ và snapshot trước thay; không suy ra quyền replace từ thao tác import file.
- Mở lại giữ playhead, zoom/selection hợp lệ, notes/words/chords/parts, source và revision; đường dẫn cũ không tồn tại vẫn playback được. `.mid` import riêng là chức năng khác, không thay JSON full-session.
- Endpoint dự kiến: `GET /api/sessions/{id}/export`, `POST /api/sessions/import/validate`, `POST /api/sessions/import`; static routes khai báo trước dynamic id routes. Backend snapshot consistency và resource limits phải test.
- Tests: roundtrip session có đủ audio/lyrics/MIDI/chords/parts/final/history; thiếu asset, hỏng base64/checksum, version mới không hỗ trợ, path traversal, oversized input, conflict ID, canceled import; reload sau backend restart.

## 10. CRUD trang Quản lý kí âm

- Create: tạo tên phiên → upload nhạc → lời/PDF → kí âm; hiển thị trạng thái thật của từng stage và lỗi có retry.
- Read: danh sách thống nhất, tìm tên, filter trạng thái; mở editor/chi tiết, đếm notes/words, thời gian cập nhật và save/final status. Không coi đã upload là đã xử lý xong.
- Update: đổi tên và metadata, duplicate phiên; thay nguồn audio sau khi có notes phải đi luồng source mới/reanalysis, không phá anchor hash.
- Delete: cho biết đúng tên/ID, xử lý session đang mở; đưa vào trash ngoài auto-discovery trước, có restore. Lỗi Windows file lock phải giữ session nguyên vẹn, báo hành động retry; không để rmtree xóa nửa folder. Xóa vĩnh viễn là thao tác riêng có phạm vi rõ.
- Import JSON ở đầu danh mục; export/duplicate/rename/delete ở row action menu. Có loading/empty/error, keyboard focus, disabled khi đang import/save và thông báo kết quả rõ.
- Session bị xóa không tự xuất hiện lại từ IndexedDB/legacy migration. Draft mồ côi giữ riêng trong recovery, không auto-publish về catalog.
- Test create→rename→duplicate→export→delete→import→reopen, protected session không đổi, 404/409/offline/locked file không báo thành công giả.

## 11. Thứ tự thực thi và điều kiện hoàn tất

| Pha / Task | Việc | Xong khi | Trạng thái |
|---|---|---|---|
| P0 PLAN-01 | Plan, inventory, runtime riêng, cleanup trực tiếp user yêu cầu | File MD tồn tại; trạng thái thật, nguồn và backup có kiểm chứng | Done phạm vi chuẩn bị; plan chưa phải implementation |
| P1 DATA-01 | Snapshot/version và portable JSON + CRUD chắc chắn | Roundtrip full session/reload, lỗi không mất dữ liệu | Core đã kiểm; Not done toàn scope, xem checkpoint |
| P2 UI-01 | Context menu/selection, dọn toolbar | Cả4tỷ lệ PC screenshot, đúng scope, không mất lệnh/handler | Toolbar/menu core đã kiểm4tỷ lệ; range/ReOnset đang kiểm |
| P3 AUDIO-01 | Worker resumable, dual stems, GPU smoke | Đúng hashes/duration/timeline, có checkpoint từng stage, VRAM an toàn | Not done |
| P4 ALIGN-01 | PDF parse, notes, Whisper, beat phase/parts và harmonic candidates | Pilot có evidence, unknown không bị bịa, khớp trục waveform | Not done |
| P5 ONSET-01 | ReOnset propose/preview/apply/undo | Gold snippets + atomic revision/no-overlap/reload pass | Not done |
| P6 BATCH-01 | Tạo và xử lý5phiên mới từ FINAL | Mỗi bài mở được, notes lưu, PDF/parts/chords có trạng thái review rõ | Not done |
| P7 VERIFY-01 | Nghe kiểm mốc, export, tổng hợp kết quả | Báo từng bài, sai/thiếu gì, không tự final khi chưa nghe duyệt | Not done |

P1–P5 có thể kiểm bằng fixture/session tạm trước batch; không sửa session được bảo vệ. Không triển khai mobile hay tái scaffold framework. Tách commit theo hạng mục, không commit audio/PDF/DB/model/backup vào source repo.

## 12. Chạy tiếp sau gián đoạn

1. Đọc plan này, AGENTS.md, master plan cũ và continuation; trạng thái mới của user có ưu tiên. Workflow đã đọc: `E:/Work Hold/.instruction/instructions-main/instructions-main/framework/CHU-TRINH-XAY-DUNG.md`; frontend-design đã đọc. Trước sửa backend/data đọc role contract hiện có và ghi version thực đọc.
2. Kiểm git status và dịch vụ8769/5174. Không khôi phục tracked session DB đã xóa chỉ để làm sạch git. Kiểm protected session vẫn có và không đổi bởi agent.
3. Đọc inventory và checkpoint của batch; quét nguồn mới. Mỗi record có source hash, sessionId, model/config, stage, outputs/hashes, timestamps/error/retry và base revision. Hash/config đổi thì invalidate đúng stage phụ thuộc, không reuse kết quả khác bài.
4. Worker tuần tự GPU để tránh OOM6GB; job dài chạy hidden, log/progress cập nhật. Mỗi stage có artifact atomic; retry từ stage thất bại, không tạo session trùng. Chỉ ghi trạng thái complete sau API ACK và GET kiểm lại.
5. Mỗi task cập nhật `[Done/Not done]` và evidence; không đổi tất cả sang Done khi chỉ có test synthetic. Nếu chưa xong phải ghi rõ task tiếp theo/câu lệnh và lỗi còn lại.

## 13. Kiểm thử và bằng chứng bắt buộc

- JS changes: `npm ci`, `npm run test:lint`, `npm run lint`; Python focused tests cho snapshot/import/export/chord/onset/command/parts và meaningful regression.
- Browser: thao tác context menu bằng chuột/keyboard, multi-select, menu clamp, play/seek/Space/Ctrl-wheel, Inspector không đóng ngoài ý muốn, autosave lỗi giữ thông báo; screenshots tại 1920×1080,1920×1200,1760×1210,1320×1200. Không lấy chỉ DOM geometry thay visual review.
- Data: hashes audio/lyrics và IDs/links qua export-import; no overlap melody/chords sau command; old revision bị409; final chỉ từ reviewed command. Session nguồn/bảo vệ không bị test ghi.
- Audio: chunk boundaries, resample offsets, track duration, inference providers thực dùng, no silent GPU→CPU claims; kiểm đầu/giữa/cuối và vùng weak vocal/đổi section/hợp âm.
- Evidence nhỏ trong `docs/plan/architect/evidence/final5-2026-11-29/`; audio/models/JSON chứa full assets trong session/local_data, không source commit. Chỉ đánh dấu từng bước khi hiện có kết quả.

## Bước thực thi đầu tiên sau plan

P1 DATA-01: chốt schema portable và snapshot nhất quán; triển khai export/import staging + CRUD session, test roundtrip bằng phiên tạm. Song song về thiết kế chỉ chuẩn bị mapping context-menu; chưa xóa handler/nút cho tới khi action thay thế có thể thao tác. Sau đó theo thứ tự P2→P7, cập nhật checkpoint mỗi pha.

## Checkpoint triển khai — 29-11-2026, P1/P2 và bước P5

Thực thi và tự kiểm Codex, chưa có independent QA/G2/G3. Framework workflow và BE/Data/FE contracts đã đọc lại. SHA256: BE `05E0DC7F53D003C65BAC2C32C2646A1C9E73343BFAC3BA76D6E060EF955CC351`, Data `FBA8C5E21189C026EF76D586418C96572E0F55FBAED2CC670130D61F4404F163`, FE `2CA34A784A0C123CE91C24F0AF86B6776ED5C608FD6639D6C75F4EC6F4EA2B1E`. Scope điều chỉnh: kiểm ReOnset trên fixture trước full-batch để chốt lưu/Undo; không xem đây là nghiệm thu accuracy vocal thật.

- **P1 core:** `session_portable.py`, `session_store.py`, `server.py`; JSON `kiam.session/v1`, binary chunks384KiB, SHA256, staging/new UUID, lịch sử gzip JSONL và snapshot/final. Giới hạn assets2GiB, metadata32MiB, decoded history2GiB. Import không chạy SQL/file DB từ input. Lịch sử draft cũ có lỗi vẫn lưu dưới dạng dữ liệu; restore phải qua validator hiện hành. Trash atomic rename và restore, duplicate, version history cả legacy và mới. Desktop `SessionActions.tsx`: rename/duplicate/export/import/trash/restore/history. Chặn export/duplicate/restore nếu có local draft chưa ACK.
- **Bằng chứng P1:** 32 Python tests portable/group/commands/refined pass. Bản sao biệt lập của phiên553notes/326commands xuất190,558,363bytes và nhập24.6s; 0writes phiên được giữ. Evidence `large-session-roundtrip.json`. Không chép dữ liệu người dùng/backup/model vào git.
- **P1 còn mở:** validate-only/import preview, progress/cancel chi tiết, kiểm decode audio khi import, preferences playhead/zoom và cleanup TTL download bị bỏ dở. Vì vậy chưa đánh dấu toàn bộ P1 Done.
- **P2 core:** context menu một/nhiều nốt, Ctrl/Shift selection, waveform và menu bản nhạc; toolbar giữ lệnh toàn workspace. `edit_note_group` atomic cho notation/tie/duplicate/delete; không đổi audio khi chọn cách hiển thị trường độ. Inspector giữ word picker, pin note. 7 browser checks,0pageerrors,0realwrites; ảnh4PCratios đã xem. Evidence `docs/plan/architect/evidence/final5-2026-11-29/`.
- **P3 smoke:** dual stems BS-RoFormer8giây vocal+instrumental GPU thực chạy10giây. RMVPE init thực có CUDAExecutionProvider trên target `local_data/runtime/cu128`. Chưa có worker resumable/full5songs; backend chính vẫn dùng env riêng CPU mặc định.
- **P5 mới triển khai, đang kiểm browser:** `reonset.py`, `assets/js/reonset-panel.js` và API `POST /api/sessions/{id}/reonset/propose`; command `apply_reonset`. Chỉ VOCAL_STEM hash khớp, attack±450ms giữa bounds; 5ms RMS, spectral flux, periodicity và raw Whisper đồng thuận≤120ms. Threshold là heuristic cần gold validation, không phải accuracy đã đạt. Thiếu/conflict trả unresolved; mọi checkbox mặc định bỏ chọn. Proposal lưu `annotations/reonset/*.json`, fingerprint/revision/hash chống stale. Giữ end/pitch/IDs, không Flowing; atomic/Undo/autosave, không tự final. Alt-drag waveform chọn vùng, nghe và đề xuất theo phạm vi. 7 unit/integration tests mới pass với decode FFmpeg thật; đang kiểm luồng browser.

**Resume:** chạy/đọc `tools/check_reonset.py` trên QA8768/5175; sửa mọi failure và xem ảnh rồi ghi checkpoint kết quả. Sau đó cập nhật runtime8769, chạy lint/build/focused tests, giữ phiên553notes nguyên vẹn. Tiếp theo P3 worker GPU resumable → P4 PDF/Whisper/parts/harmonic candidates → P6 tạo5phiên FINAL. Hiện5phiên chưa tạo, chưa transcribe. Không tự biến heuristic ReOnset thành auto-correction khi chưa nghe/gold review.

### Checkpoint kế tiếp: ReOnset và yêu cầu dịch waveform

- ReOnset browser4checks pass,0pageerrors,0realwrites: preview không sửa nốt, checkbox mặc định bỏ chọn, gióng old/yellow, batchapply/Undo và Alt-drag chọn vùng. Mười tests ReOnset pass gồm hash/revision, missing/conflictingWhisper, order/signature lyrics, overlap và actualFFmpeg decode. Bản sao8nốt đầu BôngHoaMới trả8unresolved: Emattack1.330s so vớiWhisper0s, các chỗ đè đuôi hoặc voicing yếu báo rõ; không apply. Đây là evidence cần gold review, không phải chứng minh accuracy tự động.
- GPU Whisper smoke8s thành công1.72s,11words, CUDA. Phát hiện torchvisionbase0.29 không khớp torchGPU2.11; đã cài torchvision0.26.0+cu128 vào targetGPU riêng, không sửa envCPU chính. Whisper có cảnh báo endingtimestamp ở đoạn cắt; output chỉ dùng smoke, không coi lời nhận dạng là lời chuẩn.
- User bổ sung kéo waveform kéo theo mọi lane trong khi BPM/lưới cố định. Plan mới [linked waveform placement](2026-11-29-linked-waveform-placement.md), đã triển khai và đang nghiệm thu PC. Đây là task mới ưu tiên trước batch5.
- P1 còn các phần polish đã ghi trên; P3/P4/P6 full5bài vẫn Not done. Không có worker batch đang chạy ngầm.


Checkpoint cuối lượt: placement BPM cố định đã qua browser gồmPDFparts, reset/Undo/reload; runtime chính cập nhật. Tổng68Python,14lintprobes,ESLint vàdesktopbuild pass. Xem `docs/plan/architect/evidence/final5-2026-11-29/verification.json`. Next: P3workerGPU resumable; P4PDF/Whisper/parts/harmonic candidates; P6 xử lý5FINAL. Các task goldaccuracy ReOnset và portable polish còn mở như đã ghi.
