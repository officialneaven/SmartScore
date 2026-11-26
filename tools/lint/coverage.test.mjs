import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
const start = html.indexOf('function repairLyricCoverage(');
const end = html.indexOf('\nfunction ', start + 1);
assert.ok(start >= 0 && end > start);
const context = vm.createContext({
  lyricFlowWords: doc => doc.syllables,
  scoreTimelineDuration: project => project.source.duration,
  noteById: () => null,
});
vm.runInContext(html.slice(start, end), context);

test('coverage repair preserves linked words and reports unresolved words', () => {
  const project = {
    source: { sampleRate: 1000, duration: 10 },
    notes: [{ id: 'note-1', startSample: 1000, endSample: 1500 }],
  };
  const doc = { syllables: [
    { id: 'word-1', text: 'Tim', attachedNoteIds: ['note-1'], targetSample: 1000 },
    { id: 'word-2', text: 'em', attachedNoteIds: ['missing'], targetSample: 9000 },
  ] };
  const result = context.repairLyricCoverage(project, doc);
  assert.equal(result.unassigned, 1);
  assert.equal(doc.syllables[0].attachedNoteIds.join(), 'note-1');
  assert.equal(project.unassignedSyllables.join(), 'em');
  assert.equal(doc.syllables.length, 2);
  assert.equal(project.notes.length, 1);
});
