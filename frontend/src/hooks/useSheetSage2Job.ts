import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/services/api';

// POST /api/analyze/sheetsage2/async
export function useStartSheetSage2Job() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (audioId: string) => {
      const { data } = await api.post('/api/analyze/sheetsage2/async', {
        audio: { filename: audioId }, // placeholder; real FE gửi file binary
      });
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['sheetsage2-jobs'] }),
  });
}

// GET /api/analyze/sheetsage2/status/{job_id}
export function useSheetSage2Job(jobId: string) {
  return useQuery({
    queryKey: ['sheetsage2-job', jobId],
    queryFn: async () => {
      const { data } = await api.get(`/api/analyze/sheetsage2/status/${jobId}`);
      return data;
    },
    enabled: !!jobId,
  });
}

// DELETE /api/analyze/sheetsage2/{job_id}
export function useCancelSheetSage2Job() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (jobId: string) => {
      await api.delete(`/api/analyze/sheetsage2/${jobId}`);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['sheetsage2-jobs'] }),
  });
}
