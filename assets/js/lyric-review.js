/* Display evidence without treating absent MIDI as absent lyrics. */
(function (root) {
  'use strict';
  function describe(word) {
    const review = word.review || {}, reasons = review.reasons || [];
    const hasPitch = Number.isInteger(review.candidateMidi);
    if (reasons.includes('fragmented_ctc_anchor')) return {kind:'timing', label:'Mốc từ bị tách xa', detail:'Các âm của cùng một từ bị căn vào những đoạn rời nhau; cần nghe rà vị trí, không coi nốt hiện tại là đã đúng.'};
    if (reasons.includes('localized_ctc_anchor')) return {kind:'review', label:'Đã sửa mốc từ bị lệch', detail:'Đã bỏ mốc âm yếu ở xa và đo lại cạnh phần phát âm rõ hơn; cần nghe xác nhận.'};
    if (reasons.includes('missing_timing')) return {kind:'timing', label:'Chưa rõ vị trí hát', detail:hasPitch?'Có cao độ đề xuất; chưa xác định được mốc hát.':'Chưa có mốc hợp lệ để đo cao độ.'};
    if (reasons.includes('uncertain_timing')) return {kind:'timing', label:'Mốc hát chưa chắc', detail:hasPitch?'Có cao độ đề xuất; cần rà mốc hát trước.':review.pitchAttempted?'Mốc hát chưa chắc; RMVPE chưa có cao độ phù hợp gần mốc này.':'Chưa đo cao độ vì mốc hát chưa chắc.'};
    if (reasons.includes('missing_pitch')) return {kind:'pitch', label:'Cao độ chưa rõ', detail:'Đã có cửa sổ từ; phép đo chưa cho cao độ đủ tin cậy.'};
    if (reasons.includes('approximate_timing')) return {kind:'review', label:'Nốt nháp · mốc gần đúng', detail:'Có cao độ đo từ vocal; mốc hát gần đúng, cần nghe đối chiếu.'};
    if (review.status === 'pending' || review.status === 'needs_review' || word.needs_review) return {kind:'review', label:'Cần nghe rà', detail:reasons.includes('overlap')?'Mốc chồng từ khác; cần rà trước khi tạo nốt.':'Có nốt đề xuất; cần nghe đối chiếu.'};
    return {kind:'ready', label:review.status === 'confirmed'?'Đã xác nhận':'Có nốt', detail:review.status === 'confirmed'?'Đã được người dùng xác nhận.':'Có nốt đo được; vẫn có thể nghe và sửa.'};
  }
  function sample(word) {
    // A candidate is a proposal, including sample zero. Missing data is not zero.
    for (const value of [word.targetSample, word.review?.candidateStartSample]) {
      if (Number.isInteger(value) && value >= 0) return value;
    }
    return null;
  }
  function slots(words, notes) {
    const byId = new Map(notes.map(note => [note.id, note]));
    return words.map(word => {
      const note = (word.attachedNoteIds || []).map(id => byId.get(id)).find(Boolean);
      const start = note?.startSample ?? sample(word);
      const end = note?.endSample ?? (Number.isInteger(word.review?.candidateEndSample) ? word.review.candidateEndSample : null);
      return {wordId:word.id, noteId:note?.id ?? null, midi:note?.midi ?? null,
        startSample:start, endSample:end, durationSamples:start!=null&&end!=null&&end>start?end-start:null,
        status:note ? word.review?.status || 'needs_review' : 'pending'};
    });
  }
  root.ScoreLyricReview = {describe, sample, slots};
})(typeof window === 'undefined' ? globalThis : window);
