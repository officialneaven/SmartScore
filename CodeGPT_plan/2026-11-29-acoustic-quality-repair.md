# Căn âm thanh, hợp âm và các mảnh cao độ cực ngắn

Ngày 2026-11-29. Owner Codex, tự kiểm; không có independent QA/G2/G3. Input ea111e68 + worktree hiện hành. Framework SHA256 8685883571e3225a3fdbb855fae385b04e6f3924d54340e2ba777b48bb62cc6a.

## Yêu cầu bổ sung từ user

Nghe chồng MIDI với vocal để kiểm onset/pitch/offset; waveform và Whisper là evidence, không phải gold. Hai ảnh chỉ ra nốt dạng vạch. Không khắc phục bằng tăng chiều rộng hình vẽ. Nốt được xác nhận bằng giọng hát/cao độ/attack và ngữ cảnh lời; không ép mọi onset vào lưới từ zero, không dùng độ lớn full mix thay vocal onset.

## Phát hiện đã đo

- Ba bài FINAL revision1 có 31/20/46 nốt dưới40ms, nhiều nốt chỉ10ms. pitch_segmentation giữ mọi voiced island, dù một frame, rồi đánh SHORT_VOICED_EVENT. Đây là evidence chưa đủ để xuất thành nốt hát, không chứng minh mọi nốt ngắn đều vô nghĩa.
- Loader SheetSage2 ép weights_format=full, bỏ missing/unexpected keys, tự đặt lora_merged=True. Snapshot thực là adapter. MERT parent chưa có: encoder trước đó không được nạp trọng số đã học. Không sử dụng kết quả pilot cũ toànN.
- Loader đúng dùng from_pretrained với config thật, kiểm pinned parent/hash và merge FP32 trước khi castBF16. Parent revision d8ba1c745e733b3908ce6ad16ebeb17ac7600a42. Pilot ChiềuBuông audio20–32s giờ cho D:min7/G:min7/C:maj (ứng viên).
- Chunk adapter chưa cộng source offset/chuyển24k→source sample rate. Đã sửa shared projection, cả retry/beat/section. Legacy overlap parameter vẫn chưa có stitching đầy đủ; không dùng nó cho batch mới.

## Hợp đồng triển khai

| Task | Input → output | Failure / kiểm chứng | Trạng thái |
|---|---|---|---|
| CQ-01 | Loader đúng + model parent local | Thiếu/saihash phải fail; không fallback random encoder | Pilot chạy thật pass |
| CQ-02 | Instrumental3bài → chord candidates | Core24s/context3s mỗi bên; giữ sourcehash, raw từngchunk, unknown không đoán; lưu resume | Đã chạy3bài; chờ publish/QA |
| CQ-03 | Candidates → editable Chords | Nhãn dashed/cầnnghe, không authoritative; chuyển Harte symbol/slashdegree đúng; không ghi đèchorduser | Đang kiểm |
| PQ-01 | F0fragment<40ms → pitchEvidence | Ngưỡng hỗ trợ, không khẳng định noise; giữ ID/times/pitch; nốt user/MIDI không đụng; 60ms melody/re-attacks phải giữ | Unit pass |
| PQ-02 | Rà/khôi phục fragment và wordlinks | Atomic revision/idempotency/Undo; không xóa lyrics, không tự gắn vào nốt sai; giữ lại từ cần gắn; nghe vùng±400ms | Đang browserQA |
| PQ-03 | Áp cho3phiên FINAL | Lấy revision mới, backup snapshot + commandhistory; protected BôngHoaMới không ghi; usereditednote giữ | Chưa áp |
| AL-02 | Rà timing nghe thật | Corpus câu dễnghe gồm Em/sẽ/thôi, Khổ/Không theo ảnh; đánh onset/offset/pitch bằng nghe A/B vocal+piano; compare F0/RMS/Whisper | Chưa nghiệm thu |

Raw fragments không mất: pitchEvidence trong JSON/session; Bảnnhạc→Mảnhcaođộcầnrà→Ngheđoạnnày/Giữlàmnốt. Ngưỡng40ms là gate tối thiểu của tracker10ms, không phải quy luật âm nhạc. Không nối nốt qua silence hoặc kéo dài frame thànhâm tiết nếu chưa cóbằngchứng. Các nốt40–80ms còn cần rà theo năng lượng/voicing/ngữ cảnh; words chưa gắn được phảihiệnreview. Transcript lưu không đồng nghĩa đúngbằngtai.

## Quan hệ với plan user đính kèm

MIX/HEAD đã có code,21JS +24Python pass, browser10nhóm/5PCsizes pass. Volume20/40/60/80/100 mỗi lớp, autosave không reattack; portable/finalhash kiểm riêng. Chưa hoàn tất PIANO (spessasynth4.4.11 mới pin dependency; SF2 user chưa phát), ANCHORv2, STREAM. Không dùng các pass này chứng nhận độ đúng âm nhạc. Checkpoint monitor chi tiết sẽ ghi continuation.

## Resume / bằng chứng

local_data/final-three-2026-11-29/{UUID}/chord-analysis-v2 và chord-candidates.json giữ từngchunk/nguồnhash; parent và audio bịignore. local_data/qa/midi-monitor-mix/report.json, screenshot5PC; tools/test_analysis_review.py + test_pitch_segmentation + test_project_commands. Tiếp: hoàn tất browserreview→publishcandidates/repair3sessions→reload/JSONcounts/sourcehash→cậpnhậtplan. Sau đó AL-02/piano/anchor/stream theo dependency trong plan user.


## Checkpoint thực thi — 29-11-2026

CQ-01/02/03 và PQ-01/02/03 đã qua tự kiểm trong phạm vi nêu trên:3phiên lênrevision3. ChiềuBuông500notes/30pitchEvidence/140chords, MùaMuốnYêu587/20/151 (1blank), TiếnLênNào681/42/104. Tổng92fragment dưới40ms thực (sai số1sample ởmốc40ms được giữ). Lời270/535/451 từ và audiohash nguyênvẹn;12/23/37từ đangchờgắnnốt, không tựghép sangnốt khác. Những từ này bao gồm trườnghợp chưa gắn từtrước. BôngHoaMới protected0writes.

58Python +21JS/lint pass; browserreview/restoreQA pass; mởlại3phiênread-only:0pageerrors, chordđủcount, toàn bộsymbolparseđượcđểnghe, khôngghi thêmrevision. 5PCscreenshotsMIX/HEAD, ảnhreviewđãxem. Evidence `docs/plan/architect/evidence/acoustic-quality-2026-11-29/`. Main8769 đãrestart, desktop5174 phục vụcodehiệnhành. Chordmodel inputlà BS-RoFormerInstrumental chung, chưa phải guitar/piano/synth riêng; không claim bỏđượcbrass. Không có đánhgiá chínhxácbằngtai hay tựfinal.

AL-02 còn mở: gate40ms không sửa onset/offset của các nốt còn lại, không chứng minh nốt40–80ms hoặc pitchglitch dài hơn đúng. Cần audio/voicing/Whisperphrase boundaries và ngheđốichiếu để quyếtđịnh merge/resize/pitch; không tự nối mọi khoảnghở60ms. PIANO/ANCHORv2/STREAM của plan user chưahoànthành. `spessasynth_lib@4.4.11` đượcpin đểspike, chưa phát SF2; tiếngnghe hiệnvẫnoscillator vàUIghirõ.
