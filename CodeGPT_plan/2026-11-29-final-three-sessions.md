# Ba phiên FINAL — checkpoint 29-11-2026

User yêu cầu tạo ba bài còn lại, ngoài Bông Hoa Mới/Cứ Mãi Thế Thôi. Đã tạo ba phiên trên KiAm5174/8769, không phục hồi phiên cũ hoặc ghi phiên Bông Hoa Mới. Dữ liệu nguồn trong E:/Suno & Copyright/FINAL.

- Chiều Buông FINAL: `9c328c96-75bd-4fb7-b6a5-be51392887c9`; 530 nốt / 270 từ; 236 anchors lời; 11 mốc part ứng viên. Revision1, đã reload xác minh, zero overlap và zero page errors.
- Mùa Muốn Yêu FINAL: `c9b2cb49-2ed4-459c-a6a1-2a58cb68ed90`; 607 nốt / 535 từ; 534 anchors lời; 0 mốc part ứng viên. Revision1, đã reload xác minh, zero overlap và zero page errors.
- Tiến Lên Nào, Việt Nam FINAL: `d310d2fe-6497-440e-a0fb-978172f09187`; 723 nốt / 451 từ; 320 anchors lời; 8 mốc part ứng viên. Revision1, đã reload xác minh, zero overlap và zero page errors.

Pipeline thật: GPU torch2.11cu128 RTX4050, BS-RoFormer tách fullsong vocal/nhạcđệm, RMVPEcuda 20s central chunks với1s context mỗi bên không nối dồn imlặng, Whisper Vietnamese local với wordtimestamps. Tempoước lượng từ fullmix; notes giữsample theo vocal44100Hz, waveformnguồn gốc lưu riêng. Pitchframe npz và rawanalysis/Whisper được giữ trong annotations/initial-analysis. PDFgốc copyreferences, đã xem đủ2trangChiềuBuông/3trangTiếnLên; sourceprompt giữ riêng khỏi lyric. Không cóPDFMùaMuốnYêu: lờiASR gắnWHISPER_CANDIDATE và needs_review.

Source hash kiểm lại khớpvocalđãlưu; fullmix/vocal/accompaniment/lyrics có sessioninputs. Notes/lyrics/partstags là draft, khôngfinalize. Parts gắn theo lờiWhisper nên không xem làdownbeat/pickup đã đúng;13phầnChiềuBuông/12phầnTiếnLên có trongPDF, chỉ11/8phần có ít nhất2matchedanchors mới làm tagứngviên. Các dropkhônglời vẫn giữ tronglyricsdocument/cues, không tựsuytimestamp. Whisper có worddurationdài (EmđầuChiềuBuông5.92–20.8s), phải rà lại bằngacoustic; không chứng nhậnprecision. Hợp âm chưa suy ra, không giảfill vònghợpâm. MùaMuốnYêu không bịa parts.

Bằng chứng: docs/plan/architect/evidence/final-three-2026-11-29/report.json + ảnh. Operational worker/publish và manifestresume tạilocal_data/final-three-2026-11-29; allanalysis_ready/published. Source audio/PDF không sửa. Không sửaapp code ởlượt này; không chạy lạiunit suite cho thay đổi dữ liệu. Browser save/reload thật + API/sourcehash/interval checks làverify của task. Chưa nghegold-set, chưa chạyReOnsetautoapply/chordharmonic; không tuyên bốindependentQA. Planvolume/header/negativeanchor/piano vẫn chưa triển khai.
