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

## Lệnh chạy đã xác nhận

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


