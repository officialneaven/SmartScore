# Kế hoạch triển khai Kí Âm — bản tiếp tục công việc

Ngày cập nhật: 29-11-2026, Asia/Saigon. Repo `E:/Work Hold/KiAm/ScoreLocal_V5_2_macOS`, branch `Kilo`, HEAD đầu vào `c0b2b2ab`. Có thay đổi chưa commit từ nhiều lượt; không reset/clean hoặc coi HEAD là toàn bộ mã đang chạy.

**Đây là checkpoint chính để tiếp tục sau gián đoạn.** Đọc file này cùng `docs/plan/architect/continuation-2026-11-25.md` và `AGENTS.md` trước khi sửa. Giữ các plan chi tiết cũ làm đặc tả; quyết định mới trong file này thay phần mâu thuẫn đã được người dùng sửa.

## 1. Mục tiêu và ranh giới

- Người dùng tạo phiên, thêm nhạc, kí âm tự động, nghe/đối chiếu/chỉnh nốt–lời–hợp âm, lưu nháp và chốt bản cuối.
- Kí Âm chạy độc lập. Chỉ copy phần cần từ Denoise; không sửa hoặc chạy chung frontend/backend Denoise. `desktop/` → frontend5174 → backend8769 trong KiAm. Launcher `E:/Work Hold/KiAm/start-kiam.bat`.
- Chỉ PC: 16:9,16:10,16:11,11:10. 11:10 thu sidebar. Mobile hoãn. Không scaffold lại NextJS hoặc triển khai cloud theo đề xuất Nemotron.
- Audio, lyrics, notes, chords và revisions thuộc cùng phiên. Dữ liệu thật không được dùng để thử thao tác phá hủy. Clone sang session QA; không tự cắt/xóa nốt thật để làm test/final pass.
- Layout theo ảnh người dùng; font tối thiểu12px. Một waveform; bỏ transport waveform trùng, nút Play và volume ở footer. Space phát/tạm dừng theo con trỏ, Ctrl+wheel zoom ngang.

## 2. Quyết định nghiệp vụ đã chốt

### Timeline

Sample nguyên + source hash + sampleRate + offset là mốc thời gian. Phải phân biệt: thời điểm phát audio; onset/end nốt; onset/end word từ Whisper; liên kết lời chuẩn với nốt; beat/bar theo tempo/meter. Không kéo waveform theo chiều dài chord tail. Waveform stereo hiển thị năng lượng của cả kênh.

Vùng năng lượng giảm rồi bật lên là bằng chứng onset/re-attack. Bắt chân lần tăng mới, không lấy đỉnh lớn nhất làm onset. Khi đề xuất cho “Em / sẽ / thôi”, không được dùng cùng một attack mạnh của từ bên cạnh. Giới hạn vùng tìm bởi các nốt lân cận; thiếu bằng chứng thì báo chưa rõ. Whisper không phải ground truth. Tuning, F0, phụ âm/âm bật hơi và melisma cần kiểm chứng riêng trước automatic correction.

### Flowing và hợp âm

- Chip **Flowing mặc định bật**. Kéo nốt: dịch nốt đó và các nốt sau trong melody cùng delta, giữ khoảng cách và duration; words gắn theo nốt. Kéo chord: dịch chord đó và các chord sau. Hai luồng không tự kéo nhau.
- Tắt Flowing: chỉ dịch item được chọn; từ chối va chạm. Preview phải thể hiện các item đang bị đẩy, không chỉ đổi sau khi thả.
- Resize nốt snap lưới1/16, cả preview và kết quả lưu cùng biên. Flowing bật: đẩy các nốt sau theo thay đổi duration. Căn onset audio bằng mốc vàng không bị ép lưới.
- [+] nhập N hợp âm của một vòng, lặp vòng tới hết bài; mỗi chord mặc định1bar. Không phải N chords/bar. Điểm bắt đầu do user đặt, có thể sau vài câu hát.
- Chèn blank trái: tạo1bar trống tại vị trí chord được chọn, đẩy chord đó và toàn bộ phần sau1bar. Chèn phải tương tự. Chord giữ ID/symbol; notes/words/audio không dịch theo.
- C#m7 sau vòng đầu Bông Hoa Mới: phải chèn blank hoặc kéo tới đoạn “lên đồ”, vòng `C#m7 – F# – D#m7 – G#m7` phía sau đi cùng. Blank1bar và kéo tới onset tùy chọn là hai thao tác khác nhau; không ép onset câu hát về đầu bar.
- Delete hiện giữ vị trí các slot còn lại (tạo gap), không ngầm ripple-delete. Menu6 lựa chọn: chord trái/phải, blank trái/phải, edit, delete.
- Bars là lưới nhịp, không phải số thứ tự chord. “2 · Intro” cùng hàng, tag dài ellipsis + tooltip, không bị cắt dọc. Tag click seek; edit có chủ ý.

### No overlap và final

Melody là đơn âm: interval `[start,end)` không giao nhau bất kể MIDI pitch. Chạm biên cho phép. Session cũ lỗi vẫn mở và lưu draft để sửa; không tự xóa bằng chứng. Chỉnh conflict không được tạo conflict mới hoặc làm nặng hơn. Lưu bản cuối phải qua full validation.

Lỗi final cần hiện bền vững, nói rõ draft đã lưu hay chưa, nốt lỗi và cách đi tới nốt. “Rút đuôi chồng lấn” chỉ chạy sau user xác nhận; không đổi onset/pitch/word/audio; có Undo. Các nốt cùng onset cần xử lý riêng, không tự chọn nốt để xóa. Sửa tiếp sau final thành draft; final snapshot cũ bất biến.

## 3. Trạng thái thực tế

`[x]` = đã có code và bằng chứng cho phạm vi mô tả. `[ ]` = chưa xong, đang làm hoặc thiếu nghiệm thu. Không dùng pass của fixture để tuyên bố chính xác toàn bộ bài hát.

| ID | Trạng thái | Phạm vi / entry point | Bằng chứng và giới hạn |
|---|---|---|---|
| PC-01 | [x] | `desktop/`, launcher, danh mục thống nhất, pipeline riêng | Bốn tỷ lệ PC; tạo/upload/STEM/RMVPE/final fixture pass. Denoise không đổi |
| CH-01 | [x] | Legacy isBlank và lỗi lưu, `chord_arrangement.py`/session commands | Backup migration, validate trước commit, draft giữ khi422 |
| CH-02 | [x] | Giữ beat phase thay roundtrip mỗi command; blank/drag đẩy flow | Bản sao real revision297: C#m7 từ14,286780s → blank17,077483s; drag mục tiêu18,8s → snap18,821655s. Undo/reload/IDs/notes/words/source pass |
| UI-02 | [x] | Chords một hàng; bar guides chung; “2 · Intro” inline | Browser check tag bounds và screenshot; không pack chord xuống hàng thứ2 |
| TM-01 | [x] | Waveform sample theo px/s, gutter86, stereo, không stretch theo chord tail | Pulse fixture giữ1,15s khi timeline4s→6s; PC font/bounds pass |
| TM-02 | [x] | Mốc vàng thủ công + đề xuất energy onset, marker Whisper khi có | Shift+click, Tìm onset, Áp mốc vàng; chỉ sửa khi user áp dụng; chưa là auto alignment |
| FL-01 | [x] | `move_note_flow`, chord flowing, preview, resize1/16 | Browser on/off, followers, persists, resize preview=commit. BE từ chối overlap mới/bounds |
| FV-01 | [x] | Final snapshot + panel lỗi + trim có xác nhận | Fixture overlap bị chặn → trim → final thành công. Real còn overlaps, không tự sửa |
| RC-01 | [x] | IndexedDB trước mạng, checksum/clientId/ACK, recovery cơ bản |422→reload→restore, stale revision không tự ghi đè. Chưa kiểm đầy đủ quota/crash mọi điểm |
| IN-01 | [x] | Inspector B3/phím đen, chọn pitch không tự đóng, nút tiếng Việt và Confirm theo ACK | Browser B3/B-flat3/C4,422 giữ candidate, delete/undo/split giữ panel, loop toggle, Close/Escape,4PC bounds. Size đã chuyển sang Transcription |
| IV-01 | [ ] | No-overlap trên tất cả đường sửa/restore/import/undo | Hiện typed drag/resize và final đã có; split/duplicate/legacy replace chưa đóng toàn bộ |
| RC-02 | [ ] | Autosave versions bất biến, retention, history/preview/restore | Final snapshots không thay thế lịch sử toàn bộ revisions |
| RC-03 | [ ] | Conflict diff/recovery nhiều bản, quota/download, crash matrix | Cơ bản giữ draft đã có; UI chọn nhánh và recover-as-copy chưa hoàn chỉnh |
| MI-01 | [ ] | Import MIDI staging, track/offset/tempo, overlap preview | Chưa coi import MIDI hiện hành là full project recovery |
| AL-01 | [ ] | Alignment backend SSOT + calibration/gold set | Còn frontend DP và backend fallback; chưa hợp nhất |
| AU-01 | [ ] | Acoustic quality: tuning, re-attack, vibrato, slide, MusicXML importer | Một số regression trước đã sửa; còn chất lượng vocal thật, tuning và MuseScore visual |

## 4. Trình tự triển khai tiếp

### Vòng A — Chốt năm lỗi hiện tại và đưa runtime cùng phiên bản

1. Kiểm CH-02 bằng bản sao dữ liệu hiện tại, không chỉ fixture BPM120. Blank→undo→drag→reload; giữ bốn chord trước vị trí chọn.
2. Frontend file đổi ngay nhưng Python backend không auto reload: khởi động lại **đúng backend8769** sau xác minh PID commandline. Không kill Denoise5173/8000 hay Score8767 cũ.
3. Browser kiểm note/chord Flowing, snap, waveform, final panel và tagIntro. Chụp/xem ảnh bốn tỷ lệ.
4. Lưu JSON/screenshot + continuation. Trạng thái: đã thực hiện; backend8769 đã restart bản sửa, đang dùng localhost5174.

### Vòng B — Inspector (IN-01, ưu tiên kế tiếp)

1. Tách currentMidi/draftMidi/playingMidi. Mở B3 phải tô B3 và đúng octave; phím đen tương tự.
2. Chọn phím chỉ preview; không đóng khi rebuild DOM. Bỏ document click-outside auto-dismiss. Chỉ Đóng/Escape hoặc Confirm thành công đóng panel.
3. Confirm gửi command; lỗi422/network giữ popup, giữ candidate và báo lỗi. Không báo saved trước ACK.
4. Nhóm Nghe: Nghe gốc / Nghe nốt thử / Nghe đối chiếu / Lặp đoạn. Nhóm Sửa nốt: Tách / Gộp tiếp / Nhân nốt / Xóa. Size/Auto bố cục chuyển khỏi Inspector.
5. Split/merge/delete không tự đóng panel; trường hợp nốt bị xóa giữ trạng thái đã xóa + Undo/Đóng. Không mất pitch draft âm thầm.
6. Test B3/C4/phím đen, đổi octave, click liên tiếp, Escape/Close/Confirm, failure giữ mở, 4PC ratios và ảnh thật.

### Vòng C — Ràng buộc mọi đường sửa (IV-01)

1. Tạo validator interval chung và policy rõ cho legacy conflict; lộ trình typed commands thay các mutator snapshot không kiểm soát.
2. Phủ split, merge, duplicate, add, Inspector timing, dịch lời có kéo nốt, restore/import, undo/redo và replace_project.
3. Duplicate chỉ vào gap đủ chỗ hoặc theo Flowing có preview; merge không nuốt nốt thứ ba. Không sửa audio offset chỉ để che lỗi.
4. Test cùng pitch/khác pitch, chứa trọn interval,1sample, chạm biên, cùng onset, first/last, offset, tempo change; API trực tiếp cũng phải bị chặn.
5. Giữ draft conflict cũ và chỉ cho giảm conflict; strict validation trước final/export hợp lệ. Snapshot trước sửa batch, undo khôi phục đúng.

### Vòng D — Version history và recovery (RC-02/03)

1. Bảng version snapshot riêng trong SQLite; versionId/revision/parent/time/reason/hash/source/rate/schema/pinned. Cùng transaction command + snapshot + project + idempotency.
2. API list/preview/restore; restore tạo revision mới, không tua lùi revision, giữ bản trước restore. Retry không nhân bản.
3. UI Lịch sử: xem giờ, loại thay đổi, note/word/chord counts; preview rồi restore hoặc tạo bản sao.
4.409 giữ hai nhánh; không rebase tự động. IndexedDB khác origin không dùng chung. Có download nếu quota/disk lỗi; chỉ báo local saved sau transaction.
5. Retention theo plan recovery cũ: dry-run trước, bảo vệ pinned/current/pre-migration/pre-import/restore; không xóa command ledger tùy tiện.
6. Fault injection: trước/sau DB commit, mất response, crash/reload, hai tab, stale draft, corrupt hash, source mismatch, quota. Báo chính xác điểm chưa kiểm.

### Vòng E — MIDI recovery (MI-01)

Chọn file → parse staging → chọn melody track/channel → chọn offset + giữ/nhận tempo map → preview conflicts → snapshot → apply một transaction. Hỗ trợ multiple tempo, nốt qua bar; không gộp polyphony thành melody bằng cách tự bỏ nốt. MIDI không chứa đủ audio/word links/chords/history, không thay full project backup. SMPTE/chưa hỗ trợ phải báo rõ.

### Vòng F — Alignment và chất lượng âm nhạc (AL-01/AU-01)

1. Đóng băng các đoạn audit bằng source hash/revision, tạo bản gán mốc tay sau nghe: Em/sẽ/thôi, suy, lên đồ, Bye, câu lặp, melisma, intro/outro, low energy, vibrato/re-attack/slide.
2. Tách evidence: source words, Whisper audio intervals, energy envelope/valley/rise, F0/confidence, note intervals và user corrections. Không sửa audio/Whisper raw khi user dịch melody.
3. Backend alignment một pipeline versioned, FE render proposal/commands. Matching theo thứ tự + thời gian, có bỏ qua đầu/cuối, nội suy có confidence, giữ anchors user đã xác nhận.
4. Đề xuất bất định phải hiện uncertainty; không tự tạo timestamp “chính xác” từ silence hoặc strongest peak. Không tự dịch cả bài dựa trên một từ.
5. Tách calibration và acceptance set; đo onset/end median/P95/max, link accuracy, missing/unassigned, false-confident. Chốt ngưỡng với bằng chứng trước bật auto-apply.
6. Tuning offset/standardA440, segmentation và export: nối tiếp test re-attack/vibrato/slide; MusicXML voices/rest/backup/tie/dots/tuplet/tempo-map phải qua importer thực và render. Ghi rõ giới hạn MuseScore hiện hành.

## 5. Hợp đồng dữ liệu / lỗi / khôi phục

Các command mới đi qua queue hiện hành `expectedRevision + commandId`; BE tính kết quả và validate trước commit. Mọi command fail không đổi revision/project. Chord exact startBeat giữ nếu tương thích sample (sai số rounding≤1sample); không dung túng overlap thực bằng cách nới validator tùy ý.

`move_note_flow`: noteId, requestedSample **hoặc** requestedEndSample, flowing:boolean, midi tùy chọn. `trim_note_overlaps`: reviewed:true. `update_chord_slot`: chordId, requestedSample, flowing:boolean. `insert_chord_slot`: chordId, side, isBlank/symbol. Final chỉ qua `finalize_project(reviewed:true)`.

Pending network command được retry đúng payload trước command tiếp;422 giữ lỗi và draft,409 chặn ghi tới khi giải quyết. Thay audio/source không tự chạy trong việc sửa UI. Không đổi remote/branch hoặc push dữ liệu người dùng khi cập nhật mã.

## 6. Kiểm chứng và artifact

Nguồn framework đã đọc: `E:/Work Hold/.instruction/instructions-main/instructions-main/framework/CHU-TRINH-XAY-DUNG.md`, SHA256 `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`; BE/Data/FE contracts, frontend-design. Owner triển khai/tự kiểm Codex; chưa có reviewer độc lập, không tuyên bố G2/G3.

```powershell
# Tại repo ScoreLocal; JS checks bắt buộc theo AGENTS
npm ci
npm run test:lint
npm run lint
.venv/Scripts/python.exe -m unittest tools.test_melody_flow tools.test_chord_arrangement tools.test_final_version tools.test_project_commands tools.test_refined_alignment
# Browser dùng system Python có Playwright; QA8768 phải dùng session/data dir tạm
python tools/check_timing_flow.py
python tools/check_timing_pc.py
python tools/check_draft_recovery.py
python tools/render_plan.py
python tools/render_plan.py --check
git diff --check
```

Hiện tại: Python38pass, lint probes13/13 và eslint pass; browser9 nhóm timing/flow/final/tag pass,0page errors;4 tỷ lệ PC pass; không ghi vào session thật. Candidate Em1,330s/sẽ1,600s/thôi2,075s chỉ là energy evidence đọc từ audio, chưa gold-label accuracy.

Artifacts đợt này: `local_data/qa/flow-2026-11-29/`, bản bằng chứng được giữ ở `docs/plan/architect/evidence/timing-flow-2026-11-29/`. Đợt độc lập/recovery trước: `.../evidence/standalone-kiam-2026-11-29/`. Báo cáo phải ghi revision đang xem vì user đang chỉnh session song song;276/284/296/297 là các snapshot quan sát khác nhau, không phải agent âm thầm sửa bài.

## 7. Quy trình tiếp tục nếu bị ngắt

1. Đọc plan này, continuation, AGENTS; kiểm `git status --short`. Giữ nguyên dirty session SQLite và mọi thay đổi chưa commit.
2. Kiểm các service/PID/commandline/health: frontend5174, backend8769; QA8768 nếu còn chạy. Không khởi động server thử vào sessions thật. Không suy phiên trước còn sống sau turn abort.
3. Đọc JSON kết quả gần nhất; nếu tool bị ngắt, xác minh exit/result trước khi ghi pass. Test đã pass không chạy lại vô hạn; chỉ chạy phần bị ảnh hưởng bởi sửa tiếp.
4. Sau mỗi task: cập nhật status trong mục3, failure/limit, lệnh và artifact. Ghi **NEXT** cụ thể; không để task đang làm chỉ tồn tại trong chat.
5. Trước kết thúc lượt: cập nhật continuation, renderHTML, đồng bộ bản plan ngoài repo `E:/Work Hold/KiAm/CodeGPT_plan/`, lưu checkpoint nguồn. Nếu chưa xong, ghi phần còn lại rõ, không tuyên bố full plan hoàn tất.
6. Sau sửa backend nhớ restart runtime8769 đã xác minh, rồi kiểm health/luồng; tránh frontend mới chạy với backend cũ như lỗi C#m7 vừa xảy ra.

**NEXT hiện tại:** IV-01 — kiểm interval trên toàn bộ đường sửa, ưu tiên split/merge/duplicate và replace_project/undo. IN-01 đã triển khai tiếp sau khi lưu plan, có `tools/check_inspector_flow.py` và `inspector.json`. Sau IV-01 mới đóng RC-02/03 và MI-01; AL-01 vẫn cần gold set. Nếu user gửi lỗi mới, ghi vào mục3 và xử lý ưu tiên trong cùng mục tiêu, không làm mất các hạng mục trước.
