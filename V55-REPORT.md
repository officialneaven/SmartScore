# V55-REPORT — ScoreLocal V5.5

**Cycle:** `smartscore-cycle-v55` · **Branch:** `arena/c084ca70-smartscore`
**Base:** master `2f0f3fd` (V5.4) · **Date:** 2026-11-13

Mục tiêu của vòng này, theo yêu cầu của ba: **mỗi file = 1 session** (mỗi lần
restart là 1 audio + 1 sheet editable) → nên **melody phải chuẩn thật**, và
**Sheet Sage 2 + whisper-small-vietnamese-lyrics** phải vào được quy trình để
sớm có demo.

---

## 1. Đã làm gì (và bằng chứng)

### 1.1 Melody engine mới — từ "frame F0" sang "sự kiện nhạc" (P0)

V5.4 lấy F0 của RMVPE, ngưỡng hoá rồi bóp về lưới beat (`server.segment_notes`).
Cách đó làm mất đúng những thứ người hát tạo ra. V5.5 thay bằng chuỗi:

```
decode → frame evidence (RMS + spectral flux) → voiced mask
      → pitch-stable segments (vibrato-safe, median filter 5)
      → glide detection (off-grid sustained movement)
      → ornament classification (vibrato / slide / scoop)
      → repeated-note re-articulation (RMS dip + onset)
      → rests/breath từ im lặng
      → quantise + giữ raw timing song song
      → tier: certain / probable / uncertain + lý do
```

Các module mới (pure numpy, không cần model):

| File | Nội dung |
|---|---|
| `audio_io.py` | decode (soundfile → ffmpeg → stdlib wave), frame grid, RMS, spectral flux, tempo autocorrelation, `save_wav` |
| `pitch_backends.py` | YIN vector hoá (luôn có) · RMVPE · pYIN · Sheet Sage 2; `resolve_backend()` hạ cấp có ghi lý do |
| `melody_engine.py` | segmentation, vibrato, glide, re-articulation, rests, quantise, `benchmark_melody()` |
| `pipeline_v55.py` | "1 file = 1 session": một chỗ duy nhất biết thứ tự các bước |
| `lyrics_aligner.py` | Whisper tiếng Việt + căn lời theo thời gian (melisma, unassigned, không bao giờ drop) |
| `sheetsage_adapter.py` | Sheet Sage 2: hợp âm, cấu trúc, ABC, cross-check melody |
| `setup_optional_models.py`, `requirements-sheetsage.txt` | tải model một lần, không tải trong lúc phân tích |

**Những lỗi V5.4 mà vòng này sửa được (đo bằng test, không phải lời hứa):**

| Hành vi | V5.4 | V5.5 | Test |
|---|---|---|---|
| Nốt lặp cùng cao độ ("ah ah") | gộp thành 1 nốt dài | 2 nốt, `repeated=true` (RMS dip + onset) | `TestRepeatedNote` |
| Portamento | 5 nốt sai (E4,A#3,B3,C4,D#4) | 1 sự kiện `slide` có `slideFrom/To` | `TestSlides` |
| Vibrato | rung → nhiều nốt / méo cao độ | 1 nốt + `vibratoCents`/`Rate` đo được | `TestVibrato` |
| Rests / lấy hơi | không tồn tại | entity `isRest` + `restKind` | `TestRestsAndLyrics` |
| Âm tiết ăn vào ô nghỉ | (không có rests) | nghỉ không tiêu thụ âm tiết | `test_rest_does_not_consume_a_syllable` |
| Độ tin cậy | 1 số `confidence` | + `tier` + `reason` (vì sao) | `TestSession` |
| Expressive timing | mất sau quantise | `rawStartSample/rawEndSample` giữ cạnh nốt đã quantise | `test_raw_timing_is_preserved_...` |

### 1.2 Số đo trên fixture có ground truth

`tests/fixtures/vocal-phrase-v55.wav` (+ `.truth.txt`): câu hát 6,3 s tổng hợp
có **nốt lặp, glide E4→G4, vibrato, nốt cuối ngân, 1 ô nghỉ**.

```
python benchmark_melody.py        # in JSON, ghi tests/fixtures/v55-benchmark.json
```

| Metric | Kết quả (backend YIN) |
|---|---|
| Note precision / recall / F1 | **1,00 / 1,00 / 1,00** |
| Onset MAE | **16 ms** |
| Contour accuracy | **100 %** |
| Slide recall | **1,0** (1 slide, from→to đúng chiều) |
| Vibrato | 1 nốt, **34 cents @ ~5,9 Hz** |
| Rests | 1 (đúng vị trí im lặng) |
| Tier | test sàn: F1 ≥ 0,90 · onset ≤ 40 ms · contour ≥ 0,90 |

⚠️ **Đây là fixture tổng hợp, không phải vocal thật.** Nó chứng minh engine
tách được các hiện tượng (lặp/glide/vibrato/nghỉ) và không hồi quy; nó **không**
nói gì về độ chính xác trên giọng hát thật. Muốn có con số đó cần bộ vocal
được gán nhãn tay (work package 1 trong specs.md §9.4 — vẫn ☐ Not done, xem §4).

### 1.3 Sheet Sage 2 vào quy trình

- `sheetsage_adapter.py`: `available()` trả **lý do cụ thể** (`"PyTorch is not
  installed …"`, `"weights are not cached — run setup_optional_models.py --sheetsage"`);
  `transcribe()` chạy `m-a-p/SheetSage2` `local_files_only=True` (không tải trong
  request), đọc ABC → **hợp âm, cấu trúc, key, tempo, lời trong `w:`**, MIDI →
  melody để **cross-check**.
- Hợp âm/lời/cấu trúc đi vào SSOT (`ProjectMeta.chords`, `.sections`, `syllables`)
  nên hiện trên bản nhạc và vào MusicXML.
- Cross-check: `confidence_overlap()` → `melody.sheetsageAgreement`; nốt được
  Sheet Sage 2 xác nhận được ghi `reason="corroborated by Sheet Sage 2"` và có
  thể nâng tier từ `uncertain` → `probable` (không bao giờ tự nâng thành
  `certain` khi chỉ có 1 nguồn).

**Trạng thái thật trên VM này: chưa cài torch → Sheet Sage 2 ✗.** Toàn bộ đường
ống đã sẵn sàng và có test cho phần parse (ABC, metadata, overlap); chạy thật
cần:

```bash
pip install -r requirements-sheetsage.txt
python setup_optional_models.py --all      # Sheet Sage 2 (~2,8 GB) + Whisper small
```

### 1.4 Whisper tiếng Việt vào quy trình

- `lyrics_aligner.transcribe_whisper()`: `kelvinbksoh/whisper-small-vietnamese-lyrics-transcription`
  (282 M, fine-tune trên ~8 000 bài Việt; WER 30,7 % trên benchmark của họ),
  word-level timestamps → mỗi âm tiết tiếng Việt; `language="vi"`.
- Đổi model bằng `SMARTSCORE_WHISPER_MODEL` (có `--whisper-medium/--whisper-large`).
- **Căn lời theo thời gian, đơn điệu** (`align_transcript_to_notes`): melisma
  (nhiều âm tiết trên 1 nốt dài) được báo thành lyric tie; âm tiết không có nốt
  → `unassigned_syllables` (hiện trên UI), **không bao giờ drop**.
- Lời dán tay vẫn giữ hành vi V5.4 (tuần tự) và được ghi rõ
  `"pasted lyrics have no timing"` — không giả vờ đã align.
- Trạng thái trên VM: checkpoint chưa cache → `lyrics.source="none"` kèm câu
  hướng dẫn; UI hiện "lời: whisper" khi có.

### 1.5 "1 file = 1 session" và bản nhạc editable

- `POST /api/session/analyze`: audio (stem hoặc mix) → 1 `AnalysisResponse`
  duy nhất, có `session_id = session-<hash 12 của file>`. Cùng file → cùng
  session; file khác → session khác (test `TestSession`).
- `POST /api/capabilities`: nói rõ engine nào có/không + **đúng lệnh để bật**.
- UI: mọi entity mới đều chỉnh được
  - **nốt**: double-click → sửa cao độ, lời verse 1/2, tier (build lại từ
    popup có sẵn, `openNoteEditor`);
  - **ô nghỉ**: hiện dấu pause, double-click → `rest`/`breath`;
  - **nhãn cấu trúc**: double-click trên nhãn → sửa (đi vào MusicXML);
  - **dấu hiệu**: glide (đường thẳng), scoop, chấm lặp, đường vibrato, chấm tier.
- Panel **Evidence (V5.5)** trong sidebar: pitch backend, Sheet Sage 2 ✓/✗,
  % đồng thuận, nguồn lời, số slide/vibrato/repeat/nghỉ, số nốt cần soát, cảnh
  báo. Không còn "engine ma".
- Export: MusicXML có `<rest/>`, `<lyric number="1|2">`; payload export mang đủ
  `tier/reason/vibrato/…` nên server export và client export khớp SSOT.

### 1.6 Kiểm thử

```
.venv/bin/python -m pytest tests/test_v55.py tests/test_v54.py -q
# 73 passed, 2 failed  (2 fail = TestSeparatorCli, do VM này không có
#  audio-separator + torch; chúng là test môi trường, không phải hồi quy)
```

- `tests/test_v55.py`: **39 test** mới (melody 15, session 8, lyric 6, Sheet Sage 4,
  export 2, benchmark 5) — mỗi test đo nội dung thật.
- `tests/fe-v55.mjs`: **24/24 PASS** với jsdom trên chính `index.html`
  (`PW_MODULES=~/tools/pw/node_modules node tests/fe-v55.mjs`): panel evidence,
  session pill, rests, gliss, vibrato, repeat dot, scoop, section label, tier dot,
  payload export v3.
- `tests/fe-v54.mjs` (Playwright) giữ nguyên; VM này **không tải được chromium**
  nên không chạy lại được, đây là hạn chế môi trường, đã ghi rõ.

---

## 2. Chạy thử trong 2 phút

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt          # fastapi, numpy, scipy, mido, soundfile, pytest, uvicorn
python -m uvicorn server:app --host 0.0.0.0 --port 8765
# mở http://127.0.0.1:8765 → Open → chọn tests/fixtures/vocal-phrase-v55.wav
# dán lời vào ô Lyrics → bản nhạc editable + panel Evidence xuất hiện
```

Muốn bật 2 engine mới (chords/cấu trúc/lyrics tự động):

```bash
pip install -r requirements-sheetsage.txt
python setup_optional_models.py --all
# khởi động lại server; /api/capabilities sẽ báo sheetsage2.available = true
```

CLI không cần UI:

```bash
python benchmark_melody.py            # số đo melody trên fixture
python setup_optional_models.py --check      # có gì / thiếu gì
```

---

## 3. Hợp đồng API thay đổi gì (schema v2 → v3)

Thêm trường, **không** phá v2 (mọi trường mới có default):

- `session_id`
- `NoteEvent`: `tier`, `reason`, `vibratoCents`, `vibratoRate`, `slideFromMidi`,
  `slideToMidi`, `kind` (note|slide), `scoop`, `repeated`, `isRest`,
  `rawStartSample`, `rawEndSample`, `verse`
- `AnalysisResponse.lyrics` (`source/model/language/text/timed/warnings`)
- `AnalysisResponse.melody` (`pitchBackend`, `backendsAvailable`, counts,
  `tier_counts`, `sheetsage`, `sheetsageAgreement`, `warnings`)
- `ProjectMeta.sections` (SectionSpan)
- `HealthChecks`: `sheetsage`, `whisper`, `yin`, `pitchBackend`
- Endpoint mới: `GET /api/capabilities`, `POST /api/session/analyze`

---

## 4. Còn thiếu (nói thẳng, không tô hồng)

| # | Việc | Trạng thái |
|---|---|---|
| 1 | **Benchmark trên vocal thật được gán nhãn tay** (melisma, slides, vibrato, giọng khàn, leakage) | ☐ Chưa có audio có bản quyền + chưa gán nhãn. Fixture hiện tại là tổng hợp. |
| 2 | Sheet Sage 2 chạy thật trên máy có GPU | ☐ VM này không có torch; adapter + test parse đã xong |
| 3 | Whisper tiếng Việt chạy thật | ☐ checkpoint chưa cache; code + test cắt chuỗi đã xong |
| 4 | Slide chưa được notate chuẩn (glissando/tie thật trong MusicXML) | 🟡 đang xuất `<ornaments><tremolo>` tạm; cần `<slide>`/grace note + playback |
| 5 | Verse 2 lyric: đã có `NoteEvent.verse` + `lyric2`, popup sửa từng nốt, export ra `<lyric number="2">` | 🟡 vẫn chưa có UI *dựng* verse 2 thành câu từ đầu |
| 6 | F-20 Save/Load project ra file | ☐ vẫn ngoài phạm vi (waiver V5.4), IndexedDB autosave vẫn là đường lưu |
| 7 | 58 findings typography/contrast (waiver F-15) | ☐ vòng này không chạm typography; waiver còn hiệu lực, **chưa** sửa |
| 8 | Đánh giá chất lượng trên > 3 phút / mix có nhạc cụ | ☐ mới đo trên câu ngắn; engine giả định đầu vào 1 giọng |
| 9 | `audio-separator` cho mix | ☐ chưa cài trên VM; `/api/analyze` (mix) vẫn là đường cũ |

---

## 4b. Vòng kiểm tra lỗ hổng sau khi ship (audit, cùng ngày)

Sau commit `81a7e9e` tôi rà lại toàn bộ chuỗi *schema → pipeline → UI → export →
test → git* và tìm được 12 chỗ **lệch thật** (không phải "chưa làm", mà là hai
nơi nói hai chuyện khác nhau). Tất cả đã sửa và khoá bằng test:

| # | Lệch | Hậu quả thấy được | Sửa |
|---|---|---|---|
| 1 | `export_midi.build_midi()` không lọc `isRest` | Ô nghỉ thành nốt thật (G4) trong file MIDI, nghe như hát thêm | Bỏ qua `isRest` |
| 2 | `pipeline_v55` dựng `notes` từ mọi event, kể cả rest | Im lặng đầu câu biến thành nốt G4 trên bản nhạc | Lọc event rỗng trước khi build SSOT, dedupe `(start,end,midi,kind)` |
| 3 | `quality.note_count` tính cả rest | Số nốt trong panel không khớp số nốt hát | `note_count` / `low_confidence_count` chỉ tính nốt có cao độ |
| 4 | Từ không gán được nốt chỉ nằm trong `unassigned_syllables` (text) | Không kéo thả được, trái §9.3a "mọi thứ nhìn thấy là entity" | Thêm `LyricSyllable(unassigned=True, note_id=None)` |
| 5 | `schemas.py` khai `engine='ScoreLocal V5.4 local'`, `server_version='5.4.0'` | `/api/health` nói 5.4, capabilities nói 5.5 | Thống nhất 5.5.0 |
| 6 | `<title>` còn "V5.4" | Tab trình duyệt sai phiên bản | V5.5 |
| 7 | Trang cũ (`importAudio`) chạy `mapLyrics(false)` **sau** khi nhận syllables của server | Ghi đè căn lời theo thời gian bằng map theo index → mất melisma/từ chưa gán | Một binder duy nhất `bindSyllablesToNotes()` cho cả 2 đường |
| 8 | `/api/analyze*` khai `pitchEngine='RMVPE ONNX'` | Client tưởng mix được xử lý bằng engine melody V5.5 | Ghi rõ "legacy V5.4 segmenter" |
| 9 | Piano roll / synth scheduler / score empty-state tính cả rest | Vẽ khối G4 cho im lặng, phát tiếng cho ô nghỉ, "có nhạc" dù chỉ có nghỉ | Bỏ rest khỏi 3 đường đó (rest vẫn vẽ trên khuông) |
| 10 | Export ở browser hard-code 4/4, mọi nốt `<type>eighth</type>`, không verse 2, không tempo map | File in ra sai nhịp/trường độ so với bản server của **cùng** project | `buildMusicXML()` dùng meter + tempoMap + `typeFor(beats)` + 2 verse |
| 11 | Sheet Sage 2 cross-check tính trên event **trước** quantise | `sheetsageAgreement` không mô tả nốt đang thấy; corroboration có thể gán nhầm nốt | Tính lại trên SSOT cuối, khớp theo identity (1-1, không tái dùng) |
| 12 | `.gitignore` `*.wav` / `*.json` nuốt fixture | Clone sạch không chạy được benchmark/`TestBenchmarkFixture` | `!tests/fixtures/*.wav`, `!tests/fixtures/*.json` + đã commit fixture |

Thêm 2 lỗ nhỏ cùng vòng: nút huỷ popup sửa nốt vẫn kịp ghi (mutation trước khi
đóng) và đổi tốc độ khi đang phát làm scheduler đặt nốt trùng. Cả hai đã khoá
test.

**Bằng chứng:** `pytest tests/ -q` → **92 passed, 2 failed** (2 fail là
`TestSeparatorCli`, lỗi môi trường, đã ghi ở §4); `tests/fe-v55.mjs` → **42/42**.

---

## 4c. V5.5.1 — merge `master` (models + upstream V5.4.x), 2026-11-13

`origin/master` moved to `f972d3f` ("Add all model files via Git LFS") while this
branch was at `9c2836c`. Merge result and what had to be repaired:

| Việc | Kết quả |
|---|---|
| `models/sheetsage2` (229 MB), `models/whisper` (563 MB), `models/separator` | có trong repo, **qua Git LFS** — phải `git lfs pull` |
| `sheetsage2_adapter.py` / `whisper_adapter.py` | nhận từ upstream, nhưng **`import torch` ở module scope** làm *toàn bộ* `server.py` không import được khi thiếu torch → mọi endpoint 500. Đã chuyển sang import mềm |
| Đường dẫn model | upstream hard-code `E:\Work Hold\KiAm\...` → đổi sang `models/…` trong repo |
| Kiểm tra "đã cài model" | trước chỉ `.exists()` nên **file con trỏ LFS 130 B vẫn được coi là model**. Giờ kiểm tra magic LFS + kích thước, và nói đúng: `run git lfs pull` |
| Word timings của Whisper | adapter đọc key `timestamp_words` — key này **không tồn tại** trong output của transformers, nên mọi timing từ đều rỗng; đã đọc `<\|0.00\|>` trong `chunk.text` |
| UI engine selector | upstream có `importEngineSelect` (Auto/SheetSage2/Whisper/Combined) nhưng branch này dùng đường `applySessionResult`; đã nối cả hai: AUTO → phiên V5.5, 3 engine kia gọi endpoint riêng và cùng đổ về `notes` + `syllables` |
| Panel hợp âm / cấu trúc | `renderChords`/`renderStructure` từ upstream đã thêm vào sidebar (trước đó Sheet Sage 2 trả hợp âm mà UI không hiển thị ở đâu) |
| Căn lời ở đường combined | upstream chọn "nốt gần nhất theo midpoint", cho phép 2 từ vào 1 nốt; đã thay bằng `alignSyllablesMonotonic()` (bỏ rest, 1-1, từ dư → unassigned) |
| `check_models.py` | **mới**: phân biệt weights thật / LFS stub / thiếu file, `--json`, `--deep` (sha256), `--fix` |

**Trạng thái trên máy này (nói thẳng):** sandbox không tải được binary git-lfs
(`release-assets.githubusercontent.com` bị chặn), nên 3 file `.safetensors/.ckpt`
vẫn là con trỏ. `check_models.py` báo đúng `lfs-pointer`; `/api/capabilities`
trả `weightsPresent:false` + `reason`; `/api/analyze/sheetsage2` trả **503
MODEL_MISSING** với lý do cụ thể (không phải 500). Trên máy bạn, sau
`git lfs pull` + `pip install -r requirements-sheetsage.txt`, hai engine sẽ chạy.

---

## 5. Rủi ro đã biết của engine mới

- **YIN là sàn demo, không phải đích.** Trên giọng thật có nhiễu, YIN sẽ octave-
  error và glide đọc lệch (đã thấy: YIN overshoot ~2 semitone ở glide nhanh —
  engine bù bằng cách notate theo đích đến, nhưng đây là suy luận, đã ghi
  `tier=probable`). Cài RMVPE/Sheet Sage 2 sẽ tốt hơn; đừng đánh giá sản phẩm
  bằng con số 100 % của fixture tổng hợp.
- **Tách glide vs. scale passage** dựa trên "ở giữa hai bán cung". Một câu hát
  dùng microtonal/quarter-tone thật sẽ bị hiểu thành slide. Test đã khoá trường
  hợp thường (`test_glide_before_a_note_does_not_eat_the_scale_passage`).
- **Tempo**: tự tương quan không phân biệt được half/double time một cách chắc
  chắn; `bpmConfidence` được trả về và UI cho sửa tay (nốt được quantise lại
  theo tempo người dùng đặt).
- **Licensing**: Sheet Sage 2/MERT là **CC BY-NC 4.0** → chỉ dùng phi thương
  mại. Ghi rõ trong `requirements-sheetsage.txt` + `setup_optional_models.py`.
