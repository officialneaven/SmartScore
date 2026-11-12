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
    AnalysisResponse, AudioMeta, NoteEvent, PipelineInfo, ProjectMeta,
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
    proj = ProjectMeta(title="Test", meter="4/4",
                       tempoMap=[TempoChange(startSample=0, bpm=120)],
                       **project_kw)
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

    def test_ssot_one_edit_reaches_all_views(self):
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
