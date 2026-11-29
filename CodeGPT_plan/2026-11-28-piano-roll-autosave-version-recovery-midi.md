# Plan auto-save phiên bản Piano Roll, recovery và nhập MIDI

Ngày lập: 28-11-2026. Cập nhật 29-11: **đã triển khai nháp IndexedDB trước mạng và recovery cơ bản của REC-01**; có checksum, phân biệt tab, ACK không xóa nháp mới hơn, chặn áp dụng nháp lệch revision. Đã có snapshot bất biến khi chủ động Lưu bản cuối. **Chưa hoàn tất** lịch sử tất cả autosave/retention/restore, diff conflict, UI draft Inspector và MIDI staging. Nội dung dưới mô tả mục tiêu đầy đủ, không phải tất cả đã nghiệm thu. Yêu cầu bổ sung trực tiếp của người dùng: có auto-save version thì có auto recovery hoặc import .mid. Đi cùng `2026-11-28-piano-roll-timing-and-editor-fixes.md`; không thay thế sáu yêu cầu trước.

## 1. Hiện trạng đã đọc

- `index.html:markDirty` debounce500ms; `saveProject` của session gửi replace_project lên backend. Nếu lỗi thì báo Save failed và return false, chưa ghi draft IndexedDB trong nhánh này.
- IndexedDB `ScoreLocalV3` đang có projects/audio cho đường lưu legacy; không phải kho version theo session.
- `session_store.py` lưu project hiện hành trong session_info; project_commands có commandId/digest/revision/result_json cho idempotency. Không nên coi bảng retry này là API lịch sử phục hồi đã hoàn chỉnh.
- Đã có Load MIDI guide / importMidiGuide. Cần dùng lại parser/luồng phù hợp, bổ sung preview, chọn track, offset, bảo toàn dữ liệu và snapshot trước nhập; không giả định MIDI khôi phục đủ toàn bộ project.

## 2. Hành vi người dùng nhận được

1. Mỗi chỉnh sửa đã kết thúc như thả chuột/Confirm/CRUD ghi bản nháp phục hồi cục bộ; khi rảnh500ms gửi autosave. Không lưu mỗi pixel pointermove. Inspector còn chưa Confirm có thể lưu draft UI riêng, không biến thành note đã chốt.
2. Hiện trạng thái chính xác: “Đã lưu nháp trên máy”, “Đang đồng bộ”, “Đã lưu phiên bản… lúc…”, “Chưa đồng bộ: …”. Chỉ báo đã lưu server sau transaction thành công.
3. Nút “Lịch sử” mở danh sách phiên bản theo giờ, thao tác, số note/chord/word thay đổi; có Xem trước, Khôi phục, Ghim, Xuất MIDI và Tải bản sao project. Dùng timezone của người dùng, hiển thị revision khi cần xem chi tiết.
4. Mở lại sau crash: tự tìm và dựng bản recovery hợp lệ nếu đúng session/audio/baseRevision, có thông báo đã khôi phục bản nháp cùng nút bỏ bản nháp. Chưa tự ghi đè server; bản phục hồi chỉ được đồng bộ sau khi người dùng tiếp tục chỉnh hoặc chọn lưu.
5. Nếu server đã có revision mới, không tự chọn bản local ghi đè: hiển thị bản server và bản nháp, có preview chênh lệch, giữ nháp để phục hồi thành bản sao hoặc áp dụng có kiểm tra revision.
6. “Nhập MIDI” là đường lấy lại giai điệu từ file khi không có bản recovery hoặc muốn dùng file khác. Mặc định preview và tạo bản sao làm việc; muốn thay melody hiện tại thì xác nhận trong dialog với bản sao trước nhập.

## 3. Dữ liệu và lưu trữ

### REC-01 — Nháp cục bộ trước mạng

IndexedDB store mới, migration tương thích store legacy. Key gồm origin/sessionId/audioHash/clientId/draftSequence. Record chứa baseServerRevision, schemaVersion, contentHash, timestamp, snapshot canonical, pending commandId và trạng thái chưa đồng bộ. Lưu UI draft/selection/scroll tách khỏi nội dung bản nhạc; không lưu Blob audio mỗi phiên bản.

Ghi draft theo chuỗi để completion cũ không ghi đè draft mới. Chỉ xóa/đánh dấu đã đồng bộ đúng draftSequence sau ACK của nó; ACK cũ không được xóa các chỉnh sửa mới. Có quota error/disk full rõ ràng và nút tải draft; không báo “đã lưu nháp” khi transaction IndexedDB thất bại. beforeunload/pagehide chỉ hỗ trợ bổ sung, không là cơ chế lưu chính.

Origin khác localhost/127.0.0.1/cổng khác không chia sẻ IndexedDB: lưu server là kênh khôi phục bền vững xuyên các URL; UI phải nêu bản nháp đang nằm ở trình duyệt này. Không hứa cứu được thao tác cuối chưa kịp commit trước khi nguồn điện bị cắt.

### REC-02 — Version backend bất biến

Bổ sung bảng snapshot/version riêng trong SQLite mỗi session; không trộn lifecycle/retention với project_commands. Trường dự kiến: versionId, revision, parentVersionId, createdAt, reason, schemaVersion, contentHash, sourceHash, sampleRate, payload, pinned, restoredFromVersionId. Lưu canonical notes/words/lyrics/chords/tags/tempo/meter/offset/corrections; refined output là dữ liệu dẫn xuất có phiên bản, được dựng lại.

Trong **cùng transaction**: validate command → cập nhật project → ghi snapshot của revision → ghi kết quả idempotency → commit. Retry cùng commandId trả đúng kết quả, không sinh version trùng. Project JSON mirror không phải nguồn quyết định khi chưa ghi được ra file; recovery dựa trên SQLite đã commit.

Mỗi command được chấp nhận có version, bỏ snapshot nếu nội dung canonical không đổi. Không cố định chỉ lưu “mỗi 5 phút” vì sẽ bỏ mất chỉnh sửa. UI có thể nhóm các autosave gần nhau, vẫn giữ được từng revision còn trong retention.

Retention đề xuất ban đầu, có cấu hình và đo dung lượng trước phát hành: giữ mọi version trong24h; sau đó mỗi5phút đến7ngày, mỗi giờ đến30ngày, một bản/ngày đến90ngày. Luôn giữ bản đang dùng, bản ghim và snapshot trước restore/import/migration; bảo đảm còn ít nhất100 version gần nhất. Không xóa version chưa đồng bộ, draft lỗi hay command ledger phục vụ retry bằng job retention snapshot. Bản được bảo vệ làm tăng dung lượng thì cảnh báo, không tự xóa. Retention chạy sau commit và có dry-run kiểm nghiệm.

### REC-03 — Recovery và restore

Restore là command mới với expectedRevision + commandId + versionId, không tua ngược revision và không sửa snapshot cũ. Kiểm sourceHash/rate/schema, normalize legacy trên bản sao, validate interval/link/chord/grid liên quan; giữ snapshot trước restore. Nếu version cũ có overlap hoặc dữ liệu thiếu, mở thành recovery draft để sửa, không âm thầm cắt notes rồi báo restore thành công.

Mất response sau commit: retry cùng commandId. HTTP422: giữ draft, chỉ rõ lỗi, không vòng lặp gửi lại payload y hệt. HTTP409: giữ cả hai nhánh và cho xem chênh lệch. Backend unreachable: tiếp tục cứu draft trên máy; khi reconnect so revision trước khi đồng bộ. Multi-tab có clientId và thông báo tab khác thay đổi; backend revision vẫn là lớp chống mất cập nhật cuối cùng.

App crash → tìm draft → kiểm checksum/source/schema → đối chiếu revision → tự mở draft an toàn hoặc màn chọn bản khi conflict → validate → save thành revision mới. Hash mismatch/corrupt payload không được áp dụng; giữ bản lỗi có thể tải xuống và chọn phiên bản hợp lệ gần nhất. Không thay audio gốc khi recovery.

## 4. REC-04 — Import .mid/.midi an toàn

Luồng: chọn file → parse trong staging → hiển thị track/channel, số note, tempo/meter, duration, lyric meta nếu có → chọn melody track → chọn offset so với audio hiện có → kiểm overlap/bounds → preview nghe và nhìn → tạo snapshot trước nhập → áp dụng một transaction vào bản sao hoặc melody hiện tại theo lựa chọn.

- Tick → thời gian bằng tempo map của MIDI, rồi quy đổi sang sampleRate dự án; không dùng một BPM cho cả file nhiều tempo. Đối với SMPTE/time division hoặc format chưa hỗ trợ, báo rõ thay vì đoán.
- File có nhiều track, percussion hoặc polyphony: không tự gộp tất cả vào melody đơn âm. Người dùng chọn track; nếu track đó vẫn overlap, hiển thị conflict để sửa trong staging. Không tự chọn nốt cao nhất hoặc xóa nốt ngắn.
- Tách lựa chọn dùng tempo/meter từ MIDI hay giữ timeline dự án; preview cho thấy ảnh hưởng. Offset cho phép giai điệu vào sau intro; phần vượt audio phải xử lý rõ trước khi áp dụng, không âm thầm clip.
- Mặc định giữ audio, raw lyrics, chords và tags hiện có. Note IDs nhập là ID mới có provenance fileHash/track/channel/event; links word→note cũ không thể giữ mù quáng: chuyển thành liên kết cần đối chiếu, bảo toàn text và mapping cũ trong version trước nhập. Căn lại lời là bước có preview riêng.
- MIDI chứa note/pitch/time và một số metadata; **không bảo đảm chứa waveform/audio, liên kết word đầy đủ, Inspector draft, correction và lịch sử**. Khôi phục project đầy đủ dùng snapshot/project backup; import MIDI khôi phục phần dữ liệu mà file thực sự có.
- Export MIDI từ version chọn phải là chính version ấy. Backup đầy đủ có manifest schema/hash và tham chiếu audio; nếu không đóng gói audio thì ghi rõ cần file gốc. Không dùng đuôi .mid cho snapshot JSON.

## 5. Contract API dự kiến và trách nhiệm

| API/command | Input | Output / failure |
|---|---|---|
| GET /api/sessions/{id}/versions | cursor, limit | Metadata phân trang, không tải mọi payload |
| GET /api/sessions/{id}/versions/{versionId} | session + version | Snapshot xác thực hash/schema; không cross-session |
| restore_project_version qua /commands | versionId, expectedRevision, commandId | Revision mới, restoredFrom; 409/422 không mutate |
| pin version | versionId, pinned:boolean | Metadata retention; không sửa nội dung snapshot |
| MIDI import preview | file + track/options | Staging token/hash, thống kê/conflicts, không ghi project |
| import_midi_snapshot qua /commands | stagingId/hash, offset/options, expectedRevision | Snapshot trước nhập + revision mới trong transaction |

Tên endpoint là thiết kế dự kiến, rà routing hiện hành trước khi chốt; không mở các API CRUD dư thừa nếu command hiện có đủ. Data/BE phụ trách migration/version/restore; FE phụ trách local draft, trạng thái, History và preview; kiểm thử độc lập chưa được thực hiện. Security scope: session isolation, path traversal với file/version ID, giới hạn kích thước MIDI/payload và validation. Platform scope: SQLite transaction, disk/quota/full, retention/rollback trên máy PC; chưa có cloud deploy.

## 6. Thứ tự triển khai và acceptance

| Vòng | Công việc | Điều kiện hoàn tất |
|---|---|---|
| REC-01 | Local draft trước request + status | Sửa note khi422/offline → đóng/mở → còn đúng draft và lý do chưa sync |
| REC-02 | Snapshot transaction + lịch sử | Mỗi commit đúng một version; retry không trùng; crash không sinh project/version lệch nhau |
| REC-03 | Auto recovery + restore | ACK cũ không xóa draft mới;409 giữ hai bản; restore tạo revision mới; Undo/redo và reload nhất quán |
| REC-04 | MIDI staging/import/export | Multi-track/tempo/offset, overlap, malformed file, lyric link; cancel không mutate; áp dụng có bản trước nhập |
| REC-05 | Retention + UI PC + failure tests | Giữ pinned/current/recovery, quota error trung thực; bốn tỷ lệ không cắt nút/history |

Test matrix bắt buộc: ngắt mạng trước request; commit xong nhưng mất response; crash sau local draft trước ACK; đóng tab khi debounce chưa chạy; hai tab cùng session; đổi session khi request cũ đang về; restart server; disk full; IndexedDB quota denied; corrupt snapshot/hash mismatch; schema cũ; MIDI multi-tempo, polyphony, empty/truncated và no lyrics; restore bản có chord thiếu isBlank; restore notes overlap; export/import timing round-trip sai số trong phép đổi tick/sample đã công bố.

Mutation/failure injection chỉ dùng session tạm. Lưu evidence theo commit và schemaVersion; đo thời gian ghi/lưu trên bài thật qua bản sao và fixture lớn trước chốt giới hạn. Screenshot bốn tỷ lệ PC, chữ≥12px,11:10 sidebar gọn. Không tuyên bố auto recovery thành công chỉ vì autosave HTTP200.

Traceability: NEED-05/INFO-05/REQ-REC-01/02 = biết chỉnh sửa đã được bảo vệ ở đâu; NEED-06/INFO-06/REQ-REC-03 = chọn đúng phiên bản phục hồi và xem phần khác; NEED-07/INFO-07/REQ-REC-04 = biết MIDI mang lại dữ liệu gì và ảnh hưởng timeline. Bước tiếp theo: FIX-02 và REC-01 trước, sau đó khóa contract version/restore cùng validator notes/chords.
