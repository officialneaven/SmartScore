# Hợp âm Cứ Mãi Thế Thôi và hàng thông tin sheet

Yêu cầu: gắn hợp âm bài đang mở; giảm khoảng trống đầu sheet, BPM trái và
nhạc/lời phải cùng hàng. Nếu cùng tác giả, hiển thị một dòng Nhạc và lời.

1. Đọc phiên 1427f09f-c443-4e74-8d92-344ee8b7eecd, giữ bản sao và hash audio.
2. Tách instrumental BS-RoFormer từ đúng source; nhận dạng SheetSage2 bằng
   parent weights đã kiểm, core 24s/context 3s. Lưu từng chunk để tiếp tục.
3. Chuyển sample về clock nguồn, gắn chord candidates với needs_review.
   Không ép vòng hợp âm vào bar, không tự xác nhận, không thay notes/lyrics/key.
   Fail nếu nguồn đổi, đã có chords, symbol không hỗ trợ hoặc overlap.
4. Lấy revision mới, backup rồi replace_project qua command expectedRevision;
   đọc lại kiểm invariants và hiển thị cả Piano Roll/sheet/PDF.
5. Đưa BPM đầu bài lên hàng credits, giữ tempo changes trong khuông;
   giảm khoảng trắng đầu khuông nhưng giữ vùng cho hợp âm/nốt cao.
6. npm ci/test:lint/lint; browser và PDF cùng geometry, kiểm ảnh từng trang.

Đây là bản nhận dạng cần nghe rà; instrumental chung chưa tách guitar/piano/synth
riêng. Không lấy hợp âm bài khác và không khẳng định đúng bằng tai.
Raw audio/model/report lớn ở local_data, không đưa vào Git.

Trạng thái: bắt đầu nhận dạng; chưa ghi phiên. Framework SHA256
8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.

## Checkpoint header

BPM chuyển lên hàng credits và double-click mở đúng trường; renderMeta giữ
BPM khi load xong. SYSTEM_TOP giảm 36→12, không còn placeholder subtitle trống.
35JS + lint,14Python chord/review tests pass. Fixture4PC và PDF4trang đã xem,
page geometry parity pass,0 real writes. Evidence sheet-compact-heading-2026-12-03.

## Runtime hợp âm

Phát hiện .venv hiện là torch2.14+cpu, separator chạy ~40s/chunk144chunks.
Đã dừng đúng process tác vụ này trước khi có output. Cài isolated
local_data/chord-cuda-runtime torch/torchaudio2.6.0+cu124 (Python3.12) từ
PyTorch official; không sửa .venv hoặc Denoise. Lệnh chạy dùng PYTHONPATH
trỏ vào thư mục này. Separator xuất44.1k được resample về source48k trước
nhận dạng, report giữ hash của instrumental và source gốc.

GPU available nhưng VRAM gần đầy do các app khác; không dừng process của app
khác. Đã dừng lần tách lại của tác vụ. Tái dùng vocal BS-RoFormer từ run
0280e4c7-2078-418c-8713-dfd98cb17661 với manifest đúng source hash.
Dựng residual = source resample44.1k/normalize0.9 như separator trừ vocal
PCM đã lưu (peak0.8005<0.9 nên không mất hệ số normalize vocal). Giữ hai
channels/frame count và ghi residual-provenance.json; đây là residual từ
separator, không phải tách riêng guitar/piano/synth. Report nói rõ nguồn này.

## Hoàn thành

Đã nhận dạng hết292.627s,96slots gồm95hợp âm và1blank đầu bài. Các symbol
Am7,D,Bm7,Em7,B7,Em,Bm; tất cả AUTO_CANDIDATE/needs_review, chưa xác nhận
đúng bằng tai. Giữ timestamps từ model (mốc đầu có âm1.61s), không épbar.
Backup before-v12.json rồi command expectedRevision12 → v13. Read-back
notes/words/source/metadata nguyên vẹn; chỉ chords/chordRecognition và derived
refinedOutput thay đổi. Key không tự gán.

Browser reload với audioBuffer đã decode;0writes/0pageerrors.96chord labels
trên preview vàPDF đồng nhất sample/x/y; PDF4trang đã render và xem từngtrang.
Hàng BPM80 và Nhạc và lời:ANHTUtran cùng baseline; bỏ tên trùng ởfooter.
Tăng cỡ chord SVG18px và chừa khoảng cho sốbar2chữ số, không dínhlabel.
Evidence: ../docs/plan/architect/evidence/cmtt-chords-2026-12-03/verification.json
PDF: cùng thư mục/cmtt-chords.pdf.

Không chạy lại lyrics/notes, không tựfinal, không commit/push. Pipeline tự động
audio+lyrics chưa tự thêm bướcchords; đây là nhận dạng theo yêu cầu cho đúng
phiên CMTT. Script tools/recognize_session_chords.py có --apply tách biệt,
chặn ghi đèchords cósẵn vàkiểm source/revision; rawchunk lưu đểresume.
