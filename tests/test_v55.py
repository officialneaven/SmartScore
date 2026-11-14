"""
V5.5 tests — melody engine, per-file session pipeline, Sheet Sage 2 /
Whisper adapters, V5.5 exports.

Design rule (specs.md §9.2a): every claim is measured against a signal with
known ground truth. The fixtures here are synthesised so the expected notes,
onsets, slides, vibrato and re-articulations are exact — no hand-waving, and
no ML model needed:

    MUSIC-1  note segmentation on a clean phrase
    MUSIC-2  repeated pitch (two sung "ah" on the same note) is split
    MUSIC-3  a portamento becomes one slide event, not five wrong notes
    MUSIC-4  vibrato is measured, not turned into extra notes
    MUSIC-5  rests come from real silence and never eat a lyric syllable
    MUSIC-6  pitch backend degradation (no rmvpe/torch on this VM)
    SESSION-1 one file -> one session id, stable across runs
    SESSION-2 API contract: /api/session/analyze returns schema v3
    LYRIC-1  Whisper syllable alignment: melisma, unassigned words, no drops
    LYRIC-2  ABC lyric parsing from a Sheet Sage 2 lead sheet
    SS-1     Sheet Sage 2 adapter reports *why* it is unavailable
    SS-2     ABC metadata (key/chords/sections/tempo) parsing
    EXPORT-1 MusicXML carries rests + lyric verses; MIDI still valid
"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import audio_io  # noqa: E402
import lyrics_aligner  # noqa: E402
import melody_engine  # noqa: E402
import pipeline_v55  # noqa: E402
import pitch_backends  # noqa: E402
import sheetsage_adapter  # noqa: E402
from export_midi import build_midi  # noqa: E402
from export_musicxml import build_musicxml  # noqa: E402
from schemas import (  # noqa: E402
    AnalysisResponse, AudioMeta, NoteEvent, PipelineInfo, ProjectMeta,
    QualityMetrics, TempoChange,
)

SR = 16000
HZ = {  # equal temperament, 2 decimals enough for YIN
    "A3": 220.0, "C4": 261.63, "D4": 293.66, "E4": 329.63, "G4": 392.0,
}


def _amp_env(n: int, attack: float = 0.02, decay: float = 0.15) -> np.ndarray:
    e = np.ones(n)
    a = max(1, int(n * attack))
    e[:a] = np.linspace(0.0, 1.0, a)
    d = max(1, int(n * decay))
    e[-d:] = np.linspace(1.0, 0.0, d) ** 1.5
    return e


def tone(freq: float, dur: float, amp: float = 0.3, vibrato_hz: float = 0.0,
         vibrato_depth: float = 0.0) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    phase = 2 * np.pi * freq * t
    if vibrato_hz and vibrato_depth:
        phase = phase + vibrato_depth * np.sin(2 * np.pi * vibrato_hz * t)
    return (amp * np.sin(phase) * _amp_env(n)).astype(np.float32)


def glide(f0: float, f1: float, dur: float, amp: float = 0.3) -> np.ndarray:
    n = int(SR * dur)
    f = np.linspace(f0, f1, n)
    return (amp * np.sin(2 * np.pi * np.cumsum(f) / SR) * _amp_env(n)).astype(np.float32)


def silence(dur: float) -> np.ndarray:
    return np.zeros(int(SR * dur), dtype=np.float32)


def with_noise(y: np.ndarray, level: float = 0.002, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (y + level * rng.standard_normal(len(y))).astype(np.float32)


def analyse(y: np.ndarray, bpm: float = 120.0):
    frames = audio_io.frame_signal(y, SR)
    track = pitch_backends.yin_track(np.asarray(y, dtype=np.float32), SR)
    return melody_engine.detect_melody(track, frames, SR, bpm=bpm)


# --------------------------------------------------------------------- MUSIC-1
class TestNoteSegmentation:
    def test_three_notes_and_a_rest(self):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.4), tone(HZ["C4"], 0.5), silence(0.3),
            tone(HZ["E4"], 0.5)]))
        res = analyse(y)
        midis = [e.midi for e in res.events]
        assert midis == [57, 60, 64], midis
        assert [e.kind for e in res.events] == ["note"] * 3
        assert len(res.rests) >= 1

    def test_benchmark_reports_precision_recall(self):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.4), tone(HZ["A3"], 0.4), tone(HZ["C4"], 0.5),
            silence(0.3), tone(HZ["E4"], 0.5)]), seed=4)
        res = analyse(y)
        truth = [(0.0, 0.4, 57), (0.4, 0.8, 57), (0.8, 1.3, 60), (1.6, 2.1, 64)]
        m = melody_engine.benchmark_melody(truth, res)
        assert m["precision"] >= 0.9, m
        assert m["onsetMaeMs"] is not None and m["onsetMaeMs"] <= 40, m
        # Onsets are what the score shows; the offset of a fading tone is
        # genuinely ambiguous, so it is reported but not gated.
        assert m["offsetMaeMs"] is not None

    def test_glitch_shorter_than_min_note_is_dropped(self):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.4), tone(HZ["C4"], 0.03), tone(HZ["A3"], 0.4)]))
        res = analyse(y)
        assert all(e.duration >= 0.05 for e in res.events)


# --------------------------------------------------------------------- MUSIC-2
class TestRepeatedNote:
    def test_same_pitch_reattack_is_two_notes(self):
        # Two sung "ah" on A3: pitch tracking alone sees one long note; the
        # energy dip + onset are what prove the re-articulation.
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.35), tone(HZ["A3"], 0.35),
            silence(0.25), tone(HZ["C4"], 0.4)]), seed=1)
        res = analyse(y)
        midis = [e.midi for e in res.events]
        assert midis == [57, 57, 60], midis
        assert res.events[1].repeated is True
        assert res.events[0].end_sec <= res.events[1].start_sec + 0.02

    def test_benchmark_counts_the_repeat(self):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.35), tone(HZ["A3"], 0.35),
            silence(0.25), tone(HZ["C4"], 0.4)]), seed=1)
        res = analyse(y)
        m = melody_engine.benchmark_melody(
            [(0.0, 0.35, 57), (0.35, 0.7, 57), (0.95, 1.35, 60)], res)
        assert m["recall"] == 1.0, m
        assert m["repeatedEvents"] == 1


# --------------------------------------------------------------------- MUSIC-3
class TestSlides:
    def test_portamento_is_one_slide_not_five_notes(self):
        y = with_noise(np.concatenate([
            tone(HZ["E4"], 0.4), glide(220.0, 330.0, 0.6), tone(HZ["E4"], 0.4)]),
            seed=2)
        res = analyse(y)
        slides = [e for e in res.events if e.kind == "slide"]
        assert len(slides) == 1, [(e.kind, e.midi) for e in res.events]
        s = slides[0]
        assert s.slide_from_midi is not None and s.slide_to_midi is not None
        assert s.slide_to_midi - s.slide_from_midi > 3
        assert s.duration > 0.4

    def test_slide_is_not_split_by_repeat_logic(self):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.3), glide(220.0, 330.0, 0.7)]), seed=5)
        res = analyse(y)
        assert sum(1 for e in res.events if e.kind == "slide") == 1


# --------------------------------------------------------------------- MUSIC-4
class TestVibrato:
    def test_glide_before_a_note_does_not_eat_the_scale_passage(self):
        # Regression: an earlier heuristic merged the semitone steps of a
        # descending phrase into one bogus slide. A glide must be one slide
        # AND the following real notes must survive as notes.
        y = with_noise(np.concatenate([
            tone(HZ["E4"], 0.4), glide(HZ["E4"], HZ["G4"], 0.5),
            tone(HZ["E4"], 0.4), tone(HZ["D4"], 0.4), tone(HZ["C4"], 0.4)]), seed=9)
        res = analyse(y)
        kinds = [e.kind for e in res.events]
        assert kinds.count("slide") == 1, [(e.kind, e.midi) for e in res.events]
        notes_after = [e.midi for e in res.events if e.start_sec > 0.85]
        assert notes_after == [64, 62, 60], [(round(e.start_sec, 2), e.midi, e.kind) for e in res.events]

    def test_vibrato_measured_and_kept_as_one_note(self):
        y = with_noise(tone(HZ["E4"], 0.6, vibrato_hz=5.5, vibrato_depth=0.6), seed=3)
        res = analyse(y)
        notes = [e for e in res.events if e.kind == "note"]
        assert len(notes) == 1, [(e.kind, e.midi) for e in res.events]
        assert notes[0].midi == 64
        assert notes[0].vibrato_cents >= 20, notes[0].vibrato_cents
        assert 3.0 <= notes[0].vibrato_rate <= 9.0, notes[0].vibrato_rate

    def test_flat_note_has_no_vibrato(self):
        res = analyse(tone(HZ["A3"], 0.5))
        assert res.events and res.events[0].vibrato_cents == 0.0


# --------------------------------------------------------------------- MUSIC-5
class TestRestsAndLyrics:
    def test_rests_come_from_silence(self):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.4), silence(0.4), tone(HZ["C4"], 0.4)]), seed=6)
        res = analyse(y)
        assert len(res.rests) == 1
        assert 0.3 <= res.rests[0].end_sec - res.rests[0].start_sec <= 0.55

    def test_rest_does_not_consume_a_syllable(self, tmp_path):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.4), silence(0.4), tone(HZ["C4"], 0.4)]), seed=6)
        wav = audio_io.save_wav(tmp_path / "rest.wav", y, SR)
        res = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(lyrics="Lần đầu", use_sheetsage=False,
                                             use_whisper=False))
        pitched = [n for n in res.response.notes if not n.isRest]
        assert len(pitched) == 2
        assert [n.lyric for n in pitched] == ["Lần", "đầu"]


# --------------------------------------------------------------------- MUSIC-6
class TestBackendResolution:
    def test_yin_is_always_available(self):
        assert pitch_backends.available_backends()["yin"] is True

    def test_missing_backend_degrades_with_reason(self):
        y = tone(HZ["A3"], 0.3)
        track = pitch_backends.track_pitch(y, SR, backend="rmvpe")
        if pitch_backends.available_backends()["rmvpe"]:
            pytest.skip("rmvpe is installed on this machine")
        assert track.backend == "yin"
        assert "fallback_reason" in track.detail

    def test_resolve_prefers_requested_backend_when_present(self):
        have = pitch_backends.available_backends()
        expected = next((b for b in ("sheetsage2", "rmvpe", "pyin", "yin") if have[b]), "yin")
        assert pitch_backends.resolve_backend() == expected


# ------------------------------------------------------------------- SESSION-1
class TestSession:
    def test_session_id_is_stable_for_the_same_audio(self, tmp_path):
        y = with_noise(np.concatenate([tone(HZ["A3"], 0.4), tone(HZ["C4"], 0.4)]))
        wav = audio_io.save_wav(tmp_path / "s.wav", y, SR)
        opts = pipeline_v55.PipelineOptions(use_sheetsage=False, use_whisper=False)
        a = pipeline_v55.run_audio_pipeline(wav, opts).response
        b = pipeline_v55.run_audio_pipeline(wav, opts).response
        assert a.session_id == b.session_id
        assert a.session_id.startswith("session-")
        # 1 file = 1 session: a second file must not collide
        wav2 = audio_io.save_wav(tmp_path / "t.wav", tone(HZ["E4"], 0.5), SR)
        c = pipeline_v55.run_audio_pipeline(wav2, opts).response
        assert c.session_id != a.session_id

    def test_notes_carry_tier_and_reason(self, tmp_path):
        y = with_noise(np.concatenate([tone(HZ["A3"], 0.5), tone(HZ["C4"], 0.5)]))
        wav = audio_io.save_wav(tmp_path / "tier.wav", y, SR)
        resp = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(use_sheetsage=False,
                                             use_whisper=False)).response
        pitched = [n for n in resp.notes if not n.isRest]
        assert pitched and all(n.tier in ("certain", "probable", "uncertain") for n in pitched)
        assert all(n.reason for n in pitched)
        assert resp.melody is not None
        assert resp.melody.tier_counts["certain"] + resp.melody.tier_counts["probable"] \
            + resp.melody.tier_counts["uncertain"] == len(pitched)

    def test_raw_timing_is_preserved_next_to_quantised(self, tmp_path):
        y = with_noise(np.concatenate([tone(HZ["A3"], 0.5), silence(0.2),
                                       tone(HZ["C4"], 0.5)]))
        wav = audio_io.save_wav(tmp_path / "raw.wav", y, SR)
        resp = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(use_sheetsage=False,
                                             use_whisper=False)).response
        pitched = [n for n in resp.notes if not n.isRest]
        assert all(n.rawStartSample is not None for n in pitched)
        assert all(abs(n.rawStartSample - n.startSample) < 0.15 * 44100 for n in pitched)


# ------------------------------------------------------------------- SESSION-2
class TestSessionApi:
    @pytest.fixture()
    def client(self):
        pytest.importorskip("fastapi")
        from fastapi.testclient import TestClient
        import server
        return TestClient(server.app)

    def test_session_endpoint_contract(self, client, tmp_path):
        y = with_noise(np.concatenate([
            tone(HZ["A3"], 0.4), tone(HZ["C4"], 0.4), silence(0.3),
            tone(HZ["E4"], 0.4)]))
        wav = tmp_path / "api.wav"
        audio_io.save_wav(wav, y, SR)
        with open(wav, "rb") as fh:
            r = client.post("/api/session/analyze",
                            files={"audio": ("api.wav", fh, "audio/wav")},
                            data={"lyrics": "Lần đầu gặp", "title": "API"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["schema_version"] == 3
        assert body["session_id"].startswith("session-")
        assert body["melody"]["pitchBackend"] in ("yin", "pyin", "rmvpe", "sheetsage2")
        assert body["lyrics"]["source"] in ("manual", "whisper", "sheetsage2", "none")
        assert body["notes"] and all("tier" in n for n in body["notes"])
        assert body["quality"]["note_count"] == len([n for n in body["notes"] if not n["isRest"]])
        assert body["project"]["title"] == "API"

    def test_capabilities_endpoint_states_how_to_enable(self, client):
        r = client.get("/api/capabilities")
        assert r.status_code == 200
        body = r.json()
        # V5.5.1: checkpoints are vendored (Git LFS), so the hint may also need
        # `git lfs pull` first; either way it must name a runnable command.
        en = body["sheetsage2"]["enable"]
        assert "pip install -r requirements-sheetsage.txt" in en, en
        assert "weightsPresent" in body["sheetsage2"]
        assert "weightsPresent" in body["whisperLyrics"]
        assert body["whisperLyrics"]["model"]
        assert body["pitchBackends"]["yin"] is True
        assert body["sheetsage2"]["available"] in (True, False)
        if not body["sheetsage2"]["available"]:
            assert body["sheetsage2"]["reason"]

    def test_empty_audio_is_a_422_not_a_crash(self, client):
        import io
        r = client.post("/api/session/analyze",
                        files={"audio": ("silence.wav", io.BytesIO(
                            audio_io.save_wav("/tmp/_silence.wav",
                                              np.zeros(SR, dtype=np.float32), SR)
                            .read_bytes()), "audio/wav")},
                        data={"lyrics": ""})
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["error"] == "NO_VOICED_FRAMES"


# -------------------------------------------------------------------- LYRIC-1
class TestLyricAlignment:
    def _notes(self, times):
        return [NoteEvent(id=f"n{i}", startSample=int(s * 44100),
                          endSample=int((s + 0.3) * 44100), midi=60,
                          confidence=0.9) for i, s in enumerate(times)]

    def test_timed_syllables_land_on_nearby_notes(self):
        notes = self._notes([0.0, 0.5, 1.0, 1.5])
        syls = [
            lyrics_aligner.WhisperLyric("Lần", 0.01, 0.2),
            lyrics_aligner.WhisperLyric("đầu", 0.51, 0.7),
            lyrics_aligner.WhisperLyric("gặp", 1.02, 1.2),
            lyrics_aligner.WhisperLyric("nhau", 1.51, 1.8),
        ]
        assign, warns, unassigned = lyrics_aligner.align_transcript_to_notes(notes, syls)
        assert [a["note_id"] for a in assign] == ["n0", "n1", "n2", "n3"]
        assert unassigned == []

    def test_extra_syllables_are_reported_not_dropped(self):
        notes = self._notes([0.0, 0.5])
        syls = [lyrics_aligner.WhisperLyric("a", 0.0, 0.2),
                lyrics_aligner.WhisperLyric("b", 0.5, 0.7),
                lyrics_aligner.WhisperLyric("c", 5.0, 5.2)]
        assign, warns, unassigned = lyrics_aligner.align_transcript_to_notes(notes, syls)
        assert unassigned == ["c"]
        assert any("no note" in w for w in warns)

    def test_melisma_syllable_shares_a_held_note(self):
        # One long note (2 s) with two syllables inside it: that is melisma.
        notes = [NoteEvent(id="long", startSample=0, endSample=2 * 44100,
                           midi=64, confidence=0.9)]
        syls = [lyrics_aligner.WhisperLyric("à", 0.1, 0.4),
                lyrics_aligner.WhisperLyric("a", 0.7, 1.0)]
        assign, warns, unassigned = lyrics_aligner.align_transcript_to_notes(notes, syls)
        assert len(assign) == 2
        assert assign[0]["note_id"] == assign[1]["note_id"] == "long"
        assert any("melisma" in w for w in warns)

    def test_pasted_lyrics_without_timing_stay_sequential(self):
        notes = self._notes([0.0, 0.5, 1.0])
        res = lyrics_aligner.transcribe_lyrics(
            np.zeros(SR, dtype=np.float32), SR, source="manual", pasted="a b c")
        assert [s.timed for s in res.syllables] == [False] * 3
        assign, warns, _ = lyrics_aligner.align_transcript_to_notes(notes, res.syllables)
        assert [a["note_id"] for a in assign] == ["n0", "n1", "n2"]
        assert any("no timing" in w for w in warns)

    def test_whisper_absence_is_reported_with_action(self):
        res = lyrics_aligner.transcribe_lyrics(np.zeros(SR, dtype=np.float32), SR,
                                              source="whisper")
        if lyrics_aligner.whisper_available():
            pytest.skip("whisper checkpoint is cached on this machine")
        assert res.source == "none"
        assert any("setup_optional_models" in w for w in res.warnings)


# -------------------------------------------------------------------- LYRIC-2
class TestAbcLyrics:
    ABC = """X:1
T:Demo
Q:1/4=91
K:G
M:4/4
L:1/4
P:Verse
"G"G2 A2 "Em"B2 c2 | c4 z4 |
w: Lần đầu gặp - nhau
w: anh biết em
"""

    def test_lyrics_read_from_w_lines(self):
        syl = lyrics_aligner.parse_abc_lyrics(self.ABC)
        assert syl[:4] == ["Lần", "đầu", "gặp", "nhau"]
        assert "anh" in syl

    def test_metadata_key_chords_tempo_section(self):
        meta = sheetsage_adapter.parse_abc_metadata(self.ABC)
        assert meta["key"] == "G"
        assert meta["tempo"] == 91.0
        assert meta["chords"] == ["G", "Em"]
        assert meta["sections"] == ["verse"]


# ----------------------------------------------------------------------- SS-1
class TestSheetSageAdapter:
    def test_unavailable_reason_is_actionable(self):
        ok, reason = sheetsage_adapter.sheetsage_available()
        assert isinstance(ok, bool)
        if not ok:
            # V5.5.1: the reason must name the *fix* — either pull the vendored
            # LFS weights, install the runtime, or fetch from Hugging Face.
            assert any(k in reason for k in
                       ("git lfs pull", "pip install", "setup_optional_models")), reason

    def test_unavailable_does_not_raise(self):
        res = sheetsage_adapter.transcribe(np.zeros(SR, dtype=np.float32), SR, 1.0)
        assert res.available in (True, False)
        if not res.available:
            assert res.reason

    def test_confidence_overlap_maths(self):
        ours = [(0.0, 0.3, 60), (0.5, 0.8, 62)]
        theirs = [(0.02, 0.3, 60)]
        out = sheetsage_adapter.confidence_overlap(ours, theirs)
        assert out["matched"] == 1
        assert out["agreement"] == pytest.approx(0.5, abs=1e-6)

    def test_empty_input_is_safe(self):
        assert sheetsage_adapter.confidence_overlap([], [])["agreement"] == 0.0


# ------------------------------------------------------------------- BENCH-1
class TestBenchmarkFixture:
    """Measured baseline on the bundled annotated phrase (specs.md §9.2a).

    The floors below are the V5.5 result on this fixture with the always-on
    YIN backend. They are deliberately *floors*: if a change makes any of
    them worse, the melody engine regressed and the release note must say so.
    They are NOT a claim about real vocals — see V55-REPORT.md for the
    character of the fixture (synthesised, known ground truth).
    """

    @pytest.fixture(scope="class")
    def metrics(self):
        import benchmark_melody
        fixtures = Path(__file__).resolve().parent / "fixtures"
        wav = fixtures / "vocal-phrase-v55.wav"
        truth = fixtures / "vocal-phrase-v55.truth.txt"
        if not (wav.exists() and truth.exists()):
            pytest.skip("V5.5 benchmark fixture missing")
        return benchmark_melody.run_case(wav, truth)

    def test_note_level_f1(self, metrics):
        assert metrics["f1"] >= 0.90, metrics
        assert metrics["recall"] >= 0.90, metrics

    def test_onset_accuracy(self, metrics):
        assert metrics["onsetMaeMs"] <= 40, metrics

    def test_contour(self, metrics):
        assert metrics["contourAccuracy"] >= 0.90, metrics

    def test_slide_and_vibrato_are_events(self, metrics):
        assert metrics["slideRecall"] == 1.0, metrics
        assert metrics["vibratoEvents"] >= 1, metrics
        assert metrics["restCount"] >= 1, metrics

    def test_evidence_tiers_present(self, metrics):
        counts = metrics["tierCounts"]
        assert sum(counts.values()) == metrics["noteCount"]


# ------------------------------------------------------------------- AUDIT-1
class TestAuditMismatches:
    """Every case here is a real mismatch found in the V5.5 gap audit.

    They are written as *regression* tests: if any of them goes red, one of
    these bugs is back.
    """

    def test_rest_never_becomes_a_midi_note(self, tmp_path):
        # AUDIT-1: isRest notes were exported as note_on events (a rest sang).
        import io
        import mido
        wav = audio_io.save_wav(
            tmp_path / "mixed.wav",
            with_noise(np.concatenate([tone(HZ["A3"], 0.5), silence(0.6),
                                       tone(HZ["C4"], 0.5)])), SR)
        resp = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(use_sheetsage=False,
                                             use_whisper=False)).response
        assert any(n.isRest for n in resp.notes), "fixture must contain a rest"
        mf = mido.MidiFile(file=io.BytesIO(build_midi(resp)))
        rest_spans = {(n.startSample, n.endSample) for n in resp.notes if n.isRest}
        ons = [(m.note, m.time) for t in mf.tracks for m in t if m.type == "note_on"]
        pitched = [n for n in resp.notes if not n.isRest]
        assert len(ons) == len(pitched), f"{len(ons)} note_on vs {len(pitched)} pitched"
        assert rest_spans, rest_spans

    def test_silence_at_the_start_is_a_rest_not_a_g4_note(self, tmp_path):
        # AUDIT-2: the session path did not filter rests, so a leading silence
        # rendered as a pitched G4 card in the score.
        wav = audio_io.save_wav(
            tmp_path / "lead.wav",
            with_noise(np.concatenate([silence(0.5), tone(HZ["A3"], 0.5)])), SR)
        resp = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(use_sheetsage=False,
                                             use_whisper=False)).response
        pitched = [n for n in resp.notes if not n.isRest]
        assert len(pitched) == 1
        assert pitched[0].midi == 57, [(n.midi, n.isRest) for n in resp.notes]
        assert any(n.isRest for n in resp.notes)

    def test_unassigned_syllables_are_entities_not_just_text(self, tmp_path):
        # AUDIT-3: words with no note only existed in unassigned_syllables
        # (text), so the score could not offer them as draggable entities.
        wav = audio_io.save_wav(
            tmp_path / "two.wav",
            with_noise(np.concatenate([tone(HZ["A3"], 0.4), tone(HZ["C4"], 0.4)])), SR)
        resp = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(
                lyrics="một hai ba bốn năm sáu", use_sheetsage=False,
                use_whisper=False)).response
        assert resp.unassigned_syllables, "fixture must overflow the notes"
        unassigned = [s for s in resp.syllables if s.unassigned]
        assert len(unassigned) == len(resp.unassigned_syllables)
        assert all(s.note_id is None for s in unassigned)
        assert {s.text for s in unassigned} == set(resp.unassigned_syllables)

    def test_quality_note_count_excludes_rests(self, tmp_path):
        # AUDIT-4: quality.note_count used to include rest entities.
        wav = audio_io.save_wav(
            tmp_path / "count.wav",
            with_noise(np.concatenate([tone(HZ["A3"], 0.4), silence(0.5),
                                       tone(HZ["C4"], 0.4)])), SR)
        resp = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(use_sheetsage=False,
                                             use_whisper=False)).response
        assert resp.quality.note_count == len([n for n in resp.notes if not n.isRest])
        assert resp.quality.note_count < len(resp.notes)

    def test_legacy_endpoint_does_not_claim_the_v55_engine(self, tmp_path):
        # AUDIT-5: /api/analyze* still run the V5.4 threshold segmenter and
        # must say so instead of advertising the V5.5 melody engine.
        pytest.importorskip("fastapi")
        from fastapi.testclient import TestClient
        import server
        client = TestClient(server.app)
        wav = audio_io.save_wav(
            tmp_path / "api.wav",
            with_noise(np.concatenate([tone(HZ["A3"], 0.4), tone(HZ["C4"], 0.4)])), SR)
        midi = (Path(__file__).resolve().parent / "fixtures" /
                "acoustic-sample.mid").read_bytes()
        r = client.post("/api/analyze/midi",
                        files={"midi": ("x.mid", midi, "audio/midi")})
        assert r.status_code == 200, r.text
        engine = r.json()["pipeline"]["pitchEngine"]
        # MIDI import is symbolic (no pitch engine); audio legacy paths must
        # label themselves as the V5.4 segmenter, never as the V5.5 melody.
        assert engine == "MIDI-direct" or "legacy" in engine.lower(), engine

    def test_capabilities_declares_decoder_formats(self):
        pytest.importorskip("fastapi")
        from fastapi.testclient import TestClient
        import server
        body = TestClient(server.app).get("/api/capabilities").json()
        assert "wav" in body["decoder"]["formats"]
        assert isinstance(body["decoder"]["ffmpeg"], bool)

    def test_sheetsage_agreement_only_uses_final_notes(self, tmp_path, monkeypatch):
        # AUDIT-6: agreement was computed on pre-quantisation events, so the
        # number did not describe the notes on screen. Now it is computed on
        # the final SSOT notes and can only *raise* a tier, never invent notes.
        import sheetsage_adapter as ssa_mod
        wav = audio_io.save_wav(
            tmp_path / "ss.wav",
            with_noise(np.concatenate([tone(HZ["A3"], 0.5), tone(HZ["C4"], 0.5)])), SR)

        fake = ssa_mod.SheetSageResult(
            available=True, reason="ok",
            melody=[(0.0, 0.5, 57), (0.5, 1.0, 60)],
            chords=[{"startSec": 0.0, "symbol": "Am", "confidence": 0.8}],
            sections=[{"startSec": 0.0, "endSec": 1.0, "label": "verse"}],
            key="Am", tempo=120.0)
        monkeypatch.setattr(pipeline_v55.sheetsage_adapter, "transcribe",
                            lambda *a, **k: fake)
        resp = pipeline_v55.run_audio_pipeline(
            wav, pipeline_v55.PipelineOptions(use_sheetsage=True,
                                              use_whisper=False)).response
        assert resp.melody.sheetsageAgreement is not None
        assert resp.melody.sheetsageAgreement > 0
        corroborated = [n for n in resp.notes if "Sheet Sage 2" in (n.reason or "")]
        assert corroborated, "matched notes must be marked as corroborated"
        assert all(n.tier in ("probable", "certain") for n in corroborated)
        assert [c.symbol for c in resp.project.chords] == ["Am"]
        assert [s.label for s in resp.project.sections] == ["verse"]


# --------------------------------------------------------------- MODELS-5.5.1
class TestVendoredModels:
    """The checkpoints live in models/ via Git LFS (upstream f972d3f).

    Two failure modes matter and both used to be invisible:
    an unpulled clone gives a 130-byte *pointer* that passes a naive exists()
    check, and a hard-coded developer path made the engine think the model was
    somewhere on someone else's Windows disk.
    """

    def test_lfs_pointer_is_not_a_model(self, tmp_path):
        import sheetsage2_adapter as ssa2
        d = tmp_path / "sheetsage2"
        d.mkdir()
        (d / "config.json").write_text("{}")
        (d / "model.safetensors").write_text(
            "version https://git-lfs.github.com/spec/v1\noid sha256:deadbeef\nsize 228738564\n")
        eng = ssa2.SheetSage2Engine(model_dir=d)
        assert eng.available is False
        assert "lfs" in eng.status_note.lower() or "PyTorch" in eng.status_note

    def test_whisper_pointer_is_not_a_model(self, tmp_path):
        import whisper_adapter as wa
        d = tmp_path / "whisper"
        d.mkdir()
        (d / "config.json").write_text("{}")
        (d / "model.safetensors").write_text(
            "version https://git-lfs.github.com/spec/v1\noid sha256:deadbeef\nsize 563189936\n")
        eng = wa.WhisperLyricsEngine(model_dir=d)
        assert eng.available is False

    def test_default_model_paths_point_inside_the_repo(self):
        import sheetsage2_adapter as ssa2
        import whisper_adapter as wa
        root = Path(ssa2.__file__).resolve().parent
        assert str(ssa2.SHEETSAGE2_DIR).startswith(str(root)), ssa2.SHEETSAGE2_DIR
        assert str(wa.WHISPER_DIR).startswith(str(root)), wa.WHISPER_DIR
        assert (root / "models").is_dir()

    def test_capabilities_says_weights_vs_runtime(self):
        pytest.importorskip("fastapi")
        from fastapi.testclient import TestClient
        import server
        body = TestClient(server.app).get("/api/capabilities").json()
        for key in ("sheetsage2", "whisperLyrics"):
            assert isinstance(body[key]["weightsPresent"], bool)
            assert body[key]["reason"]

    def test_whisper_word_timings_come_from_timestamp_tokens(self):
        # The transformers chunker returns "<|0.00|>Lần <|0.42|>đầu"; the old
        # code read a "timestamp_words" key that never exists, so every lyric
        # lost its word timing and fell back to even distribution.
        import whisper_adapter as wa
        words = wa._split_chunk_words({"text": "<|0.00|> Lần <|0.42|> đầu <|1.10|>"}, (0.0, 1.5))
        assert [w["word"] for w in words] == ["Lần", "đầu"]
        assert words[0]["start"] == 0.0 and abs(words[0]["end"] - 0.42) < 1e-6
        assert abs(words[1]["end"] - 1.10) < 1e-6

    def test_whisper_without_word_timings_distributes_honestly(self):
        import whisper_adapter as wa
        words = wa._split_chunk_words({"text": "Lần đầu gặp nhau"}, (0.0, 1.5))
        assert len(words) == 4
        assert words[0]["start"] == 0.0 and abs(words[-1]["end"] - 1.5) < 1e-6
        assert all(b["start"] >= a["start"] for a, b in zip(words, words[1:]))


# --------------------------------------------------------------- MODELS-CHECK
class TestCheckModelsCli:
    """check_models.py must tell a real checkpoint from an LFS stub."""

    def test_reports_pointer_state_for_this_checkout(self):
        import subprocess
        import sys as _sys
        root = Path(__file__).resolve().parent.parent
        r = subprocess.run([_sys.executable, "check_models.py", "--json"],
                           cwd=root, capture_output=True, text=True)
        import json as _json
        body = _json.loads(r.stdout)
        assert body["models"], "expected the vendored models to be listed"
        states = {m["path"]: m["state"] for m in body["models"]}
        assert "models/sheetsage2/model.safetensors" in states
        assert all(s in {"ok", "lfs-pointer", "missing", "size-mismatch", "sha-mismatch"}
                   for s in states.values())
        # exit code must agree with the reported state
        assert (r.returncode == 0) == body["ok"]

    def test_pointer_detection_is_not_size_only(self, tmp_path):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "check_models", Path(__file__).resolve().parent.parent / "check_models.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        stub = tmp_path / "model.safetensors"
        stub.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:x\nsize 228738564\n")
        assert mod._is_pointer(stub) is True
        real = tmp_path / "real.bin"
        real.write_bytes(b"\0" * 2048)
        assert mod._is_pointer(real) is False


# ------------------------------------------------------------------ EXPORT-1
class TestExports:
    def _response(self):
        notes = [
            NoteEvent(id="a", startSample=0, endSample=22050, midi=57,
                      confidence=0.9, lyric="Lần", verse=0),
            NoteEvent(id="b", startSample=22050, endSample=44100, midi=60,
                      confidence=0.9, lyric="đầu", verse=1, kind="slide",
                      slideFromMidi=57.0, slideToMidi=60.0),
            NoteEvent(id="r", startSample=44100, endSample=66150, midi=60,
                      confidence=1.0, isRest=True),
        ]
        return AnalysisResponse(
            source=AudioMeta(duration=1.5, sampleRate=44100, channels=1),
            project=ProjectMeta(title="T", meter="4/4", key="G",
                                tempoMap=[TempoChange(startSample=0, bpm=120)]),
            pipeline=PipelineInfo(separator="pre-separated", pitchEngine="YIN",
                                  bpm=120.0, bpmConfidence=0.8, meter="4/4", key="G"),
            notes=notes,
            quality=QualityMetrics(draft_allowed=True, mean_confidence=0.9,
                                   note_count=2, low_confidence_count=0,
                                   voiced_seconds=1.0),
        )

    def test_musicxml_has_rest_and_two_lyric_verses(self):
        xml = build_musicxml(self._response())
        root = ET.fromstring(xml)
        rests = root.findall(".//note/rest")
        assert len(rests) == 1
        verses = {ly.get("number") for ly in root.findall(".//note/lyric")}
        assert verses == {"1", "2"}

    def test_midi_still_valid(self):
        data = build_midi(self._response())
        assert data.startswith(b"MThd")
        import mido
        import io
        mf = mido.MidiFile(file=io.BytesIO(data))
        assert any(m.type == "note_on" for t in mf.tracks for m in t)
