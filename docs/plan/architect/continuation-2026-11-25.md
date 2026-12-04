# Kế hoạch tiếp tục ScoreLocal — kiểm chứng ngày 25-11-2026

## Checkpoint 27-11-2026 — kiểm lời theo audio anchor

Tiếp tục ngày 27-11: đối chiếu 559 từ với 552 MIDI notes tìm đúng 7 note ID đang cùng gắn 2 từ khác nhau (`nguôi/đi`, `kệ/mình`, `điều/mà`, `chắc/là`, `thôi/bớt`, `về/anh`, `anh/thì`). `build_refined_output` giữ nguyên nguồn nhưng bổ sung `sharedNoteWordCount/sharedNoteWords` và `notesMissing`; một nốt mang hai âm tiết hoặc audio có 0 note không còn được báo READY. Summary API, audit CLI và hai tab đều nhận cùng trạng thái; giao diện cho phép nhảy qua từ lỗi. Cần rà onset trên vocal và MIDI trước khi thêm/tách note, vì chỉ số lượng 7 không đủ chứng minh vị trí note bị thiếu.

Visual check Edge 1440×900: tab Notation hiển thị 301 timing + 7 shared-note flags, nút Next chọn đúng word, Transcription giữ cùng trạng thái; không có pageerror/HTTP 4xx. Chế độ Fit song nay là overview tick cao 47 px cho Notes/Words tại 3,1 px/s, tránh nở lane thành hơn 900 px; trở lại chip có chữ khi zoom từ 32 px/s. Preview A4 được tách nền từng trang bằng gap tối; kiểm ảnh tại ranh giới trang 1/2 cho thấy footer 1/4 nằm trên trang 1 và trang 2 bắt đầu trên nền trắng riêng. Đây là sửa hiển thị, chưa thay thuật toán pagination hoặc xử lý độ đúng âm nhạc. Denoise notation hub hiển thị hai trạng thái nêu trên, và source Denoise cũ đã mất hiện nút chọn lại audio; 0 HTTP 4xx trong lượt kiểm.

Đổi mật độ từ 8 lên 10 systems/trang và kiểm lại trực tiếp hai bản: Bông Hoa Mới in 4 trang A4, Cứ Mãi Thế Thôi in 3 trang A4. Với Bông Hoa Mới, khoảng từ đáy nội dung đến footer qua 4 trang lần lượt 47/80/55/243 px trong preview 1440×900; không có chữ đè footer. Bỏ shadow của title card ở CSS print; PDF trang đầu đã render lại và không còn khung bóng. Các trang vẫn chưa được nghiệm thu nội dung vì 301 lệch timing, 7 nốt gắn hai từ và Cứ Mãi Thế Thôi thiếu lyric flow. Chênh lệch lớn nhất tập trung ở vùng giữa/cuối; phép gán nearest MIDI onset giảm độ lệch thời gian nhưng tạo 117 lần dùng chung note, nên chưa đủ chứng cứ để tự thay SSOT.

Entry point: `refined_output.py::build_refined_output` nhận canonical notes, lyric flow và targetSample; đầu ra là validation nằm trong cùng refinedOutput được SQLite lưu và hai tab dùng. Nếu ID nốt thiếu, chưa có lời hoặc thời điểm word ↔ linked note lệch quá 2 giây, status là `REVIEW_REQUIRED`; không tự sửa notes hay audio. Với Bông Hoa Mới, API đang báo 301/559 từ lệch quá 2 giây (tối đa khoảng 31 giây); Cứ Mãi Thế Thôi có 519 nốt nhưng chưa có lyric flow, cũng `REVIEW_REQUIRED`. Khoảng 245–265 giây của Bông Hoa Mới có vocal RMS bằng 0 trong file nguồn, nên không ép lời vào đó. Mốc Whisper là evidence, chưa phải ground truth.

Entry point UI: `renderAudioFlow` hiện cảnh báo và nút tới từ đầu tiên cần rà; các word chip lệch được tô màu. `packAudioChips` giữ chiều rộng đọc được và xếp hàng khi các event gần nhau; không còn ẩn chữ bằng `font-size:0`. Browser thực tế 1440×900: 552 note chips/559 word chips; chiều cao hai lane 140 px, số chip có font 0 là 0; click Review chọn đúng word và cuộn. Danh sách Denoise hiện trạng thái cần rà hoặc thiếu lời từ summary backend. Denoise notation hub lấy `source_available` từ API nên không tạo thêm request 404 tới file cũ đã mất; mở iframe score không có HTTP failure. Nguồn mất vẫn cần người dùng chọn lại audio.

Rà tương tác 27-11: `sharedNoteWordIds` chứa đủ ID cho mọi lỗi dù danh sách ví dụ bị cắt ở 48; hai tab dùng cùng danh sách để tô và nhảy qua từ. Chọn note/word chip trên tab Notation không còn gọi `renderScore()` đồng bộ cho thao tác chỉ đổi selection; khi chuyển sang Transcription, score mới render selection. Kiểm Edge chọn note đầu rồi chuyển tab: ID giữ đúng, `aria-selected=true`, không có pageerror. Thao tác chỉnh dữ liệu vẫn đi qua `pushCommand()` và render hai tab.

Sau đó `renderAll()` chỉ dựng Notation audio hoặc Transcription SVG theo tab đang mở; cùng project SSOT vẫn được cập nhật khi sửa. Test Edge với POST chặn để không sửa session thật: chọn note, đổi duration thành eighth, chuyển sang Transcription, thấy override eighth và 552 note SVG, không có pageerror. Chưa đo được lợi ích trên nhiều máy hoặc kiểm mọi command; không coi đây là nghiệm thu hiệu năng toàn ứng dụng.

Log người dùng còn báo key trùng tại FolderTree Denoise. Frontend Denoise nay loại path trùng (không phân biệt slash/chữ hoa) trước khi render node con và nội dung ổ đĩa; `npm run build` qua. Mở lại `/notation/sessions/3/sources?file=3` trên Edge: sau khi session/file load, audio gốc có readyState 4, duration 265,875 s, không có HTTP 4xx/pageerror. Nguồn các session Denoise cũ đã mất trên đĩa vẫn phải nạp lại, không suy diễn là đã khôi phục file.

Gate: `npm ci`, `npm run test:lint` (7/7), `npm run lint`, 2 test mới về timing/missing lyrics và 2 audit test đều qua. Browser Play ở cả hai session: audio 314,7755 và 284,422 giây, currentTime tiến >1,5 giây, không có HTTP failure. Browser in Bông Hoa Mới từ Notation audio: PDF 5 trang A4 595×842 pt, mỗi trang 229–359 drawing, đã render trang 1 và 5; không tái hiện trang trắng nhưng lời/nốt vẫn dồn và lệch. Chưa đạt nghiệm thu nhạc lý/PDF: cần phân tích nguồn vocal từng vùng lệch, chỉ relink từ có bằng chứng rõ, kiểm mọi trang PDF và sửa layout khuông trong preview trước xuất bản. Không dùng trạng thái `REVIEW_REQUIRED` như bằng chứng kết quả đã polished.

Load progressive: `setAudioBlob(..., false)` trước đây vẫn await decode toàn bộ vocal. Nay HTMLAudioElement nhận Blob URL để phát và hiển thị metadata trước; decode waveform chạy sau lượt render đầu, kiểm token session và URL trước khi áp dụng. Edge 1440×900: Bông Hoa Mới hiện 552 notes ở ~829 ms, Cứ Mãi Thế Thôi hiện 519 notes ở ~444 ms; sau khi bấm play 1,3–2 giây, audio tiến tương ứng, waveform đã có buffer, không có pageerror. Đây là phép đo trên máy hiện tại, không thay cho benchmark nhiều máy.

Đo text trên SVG Bông Hoa Mới tìm 2 cặp lyric đè nhau trên 559 nhãn (`lì/Hết`, `thế/gian`). Sau khi giãn nhãn trong cùng staff row 4 đơn vị SVG, đo lại còn 0 cặp đè và 0 nhãn vượt viewBox 980 đơn vị. Đây là kiểm hình học cho một session, chưa chứng minh lời đã gắn vào đúng nốt/audio.

## Checkpoint 26-11-2026

Đã nối toàn bộ lần lưu project của editor vào POST command API bằng `replace_project`. Backend quyết định revision, kiểm ID nốt/từ và giới hạn audio, rồi tạo lại `refinedOutput` trong transaction SQLite. Client xếp hàng autosave, gửi `expectedRevision`, dùng cùng `commandId` khi retry mất response và dừng khi 409. Hai tab đọc cùng project trả về. `update_note` vẫn có endpoint riêng; việc tách `replace_project` thành command nhỏ cho từng thao tác và bỏ toàn bộ phép tính domain khỏi FE là phần kiến trúc cần tiếp tục, chưa thể tuyên bố hoàn tất SSOT theo yêu cầu dài hạn.

Chip Notes/Words giữ tọa độ X của audio, giới hạn chiều rộng đến event kế tiếp và chỉ dùng thêm hàng cho các event trùng onset. Kiểm va chạm ở zoom 48 px/s và Fit song đều bằng 0. Đây là kiểm hình học, chưa chứng minh nhận diện nốt/lời đúng về nhạc lý. Nguồn MP3 314,7755 giây với SHA-256 khớp fixture đã được chạy qua audio thật: kéo nốt, command 200, chuyển tab, reload giữ startSample mới, play 1,38 giây và seek 19,5 giây cho hai playhead cùng X. Dữ liệu thử nằm trong temporary session, không sửa session người dùng.

Đường in dùng layout `viewMode=all` và cắt từng mặt A4 từ chính SVG preview. PDF thử có 6 trang A4 (595×842 pt), từng trang có 128–347 drawing, footer đúng 1/6…6/6; đã render trang đầu/cuối để kiểm mắt. Chất lượng nhạc lý và độ dễ đọc của score vẫn cần đối chiếu thủ công với bản tham chiếu; khối nhạc trên PDF còn nhỏ. `quickstart.bat` khởi động Score 8767, Denoise 8000, Denoise frontend 5173; lần thứ hai báo cả ba `[ready]`. Đã sửa môi trường Python 3.11 cũ và lỗi module Denoise bị thiếu; optional engine trả 503 khi được gọi thay vì làm toàn app không khởi động.

Gate cuối: 7 JS test qua, lint qua, 11 command test qua, 2 audit test qua, browser audio/PDF qua. Bộ `tests/test_v54.py` vẫn còn 2 lỗi vì CLI `audio-separator` không có trong môi trường; 43 test còn lại qua. Chưa có chứng cứ xử lý lại hai ca khúc, độ chính xác thanh nhạc, hay tính năng online 5G. Các mục này giữ mở trong plan.

## Audit lại ngày 25-11-2026

Audit này kiểm diff P00–P02, chạy lại test và kiểm hình render. Các kết quả mock chỉ xác nhận phần giao diện đã mô tả. Chất lượng âm nhạc, playback với audio thật và PDF vẫn chưa được nghiệm thu.

| Mức | Phát hiện | Kết quả xử lý |
|---|---|---|
| Cao | Snapshot cũ có nhiều sửa local có thể mang revision bằng current+1 và ghi đè command mới | Đã tái hiện bằng test thất bại, sửa bằng expected revision gốc, test qua |
| Cao | Đường ghi mirror cũ đọc snapshot rồi nhả khóa trước khi ghi file | Đã giữ BEGIN IMMEDIATE xuyên suốt đọc/ghi mirror |
| Vừa | update_note chưa đánh dấu nguồn USER_EDIT | Đã dùng cùng giá trị nguồn với editor hiện tại, có assertion |
| Vừa | Nhãn C6/C7 trong piano roll không đi theo tọa độ nốt khi cuộn | Đã sửa CSS positioning và đồng bộ cuộn ngang, đo sai lệch nhãn 0 px |
| Vừa | Browser harness bỏ qua console.error đã được app bắt | Đã bắt console.error, chỉ cho phép lỗi 503 cố ý tạo trong test retry |
| Vừa | P01 chưa có test đọc WAL đang hoạt động | Đã thêm test lấy revision đã commit trong WAL và kiểm tất cả byte nguồn giữ nguyên |
| Tài liệu | Plan có dòng dấu cộng thừa và bảng trạng thái cũ chưa cập nhật | Đã làm sạch và ghi checkpoint hiện hành |

### Hợp đồng lưu snapshot sau audit

Sau khi một session đã dùng command API, snapshot thay đổi phải gửi header X-Project-Revision bằng revision đã đọc. Revision của snapshot mới phải bằng revision gốc cộng một. Thiếu header hoặc base cũ trả HTTP 409. Snapshot giống hệt hiện tại được chấp nhận như retry. Header sai kiểu bị API validation từ chối. Client P03 cần giữ revision gốc từ response, không suy ra từ số lần sửa local.

Các session đang dùng luồng legacy và chưa có command tiếp tục theo đường tương thích cũ. Vì vậy yêu cầu mọi thao tác đều qua một cơ chế SSOT vẫn đang triển khai. Các đường import/save_input/sync lyrics còn cần chuyển sang command để bảo đảm revision cho toàn hệ thống. Đây là phần chưa hoàn tất của P02–P04.

### Kết quả chạy lại

- tools/test_project_commands.py — 9 tests qua trong .venv, có test stale snapshot nhiều sửa local và kiểm header HTTP.
- tools/test_audit_session.py — 2 tests qua, có WAL và kiểm dữ liệu nguồn giữ nguyên.
- npm run test:lint — 4 tests qua. npm run lint — qua.
- tools/check_workstation.py — 552 chips, alignment chạy một lần, pageerror và console.error đều rỗng. Test mock chưa tải audio. Ảnh và JSON tại tmp/audit-review-browser.
- tests/test_v54.py — 43 qua, 2 lỗi TestSeparatorCli do không tìm thấy audio-separator CLI.

### Các mục còn mở sau audit

P01 thiếu baseline hai bài. P02 mới hỗ trợ update_note và còn các đường ghi legacy. P03 chưa nối giao diện vào command API nên chưa có bằng chứng sửa hai tab rồi reload cùng revision. Chip words/notes còn đè, UI chưa đạt P08. PDF và layout chưa đạt P09–P10. Lần audit này chưa xác nhận live playback, nhạc lý và liên kết online 5G.
## Tiến độ triển khai từng bước — 25-11-2026

| Bước | Trạng thái | Bằng chứng mới |
|---|---|---|
| P00 | Hoàn tất phạm vi khôi phục entry point và lint | 4 tests qua, lint qua, Next build qua, proxy mở đúng session, 552 chips, hai tab, retry 503 |
| P01 | Công cụ và regression hoàn tất, baseline hai bài còn thiếu | audit_session.py chỉ đọc, fixture 2 notes/3 words qua, session hiện tại được audit |
| P02 | Transaction update_note đã chạy, còn mở rộng | 7 tests qua, gồm HTTP, retry, concurrency, rollback, stale autosave và mirror |
| P03–P11 | Chưa triển khai theo plan này | Giữ nguyên các điều kiện nghiệm thu ở từng mục |

### Bằng chứng P00

Đã sửa lệch phiên bản alignment giữa producer 11 và consumer 10 bằng LYRIC_ALIGNMENT_VERSION dùng chung. Trước sửa, render lặp mapLyrics trên nhiều nốt. Sau sửa, snapshot 552 nốt căn lyrics một lần. Lần đo cuối trong harness local là 1,129 giây để có đủ 552 chips. Thời gian này dùng API mock và không tải audio, chưa đại diện thời gian mở file thật.

tools/check_workstation.py kiểm mở snapshot, chuyển hai tab và lỗi 503 rồi mở lại. Lần retry hoàn tất trong 1,784 giây, không có pageerror. Các request ghi bị intercept trong harness. Thử qua Next production server tại localhost:3039 đã chuyển /sessions/audit-session/editor sang /workstation#/sessions/audit-session và tải đủ 552 chips qua proxy tới backend fixture.

Đã sửa khởi tạo piano roll cuộn nhầm content sang đúng scroll container và reset khi đổi session. Ảnh kiểm tra vẫn thấy chip chồng nhau, khoảng cách và pagination cần các bước P08–P10. P00 hoàn tất không đồng nghĩa nghiệm thu giao diện toàn sản phẩm.

Bằng chứng nằm ở tmp/p00-browser/browser.json, proxy.json, notation.png, transcription.png và tmp/p00-retry/browser.json.

### Bằng chứng P01

Đã thêm tools/audit_session.py và tools/test_audit_session.py. Audit đọc SQLite với mode=ro, đối chiếu snapshot, hash audio, duration, note/word ID, liên kết thiếu và note ngoài audio. Phép thử WAV stereo xác nhận 1000 frame ở 1000 Hz tương đương 1 giây, xác định đúng word/note lỗi, kết quả lặp giống nhau và hash tất cả file session giữ nguyên.

Session 137f04d3-e916-410a-9075-c40b533052de có audio 334,051 giây ở 48 kHz, stereo, 559 word và 0 note. Report tại tmp/p01-audit.json. Giá trị barCount là projection từ dữ liệu hiện tại, cần đối chiếu tempo trước dùng làm ground truth. Chưa tìm đủ hai session ca khúc yêu cầu để nghiệm thu P01 toàn phần.


### Bằng chứng P02 — transaction cho update_note

Đã thêm LocalSessionStore.apply_command và POST /api/sessions/{sessionId}/commands. Hỗ trợ command update_note với noteId và changes chứa midi/startSample/endSample. DB dùng BEGIN IMMEDIATE, kiểm expectedRevision, lưu snapshot và kết quả command trong một transaction. Command ID lặp với cùng request trả lại kết quả đã commit. ID lặp khác payload và revision cũ trả 409. Payload sai trả 422, note mất trả 404.

Đường autosave snapshot cũ được kiểm revision sau khi session bắt đầu dùng command, tránh ghi đè thay đổi mới. File mirror được ghi từ revision mới nhất dưới khóa transaction riêng. Nếu lỗi ghi mirror sau commit, response có mirrorPending và retry sửa lại mirror.

7 phép thử trong tools/test_project_commands.py đã qua với .venv/Scripts/python.exe. Bao gồm HTTP 200/409/422, retry, concurrent writes, rollback, note ngoài audio, stale autosave và phục hồi mirror. P02 còn cần mở rộng dispatch cho các command tiếp theo, lưu lịch sử phục vụ undo và kiểm đường khôi phục khi restart. P03 chưa chuyển UI sang API command.

Bộ regression tests/test_v54.py chạy bằng .venv đạt 43 passed, 2 failed. Hai lỗi là TestSeparatorCli vì không tìm thấy audio-separator CLI. Python hệ thống thiếu dependency app nên dùng .venv của dự án để kiểm backend. Đã bỏ import torch dư thừa ở cấp module SheetSage2 và chuyển import soundfile vào hàm chunking, để dependency model chỉ được nạp khi dùng.

### Lệnh và bằng chứng cập nhật

- npm run test:lint — 4 passed.
- npm run lint — passed.
- python tools/check_workstation.py tmp/session-current.json --output tmp/p00-browser — passed.
- python tools/check_workstation.py tmp/session-current.json --output tmp/p00-retry --fail-first — passed.
- python tools/test_audit_session.py — passed.
- .venv/Scripts/python.exe tools/test_project_commands.py — 7 passed.
- .venv/Scripts/python.exe -m pytest tests/test_v54.py -q --tb=short — 43 passed, 2 failed.
- python tools/render_plan.py rồi --check — đồng bộ bản HTML từ Markdown.

Audit SQLite đã chuyển sang đọc bản copy có kèm WAL và kiểm nguồn ổn định trước đọc, để tránh SQLite tạo sidecar trong thư mục session. Tìm file session.sqlite3/project.json trong KiAm và Denoise hiện chỉ thấy session 137f04d3-e916-410a-9075-c40b533052de. P01 chưa đủ baseline hai bài.

## Trạng thái và phạm vi

Người dùng cần hai tab Notation và Transcription cùng sửa một phiên bản dữ liệu, audio gốc làm mốc thời gian, MIDI/lyrics/chords làm tham chiếu có nguồn gốc. Kết quả cuối cần đọc được, nghe đồng bộ và xuất PDF đúng preview.

Đã kiểm tra entry point thực tế. FastAPI phục vụ index.html ở đường dẫn /. NextJS là shell bổ sung. Các báo cáo vòng cũ cần đối chiếu lại bằng lệnh và ảnh hiện tại trước nghiệm thu.

| Hạng mục | Bằng chứng hiện tại | Trạng thái |
|---|---|---|
| Script workstation | ESLint đọc script trong index.html, phát hiện page và scale chưa khai báo | Đã sửa hai lỗi, lint qua |
| Cổng lint | npm run test:lint có 4 phép thử | Qua local |
| Next editor | Build sạch và proxy tới workstation đã kiểm với fixture 552 nốt | Qua phạm vi fixture, chưa E2E audio thật |
| Hai tab dùng SSOT | FE còn sửa project và tính bố cục/quan hệ tại client | Cần chuyển mutation về BE |
| Timestamp API | Mô hình DB chung tồn tại cạnh LocalSessionStore | Cần hợp nhất đường ghi |
| Trường độ/luyến | durationGlyph còn lựa chọn đơn giản, quan hệ luyến cần audit nguồn | Chưa nghiệm thu âm nhạc |
| PDF/A4 | Có luồng in và pagination hiện tại | Cần kiểm từng trang trên session thật |
| Session chuẩn | sessions/ có một thư mục tại thời điểm audit | Cần kiểm đủ hai bài người dùng yêu cầu |
| Link 5G | Chưa kiểm tra tunnel còn sống | Chưa nghiệm thu |

Nguồn instruction được đọc từ E:/Work Hold/.instruction/instructions-main/instructions-main ngày 25-11-2026. Ngày đồng bộ mirror chưa xác minh. Quy trình gốc nằm trong framework/QUY-TRINH-MULTI-AGENT và framework/CHU-TRINH-XAY-DUNG. Tài liệu này bổ sung task contract cụ thể cho ScoreLocal. Các vai trò phải dùng skills tương ứng trong nguồn đó.

## Phân rã yêu cầu

| Nhóm | Hợp đồng |
|---|---|
| Ai | Người sửa ca khúc, nhập vocal/MIDI/lyrics và xuất bản nhạc |
| Cái gì | Hai tab đồng bộ, flow notes/words/chords, sửa bằng drag/popup, A4/PDF |
| Dữ liệu | Audio bất biến, note/word/chord ID, sample rate, sample offset, revision và provenance |
| Luật | Tất cả phép sửa miền nghiệp vụ thực hiện ở BE, DB ghi nguyên tử, FE nhận thao tác và vẽ kết quả |
| Xong | Reload giữ nội dung, hai tab cùng revision, đối chiếu audio, trang và PDF có bằng chứng |
| Biên phạm vi | Các thao tác thay audio gốc cần tạo phiên bản nguồn rõ ràng. Lần audit này ưu tiên luồng vocal và bản nhạc ca khúc |

Nhánh lỗi phải bao gồm mất mạng lúc save, gửi lặp, hai tab cùng sửa, import lại MIDI, ID bị xóa, thiếu nguồn, note vượt audio, từ chưa gắn, thay tempo, trang cuối và export khi chưa tải đủ trang. Luồng ngược gồm undo, redo, mở lại session và khôi phục phiên bản.

## Hợp đồng dữ liệu dùng xuyên suốt

- Audio source giữ SHA-256, relativePath, sampleRateHz, channelCount, frameCount. durationSeconds = frameCount / sampleRateHz. Mọi derived audio ghi riêng nguồn và phép biến đổi.
- Note giữ id, startSample, endSample, midi, provenance, confidence. Khoảng thời gian dùng quy ước [startSample, endSample).
- Word giữ id, sourceOrder, lineId, text, attachedNoteIds và timingEvidence. Text nhập và các chỉnh sửa chủ động có lịch sử.
- Chord giữ id, sourceOrder, symbol, pitches, startSample, endSample và anchorNoteId.
- Revision chứa revisionId, parentRevisionId, sourceHash, schemaVersion, commandId và refinedOutput.
- Render fragment giữ sourceNoteId và fragmentId. Nốt đi qua vạch nhịp có thể có nhiều fragment. Thống kê note nguồn đếm sourceNoteId.
- Edit command gửi sessionId, expectedRevision, commandId, type và payload. Response thành công trả revision mới cùng projection cho cả hai tab.
- Các hàm mới được nêu dưới đây là thiết kế cần triển khai. Tên hàm hiện hữu được ghi rõ để model tránh tạo đường xử lý song song.

## Thứ tự triển khai

P00 → P01 → P02 → P03 → P04 → P05 → P06 → P07 → P08 → P09 → P10 → P11.

Mỗi task nhỏ phải kết thúc bằng diff và bằng chứng của chính task đó. Chỉ cập nhật Done sau khi kiểm phép thử ghi trong task. Một model coding nhận một task nhỏ cùng danh sách file owner. Khi thay public contract phải cập nhật cả caller và phép thử.

### P00 — Khôi phục đường chạy và cổng kiểm tra

Owner Platform và FE. File package.json, eslint.config.mjs, tools/lint/gate.test.mjs, .github/workflows/lint.yml, index.html.

1. ESLint dùng parser cho inline HTML và TSX. Khai báo ScoreLayoutEngine là readonly vì script asset cung cấp global này.
2. renderAudioFlow lấy phần tử audioFlowPage vào biến page trước khi truy cập playhead.
3. onDragTimedMark dùng scoreClientScale() đang có để đổi CSS pixel sang SVG pixel.
4. Chạy npm run test:lint và npm run lint từ root.
5. Build Next trong bộ dependency sạch, mở session qua /sessions/{id}/editor và xác nhận proxy đưa tới cùng session.
6. Kiểm network khi mở session. Lỗi API phải hiện thông báo và có retry, trạng thái loading phải kết thúc.

Pass khi lint cố ý gặp biến chưa khai báo phải fail, code thật qua, tab audio render được. Nếu Next build fail, giữ trạng thái task chưa xong và ghi lỗi thực tế.

### P01 — Ghi nhận baseline có thể tái hiện

Owner QC. File mới tools/audit_session.py, tái sử dụng LocalSessionStore và refined_output.

Hàm audit_session(session_dir) đọc project.json, database và metadata audio, trả report JSON. Chỉ đọc session. Thu thập hash audio, frame count, duration, số note ID duy nhất, word ID duy nhất, link mất, start/end ngoài audio, tempo và số bars từ grid.

Các bước thực hiện theo thứ tự đọc manifest → probe WAV header → đọc snapshot DB → so revision → validate ID → xuất report. Nguồn lỗi trả đường dẫn và field. Không tự sửa dữ liệu trong hàm audit.

Test bằng fixture 2 note/3 word, một link tới ID mất và một note vượt duration. Report phải chỉ đúng ID và sample. Lặp audit cùng snapshot phải cho cùng kết quả nghiệp vụ. Chạy tiếp trên hai bài thật và lưu báo cáo riêng.

### P02 — Một giao dịch cho mọi chỉnh sửa

Owner BE/Data. Mở rộng session_store.py::LocalSessionStore, refined_output.py::prepare_project_for_storage và server.py. Tạo command_service.py khi logic không còn phù hợp trong store.

Hàm apply_command(session_id, expected_revision, command_id, command) thực hiện tuần tự mở transaction → tra commandId → đọc revision → đối chiếu expectedRevision → clone snapshot → dispatch command → validate → prepare_project_for_storage → ghi revision và command result → commit.

HTTP 404 cho session/ID mất, 409 cho revision cũ, 422 cho payload sai. Retry cùng commandId cùng payload trả kết quả đã commit. Cùng commandId khác payload trả 409. File project.json là bản mirror có thể dựng lại từ DB sau crash. Ghi mirror bằng file tạm và replace sau commit.

Test hai lệnh cùng expectedRevision chỉ một lệnh thành công. Inject lỗi trước commit phải rollback toàn bộ. Retry sau mất response không tạo thêm revision. Khởi động lại sau lỗi ghi mirror phải phục hồi từ DB.

### P03 — Adapter FE cho SSOT chung

Owner FE. Tái sử dụng state.project, bindRefinedOutputFlows, renderAll và các entry point edit hiện tại trong index.html.

Hàm submitProjectCommand(command) giữ commandId qua retry, gửi expectedRevision đang hiển thị, khóa thao tác phụ thuộc đến khi nhận kết quả. Hàm acceptProjectRevision(response) thay snapshot một lần, cập nhật selection theo ID còn tồn tại, invalidates projection của cả hai tab và render vùng liên quan.

Khi 409, tải snapshot mới và hiện trạng thái cần áp dụng lại thao tác. Không tự gửi lại thao tác thứ tự trên snapshot mới khi chưa kiểm intent. Navigation/unmount không được bỏ response đã commit. Autosave phải phản ánh trạng thái command queue.

Test sửa pitch ở tab 1, chuyển tab 2, reload. Cả ba nhìn cùng midi và revision. Làm tương tự từ tab 2. Test offline/retry và undo.

### P04 — Word chain và chỉnh link

Owner BE. Tái sử dụng lyricsDocument và ID hiện hữu. Tạo hàm apply_word_command(project, payload) dùng trong P02.

Các command gồm edit_word, insert_word, delete_word, move_word, swap_words, break_word_group. Word order mặc định theo sourceOrder. Move thay mapping notes. Swap là thao tác chủ động đổi vị trí hai word. Break tách liên kết nhiều từ vào một note thành các nhóm word riêng rồi đẩy suffix sang slot note tiếp theo.

Thuật toán suffix tạo danh sách note slot theo thời gian/ID, cố định prefix, đặt nhóm đang sửa tại target, dịch suffix theo thứ tự ổn định. Nếu thiếu slot cuối, trả danh sách unresolved word còn nguyên text và ID để người dùng xử lý. Không tạo pitch bằng cách đếm từ.

Test bớt/suy/Hôm, Tim/em, hai word cùng note, kéo qua bar, cuối bài, target bị xóa và undo. Assert tổng word ID chỉ đổi khi insert/delete. Assert kéo word giữ nguyên các note nguồn. Popup phải liệt kê mọi word liên quan tới note được chọn.

### P05 — Audio, MIDI và chứng cứ thời gian

Owner BE/audio. Tái sử dụng pipeline và dữ liệu spectral hiện có. Hàm build_alignment_evidence(source, midi_notes, words, frames) trả bảng theo sourceNoteId.

1. Quy đổi frame spectral, sample vocal và tick MIDI bằng metadata nguồn.
2. Lấy onset/offset gợi ý từ voiced probability, năng lượng và spectral change.
3. Lưu các mốc MIDI, acoustic, Whisper riêng cùng độ tin cậy.
4. Chỉ tạo đề xuất thay note khi có đủ chứng cứ. Ghi lý do và chênh lệch sample/pitch.
5. Các đoạn vocal im lặng giữ khoảng nghỉ. Âm tiết phụ âm vô thanh cần xét cả lân cận hữu thanh.
6. Engine nặng chạy theo job, kết quả cache theo hash nguồn/model/settings. Release model sau job khi cấu hình yêu cầu.

Test file stereo 48kHz và mono 44.1kHz có cùng duration. Kiểm bug duration 9 phút so với nguồn khoảng 5 phút bằng frameCount/sampleRate, channel interleave và resampling. Playback luôn dùng audio.currentTime làm clock.

### P06 — Trường độ, tie và luyến

Owner BE âm nhạc. Tái sử dụng refined_output.py và export_musicxml.py. FE durationGlyph nhận projection đã tính.

Hàm classify_note_relation(left, right, evidence, word_links) trả repeat/tie/slur/separate/unresolved cùng lý do. Tie cần cùng pitch và sự liên tục của một âm được giữ hoặc fragment qua bar. Slur/melisma cần cùng âm tiết và thay pitch bền vững. Hai từ cùng chính tả cần thêm timing/audio và chỉnh sửa chủ động để quyết định nối.

Hàm spell_duration(start_beat, end_beat, meter, policy) phân rã độ dài thành ký hiệu, dấu chấm và ties theo nhịp. Thời gian playback giữ mốc audio, written duration là projection có sai số quantization được ghi lại. Threshold thay pitch và minimum stable duration phải được hiệu chỉnh trên đoạn nghe mẫu, lưu trong policy version.

Test nốt móc kép thật, nốt đen gần đúng, nốt trắng, dotted, tuplet, crossing bar, vibrato và melisma thật. Assert tổng written beats khớp khoảng đã quantize, tie cùng pitch, word không mất sau split/merge. QC nghe đoạn đã đánh dấu trước khi chấp nhận policy.

### P07 — Chord flow

Owner BE. Hàm parse_lyric_chord_refs(text) giữ token {Cadd9}, slash chord và lineId, anchor word kế tiếp. Hàm apply_chord_command xử lý symbol, pitches, thời gian và move suffix trong transaction.

Ref chord tạo candidate có provenance. Vị trí final dựa onset/harmonic evidence và manual edit. Trong bar có thể 1–3 hoặc nhiều chord event hợp lệ. Tổng span được giới hạn theo bar và các khoảng chuyển tiếp, phép split giữ tổng thời gian.

Test slash chord, chord trước cuối câu, ba chord trong bar, kéo qua bar, sửa popup, undo và transpose. Trên score, chord dùng baseline Y của số bar, X theo onset thực tế. Resolver xử lý collision với số bar và chord lân cận.

### P08 — Timeline năm lớp

Owner FE. Tái sử dụng renderAudioFlow và cơ chế drag hiện có sau P03.

Layer 0 ruler bars. Layer 1 note chips. Layer 2 word chips. Layer 3 piano roll có pitch scroll. Layer 4 waveform. Dùng cùng timeToX(sample), origin và horizontal viewport từ projection. Zoom giữ sample dưới cursor ở cùng vị trí màn hình. Chỉ vùng đang nhìn được render.

Drag note gửi start/end/pitch command. Drag word gửi word command. Waveform cho seek, loop và selection trên nguồn. Piano roll khởi tạo vào octave chứa median pitch, các octave khác cuộn được. Chiều cao chip lấy token plus padding 8px trên/dưới.

Test pointer capture, drag ra ngoài viewport, Esc, touch, zoom rồi drag, cả hai tab sau edit. Kiểm note đầu, giữa và cuối khớp X với waveform tại cùng sample.

### P09 — Templates và pagination

Owner BE layout/FE render. Tái sử dụng assets score layout engine và các hàm width hiện có. Chuyển projection đã ổn định sang backend theo P03.

Hàm measure_event_width(event, metrics) dùng max của glyph bounds, lyrics/chord label bounds, accidentals và khoảng an toàn. Hàm choose_bar_template(min_width, override) chọn X/S/M/L theo token. Hàm pack_systems(bars, page_content_width) xếp liên tiếp nhiều bars khi tổng minimum width đủ. Hàm paginate_systems(systems, page_geometry) xét cả lyrics, chords và footer.

Override X/S/M/L là mong muốn chiều rộng, min-width chống va chạm vẫn áp dụng. Nếu một bar không đủ ngang, trả trạng thái cần nới/reflow có chỉ báo. Scale score 0.9 áp dụng vào vùng nhạc, khổ giấy A4 giữ 1.0. Tránh ép một bar thành một dòng trên toàn bài.

Test bar ít/nhiều chữ, nhiều accidentals, melisma, lyric chip edit rộng hơn text, page cuối, title dài. Assert mọi bounding box nằm trong content rectangle và không đè footer.

### P10 — Preview, PDF và UI Denoise

Owner FE/QC. Xuất dùng cùng revision và page projection với preview. Trước in đợi font readiness và tất cả page cần xuất. Mỗi A4 một container, footer tên bài/tác giả và số trang. Chữ BPM căn đầu khuông. Xóa viền SVG và thông tin trùng theo ticket.

Một topbar có File/Edit/Preview/Add/Format. Status bar gắn app container. Thanh phát chỉ giữ playback/seek/volume liên quan. Lyrics sidebar giữ line breaks và refresh icon tiêu đề. Font/control tokens lấy từ hệ thống Denoise sau đo đối chiếu thực tế.

Test PDF bằng mở file đã xuất và render từng trang. So page count, note/word ID coverage và hình với preview. Test từ tab audio và score, font cache lạnh, trang cuối. Screenshot lỗi trắng phải trở thành regression.

### P11 — Session folder, launcher và nghiệm thu

Owner Platform/BE/QC. LocalSessionStore khám phá sessions/{sessionId}, xác minh UUID/manifest, sync DB idempotently. File audio ở audio/vocal, lyrics .md, MIDI .mid, export có revision. Dữ liệu cũ migrate có backup và báo cáo mapping.

quickstart.bat khởi động các dịch vụ cần thiết, kiểm health trước mở UI, ghi log PID/port để chạy lại không nhân đôi. Link online phải kiểm từ đường Internet và giới hạn truy cập đúng app được phép.

Nghiệm thu hai bài Cứ Mãi Thế Thôi và Bông Hoa Mới gồm mở folder → load session → edit mỗi tab → play/seek → reload → PDF → mở PDF. Lưu phiên bản input, command log và ảnh. Model engine chỉ gọi lại khi input/settings đổi hoặc user refresh.

## Cổng thực thi và giới hạn

| Quy tắc | Phạm vi | Ngoại lệ | Enforcement/fail | Bằng chứng |
|---|---|---|---|---|
| Biến runtime phải khai báo | Inline JS/assets | Global asset đã khai báo readonly | ESLint no-undef error | test:lint và lint |
| Hooks đúng thứ tự | React source | Không có trong component | rules-of-hooks error | test:lint |
| SSOT BE | Command/domain | Tính tọa độ hiển thị và gesture tạm ở FE | API tests + review dependency | Hai tab/reload/concurrency tests |
| Token visual | Component mới/sửa | Tọa độ âm nhạc tính từ dữ liệu | AST token rule còn cần bổ sung | Chưa tuyên bố gate này hoàn tất |
| Chất lượng âm nhạc | Refined output | Trường hợp unresolved hiện rõ | Audio/reference review | Đoạn nghe và provenance |
| Trang/PDF | Toàn tài liệu | Trang cuối có thể ít hệ | Bounding boxes + visual QA | PDF và ảnh từng trang |

ESLint hiện cưỡng chế được phần JS/TSX ở bảng. Các quy tắc Python, giao dịch DB, độ đúng âm nhạc và visual cần các cổng tương ứng. Không được lấy lint pass làm bằng chứng tất cả yêu cầu sản phẩm đã đạt.

## Checkpoint 5W + 3Q

What — khôi phục entry point, cổng lint, triển khai dần một SSOT cho hai tab.
Where — repo ScoreLocal_V5_2_macOS, session dữ liệu và nguồn Denoise được nêu trong ticket.
When — mỗi task kiểm ngay sau thay đổi, audit baseline ngày 25-11-2026.
How — dependency P00–P11, phép thử input/output cụ thể, transaction và projection.
Who — owner từng task ở trên, QC độc lập theo framework khi nguồn lực khả dụng.
What missing — kiểm end-to-end hai bài, hội tụ command API, nhạc lý và PDF.
What bottleneck — logic FE/BE còn trùng, nhiều đường DB, báo cáo cũ thiếu bằng chứng hiện hành.
What ok — lint inline và ba phép thử gate đã chạy qua trên máy local.

## Đề xuất chờ người dùng xác nhận — editor theo bar/grid (28-11-2026)

**Trạng thái:** ☐ Not done, giai đoạn 1 (yêu cầu và đánh giá tác động); chưa sửa hành vi sản phẩm. Mốc đầu vào là commit `89f2d9d0`, ảnh editor người dùng gửi 28-11-2026, framework `E:/Work Hold/.instruction/instructions-main/instructions-main/framework/CHU-TRINH-XAY-DUNG.md` đã đọc trên đĩa. Mã chu trình `CYCLE-NOTATION-GRID-20261128`. Owner triển khai: ScoreLocal FE/BE; Denoise FE sở hữu vỏ trang. QC kiểm chứng độc lập sau triển khai.

### Quy tắc SSOT đề xuất

- Audio source (hash, sample rate, sample count) bất biến. Mọi thời điểm hiển thị quy đổi về sample của audio. BPM/tempo map dựng vạch bar và beat, không tự đổi thời điểm của nốt/words đã lưu.
- Note event có ID, pitch, `startSample`, `endSample`; word có ID, thứ tự lyrics, `attachedNoteIds`. **Một piano roll là vùng Notes + Words duy nhất**: mỗi note là một khối có chữ bên trong, cùng X/Y/time. Không có lane Notes/Words riêng hay một duration thứ hai chỉ để vẽ word.
- Một word gắn một note: word và note có cùng hai mép hiển thị. Melisma có một word gắn nhiều note liên tiếp: word trải từ mép đầu note đầu đến mép cuối note cuối, các note giữ riêng ID. Nếu một note có hai word mà chưa có tách attack, hiển thị cờ cần xử lý và lệnh Split; không tự xóa hoặc gộp chữ.
- Chord event có ID, symbol, `barIndex` và `slotIndex`. Trong 4/4, mỗi bar có 16 slot: beat 1/2/3/4 bắt đầu ở slot 0/4/8/12. Backend tính sample từ tempo map để phát và vẽ; khi đổi BPM, chord giữ tọa độ bar/slot. Đây là ngoại lệ có chủ ý so với note/word neo vào audio sample.
- Gesture FE chỉ giữ preview tạm. Khi thả chuột, gửi command có `expectedRevision`; BE xác thực thứ tự, link, pitch, sample và grid, tính projection mới rồi trả về. Hai tab render cùng revision đã chấp nhận. Undo/redo là command, không tự sửa bản sao FE.

### Phạm vi UI và hợp đồng tác vụ

| ID | Giao diện / tác vụ | Command hoặc projection | Acceptance chính |
|---|---|---|---|
| REQ-G01 | Trong Denoise dùng một hàng tài liệu (Back, tên bài, File/Edit/View/Insert/Format), một toolbar theo tab (icon và tooltip), tabs, page bar chỉ ở Transcription, status bar mỏng ở cuối vùng tài liệu; audio transport cố định riêng. Gom nút Split/Duplicate/Tie/note kind, chord, snap, zoom và Retranscript theo nhóm; mỗi lệnh có đúng một vị trí chính. | `NotationScorePage.tsx`, ScoreLocal `index.html` CSS/DOM; dùng token Denoise và icon SVG có accessible name. | Ở 1366×768 và 390px không tràn, không lặp action hoặc thông tin; keyboard/tooltip/focus rõ. |
| REQ-G02 | Piano roll tăng row height; **một note là một khối bo góc, chữ nằm ngay trong khối đó** (ảnh người dùng gửi 28-11: “Qua”, “Phố” là hai khối kề nhau cùng hàng D5). Cột trái sticky hiển thị phím/pitch theo từng hàng. Bỏ lane Notes và Words tách rời. Bên dưới chỉ có Chords rồi Waveform. Word dài khi zoom nhỏ hiện ellipsis/tooltip, không kéo giãn thời gian thật. | Projection gồm `noteId`, `wordIds`, `startSample`, `endSample`, pitch và trạng thái tie/melisma. | Hai word cạnh nhau cùng pitch vẫn là hai note ID và hai mép độc lập; không chip chồng hoặc rơi ngoài, không mất từ. |
| REQ-G03 | Mép trái/phải của note body chứa word kéo được trực tiếp trên piano roll. Với link 1:1, mép note và word là một. Với melisma, word trải qua nhiều note có mép đầu/cuối từ note biên; kéo vượt attack kế tiếp bị chặn, có lệnh Ripple riêng nếu muốn dời chuỗi sau. | `resize_note`, `resize_word_span` (BE quy đổi sang note ID), `move_note`, `move_word_link`; preview bằng pointer capture, commit một command ở pointerup. | Mép composite note trùng thời gian word linked sau zoom/scroll/reload; không tạo duration âm, overlap ngầm hay link mồ côi; undo khôi phục cả hai tab. |
| REQ-G04 | Waveform kéo để tạo selection có hai mép chỉnh được, click seek, double-click phát selection, Space+drag pan; chuột phải trên selection mở context: nghe/loop, chọn note hoặc word gần vùng, Link/Unlink, Split tại mép/cursor. Menu hiển thị thời gian và ID trước khi áp dụng. | Selection là UI state; `link_word_note`, `unlink_word_note`, `split_note_at_sample`; BE kiểm sample thuộc audio và bảo toàn word order. | Không nhầm drag selection thành seek; vùng chọn giữ đúng sample khi zoom; link đúng nốt/từ rồi cả hai tab và reload đồng nhất. |
| REQ-G05 | Ruler hai tầng: số bar và beat 1–4; vạch slot 1/16 khi đủ zoom. Một trục X dùng chung cho ruler, piano roll Notes+Words, Chords và waveform. Chord kéo theo slot, nhiều chord trong một bar được; chord flow về sau giữ thứ tự. Note/word edit snap 1/16 theo bar tương ứng. | BE xuất bar boundaries + slot-to-sample map từ tempo map; `move_chord_to_grid`, `move_note_to_grid`, `resize_note_to_grid`; migration chord từ `startSample` cũ sang bar/slot với provenance. | Bar 8 có 16 vị trí hợp lệ, slot 0/4/8/12 đúng beat 1–4; không có chord đứng giữa slot; tempo change và bar cuối vẫn đúng; audio bytes không đổi. |
| REQ-G06 | Gộp horizontal viewport thay cho nhiều `scrollLeft` riêng; bar number sticky theo chiều dọc, playhead và selection đi xuyên ruler → piano roll Notes+Words → Chords → Waveform. Chỉ dựng chip trong vùng nhìn thấy cộng buffer để tránh lag. | Shared `sampleToX`/`xToSample`, `sampleToGrid`/`gridToSample` từ projection; render viewport, drag preview bằng transform/RAF. | Zoom giữ sample dưới con trỏ; không drift giữa vùng; kéo trong bài 552 note/559 word không re-render toàn score mỗi frame. |

### Thứ tự triển khai và kiểm chứng từng bước

1. **P12-A — Baseline:** lưu ảnh/đo chiều cao thanh, số nút trùng, scroll/zoom drift, thời gian drag và render với hai session thật; chụp trường hợp bar 8 và “nguôi đi”. Không đổi dữ liệu session.
2. **P12-B — BE contract:** thêm grid projection và command ID riêng cho link/resize/split/chord; migration idempotent từ chord sample cũ; test 4/4 bar 8, tempo change, melisma, hai word một note, conflict/retry. Entry point `refined_output.py`, `session_store.py`, `server.py`.
3. **P12-C — Geometry:** một time axis + một scroll container; ruler theo bar/beat/slot và zoom neo sample. Test pixel alignment tại đầu/giữa/cuối bài và mọi mức zoom.
4. **P12-D — MIDI composite:** hàng pitch lớn và word chip lồng trong note; chọn/resize/drag bằng command mới. Test ID, độ dài, collision, chain, undo/redo, reload và đồng bộ Transcription.
5. **P12-E — Waveform:** selection, context menu và link/unlink/split theo sample; test seek/loop, kéo ra ngoài viewport, chuột phải, bàn phím và audio nguồn không đổi.
6. **P12-F — Chords:** snap 1/16, nhiều chord/bar, audition và ký âm theo projection; test bar 8 và thay BPM.
7. **P12-G — UI shell:** gom menu/toolbar/page/status theo Denoise, icon + tooltip, responsive và accessibility; bỏ các nút/badge trùng sau khi toàn bộ chức năng đã chuyển chỗ.
8. **P12-H — Nghiệm thu:** `npm ci`, `npm run test:lint`, `npm run lint`, Python command/refined tests, browser E2E hai tab, playback, save/reload, PDF và visual so với baseline. Chỉ ghi Done khi từng acceptance có bằng chứng ở revision hiện hành.

**Bố cục đã được người dùng chốt:** ruler → piano roll gộp Notes + Words → Chords → Waveform. Thêm/sửa note và word trực tiếp trên piano roll, cùng một command vào SSOT. Với snap 1/16, thao tác sửa mới dùng grid; note/word đã import giữ sample gốc cho tới khi người dùng chạy Quantize riêng, để không tự dịch attack khỏi audio.

### Đặc tả code cho P12 — chỉ là proposal, chưa bật tính năng

**Đường đi dữ liệu duy nhất:** `source audio + project revision` → `session_store.py` nhận command → `refined_output.py` chuẩn hóa và dựng bar/slot projection → SQLite commit nguyên transaction → API trả revision và projection → cả Notation/Transcription vẽ lại từ response. FE chỉ đổi vị trí pixel trong lúc kéo để preview; không tự sửa `project.notes`, `project.project.chords` hoặc `attachedNoteIds` trước khi BE chấp nhận. Các hàm cũ `pushCommand()` và `replace_project` vẫn có thể phục vụ thao tác chưa di trú nhưng mọi thao tác P12 phải đi typed command. Không có hai bản ghi MIDI/word/chord độc lập theo tab.

#### Cờ triển khai và cài đặt

| Tên cờ/cài đặt | Chủ sở hữu, mặc định | Điều kiện bật và tác dụng | Khi tắt hoặc rollback |
|---|---|---|---|
| `editor.typedCommandsV2` | BE capability, `false` | Bật sau migration và test 409/retry; cho phép `resize/move/split/link/chord` qua `session_store.apply_command`. Là tiền đề mọi cờ sửa dữ liệu ở dưới. | UI ẩn gesture mới; command V2 trả 403 `feature_disabled`, dữ liệu V1 còn đọc được. |
| `editor.barGridV2` | BE capability, `false` | BE phát `barGrid` gồm ID bar, boundary sample, beat và slot; tiền đề snap/ruler/chord. | FE dùng ruler hiện tại, không ghi slot mới. |
| `editor.compositeMidiWords` | FE capability, `false` | Cần `typedCommandsV2`; render một note body chứa word label bằng cùng `wordId/noteId`; ẩn hai lane Notes/Words cũ. | UI V1 vẫn có lanes cũ để rollback, nhưng khi flag ON chỉ thấy một piano roll. |
| `editor.waveformRangeTools` | FE capability, `false` | Cần `typedCommandsV2` + `barGridV2`; bật range, context link/split. | Waveform chỉ seek/play như hiện tại. |
| `editor.chordGridV2` | BE + FE capability, `false` | Cần `typedCommandsV2` + `barGridV2`; chord dùng `barId,slotIndex`, nhiều chord/bar. | Chord cũ read-only theo sample projection; không downgrade DB hoặc mất chord. |
| `editor.sharedViewport` | FE capability, `false` | Ruler, lanes, piano roll, waveform dùng một scroll/zoom controller; nên bật trước composite. | Các scroll hiện hành vẫn hoạt động; không giữ hai controller đồng thời. |
| `editor.virtualizeLanes` | FE capability, `false` | Bật sau `sharedViewport`, chỉ mount phần nhìn thấy + buffer 1 viewport. | Render toàn bài như cũ để cô lập lỗi interaction. |
| `editor.compactChrome` | Denoise + Score FE, `false` | Bật sau kiểm tra action parity, icon, tooltip, responsive; đổi vị trí toolbar. | Khôi phục chrome cũ mà không đổi dữ liệu. |
| `snap.enabled` | UI preference, `true` khi Grid V2 bật | Kéo/sửa mới snap; toggle toolbar, không âm thầm sửa note import. | Gesture gửi sample gốc; BE vẫn kiểm bounds và link. |
| `snap.slotsPerQuarter` | BE constant + capability, `4` | 4/4 có 16 slot/bar; 6/8 có 12 slot/bar. Không coi `16` là hằng số cho mọi meter. | Không áp dụng khi không có grid. |
| `editor.quantizeImported` | Tác vụ riêng, `false` | Chỉ chạy sau nút Quantize + review sai lệch sample; lưu từng thay đổi bằng command. | Import giữ nguyên sample/time của audio. |
| `editor.ripple` | UI command option, `false` | Chỉ bật rõ trong tool để dời chuỗi phía sau; BE xử lý trong một transaction. | Resize/move không dịch chuyển event khác. |

Capability lấy từ API theo session và version, không lấy từ `localStorage`; FE chỉ lưu zoom, vị trí scroll, active tool và trạng thái bật snap/ripple như preference. BE là nơi quyết định cờ ảnh hưởng dữ liệu. Không cho bật cờ phụ khi thiếu tiền đề. Mọi response chứa `schemaVersion`, `revision`, `capabilities`; session cũ đọc được trước và sau migration. Có thể bật theo một session thử nghiệm trước hai session thực, đo log, rồi bật rộng; rollback chỉ tắt UI/command mới, không xóa migration.

Định nghĩa cụ thể: cấu hình BE `EDITOR_V2_ENABLED=false` là khóa tổng; bảng/cột `session_editor_features` trong SQLite chứa các cờ `typedCommandsV2,barGridV2,chordGridV2` theo session cùng `schemaVersion=2`; API trả giao của khóa tổng và cờ session. Cờ thuần trình bày `compositeMidiWords,waveformRangeTools,sharedViewport,virtualizeLanes,compactChrome` nằm trong cấu hình FE nhưng chỉ hiện nếu capability BE tương ứng có mặt. Không rải string cờ ở JSX/DOM: một `EditorCapabilities` object và hàm `canUse(feature, sessionCapabilities)` quyết định tất cả. `snap.enabled`/`editor.ripple` là preference gửi kèm từng command, không ghi như tính chất của note.

#### BE/DB: tệp, hàm, schema và phép tính

1. `refined_output.py`: tách `_bar_grid` hiện tại thành `build_bar_grid(source, tempo_map, meter)` trả `barId`, `index`, `startSample`, `endSample`, `beats`, `slots`. Tạo `grid_to_sample(barId, slotIndex)` bằng tích phân tempo từng đoạn trong bar, `sample_to_grid(sample, rounding)` là hàm ngược với tie-break về slot sớm hơn. Slot có tọa độ hữu tỉ theo beat; sample nguyên chỉ là projection. Bar cuối ngắn vẫn nhận slot hợp lệ nằm trong duration; không sinh slot sau EOF. Thêm `project_editor_projection()` trả note/word/chord ID và khoảng sample, link cùng `barGrid`; kiểm monotonic, unique ID, boundary và audio hash.
2. `session_store.py`: thêm migration idempotent `editor_schema_v2`. Chord cũ `startSample` được ánh xạ vào bar/slot gần nhất, giữ `legacyStartSample` và `migrationDeltaSamples` để audit; chord mới chỉ lưu `barId,slotIndex` làm tọa độ chuẩn. Không thay nguồn audio, note, word, lyrics bằng migration này. Tăng revision một lần cho migration có thay đổi; transaction rollback nếu chord ngoài duration hoặc tempo map thiếu. `get_session()` đọc V1/V2 và trả một projection thống nhất.
3. `session_store.apply_command()`: dùng dispatch map thay nhánh logic FE. Thêm validator chung `check_expected_revision`, `check_command_idempotency`, `require_editor_capability`, `check_audio_bounds`, `check_grid_position`, `check_flow_invariants`. `commandId` retry phải trả cùng result; 409 trả revision hiện tại, 422 trả mã lỗi có `entityId/field`, không ghi nửa transaction. `_validate_editor_snapshot()` giữ cho legacy nhưng không là đường P12.
4. `server.py`: expose `GET /api/sessions/{id}/editor-projection` và route command hiện hành với typed payload; nội dung response là `{schemaVersion, revision, commandId, accepted, projection, warnings}`. Có `GET /api/sessions/{id}/editor-capabilities` hoặc gộp vào projection để FE gate. Nếu API hiện có đổi tên thì dùng đường hiện hành, không tạo endpoint trùng chỉ để đổi URL.
5. `assets/js/project-commands.js`: giữ queue/retry `expectedRevision` hiện có, thêm `submitTypedCommand(type,payload)`; dedupe click/drag bởi `commandId`; 409 fetch projection rồi hiển thị conflict, không tự replay gesture trên dữ liệu mới; 422 trả marker vào đúng chip. Thay đổi projection chỉ xảy ra sau ACK.

**Bất biến BE:** `0 ≤ startSample < endSample ≤ source.sampleCount`; ID không tái sử dụng; thứ tự lyrics không đảo khi link; không xóa word để chữa lỗi thiếu note; note và word linked 1:1 có cùng hình học theo projection; melisma span bằng min/max của các note linked liên tiếp; chord slot thuộc bar và không trùng vị trí trừ khi được hỗ trợ voice riêng; đổi BPM chỉ dịch vạch bar/chord projection, không dịch audio sample/note/word. `refinedOutput` sinh lại và lưu trong cùng transaction trước khi trả ACK.

Projection JSON tối thiểu: `{schemaVersion:2,revision,source:{sha256,sampleRate,sampleCount},barGrid:[{barId,index,startSample,endSample,meter,slots:[{slotIndex,sample}]}],notes:[{id,midi,startSample,endSample,kind,wordIds}],words:[{id,ordinal,text,noteIds,startSample,endSample,reviewFlags}],chords:[{id,symbol,barId,slotIndex,startSample}],warnings:[]}`. `words.startSample/endSample` và `chords.startSample` là giá trị **suy ra**, không lưu làm nguồn sự thật thứ hai. Trường `ordinal` lấy từ lyrics pasted; khi có word chưa gắn note thì để `startSample/endSample=null` và hiển thị “cần gán” thay vì âm thầm bỏ chữ. Sample kiểu integer; bar/slot ID ổn định qua một revision, nếu đổi tempo làm thay đổi cấu trúc bar phải có migration/reconciliation rõ ràng trước khi ACK.

#### Typed command: payload, quyết định phía BE, kết quả

Envelope dùng queue hiện có: `{commandId, expectedRevision, type, payload}`. `requestedSample` là tọa độ thô lấy từ pointer trên waveform/trục X; `snap` là `{enabled, slotsPerQuarter:4}`. BE tự tính `acceptedSample/barId/slotIndex`, không tin tọa độ đã làm tròn từ FE. Kết quả mọi lệnh gồm accepted event IDs, revision và projection mới; FE dùng một renderer cho cả hai tab.

| `type` và payload bắt buộc | BE phải làm | Test bắt buộc |
|---|---|---|
| `insert_note_with_word`: `requestedStartSample,requestedEndSample,midi,wordId? OR newWordText?,snap` | Trong một transaction cấp `noteId`; nếu có `wordId` thì chỉ nhận word chưa gắn và giữ `ordinal`; nếu nhập chữ mới thì tạo `wordId`, chèn đúng vị trí trong lyrics flow/phrase và cập nhật raw source tương ứng hoặc yêu cầu user chọn điểm chèn. Không commit note mồ côi do UI bỏ qua bước nhập chữ. | Double-click vùng trống tạo note + chọn word chưa gắn; reload có cả hai ID; hủy popup không tạo gì. |
| `edit_note_word`: `noteId,wordId,text?,midi?,requestedStartSample?,requestedEndSample?,snap` | Chỉnh trực tiếp phần chữ/pitch/time của composite note, BE kiểm word thuộc note và lyrics order trước commit; sửa text là chỉnh canonical lyrics, không tạo bản chữ riêng trong FE. | Sửa “Qua” không đổi “Phố”; hai tab/PDF cùng cập nhật. |
| `move_note`: `noteId, requestedSample, requestedMidi?, snap, ripple` | Giữ duration, kiểm pitch 0–127, clamp vào audio; snap nếu bật. Nếu `ripple=false`, từ chối va chạm với attack sau thay vì tự đẩy chuỗi. Word link đi theo ID note. | Move note đầu/cuối, pitch, overlap, reload, undo. |
| `resize_note`: `noteId, edge:left/right, requestedSample, snap, ripple` | Giữ cạnh kia, min duration một slot khi snap hoặc một sample khi tắt; cập nhật word span bằng linked note IDs. Không sinh duration thứ hai cho word. | Kéo hai mép tại các mức zoom, melisma, EOF. |
| `resize_word_span`: `wordId, edge, requestedSample, snap, ripple` | Tra note đầu/cuối linked và gọi cùng domain service `resize_note`; nếu word chưa linked hoặc nhiều word chung một attack, trả 422 `requires_link_or_split`. | 1:1 cùng mép; melisma chỉ đổi note biên; shared attack có lỗi cụ thể. |
| `split_note_at_sample`: `noteId, requestedSample, snap, wordDistribution` | BE tạo ID note mới; hai note liền nhau, cùng pitch ban đầu; `wordDistribution` cho phép chọn `keep_left`, `move_right`, `split_shared_words`. Không tự tách chữ chính tả. | “nguôi đi” tách thành hai attack, giữ đủ hai word/đúng thứ tự, undo gộp lại. |
| `duplicate_note`: `noteId, requestedSample, snap, linkPolicy` | BE cấp ID mới; mặc định `linkPolicy=none` và gắn cờ cần gán word, không copy word ID gây hai note cùng sở hữu sai. Có thể chọn melisma rõ ràng. | Không copy ID, không mất word, không phủ overlap. |
| `link_word_note` / `unlink_word_note`: `wordId,noteId,mode:replace/add_melisma` | `replace` chuyển link, không xóa word cũ; `add_melisma` yêu cầu note liên tiếp trong cùng flow; báo conflict khi phá thứ tự lyric. | Kéo “nguôi/đi”, hai word một note, kéo “Hôm” không làm mất “suy”. |
| `move_chord_to_grid`: `chordId,targetBarId,targetSlotIndex,ripple` | Chỉ dùng bar+slot hợp lệ; BE duy trì thứ tự chord flow, `ripple=true` dịch các chord sau nếu slot đích đã có chord; không đẩy note/word/audio. | Bar 8, slot 0/4/8/12, hai/ba chord một bar, bar cuối. |
| `create_chord` / `update_chord` / `delete_chord`: `chordId?,symbol,barId,slotIndex` | Kiểm symbol, vị trí và thứ tự; audition FE phát piano theo pitch set suy ra từ symbol nhưng không thay SSOT; score lấy tên từ projection. | Edit một chord rồi hai tab + PDF cùng tên/vị trí. |
| `quantize_selection`: `entityIds,slotsPerQuarter,previewToken` | Chỉ áp dụng sau BE trả preview sai lệch sample cho từng event và người dùng xác nhận; cấm implicit quantize toàn project. | Nốt gần attack không bị dịch khi chỉ mở session; sai lệch được báo trước. |
| `undo_command` / `redo_command`: `targetCommandId` | BE khôi phục state transaction trước/sau command, cấp revision mới, giữ audio source bất biến. | Undo/redo qua reload và hai tab; conflict 409. |

Nếu code hiện tại đã có lệnh tương đương, tái dùng tên/route cũ nhưng phải đạt cùng hợp đồng. Không triển khai tất cả qua `replace_project`. Với lệnh split/duplicate, UI phải hiển thị preview phân phối word trước khi commit; nếu không đủ thông tin thì lệnh trả lỗi giải thích được và giữ nguyên state.

#### FE: hàm thay thế, event và vị trí giao diện

1. Tách code trong `index.html` thành `assets/js/editor-axis.js` (`sampleToX`, `xToSample`, `gridToSample`, `sampleToGrid`, `zoomAroundPointer`), `editor-viewport.js` (một horizontal scroll owner, rAF playhead, visible range + buffer), `editor-gestures.js` (pointer capture, edge hit testing, drag preview, commit typed command), `editor-projection.js` (selector thuần từ BE projection), `editor-waveform.js` (selection và menu). `index.html` chỉ wiring DOM và gọi render. Các module không tính lại bar grid từ BPM; nhận projection BE.
2. Thay `syncAudioFlowScroll()` (hiện đồng bộ nhiều `scrollLeft`) bằng một container sở hữu scroll X. Thứ tự chỉ là ruler → piano roll Notes+Words → Chords → waveform, cùng content width; cột pitch sticky ở trái và không đi theo scroll X. `sampleToX(xToSample(px))` giữ sai số ≤1px trên ba mốc đầu/giữa/cuối và các zoom Fit, 1×, 4×; zoom quanh pointer giữ cùng sample dưới con trỏ.
3. `renderAudioFlow()` chỉ dựng DOM trong `[visibleStartSample-buffer,visibleEndSample+buffer]`; keys là entity ID ổn định để click không remount toàn trang. Click trực tiếp note body chọn note và word linked; double-click phần chữ sửa word, kéo body sửa pitch/time, kéo mép sửa duration. `renderScore()`/Transcription đọc cùng revision; khi command ACK, cập nhật projection một lần rồi render cả hai. Không gọi `renderAll()` mỗi `pointermove`.
4. `startAudioFlowDrag`/`endAudioFlowDrag`: thêm handle trái/phải trên **một note body**, không tạo ba gesture cạnh tranh ở ba lane; nhận `pointerId`, `setPointerCapture`, ngưỡng drag 4px, rAF transform tạm. `pointerup` chuyển pixel → `requestedSample` và gửi đúng một command. `pointercancel`, Escape, mất focus khôi phục projection cũ. Khi backend trả 409/422, xoá preview và hiện lỗi tại chip. Keyboard: Tab tới chip/handle, Arrow theo slot, Shift+Arrow resize cạnh được focus, Enter mở editor, Escape hủy.
5. MIDI piano roll: row pitch đủ cao cho note body, padding dọc khoảng 8px; **note body chính là chip chứa chữ căn giữa**, không vẽ thêm một chip nhỏ lệch mép trong nó. X trái/phải lấy từ `startSample/endSample`; Y lấy từ `midi`; nhãn phím/pitch sticky ở trái và scroll Y theo quãng C3–C4 hoặc C4–C5, cho đổi octave. Hai note liên tiếp cùng D5 (“Qua”, “Phố” trong ảnh tham chiếu) vẽ thành hai hình chữ nhật kề nhau, mỗi cái có `noteId/wordId` riêng và hai resize handle riêng; không merge chỉ vì trùng pitch. Một word/một note hiển thị trọn khi đủ zoom. Nhiều word chung một note là trạng thái cần Split: hiển thị đủ chữ khi mở chi tiết và cảnh báo trên note, không âm thầm xếp chồng hay bỏ chữ. Note ngắn vẫn theo thời gian thật; text dùng ellipsis/tooltip thay vì ép min-width làm sai trục X. Không render hai hàng overview Notes/Words khi composite ON.
6. Waveform: click dưới 4px seek; drag ≥4px tạo range `[startSample,endSample]`; hai handle resize range; Alt+wheel/toolbar zoom X; Space+drag pan; double-click selection play/loop. `contextmenu` chặn menu browser chỉ trong waveform và mở “Link note”, “Link word”, “Unlink”, “Split”, “Audition”, “Loop”; danh sách target lấy từ projection và hiển thị ID, text/pitch, thời gian. Context action gửi typed command; selection chỉ là UI state.
7. Chords: thay `endAudioChordDrag()` đang đổi `startSample` tự do bằng `move_chord_to_grid(barId,slotIndex)`. Lane cho thấy beat mạnh 1–4 và vạch 1/16 khi zoom đủ; hiển thị symbol trong slot, kiểm overlap cùng vị trí. Click symbol audition piano; kéo chỉ preview slot, không phát nhiều lần. Score renderer và PDF lấy chord from BE projection, không tái tính từ input lyrics.
8. Ruler: `bar number` ở mép trái mỗi bar; hàng beat 1–4; tick phụ 1/16 chỉ khi mỗi slot ≥8px; hover tooltip `bar.beat.slot` và thời gian. Với meter khác 4/4, nhãn beat theo meter, số slot theo công thức trên. Playhead xuyên tất cả lane. Màu/spacing/icon dùng token Denoise, không tạo thanh trạng thái trùng trong khung score.
9. Vỏ trang: `frontend/src/pages/NotationScorePage.tsx` giữ điều hướng và một doc header; `frontend/src/components/layout/Header.tsx` giữ global app header. Score embed chứa menu/toolbar/tabs/page bar/status theo vai trò duy nhất. Các action File/Edit/Preview/Add/Format được liệt kê trong một registry `{id, label, icon, shortcut, enabledWhen, handler}`; menu và icon toolbar cùng gọi registry, không tạo handler đôi. Dời từng action rồi mới bỏ nút cũ; toolbar dùng tooltip và `aria-label` tiếng Việt, shortcut hiển thị trong menu. Bridge iframe nếu cần chỉ dùng message type đã liệt kê, kiểm `origin` + session ID + revision; không gửi code/HTML tự do.

#### Checklist từng thay đổi nhỏ, cờ và bằng chứng trước bước kế

| Bước/commit | Sửa gì, cờ nào được bật | Bằng chứng để qua bước |
|---|---|---|
| P12-00 — chụp baseline | Không bật cờ. Lưu screenshot 1366×768, 1920×1080, 390px; đo số hàng UI, chiều cao, frame time khi drag, alignment bar 8, “nguôi đi”, số render mỗi pointermove, audio seek và PDF hiện hành. Ghi session ID/revision/audio hash. | `docs/plan/architect/evidence/...` có ảnh + số đo, hai session thật được nhận dạng đúng, không ghi vào DB. |
| P12-01 — grid thuần BE | Thêm `build_bar_grid`, hàm đổi sample/grid và unit tests. `barGridV2=false`, chỉ shadow compare với `buildMeasures()` trên hai session. | Boundary mẫu đúng tempo map, bar cuối, 4/4 và 6/8; cùng input cho cùng output; sai lệch được liệt kê. |
| P12-02 — migration chord | Thêm schema V2 và migration transaction. Vẫn tắt `chordGridV2`; log `migrationDeltaSamples` theo chord. | Chạy migration hai lần có cùng kết quả; backup/restore; không đổi audio hash, note IDs, word IDs, lyrics order. |
| P12-03 — typed commands core | Thêm dispatch, revision/idempotency/422; bật `typedCommandsV2` cho session test. | Retry cùng commandId không tạo event hai lần; 409 không ghi; source bất biến; DB và projection cùng revision. |
| P12-04 — note/word commands | Thêm insert-note-with-word, edit-note-word, move/resize/split/duplicate/link/unlink/undo; FE chưa bật gesture. | Test “nguôi đi”, “Hôm/suy”, melisma, shared attack, thêm note gắn word chưa dùng, hủy thêm, overlap, EOF, undo/reload; không mất word hoặc ID. |
| P12-05 — viewport/ruler | Tạo axis và một scroll owner, bật `barGridV2` + `sharedViewport` chỉ session test. | 6 lane lệch ≤1px ở đầu/giữa/cuối; zoom dưới cursor giữ sample; scroll mobile và playback playhead đúng. |
| P12-06 — composite + resize | Bật `compositeMidiWords`; bỏ hai lane Notes/Words khi flag ON; thêm handle note body và editor chữ trực tiếp. Tạo fixture hai note D5 liên tiếp “Qua”/“Phố” đúng mẫu ảnh. | Một note body chứa word; kéo mép phải “Qua” không kéo “Phố” trừ khi bật ripple; kéo note đổi Y nhưng word đi theo note ID; 409/422 rollback preview; chip không chồng ở 3 zoom. |
| P12-07 — waveform | Bật `waveformRangeTools`; range, menu, Link/Unlink/Split. | Click seek khác drag select; loop đúng sample; context menu keyboard/mouse; không ghi audio file. |
| P12-08 — chord grid | Bật `chordGridV2`; create/move/update/delete, audition, score/PDF projection. | Bar 8 có 16 slot, 1–3 chord/bar; chord trên preview và PDF cùng Y/X theo bar/slot; đổi BPM không đổi note/word samples. |
| P12-09 — chrome + performance | Bật `compactChrome`, sau đó `virtualizeLanes`; xoá nút trùng sau khi action parity được kiểm. | 1366×768 và 390px không overflow; các action keyboard/mouse còn chạy; drag không re-render full score mỗi frame; không có thêm scroll lồng ngang. |
| P12-10 — rollout | Bật cờ trên hai session thật sau browser E2E và PDF visual. Update plan/evidence, commit code + plan; không stage file session bị user chỉnh. | Test/lint xanh, playback audible, save/reload hai tab, PDF từng trang đúng, screenshot đối chiếu baseline; feedback user được ghi. |

Mỗi bước chỉ đổi một lớp hoặc một gesture. Khi lỗi, tắt cờ bước đó và giữ dữ liệu đã commit; nếu lỗi migration thì restore backup trước khi mở editor. Không gọi trạng thái “Done” dựa trên unit test thuần: phải nhìn bằng browser thật sau từng bước UI, kiểm có âm thanh và PDF sau bước P12-08/10.

**Test matrix tối thiểu:** (a) mọi flag OFF, session V1 vẫn xem/chơi được; (b) `typedCommandsV2` ON nhưng UI flag OFF, không có gesture lộ ra; (c) session V2 edit, reload, hai tab cùng revision; (d) 4/4, 6/8, tempo đổi giữa bar, bar cuối; (e) một word/một note, melisma một word/nhiều note, hai word/một note chờ Split; (f) duplicate/split/link/undo/retry/409/422; (g) zoom Fit/1×/4×, scroll tới bar cuối, kéo ra ngoài viewport; (h) PDF trước/sau chord edit. `npm run test:lint`, `npm run lint`, Python command/refined tests là gate code; visual QA là gate UI. Tệp evidence ghi lệnh, exit code, screenshot, session revision, audio hash và kết luận pass/fail khách quan.

**Đã rõ từ hai ảnh và yêu cầu tiếp theo:** layout chỉ có ruler → piano roll **Notes + Words gộp** → Chords → Waveform. Chỉnh sửa ngay trên piano roll. Thêm note phải mở bước gắn/thêm word trong cùng thao tác; nếu có word chưa gắn trong lyrics flow thì đề xuất word đó trước, không tự bịa hoặc xóa lyrics của người dùng. Hai note cùng pitch vẫn là hai ID riêng. **Giả định còn lại để triển khai:** snap 1/16 áp dụng cho thao tác sửa mới, còn event import giữ sample audio gốc đến khi Quantize chủ động.

### Checkpoint 28-11-2026 — audio ↔ khuông nhạc, ưu tiên từ yêu cầu mới

**CYCLE-NOTATION-GRID-20261128 / TASK-P12-SYNC-01, ☑ Done cho lỗi playhead bị giữ ở nốt; ☐ Not done cho xác minh attack MIDI so với vocal thật.** Input: `89f2d9d0`, ScoreLocal `index.html`, hai session `02b7bf72…` revision 17 và `41458bed…` revision 3. Không sửa project/audio/session DB. Ảnh kiểm tra: [2026-11-28-playhead-gap.png](evidence/2026-11-28-playhead-gap.png).

- **Finding:** `scoreVoiceSampleAtTime()` trước đây trả `next.start` trước nốt đầu và giữ `previous.end` trong gap >0,12 giây. Vì `updatePlayhead()` và auto-follow dùng giá trị đó, khuông nhạc chạy trước audio khi bắt đầu, đứng yên qua khoảng nghỉ rồi nhảy; waveform/transport vẫn dùng `audio.currentTime`. Bông Hoa Mới có gap 14,320–17,491 giây và 243,597–266,908 giây nên lỗi rất dễ thấy.
- **Fix:** con trỏ score dùng sample từ `audio.currentTime` trừ offset, di chuyển liên tục qua ô nghỉ; ngoài phạm vi bản kí âm thì ẩn thay vì giữ vị trí cũ. Overlay bar-focus cũng lấy audio time thật khi ngoài score. Notation synth chia delay theo `audio.playbackRate` và khởi động lại scheduler khi đổi tốc độ.
- **Đối chiếu dữ liệu:** `ffprobe` xác nhận duration audio Bông Hoa Mới 314,7755 giây và Cứ Mãi Thế Thôi 284,422083 giây, khớp `source.duration`; cả hai offset hiện bằng 0. Trên browser Edge headless, tại 6 note Bông Hoa Mới (1,164–288,205 giây) và 5 note Cứ Mãi Thế Thôi (14,435–264,695 giây), X của notehead bằng X playhead khi seek đúng `startSample`. Trong gap Bông Hoa Mới, X playhead đi 596,32 → 619 → 656,8 → 711,73 khi audio 14,4 → 15 → 16 → 17,3 giây; ở 1,5× audio tiến 1,353 giây trong khoảng 0,95 giây quan sát và con trỏ tiến 51,1px. Sau mốc score 276 giây của Cứ Mãi Thế Thôi, audio vẫn ở 278 giây nhưng cursor score ẩn; đoạn 276–284 giây im lặng ở mức đo RMS −160 dBFS. Score Bông Hoa Mới kết thúc 314,286 giây, trước audio 0,49 giây; phần đuôi này cũng im lặng. Denoise Vite proxy `/score-engine/` và server 8767 cùng trả đúng `index.html` đã sửa.
- **Giới hạn nghiệm thu:** bằng chứng trên xác nhận phép chiếu `sample → notehead/playhead` và playback cursor, **chưa chứng minh MIDI attack đã khớp âm thanh vocal**. Validator hiện chỉ gắn timing flag khi lệch word target >2 giây; ở Bông Hoa Mới có hai link đầu lệch 0,856 và 0,706 giây mà vẫn không bị flag. Sáu note vẫn mang hai word. Cần kiểm chứng onset trực tiếp trên waveform/spectral và sửa link/note bằng command riêng trước khi tuyên bố bản kí âm 1:1 hoàn chỉnh.
- **Gate đã chạy:** `npm ci` pass, `npm run test:lint` 7/7 pass, `npm run lint` pass. Python hệ thống thiếu `mido`, nên `python -m unittest …` fail import; chạy lại bằng `.venv/Scripts/python.exe -m unittest tools.test_refined_alignment tools.test_project_commands` 16/16 pass. Browser Edge headless load audio thật và xác nhận playhead; `git diff --check` pass sau render plan cuối.

### Kế hoạch sửa tiếp P12-SYNC-02 — nốt/từ theo tiếng hát thật

**Trạng thái: ☐ Not done (kế hoạch, chưa sửa dữ liệu).** Đầu vào: commit `83c053d0`, Bông Hoa Mới `02b7bf72-eae1-4e69-9ec2-5f68c2c668c3` revision 17, Cứ Mãi Thế Thôi `41458bed-19e3-49e1-9a40-0c1670e10012` revision 3. Audio SHA-256 lần lượt `12b6c344a53aa8328a75135a248284e067575631ba16ce95418ced43390fc3a6` và `b7d78b5201f423cab13116e19f1d0288b437f2ae1d14386f4143258c171080d7`. Source audio tuyệt đối không ghi đè. Cứ Mãi Thế Thôi hiện không có lyric flow nên chỉ dùng để nghiệm thu audio↔note/bar; kiểm lyric↔note dùng Bông Hoa Mới và fixture có lyrics.

| Bước / owner | Chỗ code và output cụ thể | Trường hợp lỗi và cổng nghiệm thu |
|---|---|---|
| SYNC-02A — Data/QC: baseline bất biến | `tools/audit_session.py` thêm report **chỉ đọc**: source hash/rate/count, offset, tempo map, bar start/end, note start/end, word target/link, score duration; lưu JSON theo session ID/revision trong `docs/plan/architect/evidence/`. Trích 30–50 mốc do người nghe gắn nhãn từ hai session: mở đầu, gap, bar boundary, legato, hai từ/một attack, cuối bài. Ghi timestamp với độ không chắc chắn, không gọi Whisper/MIDI là ground truth tự động. | Nếu DB và `project.json` lệch revision hoặc audio hash đổi, dừng phép đo và nêu nguồn đang dùng. Baseline gồm cả trường hợp `nguôi đi`, `Tim em`/hai từ gần nhau và các gap dài đã thấy. |
| SYNC-02B — BE/Data: một phép đổi thời gian | `score_timeline.py` sở hữu `audio_sample ↔ score_sample ↔ bar/beat` với offset tường minh và tempo map từng đoạn; `refined_output.py` xuất projection versioned cho bar, note fragment, word target và chord. FE `index.html` chỉ dùng projection/API; bỏ phép tính bar/sample trùng hoặc fallback `120 BPM` âm thầm khi nguồn thiếu. Note/word lưu sample tuyệt đối của audio, BPM chỉ thay lưới bar; thay BPM không dịch note/word. | Unit/property test: đầu/cuối bar, tempo đổi giữa bar, partial bar, offset, silence, 44,1/48 kHz, EOF; round-trip sai ≤1 sample do làm tròn. Sau re-open, cùng revision cho cùng projection. Không sinh note ngoài audio. |
| SYNC-02C — QC/Data: đo lệch acoustic | Đọc vocal stem theo cửa sổ 10–20 ms; tính RMS/voice activity, spectral onset và F0 có confidence. Với mỗi attack MIDI, so onset lân cận và F0; với mỗi word, so target Whisper, thứ tự lyrics và attack liên kết. Xuất `timingEvidence` gồm `audioOnsetSample`, `midiStartSample`, `wordTargetSample`, `deltaMs`, `pitchDeltaCents`, confidence và provenance; hiển thị các mốc lên cùng trục X để người nghe đối chiếu. Silence/hiss chỉ là bằng chứng loại trừ, không tự khẳng định có/không có lời. | Một nốt ở vùng im lặng hoặc word trôi sang câu khác phải thành review flag. Không tự kéo toàn chuỗi dựa vào một onset mơ hồ; không sửa cao độ MIDI chỉ vì F0 yếu hoặc luyến. Ngưỡng 2 s hiện tại chỉ giữ như tín hiệu lỗi thô, không dùng để tuyên bố đồng bộ. |
| SYNC-02D — BE: sửa có kiểm soát | `session_store.py` nhận typed command `move_note_time`, `resize_note_time`, `split_note_with_word`, `relink_word`, `set_score_audio_offset`; payload có expected revision, note/word IDs, sample mới, evidence ID. Một transaction cập nhật flow và `refinedOutput`, trả revision mới. Gắn provenance `USER_EDIT`/`AUDIO_REVIEW`; giữ source hash và lyrics wording trừ khi người dùng chủ động sửa text. | 409 không ghi; retry command ID không nhân đôi; 422 cho sample ngoài audio, mất ID, đảo thứ tự word, link đứt. Undo/redo, reload và hai tab cùng revision không mất note/word. Trên session thật chỉ áp dụng sau khi report chỉ rõ từng event cần sửa. |
| SYNC-02E — FE: hiển thị cùng trục | `index.html`: Transcription, piano roll, ruler và waveform lấy cùng projection sample; diagnostic overlay có audio cursor, MIDI attack, word target và onset candidate, có thể tắt. Khi seek/drag, UI preview tạm; sau ACK render từ revision BE. Follow score qua rest/seek/speed 0,5×–1,5×, không giữ vị trí nốt cũ; reflow SVG không thay timestamp. | Browser Denoise `/score-engine/` và ScoreLocal trực tiếp: seek từng mốc thì notehead/playhead trùng ≤1 px sau render; khi playback, sai khác con trỏ–audio tối đa 2 animation frames, không tích lũy drift sau 5 phút. Cả hai tab, zoom/Fit, page turn, gap và đầu/cuối audio phải cho cùng bar/time. |
| SYNC-02F — QC: gold set và kết luận | So từng attack/word rõ onset với nhãn nghe độc lập; bảng trước/sau có số đúng, sai, không xác định và ví dụ. Đối với onset rõ, mục tiêu median lệch ≤80 ms, p95 ≤180 ms; trường hợp legato/melisma và hơi thở ghi riêng, không ép vào ngưỡng. Rà trực tiếp audio bằng nghe + waveform/spectral, render PDF để kiểm vị trí bar/note/lyric sau sửa. | Không đánh dấu bản ký âm 1:1 nếu còn note ở vùng im lặng, word mất, hai word trên một attack chưa quyết định Split/Link, hoặc audio/PDF không cùng revision. Lint/tests/browser/PDF đều cần evidence của commit cuối; session gốc không bị test ghi đè. |

**Thứ tự triển khai:** A → B → C → D → E → F. Có thể làm overlay read-only của E sau B để xem evidence của C; mọi gesture ghi dữ liệu phải chờ D. Cờ `sync.timingEvidenceV1=false` và `sync.timeCommandsV1=false` mặc định; bật lần lượt trên temporary session sau khi test BE, rồi mới trên hai session thật. Khi flag tắt, giữ playback và projection hiện có; không tự migrate note time. Mỗi bước cập nhật đúng hàng trên thành ☑ Done chỉ khi có artifact và bằng chứng của revision hiện hành.

#### Checkpoint SYNC-02A.1 — baseline cơ học đã hoàn tất, nhãn nghe vẫn chờ

**☑ Done cho audit chỉ đọc; ☐ Not done cho 30–50 nhãn nghe.** Owner Data/QC; input commit `83c053d0`, hai session/revision và audio hash ở trên. Entry point mới `tools/audit_score_timing.py`, test `tools/test_audit_score_timing.py`; sửa import của `tools/test_audit_session.py` để cả bộ audit chạy cùng lệnh. Tool chỉ đọc SQLite snapshot, `project.json`, manifest và audio; từ chối snapshot lệch hoặc hash audio khác. Output chứa mọi bar boundary, note sample, word target/link, RMS 120 ms trước/sau attack và review queue. Ngưỡng năng lượng tương đối và chênh word target ≥300 ms chỉ **xếp hàng để nghe**, không kết luận onset hoặc sửa MIDI.

- [Bông Hoa Mới: JSON gzip revision 17](evidence/timing-audit-bong-hoa-moi-2026-11-28.json.gz): 110 bar, 553 note, 559 word, 11 ứng viên (3 năng lượng thấp, 2 word target lệch, 6 note có hai word). Nốt ở 266,908 s bị gắn cờ −160 dBFS trong cửa sổ 120 ms nhưng vocal bật lại gần 267,0 s; cần nghe/spectral trước khi coi là lỗi.
- [Cứ Mãi Thế Thôi: JSON gzip revision 3](evidence/timing-audit-cu-mai-the-thoi-2026-11-28.json.gz): 92 bar, 519 note, chưa có lyrics, 9 ứng viên năng lượng thấp. Ba note đầu ở 14,435; 14,975; 17,565 s đo lần lượt −79,2; −81,8; −72,0 dBFS; năng lượng vocal tăng rõ gần 20,8–21,0 s. Đây là nghi vấn MIDI có note trong đoạn stem gần im lặng, **chưa tự xóa**.
- Failure path đã thử: fixture sai snapshot bị từ chối; audio hash đổi bị từ chối; fixture có một note ở âm thanh và một note ở im lặng tạo cờ đúng, word target lệch 500 ms được ghi, bytes của source không đổi. Test suite audit/refined/command chạy 20/20 bằng `.venv/Scripts/python.exe -m unittest tools.test_audit_score_timing tools.test_audit_session tools.test_refined_alignment tools.test_project_commands`.

**Bước tiếp theo tập trung:** nghe và đánh dấu các ứng viên đầu, nhất là 14–21 s của Cứ Mãi Thế Thôi; đối chiếu F0/spectral trước khi quyết định note thật hay nhiễu. Sau đó mới khóa `audio_sample ↔ bar/beat` ở SYNC-02B. Không dùng hai JSON này làm bản “ground truth” hoàn chỉnh.

#### Checkpoint SYNC-02A.2 — bộ nghe và bằng chứng acoustic, 28-11-2026

**☑ Done cho công cụ/bộ rà chỉ đọc; ☐ Not done cho nhãn nghe độc lập, SYNC-02B và nghiệm thu 1:1.** `CYCLE-NOTATION-GRID-20261128 / TASK-P12-SYNC-02A.2`, liên kết SYNC-02A/C; input `d2fe497d`, Bông Hoa Mới revision 17, Cứ Mãi Thế Thôi revision 3, cùng SHA-256 đã ghi ở SYNC-02A.1. Owner triển khai Data/QC tooling; chưa có reviewer nghe độc lập hoặc xác nhận G2/G3. Phạm vi là chuẩn bị bằng chứng cho các nghi vấn ở checkpoint trước, không thay đổi thuật toán editor, timeline hay session.

- Entry point `tools/review_score_acoustics.py`: tái dùng audit kiểm snapshot/hash/duration; tính RMS cửa sổ 20 ms, bước 10 ms, spectral flux và ứng viên cao độ autocorrelation 40 ms. Periodicity ≥0,8 chỉ là mức tương quan, **không phải xác suất có tiếng hát**. Pitch bị bỏ ở vùng dưới ngưỡng năng lượng; octave, legato, nhạc cụ và hơi thở vẫn cần nghe. Mỗi entry giữ note/word ID, audio sample, revision, hash nguồn và hash tool. `audioOnsetSample` của người nghe để `null`, không tự lấy peak gần nhất làm nhãn thật.
- Output: **41 mốc** (21 Bông Hoa Mới, 20 Cứ Mãi Thế Thôi), gồm mọi note bị gắn cờ, trường hợp lyrics “nguôi”/“Tim”, đầu/cuối và phủ thời gian. Số lượng tối thiểu 20/bài không được làm rơi trường hợp bắt buộc. Mỗi mốc có PNG, WAV mono 8 kHz giữ gain, JSON đo và nhãn `PENDING`. Hai packet đầy đủ ở [Bông Hoa Mới](../../../local_data/acoustic-review-2026-11-28/bong-hoa-moi/README.md) và [Cứ Mãi Thế Thôi](../../../local_data/acoustic-review-2026-11-28/cu-mai-the-thoi/README.md), thuộc `local_data` không commit. Các báo cáo đo được giữ trong Git: [Bông Hoa Mới JSON gzip](evidence/acoustic-review-bong-hoa-moi-2026-11-28.json.gz), [Cứ Mãi Thế Thôi JSON gzip](evidence/acoustic-review-cu-mai-the-thoi-2026-11-28.json.gz).
- **Finding có giới hạn:** tại ba attack 14,435 / 14,975 / 17,565 s của Cứ Mãi Thế Thôi, cả 12 frame trong 120 ms sau từng attack đều không có pitch candidate đủ điều kiện; RMS frame lớn nhất lần lượt −76,12 / −77,80 / −67,19 dBFS. Trên [phổ 13–23 s](evidence/acoustic-focus-cu-mai-the-thoi-2026-11-28.png), frame đầu vượt ngưỡng năng lượng ở 20,87 s, pitch candidate đầu ở 21,15 s ([dữ liệu](evidence/acoustic-focus-cu-mai-the-thoi-2026-11-28.json.gz)). Đây là bằng chứng cần rà ba note, chưa đủ để xóa hoặc dời. Ở attack 118,375 s bị cờ năng lượng thấp, vẫn có 3/12 frame periodic: cờ năng lượng không tương đương “không có tiếng hát”.
- **Bông Hoa Mới:** tại note 266,907664 s, 12 frame đầu bằng −160 dBFS và không có pitch; frame đầu sau gap vượt ngưỡng ở 267,04 s, khoảng **132 ms sau attack MIDI**. Đây là mốc đo tự động, chưa là onset do người nghe xác nhận. Không sửa note, link, lời hay MIDI nguồn.
- Failure paths/verification: **25/25 tests pass**, gồm silence/quiet tone/noise không gán pitch, tone 440 Hz và attack biết trước, absolute audio time/offset, EOF không padding, giữ mọi review flag, output không được nằm trong cây sessions, không ghi đè thư mục nhãn đã có, packet round-trip và hash bytes nguồn bất biến. CLI cũng tái kiểm snapshot/hash sau phân tích để từ chối session thay đổi giữa chừng. Đã kiểm ảnh mốc 14,435 s, toàn vùng 13–23 s và 266,908 s. So hash trước/sau toàn bộ **17/17 tệp** của hai session không đổi; session `137f04d3…` đã dirty từ trước và nằm ngoài công việc này. Không đổi JS/UI/runtime/PDF nên các gate lint/browser/PDF không áp dụng cho checkpoint công cụ này; không dùng kết quả này để thay nghiệm thu các phần đó.
- Nguồn hướng dẫn: framework `CHU-TRINH-XAY-DUNG.md` trên đĩa có SHA-256 `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a` (không có Git metadata); đã đọc Data `KY-NANG-DU-LIEU-CONTRACT.md`, QC `KY-NANG-KIEM-THU-TICH-HOP-VISUAL.md` và `ENGINEERING-BASELINE.md`. Môi trường `.venv`: NumPy 2.5.2, SciPy 1.18.1, matplotlib 3.11.2; dependency vẽ tùy chọn được khai báo trong `tools/requirements-acoustic-review.txt`. Chưa có kiểm chứng độc lập nên không phát `green_bug_free` hay nghiệm thu production.

Lệnh tái tạo (dùng thư mục output mới nếu packet đã tồn tại để giữ nhãn nghe):

```powershell
.venv/Scripts/python.exe -m pip install -r tools/requirements-acoustic-review.txt
.venv/Scripts/python.exe tools/review_score_acoustics.py sessions/02b7bf72-eae1-4e69-9ec2-5f68c2c668c3 --output local_data/acoustic-review-2026-11-28/bong-hoa-moi
.venv/Scripts/python.exe tools/review_score_acoustics.py sessions/41458bed-19e3-49e1-9a40-0c1670e10012 --output local_data/acoustic-review-2026-11-28/cu-mai-the-thoi
.venv/Scripts/python.exe -m unittest tools.test_review_score_acoustics tools.test_audit_score_timing tools.test_audit_session tools.test_refined_alignment tools.test_project_commands
python tools/render_plan.py
git diff --check
```

**Bước tiếp theo:** nghe/đánh dấu 41 mốc trong `labels.json`, giữ uncertainty và trường hợp không xác định; đặc biệt ba note trước 20,87 s và note Bông Hoa Mới ở 266,908 s. Gold set hiện **0/41 nhãn xác nhận**, chưa thể chấm median/p95 hay sửa SSOT dựa trên bộ này. SYNC-02B vẫn mở theo dependency đã chốt; phần đo C mới phục vụ rà baseline, chưa là detector onset hoàn chỉnh.

#### Checkpoint UI-01 — piano roll gộp lời, zoom con trỏ và tag bar, 28-11-2026

**☑ Done cho phạm vi UI-01 bên dưới; ☐ Not done cho toàn bộ P12/V2 và nghiệm thu âm nhạc.** `CYCLE-NOTATION-GRID-20261128 / TASK-P12-UI-01`, input commit `d76b946d`, branch `Kilo`. Theo yêu cầu triển khai dần và các bổ sung trực tiếp của người dùng: Ctrl + wheel zoom ngang; đặt tên/tag bar rồi click seek; bỏ waveform/Play/volume dưới; làm piano roll cao và rộng hơn. Owner triển khai FE/BE, tự kiểm browser và regression; chưa có reviewer độc lập, không phát `green_bug_free` hoặc G3.

| Phần và entry point | Hành vi đã triển khai | Bằng chứng / giới hạn |
|---|---|---|
| REQ-G02, presentation trước V2 — `index.html::renderAudioFlow` | Bốn vùng hiện hữu theo thứ tự **Bars → Notes+Words piano roll → Chords → Waveform**. Chữ nằm trong đúng khối note, chiều rộng theo duration thật; label dài ellipsis/title, giữ ID. Một word nhiều note có dấu tiếp diễn; note có nhiều word dùng picker và nút Edit word. Word chưa gắn nằm trong mục riêng, không mất chữ. | 553 note/559 word Bông Hoa Mới và 519 note Cứ Mãi Thế Thôi; fixture “Qua/Phố” hai note D5 cạnh nhau, shared-word, melisma, unlinked. Lane Notes/Words cũ được ẩn để giữ đường rollback, chưa xóa renderer legacy. Không bật các capability V2 chưa có BE contract. |
| Kích thước / mobile — CSS và `AUDIO_ROLL_ROW_HEIGHT` | Hàng pitch **36 px**, note **28 px**, zoom mặc định **144 px/s**. Panel cao tối thiểu **320 px**, tự lớn theo viewport; tận dụng hết chiều ngang khả dụng. Phím pitch sticky, mỗi semitone có nhãn. Mobile có nút Project để mở/đóng sidebar thay vì chiếm vùng timeline. | Desktop 1366×768, 1920×1080, mobile 390×844; không tràn ngang trang. Piano roll có scroll dọc để xem hết dải cao độ. |
| Zoom ngang — `setAudioFlowZoom`, `zoomAudioFlowWheel` | **Ctrl + lăn bánh xe** trên Bars, note/lời và waveform; giữ thời gian dưới con trỏ. Zoom từ 0,5 đến 384 px/s; canvas giới hạn độ phân giải riêng, không còn ép toàn timeline dưới 32700 CSS px. Đồng bộ scroll hiện có được sửa clamp chung, chưa thay bằng một scroll owner V2. | Ba lane trên hai bài: sai lệch mốc dưới con trỏ tối đa **0,396 px**. Ba mức zoom 12/72/288 px/s và đầu/giữa/cuối timeline; không zoom toàn trang. Khi đang giữ một gesture drag, Ctrl-wheel không đổi geometry giữa chừng. |
| Tag Bars — `openBarTagEditor`, `submitBarTag`, `session_store.py::_apply_bar_tag`, `assets/js/project-commands.js::submit` | Click bar chưa tag → chọn Intro/Verse/Chorus/Bridge/Outro hoặc nhập tên. Click tag → seek đầu bar, giữ trạng thái play/pause; double-click, F2 hoặc menu chuột phải mở đổi tên/xóa. Tag lưu tại `project.barTags` với ID ổn định, `barIndex` 0-based và label 1–80 ký tự; tag đi theo bar, không thay sample nốt/lời. Command `set_bar_tag`/`delete_bar_tag` dùng cùng queue revision/retry với snapshot; flush sửa legacy trước khi gửi tag, chỉ hiển thị tag sau ACK. | Backend kiểm bar tồn tại, tên hợp lệ, unique ID/bar; 409 stale/retry, 422 bad payload, reload, xóa/undo giữ ID. Snapshot undo cũng kiểm schema tag. Không thay schema SQLite hay source audio. |
| Một waveform / bàn phím — CSS app grid, `bindAudioFlowUI`, keydown | **Ẩn toàn thanh transport dưới**, bỏ DOM và handler volume/mute; bỏ track grid trống. Giữ waveform trên, click để đặt con trỏ và nhận focus; **Space phát/tạm dừng tại vị trí hiện tại**, giữ Space không lặp toggle. Space khi nhập lời/tên tag không điều khiển playback. | Browser dùng audio thật xác nhận click → Space chạy từ mốc 2 s → Space pause; kiểm không còn transport/volume thấy được. Các node transport không-volume còn hidden để tương thích scheduler cũ. Không đổi đường in PDF. |

**Gate hiện hành:** `npm ci` pass; `npm run test:lint` **8/8**; `npm run lint` pass; Python command/refined/audit/acoustic **27/27**. Browser `tools/check_composite_audio_flow.py` **25 nhóm kiểm pass**, 0 page/console error và 0 request ghi vào hai session thật. Có kiểm drag lên đúng một semitone với 36 px, resize không dời “Phố”, undo, sửa “Qua!” → Transcription → save/reload; tag create/rename/seek khi paused và playing/reload/delete/undo trên session tạm qua API thật. Session tạm được xóa sau kiểm. Bản nhúng qua Denoise `/score-engine/?embed=1&api_prefix=/score-engine` đã kiểm 1366/390 px và Ctrl-wheel 144→206,4 px/s. Server ScoreLocal 8767 đã nạp backend mới; Denoise 8000/5173 giữ chạy, server QA 8768 đã dừng.

**Revision và giới hạn evidence:** trong lúc kiểm live, có request chỉnh session thật từ phía ngoài harness; không hoàn tác các chỉnh sửa đó. Lượt cuối dùng GET snapshot đã chụp tại Bông Hoa Mới **r51**, Cứ Mãi Thế Thôi **r5**, vẫn tải audio thật, chặn mọi mutation của harness vào hai session. Bông Hoa Mới tiến đến r57 ở cuối lượt; kết quả UI gắn với snapshot đầu vào, không khẳng định r57 là dữ liệu bất biến hay đã nghiệm thu nhạc lý. Các test sửa dữ liệu/tag dùng session tạm riêng. JSON evidence lưu mode, input revisions, external revision changes và SHA-256 của ba file implementation.

Artifacts: [JSON kiểm chứng](evidence/ui-composite-bar-tags-2026-11-28.json), [baseline trước sửa](evidence/ui-composite-before-2026-11-28.png), [Denoise sau sửa](evidence/ui-composite-denoise-2026-11-28.png), [tag bar](evidence/ui-bar-tag-2026-11-28.png), [mobile](evidence/ui-composite-mobile-2026-11-28.png). Ảnh/log đầy đủ nằm ở `local_data/qa/composite-final-2026-11-28/`.

Nguồn hướng dẫn: `frontend-design/SKILL.md`, FE `KY-NANG-FRONTEND-CONTRACT.md` và framework trên đĩa đã đọc, SHA-256 framework như checkpoint SYNC-02A.2. Đây là bước trình bày nhỏ dùng thao tác note/word legacy hiện có, cộng command tag riêng theo yêu cầu mới; **chưa triển khai** lưới/snap 1/16 V2, resize mép trái, waveform range/link/split, migration chord hay virtualization. Các phần đó giữ dependency và acceptance P12; không coi UI-01 thay nghiệm thu đầy đủ P12-06/10 hoặc audio 1:1.

```powershell
python tools/check_composite_audio_flow.py --base-url http://localhost:8767 --output local_data/qa/composite-final-2026-11-28 --freeze-real-snapshots
npm run test:lint
npm run lint
.venv/Scripts/python.exe -m unittest tools.test_project_commands tools.test_refined_alignment tools.test_audit_score_timing tools.test_audit_session tools.test_review_score_acoustics
python tools/render_plan.py
python tools/render_plan.py --check
git diff --check
```

#### Checkpoint UI-02 / ALGO-01 — ảnh ref PC, vòng chord và kiểm chứng báo cáo Claude, 28-11-2026

**CYCLE-REF-CHORDS-20261128 / TASK-UI-02; CYCLE-ALGORITHM-REVIEW-20261128 / TASK-ALGO-01.** Input `cafbe777`, branch `Kilo`. Owner thực thi/tự kiểm: Codex; không có reviewer độc lập, không tuyên bố G2/G3 hoặc toàn bộ P12 hoàn tất. Framework đã đọc lại: `E:/Work Hold/.instruction/instructions-main/instructions-main/framework/CHU-TRINH-XAY-DUNG.md` (SHA-256 `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`); contract BE/Data/FE trong cùng framework, skill frontend-design và PDF. Nguồn yêu cầu: ảnh `E:/Work Hold/KiAm/ref_img/changeLayout.png`, plan Nemotron do user dán vào chat, xác nhận vòng hợp âm bắt đầu sau vài câu hát; cuối cùng **hoãn mobile, ưu tiên 16:9 / 16:10 / 16:11 / 11:10, 11:10 thu sidebar**.

**UI-02 — đã triển khai, nghiệm thu PC theo bằng chứng riêng:**

- `index.html`, `assets/css/reference-layout.css`: một toolbar dùng lại ID/handler; Bars → piano roll Notes+Words → Chords → waveform. Piano roll chiếm phần chiều cao còn lại, chữ nhỏ tối thiểu 12 px; các controls wrap thay vì bị cắt. Không đưa lại footer Play/volume. Space, Ctrl+wheel, tag bar, note drag/resize vẫn giữ.
- Denoise `frontend/src/pages/NotationScorePage.tsx` + `.css`: bỏ hàng tiêu đề trùng, giữ Back; ở màn PC ≥900px và aspect ratio ≤6/5 thu sidebar còn 64px, rời tỷ lệ đó khôi phục trạng thái trước. Không triển khai mobile. Các file Denoise khác đang dirty từ trước không thuộc thay đổi này.
- `assets/js/chord-editor.js`, `chord_arrangement.py`, command dispatch trong `session_store.py`: [+] chọn N, nhập N ký hiệu, lấy thời gian audio từ con trỏ có thể sửa, lặp một chord/bar tới EOF; **không bắt đầu mặc định tại bar 1, không phải N chord/bar**. Có checkbox thay thế nếu đã có chord. Menu đủ sáu action; insertion dịch các chord tiếp theo, drag dịch chord đang chọn và phần sau, snap 1/16 do backend tính; không cho overlap với ô trước. Delete chỉ xóa ô chọn, giữ thời gian các ô khác. Undo/retry/reload giữ ID và revision.
- Các ô chord/blank user thêm vượt cuối audio được giữ trong timeline bản nhạc, tối đa 128 bar thêm; audio, notes, words không bị kéo dài/dịch chuyển. Chord cũ chưa có duration hiển thị bề rộng một bar; chuyển sang slot khi người dùng chủ động dùng command, không tự ghi lại session khi xem. `ChordSymbol` bổ sung metadata thời lượng; `refined_output.py` tính hết phần chord tail; MusicXML tính phần cuối chord khi tạo bars.
- Plan theo yêu cầu nằm ở `E:/Work Hold/KiAm/CodeGPT_plan/1788423497053-score-local-ui-ref-and-chords.md`. File không có sẵn lúc đầu; user gửi nội dung, Codex lưu bản đã đối chiếu và các quyết định thay thế. Không scaffold lại NextJS/Storybook hay triển khai cloud theo lịch 8 tuần trong bản đề xuất.

**ALGO-01 — đối chiếu từng finding, không coi báo cáo cũ là trạng thái hiện tại:**

| # | Kết luận trên input hiện tại và thay đổi |
|---|---|
| 1 | Snap 1/16 đã bị bỏ trước `cafbe777`; `segment_notes` không nhận BPM. Thêm regression giữ sample/cents. Không sửa lại lịch sử timestamps của session. |
| 2 | Bước merge 90ms đã bỏ, nhưng vòng chính còn nối unvoiced: fixture 6 attack/gap60ms → 1. Đã tách voiced runs, không bridge frame thiếu, sau sửa 6 event. Tracker dropout cũng tách; đây là lựa chọn bảo toàn evidence. |
| 3 | Tái hiện vibrato 6Hz ±0,5/0,8/1 st thành 35/36/36 event; sau sửa đều 1. Kiểm thêm 4/5/6/8Hz, ba pha và short semitone steps. Đây là ca tổng hợp, chưa phải gold set vocal thật. |
| 4 | Slide 60→67 trong 0,3s mất khoảng 240ms. Giữ tất cả voiced spans, không drop đoạn ngắn; slide thành 3 event liên tục có `needs_review`/`reviewReasons`. Không gọi MIDI slide là đã xác định đúng nốt. |
| 5 | Bỏ global median fill; median 3 frame chỉ trong từng voiced island, edge-pad bằng pitch của island. |
| 6 | Không còn merge nên lỗi giữ cents đoạn đầu không áp dụng. Cents tính từ median từng event, chuẩn A440 theo schema. **Chưa ước lượng tuning của bài**, không âm thầm đổi chuẩn cao độ. |
| 7 | Rest, backup, tie qua bar, dots và tempo map đã có trước turn. Sửa phần còn sai: type/dots có time-modification tỷ lệ chính xác với duration; clamp sub-tick attack cuối bar không overfill. Theo [MusicXML time-modification](https://www.w3.org/2021/06/musicxml40/musicxml-reference/elements/time-modification/). Unit checks thời lượng từng voice đạt; **MuseScore CLI chưa xuất được PDF** (offscreen crash, normal conversion exit1320), không tuyên bố đã nghiệm thu importer MuseScore. |
| 8 | Backend sequential fallback và frontend timed DP vẫn là hai đường khác nhau. **Chưa hoàn tất hợp nhất căn lời về BE**; fallback được gắn review cho mọi syllable và cảnh báo không có word timestamps. Không thay thuật toán bằng suy đoán vị trí lời. |
| 9 | Global alignment/threshold0,52 còn là heuristic chưa hiệu chỉnh. Nhận xét “không ngoại suy” không đúng với `alignLyricsToNotes` hiện tại: đã có before/after-anchor extrapolation. Phát hiện/sửa lỗi thật khác: `lyricSimilarity` lấy max cả hàng DP thay vì ô cuối; nay dùng edit distance cuối, thêm test đối xứng/Vietnamese/extra tokens. Nội suy giữa anchor và threshold vẫn cần gold set. |

**Kiểm chứng và giới hạn:**

- `npm ci`, `npm run test:lint` **10/10**, `npm run lint` pass. Python regression **42/42** gồm chord commands, segmentation, rhythm, session/revision, refined output và audits. `tests/test_v54.py` lượt đầy đủ **43 pass / 2 fail** vì môi trường không có audio-separator CLI; hai failure được giữ trong báo cáo, không đổi test thành pass giả.
- Browser composite **25 nhóm pass**, 0 page errors / 0 blocked write vào session thật. Browser chord trên server tạm8768: fill từ0,5s, cả6 menu actions, drag/edit/delete/blank, undo, save/reload, notes/source bất biến. Các câu lệnh test dùng session riêng và xóa sau chạy.
- `tools/check_reference_pc.py`: 1920×1080,1920×1200,1600×1100,1100×1000; thêm1874×954 để so ref và1366×768. Font≥12px, không overflow/cắt toolbar, waveform nằm trong viewport;11:10 sidebar64px, quay lại tỷ lệ rộng256px. Chụp source Bông Hoa Mới revision82, GET snapshot cố định, không ghi session thật. Không dùng phần trăm “95% giống” không có metric; đối chiếu bằng ảnh và bounds.
- PDF nhúng phát hiện trang preview in kèm trang export do CSS `#editorApp`; đã sửa print-only specificity. PDF fixture chord hiện1 trang A4, đã render PNG và xem. Không coi fixture chord là xác minh vocal/lyric thật. UI print và MusicXML là hai đường kiểm chứng khác nhau.
- Denoise production build pass; không commit/stage các session đang được user chỉnh, không tự sửa nốt/lời của hai bài thật. Không phát hành cloud, không tuyên bố independent QA hay full P12 done. Còn mở: tuning, lyric SSOT migration, calibration/gold-set acoustic, MuseScore import visual, tempo/meter reflow đầy đủ cho slot đã lưu.

**Artifact hiện hành:** [Kết quả PC/chords + source hashes](evidence/ui-reference-chords-2026-11-28.json), [pitch trước/sau trên fixture](evidence/algorithm-review-2026-11-28.json), [ảnh cùng tỷ lệ ref](evidence/ui-reference-pc-reference-2026-11-28.png), [11:10 sidebar gọn](evidence/ui-reference-pc-11-10-2026-11-28.png), [PDF fixture chord](evidence/ui-chord-export-2026-11-28.pdf). Denoise shell được commit riêng `b870ce1`; các thay đổi khác có sẵn trong Denoise giữ nguyên. Sau nạp runtime mới, browser chord PC pass lại; pytest không cần separator **43 pass / 2 deselected**. Score8767 và Denoise5173 health200; server QA8768 đã dừng.

#### Checkpoint FIX/REC planning — 28-11-2026, sau phản hồi lỗi Piano Roll

**CYCLE-PIANO-REPAIR-20261128 / TASK-FIX-PLAN + TASK-REC-PLAN.** Input `0054972c`, branch `Kilo`. User yêu cầu **lên plan**, sau đó bổ sung plan auto-save version, auto recovery hoặc import `.mid`. Lượt này chỉ khảo sát, tái hiện trong session tạm và viết kế hoạch; **chưa sửa mã ứng dụng, chưa chữa dữ liệu session thật**. Framework workflow hiện hành đã đọc lại theo AGENTS; không tuyên bố G1/G2/G3 hoặc independent QA hoàn tất.

- Plan sáu yêu cầu: [timing, Chords, note overlap/grid và Inspector](../../../CodeGPT_plan/2026-11-28-piano-roll-timing-and-editor-fixes.md).
- Plan bổ sung: [auto-save version, recovery và MIDI](../../../CodeGPT_plan/2026-11-28-piano-roll-autosave-version-recovery-midi.md).
- **Finding Chords mở lại:** `apply_chord_command` promote chord legacy sang arrangementVersion=1 nhưng thiếu isBlank. Tái hiện bằng LocalSessionStore trong TemporaryDirectory: chord C legacy tại sample48000, audio12s/48kHz/120BPM; insert G bên phải chấp nhận revision2, replace_project sau đó báo `SessionStoreError: Chord blank state must be boolean`. Fixture cũ chỉ tạo slot mới bỏ sót đường migration; pass cũ không nghiệm thu trường hợp này. Kế hoạch: migration an toàn có snapshot, validate đầu ra command trước commit, lỗi field/entity cụ thể, giữ draft.
- **Inspector:** buildPiano chỉ tô previewMidi; openPiano đặt null nên không tô nốt B3 hiện hành. previewPitch thay DOM phím trước khi document click kiểm contains; đây là nguyên nhân đóng popup suy ra từ code, cần browser regression. Plan tách selected/draft/playing, chỉ đóng chủ ý hoặc Confirm thành công, tổ chức lại nhóm nghe/chỉnh nốt và chuyển Size về bố cục score.
- **Timing:** resize hiện đổi px thành sample tự do; snapshot validator chưa kiểm overlap giữa nốt. Plan interval nửa mở không overlap trên toàn melody, resize snap theo tempo/meter/phase; imported timing không tự quantize. Đường vàng là giả định thiết kế mốc sửa cố định theo timeline, tách khỏi cyan playhead; phải kiểm prototype và gold set trước xác nhận automatic alignment.
- **Recovery:** nhánh saveProject có sessionId chưa ghi IndexedDB khi save server lỗi. Plan local draft trước mạng, version backend transaction, restore tạo revision mới, conflict giữ hai bản, MIDI staging với track/offset và kiểm overlap. MIDI không thay backup đầy đủ của audio/word links/chords/history.

Thứ tự tiếp theo: FIX-02 + REC-01 cứu draft → versions/recovery → interval/grid → Inspector → alignment/đường vàng; MIDI preview/import theo REC-04. Giữ scope PC16:9/16:10/16:11/11:10, ở11:10 thu sidebar; mobile hoãn. Chỉ tài liệu thay đổi trong lượt này; npm/lint/browser suite không chạy vì chưa sửa app, không dùng test lịch sử thay kiểm chứng bản sửa tương lai. Hai file session `137f04d3-e916-410a-9075-c40b533052de` đang dirty từ trước được giữ nguyên.

#### Checkpoint Kí Âm độc lập + FIX-02/REC-01 — 29-11-2026

Input `c0b2b2ab`, branch Kilo. User đã xác nhận tích hợp các edit dở dang, sau đó yêu cầu copy phần cần của Denoise sang KiAm, không làm chung. Framework workflow SHA256 `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`, BE/Data/FE contracts và frontend-design đã đọc. Owner thực thi/tự kiểm Codex, không có reviewer độc lập; không tuyên bố G2/G3.

- **Ứng dụng độc lập:** `desktop/` dùng PageTitle/theme/logo/favicon copy chọn lọc từ Denoise `58aabb1`, own routing/API/shell. `tools/quickstart.ps1` chỉ chạy frontend5174 + ScoreLocal8769 trong KiAm; Denoise repo không đổi. Một danh mục phiên theo layout Quản lý phiên; full mix tách vocal, STEM đi thẳng RMVPE; lời/BPM tùy chọn. `E:/Work Hold/KiAm/start-kiam.bat` là entry point ngoài repo.
- **FIX-02:** repair legacy chord thiếu/null isBlank chỉ khi symbol hợp lệ, snapshot backup cùng transaction; validate chord output trước commit; không coercion bool tùy ý. UI giữ input và lỗi cụ thể khi save thất bại. Incoming edits bị lỗi cấu trúc đã lưu tại `local_data/qa/recovery-2026-11-29/incoming-chords.patch`, tích hợp về command/session hiện hành thay vì thêm DB chord song song.
- **REC-01 cơ bản:** IndexedDB riêng `ScoreLocalRecoveryV1` ghi draft trước HTTP, SHA256/source/rate/revision, serial queue/clientId/token ACK. Reload tự mở nháp tương thích; stale/multiple/corrupt giữ lại để chọn hoặc tải xuống, không tự overwrite server. UI có trạng thái lưu ngay trong toolbar nhúng. Chưa có diff conflict, Inspector UI drafts hay kiểm nghiệm disk-full đầy đủ.
- **Final foundation:** `finalize_project(reviewed:true)` lưu snapshot bất biến, idempotent, trong transaction; chặn empty/overlapping melody. Content hash phân biệt sửa tiếp với autosave không đổi. Đây chưa phải lịch sử tất cả autosave hoặc restore UI.
- **Windows separator:** sửa tìm `audio-separator.exe` trong venv; smoke4s synthetic pass41,45s CPU. RMVPE4s synthetic thật tạo1note, không thay thế đánh giá độ chính xác vocal thật.
- **Kiểm chứng hiện tại:** npm ci root; lint10/10 + eslint pass;32 Python chord/final/command/refined pass; pytest v54 45pass; desktop typecheck/build pass, audit0. Browser draft recovery, chord UI và standalone workflow pass; 4 tỷ lệ PC, font≥12px, không overflow bảng/trang,11:10 sidebar64px. 0page errors và0write session thật trong browser test. Browser dùng system Python; venv không có Playwright. Đã xem ảnh và sửa cột thao tác bị khuất tại11:10 rồi chạy lại. Dữ liệu SQLite đang dirty do runtime giữ ngoài thay đổi mã.

Chi tiết entry points, failure paths, scope và hạng mục còn mở: [checkpoint standalone](../../../CodeGPT_plan/2026-11-29-standalone-kiam.md). Evidence: [browser PC/pipeline](evidence/standalone-kiam-2026-11-29/standalone-desktop.json), [recovery](evidence/standalone-kiam-2026-11-29/draft-recovery.json), [ảnh11:10](evidence/standalone-kiam-2026-11-29/kiam-catalog-11-10.png), [final](evidence/standalone-kiam-2026-11-29/kiam-final.png), [separator](evidence/standalone-kiam-2026-11-29/separator-smoke.json).

**Tiếp theo:** REC-02/03 version history/restore → FIX-03/04 interval/grid → FIX-05/06 Inspector → FIX-01 timing/đường vàng; REC-04 MIDI staging còn mở. Giữ mobile hoãn. Không gọi toàn bộ plan hoàn tất chỉ vì đã có final snapshot và local recovery.

#### Checkpoint timing / Flowing / Inspector và plan tiếp tục — 29-11-2026

**CYCLE-TIMING-FLOW-20261129 / TASK-TM-01,CH-02,FL-01,FV-01,IN-01.** Input HEAD `c0b2b2ab` cộng worktree chưa commit của checkpoint trước. Theo yêu cầu mới, [master plan](../../../CodeGPT_plan/2026-11-29-kiam-master-implementation.md) là điểm tiếp tục chính, bản ngoài repo tại `E:/Work Hold/KiAm/CodeGPT_plan/2026-11-29-kiam-master-implementation.md`. Framework workflow/BE/Data/FE contracts đã đọc lại, SHA256 workflow như checkpoint trước. Owner Codex thực thi/tự kiểm, không tuyên bố independent QA/G2/G3.

- `index.html`, `audio-timing-ui.js`, `reference-layout.css`: waveform lấy sample theo px/s và decoded sampleRate, không stretch theo timeline hoặc chord tail; fixed gutter86, lấy peaks cả kênh. Chords giữ một hàng; bar guides chung tọa độ; “2 · Intro” inline không bị cắt. Active highlight xét tất cả interval trong legacy overlap, không binary-search trả một nốt tùy ý.
- Mốc vàng cố định: Shift+click waveform hoặc Tìm onset; đọc valley/rise năng lượng, tìm chân attack trong vùng giữa các nốt lân cận, tránh lấy attack mạnh của “sẽ” làm “Em”. Không tự sửa dữ liệu khi đề xuất. Preview source Bông Hoa Mới: Em1,330s/sẽ1,600s/thôi2,075s; “hát” không đủ dấu energy thì trả unresolved. Đây không phải gold-label accuracy hay alignment SSOT hoàn tất. Whisper marker tím riêng khi có evidence.
- `chord_arrangement.py`: giữ exact startBeat nếu tương thích sample, sửa lỗi roundtrip tạo overlap1sample. Blank trái đẩy toàn bộ đuôi1bar. Drag snap delta1/16 giữ phase; flowing=false chỉ di chuyển selected và vẫn validate overlap. Bản sao revision297 qua API thật QA: C#m7 từ14,286780→blank17,077483s; undo→drag mục tiêu18,8→18,821655s; giữ bốn chord trước, toàn bộ notes/words/source/IDs; reload pass. Backend8769 đã restart để tránh FE mới/BE cũ (ảnh user báo lỗi sau code fix là runtime cũ).
- `melody_commands.py`, session dispatch: Flowing mặc định bật, dịch selected và melody phía sau, linked targetSample theo; giữ raw Whisper/audio. Resize preview và commit snap1/16; từ chối overlap mới/bounds. Typed command giữ revision/idempotency/undo; chưa thay toàn bộ legacy mutator paths.
- Final failure hiển thị panel bền vững + Xem nốt chồng + Rút đuôi có xác nhận. Fixture bị chặn→trim→final thành công. Không tự rút đuôi bài thật. Số overlap phụ thuộc revision và cách đếm: initial54 cặp kề nhau; kiểm toàn cặp tại revision276 có58, snapshot284 có59. Không coi việc user đang chỉnh là agent ghi bài thật.
- Inspector: pin note ID, current/draft/playing riêng, B3 sáng khi mở. Chọn phím hoặc click ngoài không đóng. Áp dụng qua typed command và chỉ đóng sau ACK;422 giữ candidate. Nút tiếng Việt, loop On/Off, Bỏ thử/Hoàn tác/Đóng; Size chuyển sang Transcription. Delete/undo/split giữ panel, nốt bị xóa hiện trạng thái riêng.
- Kiểm chứng: root npm ci; lint probes13/13 + eslint pass; Python38 pass (melody/chord/final/commands/refined); browser timing9 nhóm pass,0page errors/0write session thật; PC4 tỷ lệ pass (font≥12, không cắt button/waveform, chord1row); Inspector browser riêng và ảnh đã xem. Browser dùng systemPython, QA8768 session/data directory tạm. Bộ standalone/full-model tests trước không chạy lại vì không sửa pipeline/model trong lượt này.

Evidence: `evidence/timing-flow-2026-11-29/` gồm timing-flow.json, timing-pc.json, real-chord-copy.json, em-se-thoi.json, inspector.json và ảnh. **NEXT:** IV-01 toàn bộ edit paths → RC-02/03 history/restore → MI-01 staged import → AL-01 backend alignment/gold set. Master plan giữ acceptance, commands, failure paths và hướng dẫn resume; cập nhật nó trước khi đổi phạm vi. Không gọi toàn bộ kế hoạch hoàn tất.

## Lệnh chạy đã xác nhận

#### Checkpoint portable/context/ReOnset/linked placement — 29-11-2026

Input `ce20b1a3` + worktree Kilo. Owner Codex thực thi/tự kiểm, không có independent QA/G2/G3. Framework workflow và BE/Data/FE contracts đã đọc; hashes trong [plan FINAL/ReOnset](../../../CodeGPT_plan/2026-11-29-final-batch-reonset-session-plan.md). User tiếp tục và bổ sung kéo waveform kéo theo notes/words/chords/parts trên lướiBPM cố định: [plan placement](../../../CodeGPT_plan/2026-11-29-linked-waveform-placement.md).

- Portable JSON có binarychunks/hash, history gzipJSONL, import staging/newID, duplicate/trash/restore/history UI; pending localdraft chặn export. Roundtrip bản sao553notes/326commands190.6MB pass, không sửa phiên nguồn. Menu một/nhiều nốt/waveform, toolbar gọn, selectionCtrl/Shift, atomicgroupcommands và Inspectorwords.
- ReOnset proposal backend/previewpanel/atomicapply; nguồnVOCAL_STEM+hash, RMS5ms/flux/periodicity và rawWhisper đối chiếu; thiếu/conflict/overlap unresolved. Không tự sửa pitch/end, không Flowing, không tự final. Fixturebrowserapply/Undo/range pass. Bản sao8nốt đầu BôngHoaMới chỉ cócandidate cầnnghe, không tự áp. Goldaccuracy chưa nghiệm thu.
- Placement toàn bài: `timelineShiftSamples`, sourceaudio bất biến, canonicalscoreevents cùngdelta; fixedBars, source↔scoreoffset tập trung, snapbar/beat, đặtbarcụthể, context/drag/Esccancel/Undo. Sections/dynamics/tags/chords/wordanchors cũng dịch. Backend cung cấp placementGrid; frontend chỉ preview và gọi command. VaryingBPM báo lỗi rõ. Browserfixture parts đã pass, runtime chính đã restart và frontend5174 trả200.
- Kiểm chứng cuối:68 Python regression pass, gồm MIDIexport leadingbar; root npmci,14lintprobes+ESLint pass; desktoptypecheck/Vitebuildpass. Browser portable7checks, ReOnset4checks, placement5checks (gồm fixtureparts);0pageerrors/0write protected. Evidence trong `evidence/final5-2026-11-29/`; source/model/audio/DB/QA data không commit. Không restore tracked session137… đã xóa theo yêu cầuuser.
- GPU: dualstems8s/10s, RMVPE CUDAprovider, WhisperGPU8s/1.72s smoke pass với cu128target riêng.5FINAL mới **chưa tạo/transcribe**,4PDF đãinventory, thiếuMùaMuốnYêuPDF lúcquét. Không có long batchjob chạy ngầm. Tiếp theo hoàn tất placementruntime/evidence rồi P3worker resumable→P4PDF/Whisper/harmoniccandidates→P6batch5.

### Checkpoint 28-11-2026 — Notation / Transcription

Nguồn chỉ dẫn: `E:/Work Hold/.instruction/instructions-main/instructions-main/framework/CHU-TRINH-XAY-DUNG.md`, phiên bản trên đĩa đã đọc trong đợt triển khai này. Entry point sửa: `index.html` (ScoreLocal nhúng trong Denoise), `session_store.py` (first save), `tools/test_project_commands.py` (regression).

| Tác vụ | Input và kết quả mong đợi | Đường lỗi | Bằng chứng hiện tại |
|---|---|---|---|
| Bỏ khoảng trống đầu editor | Denoise iframe mở session; tabs bắt đầu ngay đầu vùng Score | Toolbar grid row cũ giữ 38px | Playwright đo tabs `y=0` trong iframe, ảnh `local_data/qa/notation-embed-2026-11-28.png` |
| Tách một nốt cho hai từ | Nốt `321e402d-4524-4d08-926f-89866fb78480` gắn “nguôi đi”; tách tại onset từ “đi”, giữ thứ tự và nguồn MIDI | Nốt quá ngắn hoặc link melisma phức tạp báo rõ; không sửa file MIDI nguồn | Browser 552→553 nốt, hai chip từ ở x=487.786 và 505.327; double-click nốt trên Transcription mở inspector và Split thành công; bản lưu session tạm đọc lại 553 nốt và hai link riêng |
| Chord lane | Add, kéo chord đầu để dịch các chord sau, click nghe, double click sửa; tab score hiện tên chord | Symbol không phân tích được thì báo; không có nốt thì từ chối add | Browser tạo 2 chord, kéo 70px thì cả 2 dịch 70px; session tạm lưu lại 1 chord và score có `.chord-text` |
| Retranscript | Lưu revision hiện hành qua backend, dùng refined output mở Transcription | Save thất bại giữ ở Notation và báo lỗi | Session tạm có audio: nút mở score, 641 glyph note, chord hiện, revision 1→2; trở về Notation còn 552 note và 1 chord |
| View/Edit | Hai nút ở Transcription, đổi `scoreMode` trên cùng project | Không có project thì chỉ thay mode UI | Browser kiểm `aria-pressed` đổi đúng; cả hai tab không có page error |
| First save | Session mới `project_json=NULL`, expected revision 0 | Trước sửa trả 500 do `json.loads(None)` | Unit test mới và API session tạm trả 200; session tạm được xóa sau phép thử |

Trạng thái: các thay đổi này đã qua kiểm tra trình duyệt và test, chưa thay thế cổng nghiệm thu toàn bộ P00–P11. Các tệp dữ liệu session đang thay đổi bởi dịch vụ local được giữ ngoài commit mã nguồn.

```powershell
npm ci
npm run test:lint
npm run lint
```

Lệnh typecheck dùng trong audit là node node_modules/typescript/bin/tsc -p frontend/tsconfig.json --incremental false. Lần đầu thất bại vì dependency frontend thiếu. Cần build với dependency sạch và cập nhật bằng chứng. Chưa có xác nhận deploy hay green_bug_free trong checkpoint này.




#### Checkpoint nghe đồng thời audio / MIDI notes / MIDI chords — 29-11-2026

Input ce20b1a3 + worktree hiện hành. User cần nghe MIDI notes và chords song song lời hát để rà lệch. Entry `Nghe đối chiếu` trong toolbar → ba lớp và tốc độ0.5–1.5×. `assets/js/midi-monitor.js` dùng nguồn audio làm đồng hồ, chuyển sample bằng effective placement offset; lookahead120ms/tick25ms, seek giữa nốt phát remainder, hủy voices khi pause/seeking/wait/end/sourcechange, refresh khi revision/tempo nghe đổi. Blank không phát, parser hỗ trợ hợp âm thông dụng/slash/extensions và báo ký hiệu không hỗ trợ. Không mutate project/autosave trong khi nghe. Melody triangle, chords sine, fixed gain; không thêm volume/player.

Plan/contract/failure/evidence: [nghe đối chiếu](../../../CodeGPT_plan/2026-11-29-parallel-midi-monitor.md). Kiểm hiện hành npmci,19tests+lint pass; browser8nhóm/4tỷ lệPC,0pageerrors/0writesprotected; PCM synth RMS0.0461/tail0; runtime5174HTTP200, module khớp disk. [Báo cáo](evidence/final5-2026-11-29/midi-monitor/report.json). Không tái chạy68Python vì thay đổi chỉ FE, không nhận pass cũ làm test mới; chưa đánh giá bằng nghe loa/tai nghe, không khẳng định notes thật đúng. Codex tự kiểm, không independentQA/G2/G3. P3/P4/P6batch5FINAL, goldReOnset và portablepolish vẫn theo plan trước.


#### Plan volume / header / negative anchor / piano — 29-11-2026

User yêu cầu Plan, chưa triển khai: [plan bốn mục](../../../CodeGPT_plan/2026-11-29-monitor-volume-negative-anchor-piano.md). Mỗi lớp đối chiếu có20/40/60/80/100%; metadata một hàng; mốc vàng trongsource neo bar2, đầuclip có thể trước0; SoundFontSF2 được đề xuất trướcVSThost. Placementv1 chặn âm ởBE/FE; cầnv2projection/migration/transport/export, không chỉ xóa clamp. P1volume→P2header→P3mapping→P4anchor→P5piano→P6QA, tất cả chưa làm. Source chính thức engine/VST và testacceptance trongplan. Chỉ sửa tài liệu, không sessionwrites/cài engine; batch5FINAL và goldReOnset vẫn mở.


#### Ba phiên FINAL đã tạo — 29-11-2026

[Checkpoint và IDs](../../../CodeGPT_plan/2026-11-29-final-three-sessions.md): Chiều Buông530nốt/270từ, MùaMuốnYêu607nốt/535từ, TiếnLênNàoViệtNam723nốt/451từ. BS-RoFormer/RMVPE/WhisperGPU chạy xong, save/reloadpass, zerooverlap/pageerrors; 11/8parttags làứngviên. MùaMuốnYêu chưaPDF nênlờiWhisper cầnrà. Chords/pickup/downbeat vàgoldqualitychưaxácminh. BôngHoaMới khôngghi, không tạoCứMãiThếThôi tronglượtnày. Plan4mụcmonitor/anchor/piano vẫn mở.


#### Checkpoint MIX/HEAD và sửa loader hợp âm / mảnh F0 — 29-11-2026

Input ea111e68+worktree, ownerCodex tựkiểm. [Plan và resume](../../../CodeGPT_plan/2026-11-29-acoustic-quality-repair.md), [báo cáo](evidence/acoustic-quality-2026-11-29/quality-browser-report.json). LoaderadapterSheetSage2 cũ bỏparentweights, đã thayfrom_pretrained strict/pinnedparentmergeFP32; đoạnthửN→Dm7/Gm7/C. Batch3instrumental core24s+context3s, savedraw/resumable; projected24k→sourceclock cóoffset. Publish140/151/104candidatechords, nhãndashedreview, chưaauthoritative,0unknownsymbol. Revision3:500/587/681notes,30/20/42pitchEvidence giữID/sample/lời; táchfragment<40ms khỏiMIDI, menu rà/nghe/restore, không xóatừ/khôngchạmUSER_EDIT. Sourcehash/textnguyênvẹn. Lời chưa gắn12/23/37 cầnreview. ProtectedBôngHoaMới0writes.

MIX20–100% từnglớp,lưu/reload/portable giữsettings/finalhash; gainrampkhôngreattack và revisionACKkhôngrestartvoices. HEADmetadata mộtline,5PCratios/laptopđãchụp. Mứcnghe khôngtựacceptnhápphụchồi. JS21+lint/Python58pass; browserQArestore và3realread-onlyreload0errors. Đãxemảnh. Entryfiles midi-monitor/index/reference-layout, pitch_segmentation/review/schema/server/session_store, sheetsage2_adapter/chord_candidates/chord_arrangement; tests/evidence/plan cùngworktree. Runtime8769đãrestart.

**NEXT:** AL-02nghe/goldonset/pitch/offset vàlờichưa gắn; P5pianoSoundFont (dependency4.4.11pin,bankuserlocalchưaload), P3mapping→P4negativeanchor→P7STREAM. Chưaclaimchínhxácâmnhạc/G2/G3/toànplanDone. Chordinputchưatáchguitar/piano/synthriêng. Oldchunkoverlapparameter chưa cóstitchingđầyđủ; batchmới dùngworkercontext/core riêng tronglocal_data. Source/model/session/audio khôngđưa vàoGit.

#### Sửa lời trên nốt trống — 29-11-2026

Input 9e24116c. [Plan](../../../CodeGPT_plan/2026-11-29-note-lyrics-repair.md),
[evidence](evidence/note-lyrics-2026-11-29/report.json). GET Tiến Lên Nào
revision3 có282 nốt chưa liên kết,37 từ chờ,0 khung luyến. Lỗi UI khóa
Sửa lời khi nốt trống đã sửa ở Inspector/F2/context menu. Dialog giữ noteId,
cho gắn từ chờ, nối từ của nốt liền kề (tối đa2), thêm/sửa từ và gỡ liên kết.
Giữ ID/thứ tự nguồn, đồng bộ singingParts và các view, không sửa timing/pitch.
Lưu snapshot theo revision queue; lỗi503 giữ nháp và retry; Undo/reload pass.
26 JS tests + lint, browser13 nhóm/5 kích thước PC; source/MIDI bất biến;
phiên thật GET-only0write, đã xem ảnh. Codex tự kiểm, không independentQA.
Không tự điền lời vào282nốt; acoustic alignment/gold listening vẫn AL-02.

#### ReOnset lời trước, nốt theo sau — 30-11-2026

Input a886f18d. Workspace hiện tại E:/WorkHold/KiAm/ScoreLocal_V5_2_macOS.
[Plan](../../../CodeGPT_plan/2026-11-30-words-first.md): ReOnsetv2 tìm attack
trong word window được kiểm với rawWhisper, không tìm quanh nốt cũ. Năng
lượng so cả word window; invalid/ambiguous timestamps không dùng MIDI làm
fallback. Word vocalTiming source-samples/hash/text độc lập; apply nốt từ
mốc từ, bảo vệ USER_EDIT/MIDI_IMPORT, overlap/stale/hash guards và Undo.
Panel hiện mốc hát/nốt cũ/Whisper; không vạch vàng giả khi chưa có candidate.

46Python+26JS+lintpass; browser4nhóm,ảnh16:9/11:10 đãxem,0errors.
[Audit](evidence/words-first-2026-11-30/real-report.json) revision62 chỉđọc:
297wordwindows/7review,Muôn0.9Whisper→2.680vocalcandidate; chưa gold.
Main5174/8769 đãmở, môi trường model trỏ đường dẫn mới. Khôngsessionwrites.
**NEXT:** bước4 word-window→F0→note dựng lại batch/import, xử lý offset và
melisma; legacy alignLyricsToNotes chưa thay toàn bộ. Chưa áp sửa lên bài
thật hoặc claim đúng cao độ. Codex tựkiểm, không independentQA/G2/G3.


#### Strict words / CTC prototype — 02-12-2026

Input 5e6327f7 + P1–P3 worktree. [Plan/resume](../../../CodeGPT_plan/2026-11-30-strict-word-sessions.md).
P4 guards FE/BE/PUT/generic updates, source-order bijection/no-overlap, explicit saved-version recovery, no legacy remap on strict load, chord timing independent. P3 source/decoded sample clock corrected, frame pitch evidence retained. CTC model provisioned local, exact custom-head/weight-norm loading, GPU smoke + full emissions. Prototype Viterbi consumes canonical transcript, no old note anchors. User confirmed 5→năm/6→sáu for matching only. Tiến proposal classifies two parenthesis tokens as non-spoken, preserves source IDs/text.

60 Python + 28 JS + npm ci/lint; browser six groups/four PC ratios, zero errors. [Report](evidence/strict-word-sessions-2026-12-02/browser-report.json), [prototype](evidence/strict-word-sessions-2026-12-02/prototype-summary.json). Bông 312/559, Chiều 165/270, Tiến 258/449 unresolved. These are heuristic review flags, not measured singing errors. P5 NOT applied, no real session writes, Mùa skipped. Model CC-BY-NC for local evaluation, production choice/gold remain open. NEXT acoustic QC + CTC review UI + atomic apply/pilot/backup; no fake count-completion or final save.

#### Automatic audio + lyrics draft — 02-12-2026

User authorized complete upload-to-edit flow with uncertainty flags and no dropped words or guessed notes. [Plan and resume](../../../CodeGPT_plan/2026-12-02-automatic-audio-lyrics.md). Added Create/Prepare audio + authoritative lyrics preview (TXT/MD/text PDF), durable SQLite job and serialized subprocess worker, pinned local CTC then measured word-window F0, atomic revision/hash-checked publish, automatic editor opening. Reload observes current job; failure/restart supports retry. Publish fences stale workers; existing score cannot be overwritten. Fixed broken Windows separator launcher by calling the installed Python console entry point.

`words_draft` retains every word and permits pending words without MIDI; assigned words remain one-to-one, source ordered, non-overlapping, no orphan notes. FE and BE guards cover save paths. Pending/review list opens a timing/pitch dialog; unknown fields stay blank, explicit human correction saves USER_EDIT. Audio plus MIDI plays together. Final rejects remaining pending. Legacy strict mode unchanged; no old-session proposals applied.

71 Python + 29 JS + npm ci + ESLint + desktop TypeScript/Vite build pass. Actual vocal 17s upload through browser: 24 words retained, 8 measured notes / 16 pending. Actual mix 17s through BS-RoFormer: 24 words retained, 10 notes / 14 pending. UI zero-note case, manual resolve/save/reload, overlap rejection, error/retry and four PC ratios verified without page errors. [Evidence](evidence/automatic-audio-lyrics-2026-12-02/pending-result.json), [real vocal](evidence/automatic-audio-lyrics-2026-12-02/real-vocal-result.json), [real mix](evidence/automatic-audio-lyrics-2026-12-02/real-mix-result.json). Main app running 5174/8769; QA isolated at 5175/8768. Read-only check: original revisions remain 652/3/62; Mùa skipped.

Scope complete: automatic draft workflow, not musical gold or independent QA. Pending proportion remains high; next acoustic QC must calibrate CTC vowel boundaries and pitch support against listened examples. No threshold lowering to fabricate completion. Model remains local CC-BY-NC evaluation; production model/license and full-song gold audit open. Retry currently reruns inference; no cross-job cache. Framework SHA256 8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.

#### User-authorized full rerun — 02-12-2026

User requested all sessions/files rerun. [Plan/results](../../../CodeGPT_plan/2026-12-02-rerun-all-sessions.md). `tools/rerun_all_sessions.py` backed up all four original sessions as portable JSON + project snapshots before analysis. Manifest/resume and acoustic evidence: `local_data/batch-rerun-2026-12-02/`. PDF rendered/read; parser now treats wrapped bracketed production labels as metadata, preserving raw text. Explicit 5/6 pronunciation passed to CTC only; display unchanged.

Completed old sessions: Bông Acapella v653, 304 notes / 559 words / 255 pending; Chiều v6, 162/270/108; Tiến v63, 243/449/206 (plus two preserved punctuation placeholders). Existing source, word IDs/text/order, chords/tags/tempo and placement retained, previous versions recoverable. Chiều initial batch v4; QA audition preference change v5 was restored in v6, no musical edit. Created Bông FINAL `64a3b6ed-a56a-4dcf-bcbc-6164b486fda0` v1, 279/550/271, and CMTT FINAL `1427f09f-c443-4e74-8d92-344ee8b7eecd` v1, 190/366/176. Both processed full FINAL mix through separation/CTC/F0; raw FINAL hashes unchanged. No automatic chords for new sessions. Mùa remains exactly unchanged v3: prior user skip, no authoritative lyrics.

26 relevant Python tests pass; [read-back/browser verification](evidence/batch-rerun-2026-12-02/verification.json) covers five sessions: source audio decoded/played, pending dialog, no overlap/orphan, no page errors, no writes during final verification. [Manifest](evidence/batch-rerun-2026-12-02/manifest.json), screenshots in same folder. All remain reviewable drafts, not gold/final; 1016 words total remain pending rather than guessed MIDI. Batch complete; next task is acoustic QC/calibration when requested, not rerunning completed entries automatically.


#### Lyrics visibility and pitch diagnostics — 02-12-2026

User reported missing supplied lyrics and asked why pitch was unresolved.
[Plan](../../../CodeGPT_plan/2026-12-02-visible-lyrics-diagnostics.md).
Bông FINAL v1 retains 550 words; 271 pending = 240 timing-blocked before F0,
22 without accepted periodic frames, 9 ambiguous dominant pitch. Do not call
all pending words failed pitch measurements or blame echo without evidence.

Added always-visible source-ordered phrase transcript independent of MIDI in
words_draft. Bounded scroll preserves piano space; yellow review text separates
timing and pitch reasons. Unknown timestamps no longer default to zero in the
hidden word lane. Dialog preserves explicit human correction/save workflow.
Entry: index.html, lyric-review.js, reference-layout.css; no acoustic/data rewrite.

33 JS tests, npm ci, lint pass. [Browser evidence](evidence/visible-lyrics-2026-12-02/report.json):
five real projects unchanged, all words/text/IDs in order, four PC ratios,
zero notes still shows words, isolated manual correction/reload pass; zero JS
errors. Screenshots inspected. npm audit reports pre-existing critical cross-spawn
in toolchain; dependency remediation outside this change, no clean security claim.
Codex self-check only. Next acoustic task remains better singing word boundaries
and F0 evidence; UI fix does not resolve 1016 pending words. Mùa remains skipped.

#### Word-owned RMVPE performance / 1 word = 1 slot — 03-12-2026

Input 5e6327f7 + authorized uncommitted work. [Plan/results/resume](../../../CodeGPT_plan/2026-12-02-word-owned-performance.md).
User reaffirmed 599 words = 599 note slots; supplied lyrics remain lexical SSOT.
Restored old RMVPE pitch engine with pinned model/hash, source-clock whole-vocal
contour and local cache; bounded acoustic word ownership replaces old MIDI timing
as input. Weak CTC with measured nearby F0 yields yellow approximate draft;
no usable evidence keeps visible pending slot, never fabricated MIDI.
automatic_worker.py now routes uploads through this path. Measured word contour
retained; one primary note per word. Original notes do not position lyrics.

Added CHỜ NỐT lane, word/slot counters and pending [?] in printed draft; removed
legacy barline timing snap for words_draft/strict paper projection. Explicit
vocal-extra listen/accept/dismiss records human amendments, preserves original
lyrics and source order; no automatic ad-lib text. Fixed UTF-8 mirror byte writes
on Windows so accepted lyric edits export/import portable JSON without hash drift.
Command validation keeps revisions, IDs, source clock, overlap and ordering guards.

Backed up all five before writes in local_data/word-performance-2026-12-02/backups-before-apply;
applied.json records result. Updated Bông Acapella v654: 550/559 pitched/slots,
CMTT FINAL v2: 365/366, Bông FINAL v2: 542/550, Chiều v7: 267/270,
Tiến v64: 443/449. Total 2194 slots, 2167 measured notes, 27 pending.
IDs/text/order, source/chords/tags/tempo/placement preserved. Mùa unchanged/skip.
Historical batch rerun_all_sessions.py must not overwrite this completed RMVPE run.

34 JS tests + npm ci/lint; final 51 relevant Python tests pass, preceding automatic
upload/CTC/ReOnset tests pass. Browser actual 17s vocal/24 words -> 21 notes/3 pending;
no fresh MIX upload this round. Isolated explicit ad-lib, dismissal, save/reload,
JSON roundtrip, 4 PC ratios and rendered PDF inspected. Final real-session read-only
verification: slot bijection, non-overlap, printed timing equal to notes, audio play,
no page errors, zero writes. [Five-session evidence](evidence/word-performance-2026-12-03/applied-verification.json),
[browser](evidence/word-performance-2026-12-03/browser-report.json),
[upload](evidence/word-performance-2026-12-03/real-vocal-result.json).

Implementation/application complete, not musical accuracy certification or independent QA.
Approximate notes remain yellow; vocal extras may be tails/echo, require listening.
CTC evaluation-license and pre-existing cross-spawn advisory remain as previously recorded.
Main 5174/8769 restarted on new backend. Framework SHA256 unchanged:
8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.

#### CMTT misplaced Lần; reversible blank bars; preview = print — 03-12-2026

[Plan/resume/results](../../../CodeGPT_plan/2026-12-03-cmtt-word-timing-audit.md).
User reported missing Lần and strange sheet, then requested hiding (not deleting)
blank bars and identical preview/print. Independent PDF comparison found all
366 lexical words, no missing text. Lần existed at wrong time: CTC linked an intro
consonant at 5.992s to its ending at 24.212s; RMVPE picked intro bleed at 6.385s.
Added dominant local acoustic-core guard, preserving raw path evidence; broad or
ambiguous lexical windows cannot claim unrelated F0. Sustained vowels/humming
remain intact. Corrected only Lần to 24.135–24.402s/A3; next word đầu at 24.505s.
Full backup before expectedRevision6 → revision7. Other note IDs/edits, lyrics,
chords and source placement retained. Three weak fragmented windows (ai, Lá, ai)
marked for review, not silently moved. Musical gold/listening not claimed.

Paper toggle defaults to hiding truly empty bars; preference is local display only.
Discontinuous layout ranges retain canonical bar numbers, audio clock and all
events. Bars containing harmony, pending words, tempo/dynamics or overrides remain.
Playback cursor hides during omitted bars; toggling restores them. Rest symbols
when shown group continuous empty bars with clearer glyphs. Printing clones same
SVG preview; verified exact page-layer geometry before/after print, both modes.

35 Python + 35 JS, npm ci/lint pass; existing cross-spawn audit advisory remains.
PDF pages rendered/viewed. CMTT 108 visible/130 source bars, 366 notes, 3 pages;
Tiến 183/183 (harmony remains), 443 notes, 5 pages. Browser tests have 0 errors,
0 session writes, reversible/reload checks and four PC ratios.
[Timing audit](evidence/cmtt-timing-audit-2026-12-03/verification.json),
[preview/print](evidence/cmtt-timing-audit-2026-12-03/hidden-bars-verification.json).
No commit/push this task. Codex self-check only; model/evidence limits unchanged.

Follow-up verification after user's concurrent edits: CMTT now v10/BPM80,
366 notes, 80 visible/97 canonical bars, 3 pages; Tiến v82, 448 notes,
187 bars (harmony retained), 6 pages. Kept these revisions untouched. Fixed
fallback-font width caching via preload/loadingdone invalidation; print clones
now freeze preview typography before removing IDs (lyrics previously shrank
16.25px → 13px). View uses print note colors; Edit/Piano Roll retain review colors.
Verified preview/print geometry plus computed lyric typography and actual PDF
page counts, both hide/show modes; rendered and inspected all 3 + 6 pages.
Embedded/standalone system ranges agree after fonts load. Main 5174/8769 reopened;
final read-only checks have zero writes. Previous counts above are historical.


#### Rerun all current eligible sessions — 03-12-2026

[Plan/results](../../../CodeGPT_plan/2026-12-03-rerun-current-sessions.md).
Fresh CTC local-core v2 for all five eligible sessions; verified RMVPE contour
caches reused. Portable backups taken before writes. New merge preserves all
USER_EDIT/MIDI_IMPORT/confirmed notes and resolves automatic/manual conflicts
as pending words, never fabricated notes. Atomic expectedRevision and full
snapshot/input guards; current user BPM/chords/tags/offset/layout retained.

Applied Chiều v13 263/270 pitched/slots, Tiến v83 447/449, CMTT v11 363/366,
Bông FINAL v3 539/550, Bông Acapella v655 546/559. Total 2194 words/slots,
2158 notes, 36 pending; 344 manual notes retained exactly. Mùa v3 unchanged.
CMTT Lần retained; three ambiguous ai/Lá/ai windows now pending, lyrics visible.

23 Python tests pass (includes 7 imported/discovered duplicates). Read-back
and browser verify all five sessions: words/IDs, one slot per word, no overlap,
manual/metadata invariants, source audio playback and decoded waveform, canonical
printed-fragment timing, no JS errors or QA writes. Screenshots inspected.
[Evidence](evidence/rerun-current-2026-12-03/verification.json).
No print code change or new PDF export this rerun; prior print parity checks
remain historical. This is a measured draft, not musical accuracy certification.
Backend 8769 restarted after connection-refused before initial apply; all five
commands then succeeded. Full recoverable inputs/proposals/manifest under
local_data/rerun-current-2026-12-03/. No commit/push in this task. Framework version
unchanged: 8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.


#### Sheet metadata and visible PDF export — 03-12-2026

[Plan/results](../../../CodeGPT_plan/2026-12-03-sheet-info-pdf.md).
User lacked accessible author/BPM/sheet metadata editing and PDF action.
Added sheet toolbar actions and native dialog (title, subtitle, composer,
lyricist, BPM, meter, key), existing command queue/undo history and server save.
Project title now wins over lyrics-document title without changing source words.
Equal author names combine as Nhạc và lời; all header double-clicks open dialog.
Failed saves keep inputs for retry; Cancel makes no write. PDF opens browser
print/Save as PDF using current preview, same fonts and page layer geometry.

QA caught stale initial tempo label/raw bpmAtSample despite new manual BPM;
uses canonical scoreTempoSegments now. Future tempo marks retained/editable.
Subtitle/credits typography and ink consistent on screen/print.
35 JS tests, npm ci and lint pass. Existing dependency advisory unchanged.
Disposable session tests cover save/reload, invalid BPM, 503/retry, unchanged
notes/words/source, both author layouts, all four PC ratios. Actual 4-page PDF
rendered and visually inspected, normalized page geometry/typography equal,
zero JS errors, no real-session writes. Undo history uses existing pushCommand;
no new UI undo check or independent QC claim this task.
[Evidence](evidence/sheet-info-2026-12-03/verification.json).
No server/model change, no commit/push. Framework SHA256 unchanged.


Sheet heading follow-up: header no longer floats as a separate card. A4 first
surface includes heading at actual paper width; print/preview retain same layers.
Double-click title/subtitle/credits/initial BPM focuses the corresponding field;
Enter supported. Fixed View-mode capture handler that blocked metadata dblclick.
35 JS tests/lint/npm ci pass, fixture browser and all four rendered PDF pages
inspected; zero real-session writes. [Evidence](evidence/sheet-heading-2026-12-03/verification.json).
User side questions answered from code/current session: words-first worker has
no chord inference integration (legacy SheetSage2 route exists), reruns preserve
chords; CMTT project/analysis key=null and renderer falls back to no key signature.
No key inferred or assigned and no chord inference executed in this UI task.


Sheet margin follow-up: centered engraving instead of left-anchored scale;
credits align with staff right edge. Shared screen/print margin tokens (24px
horizontal,28px vertical); inter-page surfaces/gaps include page padding.
Measured left/right staff margins92.129/92.130px; credits align within0.005px.
35JS tests/npm ci/lint and disposable browser flow pass,4-pagePDF rendered/viewed,
preview/print layers equal,0 real-session writes. [Evidence](evidence/sheet-margins-2026-12-03/verification.json).
No model/session changes; framework version and existing advisory unchanged.


#### Compact sheet heading and requested CMTT chords — 03-12-2026

[Plan](../../../CodeGPT_plan/2026-12-03-cmtt-chords-header.md). Initial BPM now
shares the author row and opens the BPM field on double-click/Enter. Matching
author names remain one Nhạc và lời line. Empty subtitle no longer reserves
a placeholder row; score system top inset reduced36→12. Later tempo changes
remain in the staff; initial mark is not duplicated. Fixed load completion
clearing header BPM. Preview/print use class-based tempo typography.
35JS/lint and14Python chord/review tests pass; disposable4PC browser/PDF checks
pass,4rendered pages inspected,0real-session writes in UI QA.

CMTT recognition is running separately with source/hash/provenance safeguards;
report and raw chunks in local_data/session-chords-2026-12-03/<sessionId>.
Do not claim applied until applied.json and browser read-back exist.


CMTT chord checkpoint completed: v12→v13,95named candidates+1initialblank,
source/notes/words/metadata invariant checks pass. Recognition uses verified
source-minus-cached-BS-RoFormer-vocal residual; model timestamps retained,
review required, not listening-certified. Local CUDA runtime isolated after
current .venv was found CPU-only; original .venv/Denoise untouched. Rawchunks
and before-v12 recovery snapshot under local_data/session-chords-2026-12-03.
Readable chord font and spacing from measure labels; duplicate footer author
removed. Browser full audio load/reload0writes/errors;4-pagePDF inspected,
96chord labels share exact preview/print positions. [Evidence](evidence/cmtt-chords-2026-12-03/verification.json).
No auto-key/final/rerun/commit/push; on-demand operation for CMTT only.


#### Hide wordless measures / simplify sheet toolbar — 03-12-2026

[Plan](../../../CodeGPT_plan/2026-12-03-hide-wordless-bars.md). Filter renamed
Ẩn ô lời trống and uses lyric coverage including linked note sustains and
pending word positions. Chord-only/note-only measures no longer force visibility.
Hidden-bar overlays are omitted rather than projected onto the next visible bar;
underlying chord/note/word timestamps and real bar numbers stay intact.
Removed bar-layout entry/status from toolbar; available in Inspector. Auto was
a span status, not an action.35JS/npmci/lintpass. Read-only CMTT v13 80/98bars,
363notes preserved; Tiến v83 156/187bars,447notes preserved. Toggle/reload,4PC,
preview/print SVG+type parity pass;9PDF pages rendered/inspected,0writes/errors.
[Evidence](evidence/hide-wordless-bars-2026-12-03/hidden-bars-verification.json).
No session/model changes or commit/push. Framework SHA256 unchanged.


#### Local sampled piano monitor — 04-12-2026

[Plan](../../../CodeGPT_plan/2026-12-04-piano-soundfont.md). Continued P5:
local Full Grand Piano SF2/Grand for monitor notes/chords and Inspector/chord
preview. Content-addressed catalogue/import,64MB limit, local bank stays out of
Git/portable. auditionSettings v2 carries bank hash/preset; final music hash
unchanged. Missing/corrupt bank fails visibly and can be relinked, no oscillator
fallback. Core4.4.13 + esbuild0.25.12 pinned; generated worklet/licenses committed
with source when committing. CSP permits wasm compilation only, not JS eval.

App-owned sample-clock queue cancels future events + release tails on stop,
seek/rate/mute; repeated-pitch tokens avoid stale note-off. Separate note/chord/
preview gains; normal note-off retains piano release. Inspector Together now
aligns to source time and stops by media clock, including0.5x. Source audio,
notes/words/chords/timestamps untouched. Backend8769/frontend5174 started.

npmci/build:piano,36JS +14Python tests,lint/compile pass. Browser9groups/realPCM,
A4~441.43Hz FFT,attack+0.023ms within graph (not device latency),pause/seek/rate,
missing/corrupt/relink,4PC screenshots inspected;0browsererrors/real-session
writes,CMTTv13 unchanged. [Evidence](evidence/piano-soundfont-2026-12-04/verification.json).
No independent QA/listening-quality certification, no PDF rerender needed.
Existing cross-spawn advisory remains. No commit/push yet. Next: signed timeline
P3/P4 mapping/negative anchor, then preroll export; full P6 remains open.
Framework SHA256 unchanged:8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.
