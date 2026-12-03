# Chạy lại toàn bộ session và FINAL — 02-12-2026

User yêu cầu chạy lại tất cả. Owner Codex, tự kiểm; không tự nhận QA độc lập.

## Phạm vi đã đối chiếu

- Chạy lại session Bông Hoa Mới Acapella, Chiều Buông FINAL, Tiến Lên Nào Việt Nam FINAL. Giữ session ID, word ID/text/order, nguồn audio, vị trí hợp âm/tags/BPM và dịch timeline; thay nốt cũ bằng kết quả mới có evidence, phần thiếu giữ pending.
- Chiều/Tiến đã có vocal tách từ đúng file FINAL; đối chiếu hash source_audio với file trước khi dùng lại vocal. Không tạo trùng session.
- Tạo Bông Hoa Mới FINAL riêng: file mix khác bản Acapella. Tạo Cứ Mãi Thế Thôi FINAL vì chưa có session. Đọc lyrics PDF tương ứng, giữ chữ/ngắt câu; các nhãn hướng dẫn trong ngoặc vuông là metadata, không phải lời hát. PDF nhãn dài xuống dòng/trang phải được ghép đúng.
- Mùa Muốn Yêu chỉ có WHISPER_CANDIDATE, không có PDF chuẩn. Tiếp tục skip theo chỉ định trước; không nâng bản Whisper thành lyrics chuẩn.
- Hai số 5/6 của Bông Hoa Mới: dùng phát âm năm/sáu theo xác nhận của user để căn âm; không đổi chữ hiển thị.

## Các bước và checkpoint

1. Lưu portable JSON backup đầy đủ các session hiện có trước khi sửa; lưu manifest source hashes, revisions, số lượng words/chords.
2. Chạy tuần tự GPU, lưu progress/evidence/draft theo bài ngoài session. CTC theo lời chuẩn → đo F0 → draft. Không dùng nốt cũ để suy ra mốc hay cao độ mới.
3. Bản cũ: giữ metadata/chords và dịch source-time mới theo timelineShift hiện có; kiểm 1 từ/tối đa 1 nốt, không overlap/orphan. Commit `replace_project` với revision đã backup; conflict thì dừng bài đó, không ghi đè thay đổi mới.
4. Bản mới: tách vocal từ mix, giữ audio gốc làm playback; lưu PDF như reference. Commit `apply_auto_transcription` có input hashes. Không tự thêm hợp âm.
5. Đọc lại tất cả kết quả, đối chiếu chữ/ID/order/count, notes + pending = spoken words, nguồn và chords, save/reload/browser. Giữ bản nháp, không tự xác nhận final.

Manifest/resume: `local_data/batch-rerun-2026-12-02/manifest.json`; backup trong `backups/` cùng thư mục. Có thể tiếp tục theo manifest, không nhân session/commit. File gốc FINAL không sửa.

Trạng thái: **đã chạy xong 5 bản kí âm, đã đọc lại và kiểm tra browser/audio**. Framework: 8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a. Nghiệm thu ở mức bảo toàn dữ liệu và luồng; timing/pitch còn cần nghe rà.

## Kết quả

| Bản | Revision đã kiểm | Từ hát giữ lại | Nốt có evidence | Từ chưa tạo nốt | Tổng từ cần rà (gồm nốt đã có nhưng chưa chắc) |
|---|---:|---:|---:|---:|---:|
| Bông Hoa Mới Acapella | 653 | 559 | 304 | 255 | 348 |
| Chiều Buông FINAL | 6 | 270 | 162 | 108 | 158 |
| Tiến Lên Nào, Việt Nam FINAL | 63 | 449 | 243 | 206 | 269 |
| Bông Hoa Mới FINAL | 1 | 550 | 279 | 271 | 358 |
| Cứ Mãi Thế Thôi FINAL | 1 | 366 | 190 | 176 | 242 |

- Tiến có thêm hai token dấu ngoặc được giữ nguyên ID/text và phân loại PLACEHOLDER; tổng 451 token, 449 từ hát. Không mất từ hát.
- Bản FINAL mới lấy nguyên chữ từ PDF, 16/14 section/cue tương ứng. Nhãn prompt có xuống dòng/trang không bị tính là lời. Số 5/6 của Bông được căn theo năm/sáu, chữ hiển thị giữ nguyên.
- Ba session cũ giữ source, lyricsText, word IDs/text/order, chords, barTags, tempoMap và timeline placement. Chỉ thay phần phân tích nốt/liên kết và đánh dấu pending/review. Chưa tự lưu final.
- Chiều publish revision 4; lần thử bật nghe MIDI lưu preference thành revision 5. Đã khôi phục preference gốc ở revision 6, không đổi notes/lyrics. Lượt kiểm cuối chỉ đọc/phát audio, không ghi session.
- Mùa Muốn Yêu so sánh toàn bộ project với backup: giữ nguyên revision 3. Chưa có lyrics chuẩn, không xử lý bản Whisper như lời chuẩn.
- 4 portable JSON backups đầy đủ: Bông ~551 MB, Chiều ~218 MB, Tiến ~348 MB, Mùa ~453 MB; có SHA256 trong manifest và snapshot project trước xử lý. File FINAL gốc giữ hash.
- 26 Python tests liên quan pass (batch offset/preserve links, parser PDF multiline, words draft/API/strict/CTC). Browser cả 5 session: nguồn audio tải/phát, editor và dialog cần rà mở được, notes/pending/ownership/no-overlap hợp lệ; không page errors, revision không thay trong lượt cuối. Đã xem screenshots các bản mới và bản Acapella.

[Manifest](../docs/plan/architect/evidence/batch-rerun-2026-12-02/manifest.json) · [Kiểm tra cuối](../docs/plan/architect/evidence/batch-rerun-2026-12-02/verification.json).

Session mới: Bông FINAL `64a3b6ed-a56a-4dcf-bcbc-6164b486fda0`, CMTT FINAL `1427f09f-c443-4e74-8d92-344ee8b7eecd`. App tại http://localhost:5174/sessions. Không chạy lại batch đã completed trừ khi có yêu cầu mới; script resume giữ checkpoint và chống ghi đè revision mới.
