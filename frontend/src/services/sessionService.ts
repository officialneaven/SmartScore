import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from './api';
import type { Session } from '@/types';

const SESSIONS_URL = '/api/sessions';

export function useSessions() {
  return useQuery({
    queryKey: ['sessions'],
    queryFn: async () => {
      const { data } = await api.get<{ sessions: Session[] }>(SESSIONS_URL);
      return data.sessions;
    },
  });
}

export function useSession(id: string) {
  return useQuery({
    queryKey: ['session', id],
    queryFn: async () => {
      const { data } = await api.get<Session>(`${SESSIONS_URL}/${id}`);
      return data;
    },
    enabled: !!id,
  });
}

export function useCreateSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: { name?: string; id?: string }) => {
      const { data } = await api.post(SESSIONS_URL, payload);
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}
