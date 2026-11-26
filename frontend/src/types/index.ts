export interface TimestampAnchor {
  id: string;
  timestamp_seconds: number;
  audio_source_id: string;
  created_at: string;
  updated_at: string;
}

export interface ChordLink {
  id: string;
  timestamp_anchor_id: string;
  symbol: string;
  source: 'LYRICS_TEXT' | 'AUDIO_DETECT' | 'USER_EDIT';
  is_editable: boolean;
  order_index: number;
}

export interface NoteLink {
  id: string;
  timestamp_anchor_id: string;
  midi: number;
  confidence: number;
  volume: number;
  is_vocal_melody: boolean;
  slur_group_id: string | null;
  is_editable: boolean;
  order_index: number;
}

export interface WordLink {
  id: string;
  timestamp_anchor_id: string;
  text: string;
  source: 'USER_PASTE' | 'WHISPER' | 'ALIGN_HEURISTIC';
  is_editable: boolean;
  order_index: number;
}

export interface TimestampLinkGroup {
  id: string;
  timestamp_anchor_id: string;
  chord_link_id: string | null;
  note_link_ids: string[];
  word_link_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface TimestampLinkGroupResponse {
  group: TimestampLinkGroup;
  anchor: TimestampAnchor | null;
  chord: ChordLink | null;
  notes: NoteLink[];
  word: WordLink | null;
}

export interface Session {
  id: string;
  name: string;
  projectTitle?: string;
  noteCount?: number;
  updatedAt?: string;
}

export interface SheetSage2Job {
  job_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  result?: any;
  error?: string;
}
