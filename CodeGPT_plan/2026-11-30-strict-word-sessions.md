# Căn lại ba phiên theo words chuẩn — strict 1:1 (30-11-2026)

Input: `5e6327f7`. Nối tiếp `CodeGPT_plan/2026-11-30-words-first.md` (ReOnset v2).
Repo: `E:/WorkHold/KiAm/ScoreLocal_V5_2_macOS`, branch `Kilo`. Owner: Codex tự kiểm, không subagents/QA độc lập.

## 1. Phạm vi

| Phiên | UUID | Ghi chú |
|---|---|---|
| Bông Hoa Mới | `02b7bf72-eae1-4e69-9ec2-5f68c2c668c3` | Trước là protected; lần này user yêu cầu áp dụng → vẫn backup + không ghi đè sửa tay (baseline Bông: revision 652; Tiến: revision 62) |
| Chiều Buông | `9c328c96-75bd-4fb7-b6a5-be51392887c9` | |
| Tiến Lên Nào, Việt Nam | `d310d2fe-6497-440e-a0fb-978172f09187` | |
| ~~Mùa Muốn Yêu~~ | `c9b2cb49-...` | **Skip** theo trả lời trực tiếp của user |

## 2. Hợp đồng dữ liệu (chốt)

1. **1 word = 1 note event**: không thiếu, không dư, không overlap. Thay khung 2-nốt/từ và 2-từ/nốt của plan cũ **cho chế độ strict**.
2. **Lyrics nguồn bất biến**: chữ/ID/thứ tự không đổi. Whisper không sửa chính tả, không thêm/bớt từ. Humming/vocalise sai số → cảnh báo riêng.
3. **Whisper = bằng chứng đối chiếu, không phải nguồn chữ** (làm rõ theo user):
   - Lyrics chuẩn (chính tả 100%) → Whisper **bám theo** để định thời điểm.
   - Số lượng có thể lệch → Whisper chỉ **remind**; lệch thường nằm ở đoạn "hmmm" viết ngắn, không phải từ hát thật.
   - Logic: vocal stem + lyrics = từ chắc chắn có, không được thiếu/đè (một mồm không hát 2 từ cùng lúc). 4 bars A có 8 words → **đúng 8 notes**, không 7, không 9.
4. **Word windows**: theo source sample, đơn điệu, không overlap; nguồn chính là **CTC forced alignment tiếng Việt**, Whisper cross-check; onset rà bằng ReOnset/F0, **không lấy nốt cũ làm mốc hát**.
5. **Pitch đại diện**: mỗi word lấy **1 cao độ từ F0** trong cửa sổ hát; biến động pitch giữ làm evidence, không sinh thêm nốt. Không có F0 → `unresolved`, không báo done giả.
6. **Chords** (làm rõ theo user):
   - Mặc định **nhập tay**, độc lập trên audio timeline; giữ nguyên vị trí/ký hiệu/độ dài khi căn vocal; **không** chạy nhận dạng hợp âm nền.
   - Chord không nhất thiết link word; nhưng nếu nằm **quá gần (phía dưới)** một word → coi như nhạc sĩ gắn chord đó với word (gợi ý, không ép link).
   - Hai hướng input: (1) tay — mặc định; (2) tự động từ stem nhạc cụ — **chưa làm**, triển khai manual sau.
7. **Strict mode**: chặn Split/Duplicate/Merge/lyric-extend phá tỷ lệ 1:1. Đổi word phải qua editor lời có chủ ý. Chords không bị kéo theo melody, trừ dịch cả bài đã chỉ định.

## 3. Hiện trạng code khi bắt đầu (cập nhật mới nhất ở mục 6)

- `reonset.py` — `words-first-vocal-onset/v2` + `word_windows_from_ctc`/`cross_check_word_windows`: word windows từ nguồn alignment, attack candidates độc lập nốt.
- `lyric_align.py` / `lyric_normalize.py` — sequential DRAFT, **không có forced aligner/CTC/MMS/SOFA**.
- `session_store.py::apply_command` — dispatch: `apply_reonset`, `edit_note_group`, `move_note_flow`, `trim_note_overlaps`, `finalize_project`, chord commands, `replace_project`.
- `session_store.py::_validate_editor_snapshot` — kiểm notes/words/links/chords + bây giờ cưỡng chế 1:1/no-overlap khi `editorMode='strict'` qua `_validate_strict_words`.
- `note_group_commands.py` — split/duplicate/delete/tie/duration; duplicate đã chặn overlap.
- `note-lyrics.js` — attach/extend/create/edit/detach; `extend` cho 1 word gắn 2 nốt → strict phải chặn.
- `chord_arrangement.py` — chords trong `project.project.chords`, neo audio timeline; `anchorNoteId` optional.
- `melody_commands.py` — `overlaps()`, move_note_flow, trim.

## 4. Việc cần làm (thứ tự)

### P0 — Provision CTC forced aligner tiếng Việt (TIỀN ĐỀ)
- Chọn model CTC tiếng Việt (vd wav2vec2 Vietnamese), tải local, chạy GPU (RTX4050 + torch cu128 đã có).
- Cache theo `source hash + model version`; lưu word windows vào `annotations/alignment/`.
- **Fallback nếu không provision được**: Whisper word windows + F0, ghi rõ **chưa đạt CTC**, không claim hoàn thành.
- Acceptance: load model, decode 1 đoạn mẫu, windows đơn điệu/không overlap.

### P1 — Schema & strict contract (Đã triển khai)
- Thêm `project.editorMode='strict'` + word↔note 1:1.
- Validator `_validate_strict_words` (mở rộng `_validate_editor_snapshot`): notes == spoken words; mỗi word đúng 1 note, mỗi note đúng 1 word; zero overlap; không duration<=0.
- Word window lưu `{wordId,startSample,endSample,source,sampleRate,sourceHash,algorithm,confidence}`.
- Test: `tools/test_project_commands.py::test_strict_words_requires_one_note_per_word`.

### P2 — Alignment pipeline (CTC primary + Whisper cross-check) (Đã triển khai phần pipeline)
- `word_windows_from_ctc(project, samples)` → windows theo source sample + `cross_check_word_windows` cho missing evidence.
- Nguồn hiện tại: `whisper_evidence` (backend CTC thật chờ P0).
- Whisper chỉ đối chiếu/remind; lệch "hmmm" → cảnh báo riêng, không sửa chữ.
- Hợp nhất attack candidates của `reonset.py` để rà onset; thiếu bằng chứng → unresolved (đã có test).

### P3 — Pitch đại diện từ F0 (Prototype đã triển khai; chưa nghiệm thu âm nhạc)
- Mỗi word window → F0 (estimate_f0 autocorrelation) → 1 midi note (`69 + 12*log2(f0/440)`).
- Không F0 / window thiếu → `unresolved`, không tạo note đoán.
- Pitch variation giữ làm evidence, không sinh nốt phụ. Test: `test_pitch_from_windows_uses_f0_and_marks_missing_evidence_unresolved`.

### P4 — Strict mode commands & UI guards (Đã triển khai và tự kiểm 02-12-2026)
- BE chặn (422): `edit_note_group` split/duplicate/merge, `note-lyrics` extend, move/resize phá 1:1.
- FE ẩn/disable action phá tỷ lệ + nêu lý do.
- `place_audio_timeline` (dịch cả bài) vẫn cho phép; chords không kéo theo.

### P5 — Áp dụng 3 phiên
- Mỗi phiên: snapshot + hash/revision → chạy alignment → draft qua revision-checked commands → validate 1:1 → giữ bản gốc để restore.
- Bông Hoa Mới: backup + không ghi đè sửa tay revision 62+.

### P6 — Kiểm chứng & evidence
- Unit + browser save/reload/strict edit checks; screenshot đối chiếu.
- Fail: stale revision/hash/lyrics, pending evidence, thiếu F0 → reject nguyên tử, không ghi dở; restore bằng history/backup.
- Không claim gold accuracy; không auto Save final; cập nhật evidence + việc còn lại.

## 5. Rủi ro / mở

- **CTC model là dependency ngoài** — cần chốt model + license trước P2.
- Bông Hoa Mới protected (plan cũ) vs yêu cầu áp dụng lần này — đã theo user, vẫn backup.
- Ngưỡng/nhãn "hmmm" cần định nghĩa riêng để không nhầm với từ hát thật.
- Kết quả nghe chưa chứng minh bằng structural tests; không tự final.

## 6. Checkpoint tiếp tục — 02-12-2026

Input vẫn `5e6327f7` + P1/P2/P3 chưa commit trong worktree. Lượt này tích hợp phần đang làm, không reset thay đổi cũ. Framework SHA256 đã đọc: `8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a`. Codex tự kiểm; không claim QA độc lập/G2/G3.

### Đã sửa và kiểm chứng

- **P1/P4:** validation 1:1 cho mọi command, kể cả `update_note`, và đường PUT project. Kiểm ID trùng, ownership, thứ tự nguồn, placeholder, duration/overlap và liên kết ngược. Không tắt strict bằng snapshot; phục hồi bản cũ qua `restore_project_version`, đọc revision đã lưu trong transaction. Save/retry/restore nguyên tử.
- **P4 UI:** khóa split/duplicate/merge/delete, và attach/extend/create/detach riêng lẻ. Sửa chữ có chủ ý, sửa cao độ, move/resize hợp lệ vẫn dùng được. Tooltip/context menu giải thích 1 từ–1 nốt. Thay đổi word count cần workflow sửa lời + dựng lại proposal, chưa cung cấp trong strict editor ở lượt này.
- **P4 load:** không chạy remap/repeated-word normalization/token migration legacy trên strict snapshot. Chords giữ vị trí tường minh, không theo `anchorNoteId` cũ khi render/projection. Dịch cả bài vẫn là command riêng.
- **P2/P3:** sửa lỗi source samples bị trừ score offset, chuyển source sample rate sang decoded rate trước khi đo F0. Tách `word_windows_from_whisper` khỏi `word_windows_from_ctc`; thiếu CTC không giả là đã căn CTC. F0 tính theo frame, giữ contour/confidence, reject silence/noise/khung không hợp lệ hoặc cao độ mơ hồ. Đây vẫn là fallback autocorrelation để thử nghiệm, chưa thay bằng pitch model đã nghiệm thu cho singing.
- **P0 prototype:** tải model tiếng Việt local, chạy RTX4050, có smoke 20 giây và emissions toàn bài. Adapter stock bị phát hiện bỏ feature-transform weights; đã viết adapter local đúng kiến trúc, đổi tên weight-norm theo torch mới và `load_state_dict(strict=True)`. Không chạy Python tải từ mạng.
- **CTC thật:** `word_forced_alignment.py` dùng Viterbi CTC với transcript khóa, khoảng blank đầu/cuối và ràng buộc ký tự lặp. Không dùng notes cũ để tìm word windows. Low-confidence/short windows/vocalise giữ unresolved. `tools/propose_strict_alignment.py` chỉ ghi proposal/cache/manifest ngoài sessions.

### Model và giới hạn

Model `nguyenvulebinh/wav2vec2-base-vi-vlsp2020`, revision `50a30dadb3ec98a0d4cdb1eb1ea315aff538f7c2`. [Model card](https://huggingface.co/nguyenvulebinh/wav2vec2-base-vi-vlsp2020) công bố model speech 16 kHz, giấy phép CC-BY-NC-4.0. Chỉ dùng prototype local; chưa chọn dependency để phát hành thương mại. [Kiến trúc tham chiếu](https://huggingface.co/nguyenvulebinh/wav2vec2-base-vi-vlsp2020/blob/main/model_handling.py) có ba lớp feature transform bổ sung trước CTC head. Model không được đưa vào Git. Chưa có đánh giá nghe/gold singing; confidence không đồng nghĩa đúng 100%.

### Kết quả proposal, chưa áp phiên thật

| Bài | Revision nguồn | Từ hát đưa vào CTC | Cần rà / unresolved | Ứng viên review |
|---|---:|---:|---:|---:|
| Bông Hoa Mới | 652 | 559 | 312 | 247 |
| Chiều Buông | 3 | 270 | 165 | 105 |
| Tiến Lên Nào, Việt Nam | 62 | 449 | 258 | 191 |

Các số trên là bộ lọc QC prototype, không phải số lỗi đã chứng minh bằng nghe. Unresolved gồm hỗ trợ CTC thấp, window quá ngắn, F0 chưa đủ và lệch với Whisper; không được diễn giải tất cả là thiếu giọng hát. Mọi manifest `readyToApply=false`, `sessionWrites=0`.

- **User đã xác nhận 02-12:** Bông “5” đọc “năm”, “6” đọc “sáu”. Áp pronunciation vào lớp matching bằng word ID, giữ text/ID “5”, “6” nguyên vẹn. Mapping: `33f0c5b1-3474-4e07-8c47-f105f73844dd` → năm; `04b511e7-1e74-4822-aa59-534f6a15ba5c` → sáu.
- **Tiến:** 451 tokens nguồn có hai token chỉ là `(` và `)` bị gán LEXICAL. Proposal ghi diff `proposedNonSpokenTokens` để chuyển chúng thành PLACEHOLDER, vẫn giữ ID và văn bản; 449 từ hát. Chưa sửa project thật. IDs: `a70bcb5d-ddd2-4916-bede-a8a566267b35`, `45e33da1-5341-4580-9737-ed65928eb813`.
- **Mùa Muốn Yêu:** bỏ qua; không chạy model hoặc ghi phiên.

### Artifact và lệnh resume

Repo: `E:/WorkHold/KiAm/ScoreLocal_V5_2_macOS`.

- `local_data/strict-word-alignment-2026-12-02/<sessionId>/manifest.json`, `proposal.json`, cached emissions `.npz`.
- `local_data/strict-word-alignment-2026-12-02/user-pronunciations.json`: cách đọc được user xác nhận.
- `docs/plan/architect/evidence/strict-word-sessions-2026-12-02/`: browser report, readiness audit, prototype summary, screenshot PC.
- Không tái chạy model nếu cache hash/model/clip length/config không đổi. Không dùng proposal nếu revision/lyrics/audio fingerprint khác.

```powershell
$env:PYTHONPATH=Join-Path (Get-Location) 'local_data/runtime/cu128'
.\.venv\Scripts\python.exe tools/propose_strict_alignment.py --pronunciations local_data/strict-word-alignment-2026-12-02/user-pronunciations.json
.\.venv\Scripts\python.exe -m unittest tools.test_word_forced_alignment tools.test_reonset tools.test_strict_words tools.test_project_commands tools.test_session_portable
npm run test:lint
npm run lint
python tools/check_strict_words.py
```

Browser QA cần backend 8768 với `SCORE_ENGINE_SESSION_DIR=local_data/qa/strict-words/sessions`, frontend 5175 proxy đến 8768. Không dùng backend thật cho fixtures.

### Bằng chứng hiện hành và phần còn lại

- 60 Python tests pass; 28 JS tests pass; `npm ci`, ESLint, browser 6 nhóm pass, 0 page errors. 4 tỷ lệ PC đã chụp; ảnh kiểm trực quan. Model strict loading + smoke/full emissions đã chạy thật trên GPU.
- `npm ci` báo advisory `cross-spawn` hiện hữu trong dev dependency (GHSA-ghv9-86vm-4v8m); ghi nhận riêng, chưa nâng dependency trong phạm vi alignment.
- **P0:** prototype provision/inference có bằng chứng; lựa chọn model production và gold chưa done.
- **P2/P3:** acoustic candidates có thật nhưng độ tin cậy chưa đủ; chưa có gold onset/offset/pitch.
- **P4:** hoàn tất guards trong phạm vi đã test. Legacy sessions vẫn legacy; không tự bật strict.
- **P5:** CHƯA ÁP. Không backup/publish giả và không tạo nốt đủ số lượng để che thiếu evidence. Runtime thật/session thật chưa đổi.
- **P6:** structural/API/browser có bằng chứng; acoustic listening/real-session apply/restore sau migration còn mở.

**NEXT:** (1) phân tích từng nhóm unresolved bằng vocal/F0/Whisper, bắt đầu câu mẫu đã nêu của Tiến; đánh dấu mốc nghe chuẩn, hiệu chỉnh word boundaries và pitch model; (2) nối proposal CTC vào màn review với diff old/new và phân loại dấu câu; (3) command apply riêng kiểm source/lyrics/revision, bảo toàn manual pitch overrides/chords, ghi draft chứ không dùng `reviewed=true` để giả nghe; (4) backup + pilot bản sao, chỉ áp từng phiên sau khi đủ bằng chứng, reload/restore; (5) cập nhật evidence. Không claim hoàn thành ba phiên ở checkpoint này.
