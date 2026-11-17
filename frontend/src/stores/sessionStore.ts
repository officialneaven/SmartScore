import { create } from 'zustand';
import type { Session, TimestampLinkGroupResponse } from '@/types';

interface SessionState {
  sessions: Session[];
  currentSession: Session | null;
  timestampLinks: TimestampLinkGroupResponse[];
  setSessions: (sessions: Session[]) => void;
  setCurrentSession: (session: Session | null) => void;
  setTimestampLinks: (links: TimestampLinkGroupResponse[]) => void;
  addTimestampLink: (link: TimestampLinkGroupResponse) => void;
  removeTimestampLink: (id: string) => void;
}

export const useSessionStore = create<SessionState>((set) => ({
  sessions: [],
  currentSession: null,
  timestampLinks: [],
  setSessions: (sessions) => set({ sessions }),
  setCurrentSession: (session) => set({ currentSession: session }),
  setTimestampLinks: (links) => set({ timestampLinks: links }),
  addTimestampLink: (link) =>
    set((state) => ({ timestampLinks: [...state.timestampLinks, link] })),
  removeTimestampLink: (id) =>
    set((state) => ({
      timestampLinks: state.timestampLinks.filter((l) => l.group.id !== id),
    })),
}));
