import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/services/api';

// GET /api/timestamp-links?audio_source_id=
export function useTimestampLinks(audioSourceId?: string) {
  return useQuery({
    queryKey: ['timestamp-links', audioSourceId],
    queryFn: async () => {
      const res = await api.get('/api/timestamp-links', {
        params: audioSourceId ? { audio_source_id: audioSourceId } : undefined,
      });
      return res.data.groups || [];
    },
    enabled: !!audioSourceId,
  });
}

// POST /api/timestamp-links
export function useCreateTimestampLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (payload: any) => {
      const { data } = await api.post('/api/timestamp-links', payload);
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['timestamp-links'] }),
  });
}

// PUT /api/timestamp-links/{id}
export function useUpdateTimestampLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ groupId, payload }: { groupId: string; payload: any }) => {
      const { data } = await api.put(`/api/timestamp-links/${groupId}`, payload);
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['timestamp-links'] }),
  });
}

// DELETE /api/timestamp-links/{id}
export function useDeleteTimestampLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (groupId: string) => {
      await api.delete(`/api/timestamp-links/${groupId}`);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['timestamp-links'] }),
  });
}

// POST /api/timestamp-links/{id}/swap
export function useSwapTimestampLinks() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      groupId,
      targetGroupId,
    }: {
      groupId: string;
      targetGroupId: string;
    }) => {
      const { data } = await api.post(
        `/api/timestamp-links/${groupId}/swap`,
        { group_id_b: targetGroupId }
      );
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['timestamp-links'] }),
  });
}

// POST /api/timestamp-links/{id}/swap
export function useSwapTimestampGroups() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      groupIdA,
      groupIdB,
    }: {
      groupIdA: string;
      groupIdB: string;
    }) => {
      const { data } = await api.post(
        `/api/timestamp-links/${groupIdA}/swap`,
        { group_id_b: groupIdB }
      );
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['timestamp-links'] }),
  });
}
