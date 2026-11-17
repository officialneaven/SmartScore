/*
 * ScoreLocal engraving layout primitives.
 * Keep spacing and lane geometry separate from audio, note detection, and lyric alignment.
 */
(() => {
  'use strict';

  const LANES = Object.freeze({
    section: -56,
    tempo: -40,
    chord: -23,
    measure: -8,
    staff: 0,
    lyric: 84,
    overflowLyric: 100,
    dynamics: 124,
  });

  function headerLayout({ left, keyCount = 0, firstSystem = false }) {
    const count = Math.abs(Number(keyCount) || 0);
    // Leave room for the full Bravura clef silhouette before the signature.
    // Keep full Bravura accidentals from touching. The first note, meter and
    // system prefix all use the same measured signature width.
    const keyStart = left + 62;
    // Keep the first accidental anchored; pack the remaining key signature
    // marks closer together so larger signatures stay compact.
    const keyStep = 14;
    const meterX = left + 68 + count * keyStep;
    const prefix = 68 + count * keyStep + (firstSystem ? 34 : 0);
    return { clefX: left - 2, keyStart, keyStep, meterX, prefix };
  }

  function groupMarkers(markers = []) {
    const sorted = markers
      .filter(m => Number.isFinite(Number(m.sample)) && Number.isFinite(Number(m.width)))
      .map(m => ({ ...m, sample: Number(m.sample), width: Math.max(12, Number(m.width)) }))
      .sort((a, b) => a.sample - b.sample);
    const groups = [];
    for (const marker of sorted) {
      const last = groups.at(-1);
      if (last && Math.abs(last.sample - marker.sample) <= 1) {
        last.width = Math.max(last.width, marker.width);
        last.lanes[marker.lane || 'event'] = Math.max(last.lanes[marker.lane || 'event'] || 0, marker.width);
        last.markers.push(marker);
      } else {
        groups.push({
          sample: marker.sample,
          width: marker.width,
          lanes: { [marker.lane || 'event']: marker.width },
          markers: [marker],
        });
      }
    }
    return groups;
  }

  function minimumWidth(groups, edge = 8, gap = 4) {
    if (!groups.length) return edge * 2 + 30;
    let width = edge * 2 + groups[0].width / 2 + groups.at(-1).width / 2;
    for (let i = 0; i < groups.length - 1; i++) {
      width += Math.max(gap, (groups[i].width + groups[i + 1].width) / 2 + gap);
    }
    return width;
  }

  function fitMeasuresPerSystem({ configured = 4, availableWidth = 0, requiredWidths = [] } = {}) {
    const maxMeasures = Math.max(1, Math.min(8, Math.floor(Number(configured) || 4)));
    const widths = requiredWidths.map(value => Number(value) || 0).sort((a, b) => a - b);
    const targetWidth = Math.max(120, widths.at(-1) || 0);
    for (let count = maxMeasures; count > 1; count--) {
      if (availableWidth / count >= targetWidth) return count;
    }
    return 1;
  }

  function allocateMeasureSlots({ left = 0, right = 0, minimumWidths = [], weights = [] } = {}) {
    const count = minimumWidths.length;
    if (!count) return [];
    const available = Math.max(count, Number(right) - Number(left));
    const mins = minimumWidths.map(value => Math.max(1, Number(value) || 1));
    const minTotal = mins.reduce((sum, value) => sum + value, 0);
    const scale = minTotal > available ? available / minTotal : 1;
    const fittedMins = mins.map(value => value * scale);
    const extra = Math.max(0, available - fittedMins.reduce((sum, value) => sum + value, 0));
    const positiveWeights = weights.slice(0, count).map(value => Math.max(0, Number(value) || 0));
    const weightTotal = positiveWeights.reduce((sum, value) => sum + value, 0);
    let x = Number(left) || 0;
    return fittedMins.map((minimumWidth, index) => {
      const width = minimumWidth + (weightTotal ? extra * positiveWeights[index] / weightTotal : 0);
      const slot = { left: x, right: x + width, width };
      x += width;
      return slot;
    });
  }

  function measureIndexAtX(slots = [], x = 0) {
    if (!slots.length) return -1;
    const value = Number(x);
    let low = 0, high = slots.length - 1;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (value < slots[middle].right) high = middle;
      else low = middle + 1;
    }
    return low;
  }

  function packRows(items = [], gap = 4) {
    const ends = [];
    const placements = [];
    for (const item of [...items].sort((a, b) => a.x - b.x || String(a.id).localeCompare(String(b.id)))) {
      const left = item.x - item.width / 2;
      let row = ends.findIndex(end => left >= end + gap);
      if (row < 0) row = ends.length;
      ends[row] = item.x + item.width / 2;
      placements.push({ ...item, row });
    }
    return { placements, rowCount: ends.length };
  }

  function dynamicsOffset(overflowRows = 0, rowGap = 14) {
    const lastOverflowY = overflowRows > 0
      ? LANES.overflowLyric + (overflowRows - 1) * rowGap
      : LANES.lyric;
    return Math.max(LANES.dynamics, lastOverflowY + 24);
  }

  function systemHeight({ baseHeight = 170, overflowRows = 0, rowGap = 14 } = {}) {
    return Math.max(baseHeight, dynamicsOffset(overflowRows, rowGap) + 34);
  }

  function lanesForSystem(top, overflowRows = 0, rowGap = 14) {
    const lanes = laneY(top);
    lanes.dynamics = top + dynamicsOffset(overflowRows, rowGap);
    return lanes;
  }

  function measureAnchors({ startSample, endSample, left, right, markers = [], edge = 8, gap = 4, silenceThresholdSamples = 0, voiceIntervals = [] }) {
    const groups = groupMarkers(markers);
    if (!groups.length) {
      return {
        requiredWidth: minimumWidth(groups, edge, gap),
        anchors: [{ sample: startSample, x: left }, { sample: endSample, x: right }],
        groups,
      };
    }

    const requiredWidth = minimumWidth(groups, edge, gap);
    const halfRange = Math.max(0, (right - left - edge * 2) / 2);
    const firstCenter = left + edge + Math.min(groups[0].width / 2, halfRange);
    const lastCenter = right - edge - Math.min(groups.at(-1).width / 2, halfRange);
    const gaps = groups.slice(0, -1).map((group, i) =>
      Math.max(gap, (group.width + groups[i + 1].width) / 2 + gap));
    const span = Math.max(1, endSample - startSample),barWidth = Math.max(1, right - left),silenceWeight = Math.max(1, span * 0.035);
    const intervals = voiceIntervals.map(item => ({
      start: Math.max(startSample, Number(item.startSample)),
      end: Math.min(endSample, Number(item.endSample)),
    })).filter(item => Number.isFinite(item.start) && Number.isFinite(item.end) && item.end > item.start)
      .sort((a, b) => a.start - b.start);
    const voiced = [];
    for (const interval of intervals) {
      const last = voiced.at(-1);
      if (last && interval.start - last.end <= silenceThresholdSamples) last.end = Math.max(last.end, interval.end);
      else voiced.push({ ...interval });
    }
    const segments = [];
    let cursor = startSample;
    for (const interval of voiced) {
      if (interval.start > cursor) segments.push({ start: cursor, end: interval.start, weight: Math.min(interval.start - cursor, silenceWeight), vocal: false });
      segments.push({ start: interval.start, end: interval.end, weight: interval.end - interval.start, vocal: true });
      cursor = interval.end;
    }
    if (cursor < endSample) segments.push({ start: cursor, end: endSample, weight: Math.min(endSample - cursor, silenceWeight), vocal: false });
    if (!segments.length) segments.push({ start: startSample, end: endSample, weight: span, vocal: false });
    const totalWeight = Math.max(1, segments.reduce((sum, segment) => sum + segment.weight, 0));
    let usedWeight = 0;
    for (const segment of segments) {
      segment.x1 = left + (usedWeight / totalWeight) * barWidth;
      usedWeight += segment.weight;
      segment.x2 = left + (usedWeight / totalWeight) * barWidth;
    }
    const warpedX = sample => {
      const value = Math.max(startSample, Math.min(endSample, Number(sample)));
      const segment = segments.find(item => value <= item.end) || segments.at(-1);
      const progress = segment.end === segment.start ? 0 : (value - segment.start) / (segment.end - segment.start);
      return segment.x1 + (segment.x2 - segment.x1) * Math.max(0, Math.min(1, progress));
    };
    const desired = groups.map(group => warpedX(group.sample));
    // Keep each barline fixed while giving silent spans fewer visual units.
    // The same anchors drive notes, lyrics, playback, seeking, and edits.
    const usedGaps = gaps.map((minimum, i) => Math.max(minimum, desired[i + 1] - desired[i]));
    const requiredCenters = gaps.reduce((sum, value) => sum + value, 0);
    const availableCenters = Math.max(0, lastCenter - firstCenter);
    const usedCenters = usedGaps.reduce((sum, value) => sum + value, 0);
    const compressed = requiredCenters > availableCenters || usedCenters > availableCenters;
    // Keep all event anchors inside their bar. If timing-derived spacing does
    // not fit, first compress only the extra space above each typographic
    // minimum. Compress the minima only for a genuinely overfull bar.
    let fittedGaps;
    if (requiredCenters > availableCenters) {
      const scale = availableCenters / Math.max(1, requiredCenters);
      fittedGaps = gaps.map(value => value * scale);
    } else if (usedCenters > availableCenters) {
      const extraCapacity = Math.max(0, availableCenters - requiredCenters);
      const desiredExtra = Math.max(1, usedCenters - requiredCenters);
      const scale = extraCapacity / desiredExtra;
      fittedGaps = gaps.map((minimum, i) => minimum + (usedGaps[i] - minimum) * scale);
    } else fittedGaps = usedGaps;
    const positions = [];
    const firstUpper = lastCenter - fittedGaps.reduce((sum, value) => sum + value, 0);
    positions[0] = Math.max(firstCenter, Math.min(firstUpper, desired[0]));
    for (let i = 1; i < groups.length; i++) positions[i] = positions[i - 1] + fittedGaps[i - 1];

    // Apply the minimum-spacing correction to the whole time map, not just
    // event centers. This keeps note ends and cursor positions monotonic while
    // preserving the contracted silent spans between vocal intervals.
    const visualEndX = right;
    const mapKnots = [{ from: left, to: left }];
    groups.forEach((group, i) => mapKnots.push({ from: desired[i], to: positions[i] }));
    mapKnots.push({ from: visualEndX, to: right });
    mapKnots.sort((a, b) => a.from - b.from);
    const monotoneKnots = [];
    for (const knot of mapKnots) {
      const last = monotoneKnots.at(-1);
      if (last && Math.abs(last.from - knot.from) < 0.001) last.to = Math.max(last.to, knot.to);
      else monotoneKnots.push({ from: knot.from, to: knot.to });
    }
    for (let i = 1; i < monotoneKnots.length; i++) monotoneKnots[i].to = Math.max(monotoneKnots[i - 1].to, monotoneKnots[i].to);
    const adjustedX = sample => {
      const raw = warpedX(sample);
      let i = 0;
      while (i + 1 < monotoneKnots.length && monotoneKnots[i + 1].from < raw) i++;
      const a = monotoneKnots[i], b = monotoneKnots[Math.min(i + 1, monotoneKnots.length - 1)];
      const t = b.from === a.from ? 0 : Math.max(0, Math.min(1, (raw - a.from) / (b.from - a.from)));
      return a.to + (b.to - a.to) * t;
    };
    const anchorBySample = new Map();
    for (const interval of voiced) {
      anchorBySample.set(interval.start, { sample: interval.start, x: adjustedX(interval.start) });
      anchorBySample.set(interval.end, { sample: interval.end, x: adjustedX(interval.end) });
    }
    // Note and lyric attacks are the typographic anchors. A previous note's
    // release can share that exact sample; it must not overwrite the packed
    // attack position and pull the next word across its barline.
    groups.forEach((group, i) => anchorBySample.set(group.sample, { sample: group.sample, x: positions[i] }));
    anchorBySample.set(startSample, { sample: startSample, x: left });
    anchorBySample.set(endSample, { sample: endSample, x: right });
    const anchors = [...anchorBySample.values()];
    anchors.sort((a, b) => a.sample - b.sample);
    return { requiredWidth, overfull: compressed, anchors, groups };
  }

  function laneY(top) {
    return Object.fromEntries(Object.entries(LANES).map(([name, offset]) => [name, top + offset]));
  }

  window.ScoreLayoutEngine = Object.freeze({ SYSTEM_TOP: 36, ROW_GAP: 14, LANES, headerLayout, groupMarkers, minimumWidth, fitMeasuresPerSystem, allocateMeasureSlots, measureIndexAtX, packRows, systemHeight, lanesForSystem, measureAnchors, laneY });
})();
