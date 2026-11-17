"""
V5.4 tests — R2/R3/R6 + BUG-1. Pure modules need NO ML model.
TEST-BE-2 (align), TEST-BE-3 (normalize), TEST-EX-1 (exports),
TEST-BE-0 (lyrics wiring through the API, pipeline monkeypatched so no
RMVPE/BS-RoFormer is needed), TEST-SSOT-1 (one edit -> all views).
"""
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lyric_normalize import parse_lyric_text  # noqa: E402
from lyric_align import align_syllables_to_notes, align_lyrics  # noqa: E402
from schemas import (  # noqa: E402
    AnalysisResponse, AudioMeta, LyricSyllable, NoteEvent, PipelineInfo, ProjectMeta,
    QualityMetrics, TempoChange,
)
from export_musicxml import build_musicxml, key_to_fifths  # noqa: E402
from export_midi import build_midi  # noqa: E402

SR = 44100


def _note(start_s, end_s, midi=69):
    return NoteEvent(
        id=str(uuid.uuid4()),
        startSample=int(start_s * SR), endSample=int(end_s * SR),
        midi=midi, confidence=0.9, source="AI_DRAFT",
    )


def _response(notes, lyrics_syl=None, **project_kw):
    project_data = {"title": "Test", "meter": "4/4",
                    "tempoMap": [TempoChange(startSample=0, bpm=120)]}
    project_data.update(project_kw)
    proj = ProjectMeta(**project_data)
    return AnalysisResponse(
        source=AudioMeta(duration=10.0, sampleRate=SR, channels=1),
        project=proj,
        pipeline=PipelineInfo(separator="pre-separated", pitchEngine="RMVPE ONNX",
                              bpm=120.0, bpmConfidence=0.9, meter="4/4"),
        notes=notes, quality=QualityMetrics(draft_allowed=True, mean_confidence=0.9,
                                            note_count=len(notes),
                                            low_confidence_count=0,
                                            voiced_seconds=5.0),
        syllables=lyrics_syl or [],
    )


# ---------------------------------------------------------------- TEST-BE-3
class TestNormalize:
    def test_nfc_keeps_vietnamese_diacritics(self):
        # NFD input (e + combining acute) must come out NFC, diacritics kept.
        raw = "Lần đầu gặp nhau"
        p = parse_lyric_text(raw)
        assert [s.align_text for s in p.syllables] == ["Lần", "đầu", "gặp", "nhau"]
        assert all(s.text for s in p.syllables)

    def test_bom_crlf_nbsp_zero_width_cleaned(self):
        raw = "﻿Lần\u00a0đầu\r\n\u200bgặp\u200c nhau\t!"
        p = parse_lyric_text(raw)
        assert [s.align_text for s in p.syllables] == ["Lần", "đầu", "gặp", "nhau"]

    def test_punctuation_kept_for_display_dropped_for_align(self):
        p = parse_lyric_text("nhau. Nếu, mai!")
        assert [s.align_text for s in p.syllables] == ["nhau", "Nếu", "mai"]
        assert p.syllables[0].text == "nhau."

    def test_hyphen_splits_with_syllabic(self):
        p = parse_lyric_text("yêu-thương")
        assert [s.align_text for s in p.syllables] == ["yêu", "thương"]
        assert [s.syllabic for s in p.syllables] == ["begin", "end"]

    def test_underscore_extends_previous(self):
        p = parse_lyric_text("là _")
        assert len(p.syllables) == 1
        assert p.syllables[0].extend is True

    def test_elision_plus_and_tie(self):
        p = parse_lyric_text("a+b c‿d")
        assert [s.align_text for s in p.syllables] == ["a", "b", "c", "d"]
        assert p.syllables[0].elision is True
        assert p.syllables[2].elision is True

    def test_section_markers_not_lyrics(self):
        p = parse_lyric_text("[Verse]\nLần đầu\n[Chorus]\ngặp nhau")
        assert p.sections == ["Verse", "Chorus"]
        assert [s.align_text for s in p.syllables] == ["Lần", "đầu", "gặp", "nhau"]

    def test_repeat_marker_not_lyric(self):
        p = parse_lyric_text("Lần đầu\n(x2)")
        assert [s.align_text for s in p.syllables] == ["Lần", "đầu"]
        assert any("repeat" in w for w in p.warnings)

    def test_vocalise_kept(self):
        p = parse_lyric_text("(ah) là lá")
        assert p.syllables[0].vocalise is True
        assert p.syllables[0].align_text == "ah"

    def test_emoji_dropped_and_logged(self):
        p = parse_lyric_text("Lần 😀 đầu 🎵")
        assert [s.align_text for s in p.syllables] == ["Lần", "đầu"]
        assert p.dropped_chars, "emoji must be logged, not silently dropped"

    def test_curly_quote_normalised_for_align_kept_for_display(self):
        p = parse_lyric_text("l’amour")
        assert p.syllables[0].align_text == "l'amour"
        assert p.syllables[0].text == "l’amour"

    def test_number_flagged_for_review(self):
        p = parse_lyric_text("năm 2026 rồi")
        assert p.syllables[1].needs_review is True
        assert p.syllables[1].align_text == "2026"

    # --- F-06 / F-07 / F-12 / F-13 (audit vòng 1): assert nội dung thật ---
    def test_em_dash_alone_is_not_a_sung_syllable(self):
        # F-06: '—' đứng một mình không được hát (CYCLE §4).
        p = parse_lyric_text("Lần — đầu")
        assert [s.align_text for s in p.syllables] == ["Lần", "đầu"]
        # Dấu vẫn gắn vào âm tiết trước để hiển thị.
        assert p.syllables[0].text == "Lần—"
        p2 = parse_lyric_text("Lần – đầu")
        assert [s.align_text for s in p2.syllables] == ["Lần", "đầu"]

    def test_inline_section_marker_is_not_a_lyric(self):
        # F-07: marker ở bất cứ vị trí nào trong dòng cũng là section.
        p = parse_lyric_text("Lần đầu [Chorus] gặp nhau")
        assert [s.align_text for s in p.syllables] == ["Lần", "đầu", "gặp", "nhau"]
        assert p.sections == ["Chorus"]
        p2 = parse_lyric_text("[Verse] Lần đầu")
        assert [s.align_text for s in p2.syllables] == ["Lần", "đầu"]
        assert p2.sections == ["Verse"]

    def test_elision_syllabic_is_single_not_begin_end(self):
        # F-12: '+' / '‿' là elision, không phải hyphen nối từ.
        p = parse_lyric_text("a‿b rock+roll")
        assert [s.align_text for s in p.syllables] == ["a", "b", "rock", "roll"]
        assert [s.syllabic for s in p.syllables] == ["single"] * 4
        assert [s.elision for s in p.syllables] == [True, False, True, False]

    def test_standalone_ampersand_dropped_not_a_syllable(self):
        # F-13: '&' đứng một mình không phải lời hát; '<' '>' cũng bị
        # drop có log; '&' trong từ (R&B) thì giữ và escape khi export.
        p = parse_lyric_text('a & <b> "c"')
        assert [s.align_text for s in p.syllables] == ["a", "b", "c"]
        assert "<" in p.dropped_chars and ">" in p.dropped_chars
        p2 = parse_lyric_text("R&B")
        assert p2.syllables[0].align_text == "R&B"

    def test_original_preserved(self):
        raw = "[Verse]\nLần đầu, gặp nhau!"
        p = parse_lyric_text(raw)
        assert p.raw_original == raw


# ---------------------------------------------------------------- TEST-BE-2
class TestAlign:
    def test_vietnamese_one_token_one_syllable(self):
        notes = [_note(0, 1), _note(1, 2), _note(2, 3), _note(3, 4)]
        r = align_lyrics(notes, "Lần đầu gặp nhau", SR)
        assert [n.lyric for n in notes] == ["Lần", "đầu", "gặp", "nhau"]
        assert r.unassigned == []

    def test_fragment_attaches_to_first_notes(self):
        # A pasted phrase starts at the first note; the rest stay empty.
        notes = [_note(0, 1), _note(1, 2), _note(2, 3), _note(3, 4)]
        r = align_lyrics(notes, "Lần đầu", SR)
        assert [n.lyric for n in notes] == ["Lần", "đầu", "", ""]

    def test_explicit_underscore_marks_melisma(self):
        notes = [_note(0, 1), _note(1, 2), _note(2, 3)]
        r = align_lyrics(notes, "là _", SR)
        assert [n.lyric for n in notes] == ["là", "", ""]
        assert r.syllables[0].extend is True

    def test_melisma_skips_next_note_for_following_syllables(self):
        # F-03 REGRESSION: 'là_ b c' — note giữ 'là' xong, note sau
        # phải TRỐNG, 'b' sang note thứ 3, 'c' note thứ 4.
        notes = [_note(i, i + 1) for i in range(5)]
        r = align_lyrics(notes, "là_ b c", SR)
        assert [n.lyric for n in notes] == ["là", "", "b", "c", ""]
        assert r.syllables[0].extend is True
        assert [s.note_id for s in r.syllables] == [
            notes[0].id, notes[2].id, notes[3].id]
        # Melisma ở cuối: không còn note thì âm tiết sau thành unassigned.
        notes2 = [_note(0, 1), _note(1, 2)]
        r2 = align_lyrics(notes2, "a_ b", SR)
        assert [n.lyric for n in notes2] == ["a", ""]
        assert [s.text for s in r2.unassigned] == ["b"]

    def test_fragment_does_not_spread_over_long_song(self):
        # REGRESSION (found by screenshot, run5): 7 syllables over 160
        # notes must land on notes 0..6 — NOT one per ~23 notes across
        # the whole song (the old duration-proportional method did that).
        notes = [_note(i * 0.5, i * 0.5 + 0.25) for i in range(160)]
        r = align_lyrics(notes, "Lần đầu gặp nhau vào cuối thu", SR)
        assert [n.lyric for n in notes[:7]] == [
            "Lần", "đầu", "gặp", "nhau", "vào", "cuối", "thu"]
        assert all(n.lyric == "" for n in notes[7:])
        assert r.unassigned == []

    def test_more_syllables_than_notes_reported_not_dropped(self):
        notes = [_note(0, 1), _note(1, 2)]
        r = align_lyrics(notes, "Lần đầu gặp nhau", SR)
        assert [n.lyric for n in notes] == ["Lần", "đầu"]
        assert [s.text for s in r.unassigned] == ["gặp", "nhau"]
        assert any("no note left" in w for w in r.warnings)

    def test_sequential_ignores_note_duration(self):
        # Sequential 1:1 in time order — a long first note does NOT push
        # the next syllable further down the line.
        notes = [_note(0, 3), _note(3, 3.5), _note(3.5, 4)]
        r = align_lyrics(notes, "a b c", SR)
        assert [n.lyric for n in notes] == ["a", "b", "c"]

    def test_no_notes_all_unassigned(self):
        r = align_lyrics([], "Lần đầu", SR)
        assert len(r.unassigned) == 2

    def test_no_lyrics_no_fill(self):
        notes = [_note(0, 1)]
        r = align_lyrics(notes, "", SR)
        assert notes[0].lyric == "" and r.syllables == []


# ---------------------------------------------------------------- TEST-EX-1
class TestExports:
    def _resp_with_lyrics(self):
        notes = [_note(0, 0.5, 67), _note(0.5, 1.0, 69),
                 _note(1.0, 1.5, 71), _note(1.5, 2.0, 72)]
        r = align_lyrics(notes, "Lần đầu gặp nhau", SR)
        from schemas import LyricSyllable
        syls = [LyricSyllable(text=s.text, align_text=s.align_text,
                               order=s.order, section=s.section,
                               syllabic=s.syllabic, elision=s.elision,
                               extend=s.extend, note_id=s.note_id)
                for s in r.syllables]
        return _response(notes, syls, key="G",
                         chords=[], dynamics=[]), notes

    def test_musicxml_parses_and_has_syllabic(self):
        resp, _ = self._resp_with_lyrics()
        xml = build_musicxml(resp)
        root = ET.fromstring(xml)  # must be well-formed XML
        lyrics = root.findall(".//lyric")
        assert len(lyrics) == 4
        assert [l.findtext("syllabic") for l in lyrics] == ["single"] * 4
        assert [l.findtext("text") for l in lyrics] == ["Lần", "đầu", "gặp", "nhau"]
        assert root.find(".//fifths").text == "1"  # G major

    def test_musicxml_melisma_extend_and_elision(self):
        notes = [_note(0, 0.5, 67), _note(0.5, 1.0, 67),
                 _note(1.0, 1.5, 69), _note(1.5, 2.0, 69)]
        r = align_lyrics(notes, "a_ b", SR)
        from schemas import LyricSyllable
        syls = [LyricSyllable(text=s.text, align_text=s.align_text,
                               order=s.order, syllabic=s.syllabic,
                               elision=s.elision, extend=s.extend,
                               note_id=s.note_id) for s in r.syllables]
        resp = _response(notes, syls)
        root = ET.fromstring(build_musicxml(resp))
        lyrics = root.findall(".//lyric")
        assert len(lyrics) == 2
        assert lyrics[0].find("extend") is not None  # 'a_' held (melisma)
        assert lyrics[0].findtext("text") == "a"
        # F-03 REGRESSION (audit vòng 1): 'b' phải ở lyric thứ 2, tức
        # là note thứ 3 (note thứ 2 trống vì melisma), không phải note 2.
        assert [n.lyric for n in notes] == ["a", "", "b", ""]
        assert lyrics[1].findtext("text") == "b"
        assert lyrics[1].find("extend") is None
        # Elision: '+' joins two syllables.
        notes2 = [_note(0, 0.5, 67), _note(0.5, 1.0, 69)]
        r2 = align_lyrics(notes2, "a+b", SR)
        syls2 = [LyricSyllable(text=s.text, align_text=s.align_text,
                                order=s.order, syllabic=s.syllabic,
                                elision=s.elision, extend=s.extend,
                                note_id=s.note_id) for s in r2.syllables]
        resp2 = _response(notes2, syls2)
        root2 = ET.fromstring(build_musicxml(resp2))
        lyrics2 = root2.findall(".//lyric")
        assert lyrics2[0].find("elision") is not None

    def test_musicxml_escapes_special_chars(self):
        notes = [_note(0, 0.5, 67)]
        notes[0].lyric = "a & <b>"
        resp = _response(notes)
        xml = build_musicxml(resp)
        assert "&amp;" in xml and "&lt;" in xml
        ET.fromstring(xml)

    def test_key_to_fifths(self):
        assert key_to_fifths("G") == 1
        assert key_to_fifths("F") == -1
        assert key_to_fifths("Am") == 0
        assert key_to_fifths("C") == 0
        assert key_to_fifths(None) == 0

    def test_key_to_fifths_enharmonic_keys(self):
        # F-04: key lạ sau transpose không được rơi về C major (0).
        # G# major (8 sharps, chỉ tồn tại trên lý thuyết) viết thành
        # Ab major = -4 flats; tương tự D# -> Eb, A# -> Bb, E# -> F,
        # B# -> C, Fb -> E. Minor thật giữ nguyên (G#m = 5, D#m = 6);
        # minor lý thuyết về enharmonic (A#m -> Bbm = -5, Abm = -7).
        assert key_to_fifths("G#") == -4
        assert key_to_fifths("D#") == -3
        assert key_to_fifths("A#") == -2
        assert key_to_fifths("E#") == -1
        assert key_to_fifths("B#") == 0
        assert key_to_fifths("Fb") == 4
        assert key_to_fifths("G#m") == 5
        assert key_to_fifths("D#m") == 6
        assert key_to_fifths("A#m") == -5
        assert key_to_fifths("Abm") == -7
        assert key_to_fifths("Dbm") == 4  # enharmonic C#m
        assert key_to_fifths("G# major") == -4
        assert key_to_fifths("G# minor") == 5

    def test_midi_roundtrip_with_lyrics(self):
        pytest.importorskip("mido")
        import mido
        resp, _ = self._resp_with_lyrics()
        data = build_midi(resp)
        assert data[:4] == b"MThd"
        mid = mido.MidiFile(file=__import__("io").BytesIO(data), charset='utf-8')
        assert mid.type == 1 and len(mid.tracks) == 2
        lyric_events = [m.text for t in mid.tracks for m in t
                        if m.type == "lyrics"]
        assert lyric_events == ["Lần", "đầu", "gặp", "nhau"]
        note_ons = [m for t in mid.tracks for m in t
                    if m.type == "note_on" and m.velocity > 0]
        assert len(note_ons) == 4

    def test_midi_lyric_bytes_are_utf8_with_marker(self):
        # F-11: lyric bytes phải là UTF-8 thật (không phải latin-1), và
        # file mang marker text 'Lyrics: UTF-8' vì SMF không có field
        # khai báo charset. Đọc bằng mido mặc định (latin-1) vẫn sẽ
        # mojibake — đó là giới hạn của reader, không phải của file.
        resp, _ = self._resp_with_lyrics()
        data = build_midi(resp)
        assert "Lần".encode("utf-8") in data
        assert b"Lyrics: UTF-8" in data

    def test_midi_key_signature_gsharp_is_ab(self):
        # F-04 (MIDI): key G# -> key-sig meta fifths=-4 (0xFC), mode 0.
        resp, _ = self._resp_with_lyrics()
        resp.project.key = "G#"
        data = build_midi(resp)
        assert b"\xff\x59\x02\xfc\x00" in data
        resp.project.key = "Am"
        data2 = build_midi(resp)
        assert b"\xff\x59\x02\x00\x01" in data2  # Am: 0 fifths, mode minor

    def test_musicxml_uses_tempo_map_gaps_and_audio_tail(self):
        notes = [_note(0, 0.5, 67), _note(2, 3, 69)]
        resp = _response(notes, tempoMap=[
            TempoChange(startSample=0, bpm=120),
            TempoChange(startSample=SR, bpm=60),
        ])
        root = ET.fromstring(build_musicxml(resp))
        measures = root.findall(".//measure")
        assert len(measures) == 3  # duration remains on the score, even after last note
        assert [node.text for node in root.findall(".//per-minute")] == ["120", "60"]
        first_measure = measures[0]
        notes_and_rests = first_measure.findall("note")
        assert [node.find("rest") is not None for node in notes_and_rests] == [False, True, False]
        assert [int(node.findtext("duration")) for node in notes_and_rests] == [
            480, 960, 480,
        ]

    def test_musicxml_splits_barline_crossing_note_with_ties(self):
        notes = [_note(1.75, 2.25, 67)]  # 3.5–4.5 beats at 120 BPM
        root = ET.fromstring(build_musicxml(_response(notes)))
        fragments = [node for node in root.findall(".//note")
                     if node.find("rest") is None]
        assert [int(node.findtext("duration")) for node in fragments] == [240, 240]
        assert [node.find("tie").get("type") for node in fragments] == ["start", "stop"]
        assert [node.find("notations/tied").get("type") for node in fragments] == [
            "start", "stop",
        ]

    def test_musicxml_and_midi_keep_two_note_lyric_frame_once(self):
        notes = [_note(0, 0.5, 67), _note(0.5, 1, 69)]
        syllable = LyricSyllable(text="Dior", align_text="Dior", order=0,
                                 note_id=notes[0].id,
                                 note_ids=[notes[0].id, notes[1].id])
        resp = _response(notes, [syllable])
        root = ET.fromstring(build_musicxml(resp))
        lyrics = root.findall(".//lyric")
        assert len(lyrics) == 2
        assert [lyric.findtext("text") for lyric in lyrics] == ["Dior", None]
        assert [lyric.find("extend").get("type") for lyric in lyrics] == ["start", "stop"]
        pytest.importorskip("mido")
        import mido
        mid = mido.MidiFile(file=__import__("io").BytesIO(build_midi(resp)), charset="utf-8")
        lyrics_midi = [message.text for track in mid.tracks for message in track
                       if message.type == "lyrics"]
        assert lyrics_midi == ["Dior"]

    def test_midi_tempo_map_changes_tempo_and_keeps_audio_tail(self):
        pytest.importorskip("mido")
        import mido
        notes = [_note(2, 3, 69)]
        resp = _response(notes, tempoMap=[
            TempoChange(startSample=0, bpm=120),
            TempoChange(startSample=SR, bpm=60),
        ])
        mid = mido.MidiFile(file=__import__("io").BytesIO(build_midi(resp)), charset="utf-8")
        tempo_events = [(message.time, message.tempo) for message in mid.tracks[0]
                        if message.type == "set_tempo"]
        assert tempo_events == [(0, mido.bpm2tempo(120)), (960, mido.bpm2tempo(60))]
        tick = 0
        note_on_tick = None
        for message in mid.tracks[1]:
            tick += message.time
            if message.type == "note_on" and message.velocity:
                note_on_tick = tick
        assert note_on_tick == 1440  # one sec at 120, then one sec at 60
        assert sum(message.time for message in mid.tracks[0]) == 11 * 480

    def test_export_after_user_edit_still_200(self):
        # F-01 REGRESSION: sửa note (pitch/start/end/kéo/split/merge/
        # duplicate/add) rồi export MIDI + MusicXML phải 200. Mọi sửa
        # note trong UI gán source='USER_EDIT' — giá trị duy nhất hợp lệ
        # cho sửa tay trong NoteEvent.source Literal.
        from fastapi.testclient import TestClient
        import server
        resp, notes = self._resp_with_lyrics()
        # Mô phỏng từng kiểu sửa note trong UI, export sau mỗi kiểu.
        edits = [
            ("inspector pitch", lambda: (setattr(notes[0], "midi", 72),
                                          setattr(notes[0], "source", "USER_EDIT"))),
            ("inspector start/end", lambda: (setattr(notes[1], "startSample", 22050),
                                              setattr(notes[1], "endSample", 44100),
                                              setattr(notes[1], "source", "USER_EDIT"))),
            ("drag note", lambda: setattr(notes[2], "source", "USER_EDIT")),
            ("split/merge/duplicate/add", lambda: setattr(notes[3], "source", "USER_EDIT")),
        ]
        with TestClient(server.app) as client:
            for label, edit in edits:
                edit()
                body = resp.model_dump(mode="json")
                r1 = client.post("/api/export/midi", json=body)
                r2 = client.post("/api/export/musicxml", json=body)
                assert r1.status_code == 200, (label, r1.text)
                assert r2.status_code == 200, (label, r2.text)
            # Giá trị cũ 'HUMAN_EDITED' không nằm trong Literal -> 422
            # (hợp đồng này là lý do UI phải dùng 'USER_EDIT').
            body = resp.model_dump(mode="json")
            body["notes"][0]["source"] = "HUMAN_EDITED"
            assert client.post("/api/export/midi", json=body).status_code == 422
            assert client.post("/api/export/musicxml", json=body).status_code == 422
        # TEST-SSOT-1: change one note's lyric -> MusicXML AND MIDI both change.
        resp, notes = self._resp_with_lyrics()
        notes[0].lyric = "ĐỔI"
        resp.syllables[0].text = "ĐỔI"
        assert "ĐỔI" in build_musicxml(resp)
        import mido
        mid = mido.MidiFile(file=__import__("io").BytesIO(build_midi(resp)), charset='utf-8')
        texts = [m.text for t in mid.tracks for m in t if m.type == "lyrics"]
        assert texts[0] == "ĐỔI"


# ---------------------------------------------------------------- TEST-BE-0
class TestLyricsWiring:
    def test_analyze_midi_with_lyrics_fills_notes(self, tmp_path):
        """BUG-1: lyrics passed to /api/analyze/midi must reach NoteEvent.lyric."""
        pytest.importorskip("mido")
        import mido
        from fastapi.testclient import TestClient
        import server

        mid = mido.MidiFile(type=1, ticks_per_beat=480)
        tr = mido.MidiTrack()
        mid.tracks.append(tr)
        tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0))
        for i, pitch in enumerate([67, 69, 71, 72]):
            tr.append(mido.Message("note_on", note=pitch, velocity=80, time=0 if i == 0 else 240))
            tr.append(mido.Message("note_off", note=pitch, velocity=0, time=240))
        p = tmp_path / "t.mid"
        mid.save(str(p))

        with TestClient(server.app) as client:
            r = client.post("/api/analyze/midi",
                            files={"midi": ("t.mid", p.read_bytes(), "audio/midi")},
                            data={"lyrics": "Lần đầu gặp nhau"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert [n["lyric"] for n in body["notes"]] == ["Lần", "đầu", "gặp", "nhau"]
        assert len(body["syllables"]) == 4
        assert body["lyric_method"] is not None

    def test_audio_pipeline_passes_lyrics(self, monkeypatch):
        """BUG-1: audio_pipeline(lyrics=...) must fill notes; stub ML parts."""
        import server
        from schemas import AnalysisResponse as AR

        captured = {}

        def fake_pipeline(inp, job, skip_separation=False, lyrics=""):
            captured["lyrics"] = lyrics
            captured["skip"] = skip_separation
            notes = [_note(0, 1), _note(1, 2)]
            r = align_lyrics(notes, lyrics, SR)
            from schemas import LyricSyllable
            syls = [LyricSyllable(text=s.text, align_text=s.align_text,
                                   order=s.order, note_id=s.note_id)
                    for s in r.syllables]
            return _response(notes, syls)

        monkeypatch.setattr(server, "audio_pipeline", fake_pipeline)
        from fastapi.testclient import TestClient
        with TestClient(server.app) as client:
            r = client.post("/api/analyze/stem",
                            files={"audio": ("stem.wav", b"RIFFfake", "audio/wav")},
                            data={"lyrics": "Lần đầu", "meter": "4/4"})
        assert r.status_code == 200, r.text
        assert captured["lyrics"] == "Lần đầu"
        assert captured["skip"] is True  # stem route skips BS-RoFormer (R1)
        assert [n["lyric"] for n in r.json()["notes"]] == ["Lần", "đầu"]

    def test_export_endpoints(self):
        from fastapi.testclient import TestClient
        import server
        resp, _ = TestExports()._resp_with_lyrics()
        with TestClient(server.app) as client:
            r = client.post("/api/export/musicxml", json=resp.model_dump(mode="json"))
            assert r.status_code == 200, r.text
            assert r.headers["content-type"].startswith(
                "application/vnd.recordare.musicxml")
            ET.fromstring(r.text)
            r2 = client.post("/api/export/midi", json=resp.model_dump(mode="json"))
            assert r2.status_code == 200, r2.text
            assert r2.content[:4] == b"MThd"


class TestMidiTempoAndTracks:
    def test_metadata_track_tempo_and_all_note_tracks_are_used(self, tmp_path):
        """MIDI guides often store tempo/key separately from their note tracks."""
        pytest.importorskip("mido")
        import mido
        from midi_parser import parse_midi

        mid = mido.MidiFile(type=1, ticks_per_beat=480)
        meta = mido.MidiTrack()
        meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(84), time=0))
        meta.append(mido.MetaMessage("key_signature", key="B", time=0))
        mid.tracks.append(meta)

        first = mido.MidiTrack()
        first.append(mido.Message("note_on", note=59, velocity=80, time=480))
        first.append(mido.Message("note_off", note=59, velocity=0, time=480))
        mid.tracks.append(first)

        second = mido.MidiTrack()
        second.append(mido.Message("note_on", note=64, velocity=80, time=960))
        second.append(mido.Message("note_off", note=64, velocity=0, time=480))
        mid.tracks.append(second)

        path = tmp_path / "multi_track.mid"
        mid.save(path)
        notes, pipeline, _ = parse_midi(path)

        assert len(notes) == 2
        assert pipeline.bpm == pytest.approx(84.0, abs=0.01)
        assert pipeline.key == "B"
        assert [n.midi for n in notes] == [59, 64]
        assert notes[0].startSample / 44100 == pytest.approx(60 / 84, abs=1 / 44100)
        assert notes[1].startSample / 44100 == pytest.approx(120 / 84, abs=1 / 44100)


class TestSeparatorCli:
    """F-09-mix: /api/analyze (mix fallback) must find the audio-separator CLI.

    Root cause (QC vòng 2): have('audio-separator') only checked PATH
    (shutil.which), but the server runs as .venv/bin/python -m uvicorn from
    a shell whose PATH has no .venv/bin — so the mix endpoint always 503'd
    even though .venv/bin/audio-separator exists and torch imports fine.
    separator_cmd() must resolve the CLI from PATH or from the venv next
    to sys.executable. (Full /api/analyze E2E is verified by hand with curl
    — BS-RoFormer takes minutes — not in this fast suite.)
    """

    def test_separator_cmd_resolves_in_this_venv(self):
        import server
        cmd = server.separator_cmd()
        assert cmd, "separator_cmd() found no audio-separator CLI"
        assert Path(cmd[0]).is_file(), f"CLI path does not exist: {cmd[0]}"
        assert server.have_separator() is True

    def test_health_reports_separator_present(self):
        from fastapi.testclient import TestClient
        import server
        with TestClient(server.app) as client:
            r = client.get("/api/health")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["checks"]["audio_separator"] is True
        assert "audio-separator missing" not in body["issues"]
