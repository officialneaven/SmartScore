# Plan sửa timing, Chords và Note Inspector

Ngày lập: 28-11-2026. Cập nhật 29-11: **đã triển khai FIX-02**, có regression legacy chord → insert → save, backup migration và lỗi giữ draft. Các FIX còn lại bên dưới vẫn là kế hoạch; chặn note overlap khi lưu bản cuối chưa thay thế kiểm soát toàn bộ edit paths. Xem checkpoint trong continuation và `2026-11-29-standalone-kiam.md`.
Đầu vào: ScoreLocal commit `0054972c`, branch `Kilo`; sáu yêu cầu và ba screenshot người dùng gửi. Yêu cầu trực tiếp của người dùng ưu tiên hơn nội dung tài liệu Nemotron. Kế thừa layout PC từ `1788423497053-score-local-ui-ref-and-chords.md`.

## 1. Phạm vi và thứ tự

Người dùng: người chỉnh giai điệu đơn âm, lời và hợp âm trong Piano Roll. Dữ liệu: audio gốc, Whisper words, lời nhập, notes, chords, tempo/meter, offset, revision và các liên kết có ID.

| Thứ tự | Task | Kết quả cần có | Owner khi triển khai |
|---|---|---|---|
| 1 / P0 | FIX-02 | Lưu Chords ổn định; sửa dữ liệu cũ thiếu isBlank; lỗi chỉ đúng ô và nguyên nhân | Data/BE, FE |
| 2 / P0 | REC-01–03 trong plan recovery | Bản nháp cục bộ và lịch sử phiên bản trước các chỉnh sửa lớn | Data/BE, FE |
| 3 / P1 | FIX-03 + FIX-04 | Một nốt tại một thời điểm; kéo độ dài theo lưới thống nhất | BE, FE |
| 4 / P1 | FIX-05 + FIX-06 | Inspector giữ mở, tô đúng B3, thao tác rõ và đồng nhất | FE, BE |
| 5 / P1 | FIX-01 | Căn lời có bằng chứng và đường vàng sửa timing | Data/BE, FE |

Owner là trách nhiệm dự kiến, không phải tuyên bố đã có reviewer độc lập. Từng phần chỉ hoàn thành khi acceptance tương ứng đạt. Mobile ngoài phạm vi. PC kiểm 16:9, 16:10, 16:11, 11:10; ở 11:10 thu sidebar, giữ chữ ≥12px và vùng piano roll.

## 2. Findings đã đối chiếu với code

| Finding | Bằng chứng | Mức xác nhận |
|---|---|---|
| Chords cũ được nâng arrangementVersion=1 nhưng thiếu isBlank | `chord_arrangement.py:apply_chord_command`; vòng promote không điền boolean; `validate_chord_slots` yêu cầu bool | **Đã tái hiện bằng LocalSessionStore trong thư mục tạm**: insert chấp nhận revision2; replace_project tiếp theo báo `Chord blank state must be boolean` |
| Nhánh save của session không lưu nháp IndexedDB khi server lỗi | `index.html:saveProject`: nhánh session return false trong catch; IndexedDB chỉ ở nhánh không có sessionId | Đã đọc code; chưa thử crash browser |
| Resize tự do và không kiểm tra nốt lân cận | `moveAudioFlowDrag` đổi width theo px; `endAudioFlowDrag` đổi sample theo dx/zoom | Đã đọc code |
| Validator snapshot chỉ kiểm từng nốt, chưa loại trừ giao nhau toàn timeline | `session_store.py:_validate_editor_snapshot` | Đã đọc code; phải kiểm thêm mọi đường ghi khi triển khai |
| B3 không sáng khi mở Inspector | `openPiano` đặt previewMidi=null; `buildPiano` chỉ tô sel theo previewMidi | Đã xác nhận từ code và screenshot |
| Click phím có thể bị nhận thành click ngoài | `previewPitch` gọi buildPiano, thay toàn bộ phím; listener document dùng contains(e.target) sau khi phím cũ bị tháo khỏi DOM | Nguyên nhân suy ra từ luồng sự kiện; cần browser regression xác nhận |
| Nhiều action chủ động đóng Inspector | split/merge/duplicate/delete gọi closePiano; listener click ngoài cũng đóng | Đã đọc code |
| Alignment chưa có một đường quyết định duy nhất | Backend sequential fallback và frontend matchLyricsToWhisperSlots/alignLyricsToNotes | Khoản chưa hoàn tất đã được ghi ở checkpoint ALGO-01 |

Phép tái hiện Chords dùng audio giả 12s/48kHz/120BPM, chord C cũ tại sample48000; insert G bên phải. Không đọc/ghi session bài hát thật. Test trước đây chủ yếu tạo chord mới từ đầu nên bỏ sót trường hợp nâng dữ liệu cũ; bằng chứng pass cũ không đóng finding mới này.

## 3. FIX-02 — Chords: sửa lưu và phục hồi dữ liệu cũ

1. Tách chuẩn hóa dữ liệu legacy khỏi validation command mới. Migration có version, chạy lặp an toàn; giữ ID, vị trí, ký hiệu và nguồn gốc. Với chord cũ có ký hiệu hợp lệ và thiếu isBlank, đặt false. Chỉ đặt true khi có bằng chứng ô blank; dữ liệu mơ hồ giữ nguyên bản gốc và báo cần sửa, không tự xóa ký hiệu.
2. Sửa vòng promote; kiểm toàn bộ kết quả command trước commit. Cùng một validator áp dụng fill/insert/update/delete/replace/import/recovery. Kiểm boolean, ký hiệu, start/end, bounds, ID và giao nhau của chord slots.
3. Chữa cả session đã lưu arrangementVersion=1 nhưng thiếu isBlank; thực hiện bằng migration riêng có snapshot trước sửa, không phụ thuộc vào save snapshot vốn đang bị 422. Lịch sử cũ giữ nguyên; chuẩn hóa bản làm việc khi phục hồi.
4. Lỗi có code, entityId, field, message; dialog nêu cụ thể ô nào sai, giữ các ô người dùng đang nhập. Phân biệt lỗi vị trí, ký hiệu không hỗ trợ, thiếu BPM, lỗi schema, lỗi mạng và xung đột revision.
5. Queue hiện đã xóa pending cho 422; không quy sai nguyên nhân thành retry mạng. Ngăn autosave tạo lại cùng payload lỗi liên tục: đánh dấu draft chưa hợp lệ, chỉ thử lại khi dữ liệu được sửa hoặc người dùng bấm thử lại. Mất response phải retry đúng commandId; 409 không âm thầm ghi đè.

Acceptance: legacy-only, mixed legacy/new, blank thật, thiếu/null/string isBlank; đủ sáu menu actions; save → reload → edit → save; undo/redo; response bị mất và hai tab sửa cùng revision. Dữ liệu xấu trả lỗi rõ và rollback toàn transaction; không mất notes/lyrics/audio/chords đang có.

## 4. FIX-03 — Cấm notes chồng thời gian

Hợp đồng: mọi nốt trong melody Piano Roll dùng khoảng nửa mở `[startSample, endSample)`. Sau khi sắp theo start, `previous.endSample <= next.startSample`, **không phụ thuộc cao độ**. A=[2s,4.1s) cho phép B bắt đầu đúng 4.1s; bắt đầu 4.099s là không hợp lệ. Quy tắc này không áp lên các âm cấu thành hợp âm trong phần nghe thử Chords.

- Validator BE là điểm quyết định; FE dùng cùng kết quả/quy tắc để preview. Phủ drag, resize, nhập Inspector, add, split, duplicate, merge, dịch lời có kéo notes, import, restore, undo/redo và replace_project.
- Resize chặn tại vị trí lưới hợp lệ trước nốt kế tiếp. Move giữ độ dài, không đẩy nốt khác; nếu không có vị trí hợp lệ thì trả về vị trí cũ và nêu nốt gây va chạm.
- Split tạo hai khoảng liền nhau, giữ/link lại words theo chủ ý. Merge chỉ hai nốt liền kề theo thời gian, không nuốt nốt thứ ba, phải hiển thị cách xử lý khác pitch/khác word. Duplicate chỉ vào khoảng trống đủ dài.
- Session cũ có overlap: mở được trong chế độ sửa conflict và có bản sao phục hồi; tô vùng lỗi. Không tự cắt/xóa nốt. Bản draft được cứu cục bộ, nhưng không đánh dấu là bản melody hợp lệ hoặc xuất bản kết quả cuối cho đến khi sửa xong. Command sửa từng conflict không được tạo conflict mới; validator đầy đủ bắt buộc trước khi chốt bản hợp lệ.

Acceptance: cùng/khác MIDI, chứa trọn interval, giao một sample, chạm biên, duration0, nốt đầu/cuối; thao tác theo mọi đường ghi; request trực tiếp bỏ qua FE vẫn bị chặn; thất bại không đổi revision/project.

## 5. FIX-04 — Resize snap to grid

- Dùng timeline backend chung cho tempo map, meter, pha/bar origin và audio offset; không chia giây theo một BPM lấy từ frontend. Hiển thị grid đang dùng: mặc định 1/16, cho chọn 1/4, 1/8, 1/16, 1/32 và triplet nếu hỗ trợ.
- Cả preview lúc kéo và giá trị lưu phải trùng vị trí lưới. Chỉ handle đang kéo được snap; đầu còn lại giữ nguyên để không làm lệch onset gốc. Duration dương, tối thiểu một bước lưới cục bộ; không có điểm hợp lệ trước hàng xóm thì từ chối.
- Không có fallback kéo tự do khi va chạm; tooltip hiển thị bar/beat và thời gian kết quả. Zoom/scroll không thay sample kết quả.
- Không tự quantize toàn bộ nốt nhập/audio transcription. Snap là quy tắc chỉnh sửa theo nhịp; sửa onset bằng chứng audio trong FIX-01 là chế độ riêng, ghi rõ đơn vị samples/ms.

Acceptance: tempo change, 3/4, 6/8, offset khác0, pickup và pha không nằm t=0, zoom nhỏ/lớn, nốt hàng xóm nằm ngoài grid, kéo nhanh và pointer cancel, save/reload. Sai lệch phép đổi beat/sample tối đa một sample do làm tròn.

## 6. FIX-05/06 — Note Inspector

Giữ ba trạng thái riêng: **nốt đang sửa**, **cao độ đang thử**, **nốt đang phát**. Mở “suy” B3 thì MIDI59 phải sáng ngay, label ghi B3; chọn C4 để nghe thử không làm mất dấu B3 hiện hành. Mỗi trạng thái có label/aria rõ, không dựa riêng vào màu.

Vòng đời popup: click phím đàn, đổi octave, play/loop, click nền, cập nhật playback và autosave không tự đóng. Chỉ nút Đóng/Cancel, Escape như thao tác đóng chủ ý, hoặc Confirm thành công mới đóng. Confirm lỗi giữ mở và giữ draft. Confirm không đổi dữ liệu vẫn có thể đóng. Dùng event path ổn định hoặc bỏ outside-click-dismiss, không kiểm contains trên phần tử vừa bị thay. Nếu xóa nốt đang xem, giữ panel ở trạng thái “Nốt đã xóa / Hoàn tác / Đóng”.

| Nút hiện tại | Ý nghĩa | Thiết kế dự kiến |
|---|---|---|
| Original | Nghe đoạn audio gốc quanh nốt | “Nghe gốc” |
| Candidate | Nghe âm tổng hợp của pitch thử | “Nghe nốt thử”; chưa chọn pitch thì disabled có lý do |
| Together | Nghe audio và pitch thử cùng nhau | “Nghe đối chiếu”; dùng cùng mốc bắt đầu, kiểm lại delay80ms đang có |
| Loop note | Lặp đoạn nốt | Toggle “Lặp đoạn” có On/Off, dừng rõ ràng |
| Split / Merge next | Tách / gộp nốt | Nhóm “Chỉnh nốt”; giải thích điều kiện bị khóa |
| Duplicate | Hiện là thêm nốt cho cùng từ/melisma, không phải copy tự do | “Nhân nốt cùng từ”; không lén biến thành Split; tách hai từ dùng action riêng |
| Delete | Xóa nốt và xử lý links | Nhóm nguy hiểm tách riêng, có Undo |
| Size · bar layout / Auto | Bố cục bản nhạc, không phải thuộc tính nốt | Chuyển về toolbar bố cục Transcription |
| Confirm | Chốt pitch thử | “Áp dụng”; chờ backend ACK rồi mới báo đã lưu và đóng |

Đồng nhất ngôn ngữ theo VI/EN, kích thước control, trạng thái disabled/loading/active, tooltip và focus. Inspector gồm thông tin note/word/start/end, bàn phím, nhóm nghe, nhóm chỉnh nốt, footer Đóng/Áp dụng. Tách thay đổi pitch nháp khỏi các command cấu trúc; khi còn pitch nháp, không âm thầm mất nháp khi Split/Merge.

Acceptance: B3, C4 và phím đen, đổi octave; click phím nhiều lần không đóng; Escape/Đóng/Confirm đúng quy tắc; 422/network failure giữ mở; loop bật/tắt; keyboard focus; viewport bốn tỷ lệ PC; ảnh chụp kiểm trực quan.

## 7. FIX-01 — Whisper, waveform, lời, notes và đường vàng

### Hợp đồng thời gian và alignment

- SSOT là sample nguyên theo audio hash + sampleRate + offset có dấu và phiên bản. Whisper word timestamps là bằng chứng đầu vào, không phải ground truth. Waveform cung cấp tín hiệu để nghe/đối chiếu; không suy ra mọi đỉnh sóng là onset từ.
- Giữ riêng audioStart/audioEnd của word, noteStart/noteEnd của MIDI, token lời chuẩn, link word↔note, confidence và provenance. Một từ có thể nhiều nốt; nhiều từ dùng chung nốt cần flag/tách có chủ ý. Không ép liên kết thành một thời điểm duy nhất.
- Chuyển quyết định alignment về một pipeline backend; frontend gửi lựa chọn/chỉnh sửa và render kết quả cùng revision. Duy trì bản cũ để đối chiếu khi đổi algorithmVersion.
- Matching giữ thứ tự, xử lý câu lặp/điệp khúc, dấu tiếng Việt, bỏ sót từ, intro/outro không hát; xét vị trí thời gian và khoảng trống. Không dùng threshold0.52 chưa hiệu chỉnh như bảo đảm đúng. Anchor người dùng đã xác nhận không bị auto-align ghi đè.
- Từ không đủ bằng chứng đánh dấu cần sửa, không trải đều cả bài rồi coi là chính xác. Xem xét alignment đầu/cuối tự do bằng gold set, không thay heuristic chỉ để giảm số flag.

### Đường vàng để sửa

Giả định thiết kế cần kiểm bằng prototype: “fix line màu vàng” là **mốc thời gian sửa cố định theo timeline**, không chạy theo playback. Playhead đang phát giữ cyan. Đường vàng chạy xuyên lanes words/notes/waveform tại cùng sample, giữ đúng vị trí khi zoom/scroll; không cố định vào một pixel màn hình.

Chọn word/note → hiện onset/end hiện tại, timestamp Whisper và mức chênh → chọn biên đang sửa → đặt/kéo đường vàng → nghe đoạn trước/sau → chọn “Sửa thời gian từ”, “Sửa biên nốt” hoặc “Sửa liên kết” → xem preview → Áp dụng một transaction. Không sửa word và note cùng nhau nếu user chưa chọn. Có thể chọn biên start/end lần lượt; chỉ mốc đang sửa là đường vàng chính để tránh rối.

Sửa timing audio cho phép độ chính xác samples/ms, khác với resize theo grid. Vẫn kiểm không overlap và audio bounds. Lưu correction có before/after, ID, loại biên, nguồn bằng chứng, baseRevision; Undo/reload tái hiện được. Không tự sửa khi mở session hoặc chỉ click mốc vàng.

### Nghiệm thu alignment

Tạo bộ đoạn audio đã nghe và đánh dấu tay: onset từ, onset/end nốt, khoảng lặng, melisma, hai từ/một nốt, câu lặp, pickup; ưu tiên đoạn “suy” và các vị trí lệch đã báo ở Bông Hoa Mới. Mốc còn mơ hồ ghi khoảng bất định, không ép một timestamp giả chính xác.

Đo lỗi onset/end median, P95, max theo ms; tỷ lệ link đúng, missing/unassigned, false confident. Chốt ngưỡng dựa trên gold set trước bật automatic; tách tập hiệu chỉnh và tập nghiệm thu. Không dùng việc giảm số flag làm tiêu chí duy nhất. Kiểm thêm offset, playback seek, Space, zoom/scroll, save/reload và mọi lane dùng cùng sample. Giai đoạn đầu đường vàng hỗ trợ sửa thủ công trước khi thuật toán tự động đủ bằng chứng.

## 8. File và cổng kiểm tra

Entry points dự kiến: `index.html` (drag, inspector, alignment, save), `assets/js/project-commands.js`, `assets/js/chord-editor.js`, `chord_arrangement.py`, `session_store.py`, `score_timeline.py`, `lyric_align.py`, schema/refined output và tests liên quan. Khi triển khai tách module theo trách nhiệm, tránh thêm toàn bộ logic vào file HTML lớn.

Traceability: NEED-01/INFO-01/REQ-FIX-01 = nghe đúng word/note + bằng chứng timing; NEED-02/INFO-02/REQ-FIX-02 = biết lưu thành công hoặc ô lỗi; NEED-03/INFO-03/REQ-FIX-03/04 = interval hợp lệ + grid; NEED-04/INFO-04/REQ-FIX-05/06 = note hiện hành/draft/playback và thao tác Inspector.

Các test mutation chạy session tạm. Session thật chỉ đọc snapshot để đối chiếu và nghe; không tự sửa lịch sử/nốt/lời thật. Sau sửa JS: npm ci, npm run test:lint, npm run lint; Python tests đúng phạm vi; browser interaction + screenshot bốn tỷ lệ. Nếu ảnh hưởng export, kiểm MIDI/MusicXML/PDF riêng. So sánh screenshot với ref và screenshot lỗi, không dùng phần trăm tương đồng tùy ý.

Rủi ro chính: migration legacy, xung đột revision, note overlap đang tồn tại, nhầm audio offset, mất draft khi rerender. Kiểm session isolation, payload validation và rollback; không có deploy cloud trong phạm vi. G2/G3 và nghiệm thu độc lập chưa được thực hiện. Bước tiếp theo: triển khai FIX-02 và lớp cứu draft của plan recovery, sau đó ràng buộc interval/grid.
