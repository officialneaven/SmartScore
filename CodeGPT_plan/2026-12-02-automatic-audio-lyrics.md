# Audio + lyrics → bản kí âm nháp — 02-12-2026

Cycle AUTO-WORDS-20261202. Input 5e6327f7 + worktree strict/CTC đã tự kiểm. Owner Codex, không QA độc lập. Tiếp nối plan strict; yêu cầu mới cho phép mở bản nháp còn từ chưa chắc để nghe/sửa, không cần chặn cả bài.

## Hợp đồng

- Người dùng chọn audio và dán/upload lyrics (TXT/MD/PDF có text), bấm tạo bản kí âm. Mix là mặc định; vocal đã tách là tùy chọn.
- Job nền: giữ nguồn → tách vocal khi cần → CTC theo lời chuẩn → F0 theo word windows → lưu draft nguyên tử → mở editor. Hiện phase/progress, reload tiếp tục theo dõi, lỗi có thử lại; không tự chạy lại khi đã tạo draft.
- Chế độ `words_draft`: mỗi từ có đúng một mục; có bằng chứng mới có tối đa một note event. Thiếu thời gian/cao độ thì giữ word ID/text/order, không tạo MIDI giả. Pending có lý do và cách đặt mốc/cao độ thủ công. Từ có timing/pitch còn nghi vấn được đánh dấu để rà, không coi là final.
- Strict hoàn chỉnh giữ nguyên contract; draft là mode riêng, được kiểm ownership/thứ tự/no-overlap. Không dùng legacy note-first remap khi load.
- Chords nhập tay mặc định, không chạy tự động; không ghi vào các phiên cũ/Mùa Muốn Yêu.
- Raw lyrics bất biến bởi máy; parser giữ mọi token hát, section/punctuation phân loại riêng, không mở rộng các đoạn lặp hoặc humming. Cách đọc số không rõ để pending, không tự thay chữ.
- Audio + MIDI nghe đồng thời theo đồng hồ chung. Pending không phát MIDI; khi người dùng nhập timing/pitch hợp lệ, tạo một note có provenance USER_EDIT và save/reload được.

## Thực thi

1. Module parse/document + builder draft + validator/resolve-word command; tests missing evidence/no guess/IDs/overlap/final guard.
2. Tách inference CTC thành service local dùng lại adapter strict loading; progress, F0 theo cửa sổ. Model/engine thiếu thì báo lỗi có thể retry, không báo xong giả. Retry chạy lại inference, chưa có cache dùng chung giữa các job.
3. Job durable SQLite + subprocess worker, serialize GPU, fingerprint input/revision, idempotent start/publish. Restart đánh dấu interrupted và cho retry; worker cũ không ghi đè kết quả mới.
4. UI Create/Prepare: hai đầu vào, lyrics preview, progress, polling/reload/retry; xong mở editor không cần bấm tiếp.
5. Editor: danh sách pending nổi bật, nghe vùng ứng viên, dialog sửa timing/cao độ; có tất cả từ ngay cả khi zero notes. Save final chặn khi pending.
6. Tests unit/API/job retry/stale/restart; E2E upload→job→editor→manual resolve→reload, bốn tỷ lệ PC; chạy smoke ML thật trên audio ngắn riêng, không sửa phiên gốc.

## Evidence / resume

Lưu report và screenshots ở `docs/plan/architect/evidence/automatic-audio-lyrics-2026-12-02/`. Phiên thử trong QA storage. Không đưa audio/model vào Git. Framework đã đọc SHA256 `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`.

Trạng thái: hoàn thành luồng bản nháp trên máy hiện tại. Chất lượng cao độ/timing vẫn cần nghe rà; đây không phải bản final tự chứng nhận.

## Kết quả thực thi

- Entry: `desktop/src/components/AutomaticSession.tsx` → `/api/sessions/{id}/automatic` → `automatic_jobs.py` / `automatic_worker.py` → `ctc_service.py` / `automatic_score.py` → command `apply_auto_transcription` → editor. TXT/MD/PDF được đọc và hiển thị để kiểm tra trước khi chạy.
- SQLite giữ tiến trình; đóng/reload trang vẫn theo dõi được. Start lặp trả cùng job; retry sau lỗi tạo lượt mới trên cùng phiên. Restart đánh dấu interrupted; khóa job bao trùm publish để worker cũ không ghi sau khi bị ngắt. Hash audio/lyrics và revision được kiểm lại trước commit; không ghi đè bản nhạc đã sửa.
- `words_draft` được kiểm ở FE, BE, PUT, typed commands, khôi phục. Mỗi từ có tối đa một nốt, đúng thứ tự, không overlap và không nốt mồ côi. Pending có lý do, giữ ID/chữ/thứ tự, không phát MIDI. `resolve_draft_word` cho người dùng xác nhận timing/cao độ, lưu USER_EDIT và phiên bản mới. Final bị chặn khi còn pending.
- CTC transcript-locked dùng lyrics làm nguồn chữ; không dùng chữ Whisper thay lời. CTC từ quá ngắn/khớp yếu hoặc không đo được F0 → pending. Kết quả trung gian chưa chắc → needs_review. Ngưỡng chỉ là heuristic, không phải xác suất đã hiệu chuẩn.
- Sửa launcher Windows bị hỏng (audio-separator.exe chỉ 1 byte): gọi entry point Python của package cùng môi trường. Nhánh AUDIO tách BS-RoFormer thực sự; không fallback giả sang mix.

## Xác minh ngày 02-12-2026

- **71 Python**, **29 JS**, `npm ci`, ESLint và TypeScript/Vite build đều pass. Tests gồm bảo toàn từ/section, thiếu evidence, overlap, final gate, input hash/revision, retry/restart/stale worker, TXT/PDF và lỗi upload.
- Browser thực: upload vocal 17 giây + file lyrics → reload khi xử lý → tự mở editor → dialog rà từ → reload giữ nốt. **24/24 từ, 8 nốt, 16 pending**. Bốn tỷ lệ PC 16:9, 16:10, 16:11, 11:10; screenshots đã xem.
- Nhạc mix thật 17 giây: tách vocal → CTC → F0 → commit draft. **24/24 từ, 10 nốt, 14 pending**. Playback audio + MIDI hoạt động. Đây là smoke luồng, không phải chấm đúng/sai âm nhạc.
- Browser fixture zero notes: toàn bộ từ vẫn hiện; ô không có evidence để trống; nghe đoạn, sửa/lưu USER_EDIT, reject overlap và giữ popup; reload đúng; nguồn hỏng báo lỗi, thử lại cùng phiên; không tạo draft giả. Không page errors.
- Evidence: [vocal](../docs/plan/architect/evidence/automatic-audio-lyrics-2026-12-02/real-vocal-result.json), [mix](../docs/plan/architect/evidence/automatic-audio-lyrics-2026-12-02/real-mix-result.json), [pending/retry](../docs/plan/architect/evidence/automatic-audio-lyrics-2026-12-02/pending-result.json).
- App chính chạy lại ở `http://localhost:5174`, backend 8769. QA tách riêng 5175/8768. Ba phiên thật giữ revision 652 / 3 / 62; Mùa Muốn Yêu không xử lý. Không áp proposal cũ lên phiên thật.

## Giới hạn / bước tiếp theo

- Model CTC local hiện là prototype CC-BY-NC; không coi việc nối workflow là nghiệm thu chất lượng singing hay lựa chọn model phát hành thương mại. Chỉ kiểm luồng ML thực trên đoạn ngắn; chưa chấm gold trọn bài.
- Tỷ lệ pending còn cao trong đoạn thử. Cần hiệu chuẩn mốc CTC theo vowel sustain/vocal energy và F0 bằng bộ mẫu nghe đã xác nhận; không hạ ngưỡng để tăng giả số nốt.
- Lyrics số hoặc phát âm không nằm trong vocab ở lại pending, chưa có UI từ điển phát âm theo từ. Không tự mở rộng humming/câu lặp. PDF scan không OCR; báo để dán lời văn bản.
- Chords vẫn nhập tay. Model/audio/work files không nằm trong Git. Các thao tác thử chỉ ghi QA storage.
