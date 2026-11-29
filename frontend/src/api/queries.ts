import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import type { QueryClient } from "@tanstack/react-query";

import { api } from "./client";
import type { TicketFilters, TicketStatus, TicketUpdate } from "./types";

function invalidateTicket(queryClient: QueryClient, id: string): void {
  void queryClient.invalidateQueries({ queryKey: ["ticket", id] });
  void queryClient.invalidateQueries({ queryKey: ["events", id] });
  void queryClient.invalidateQueries({ queryKey: ["similar", id] });
  void queryClient.invalidateQueries({ queryKey: ["tickets"] });
  void queryClient.invalidateQueries({ queryKey: ["metrics"] });
}

export function useTickets(filters: TicketFilters) {
  return useInfiniteQuery({
    queryKey: ["tickets", filters],
    queryFn: ({ pageParam, signal }) => api.tickets(filters, pageParam, 25, signal),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
    refetchIntervalInBackground: false,
    staleTime: 5_000,
  });
}

export function useTicket(id: string, options?: { enabled?: boolean; refetchInterval?: number }) {
  return useQuery({
    queryKey: ["ticket", id],
    queryFn: ({ signal }) => api.ticket(id, signal),
    enabled: (options?.enabled ?? true) && Boolean(id),
    refetchInterval: options?.refetchInterval ?? 15_000,
  });
}

export function useTicketEvents(id: string) {
  return useQuery({
    queryKey: ["events", id],
    queryFn: ({ signal }) => api.events(id, signal),
    enabled: Boolean(id),
    refetchInterval: 15_000,
  });
}

export function useSimilarTickets(id: string) {
  return useQuery({
    queryKey: ["similar", id],
    queryFn: ({ signal }) => api.similar(id, signal),
    enabled: Boolean(id),
    retry: false,
  });
}

export function useMetrics() {
  return useQuery({
    queryKey: ["metrics"],
    queryFn: ({ signal }) => api.metrics(signal),
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  });
}

export function useAssignableUsers() {
  return useQuery({
    queryKey: ["assignable"],
    queryFn: ({ signal }) => api.assignable(signal),
    staleTime: 60_000,
  });
}

export function useApiKeys() {
  return useQuery({
    queryKey: ["api-keys"],
    queryFn: ({ signal }) => api.apiKeys(signal),
  });
}

export function useUsers() {
  return useQuery({
    queryKey: ["users"],
    queryFn: ({ signal }) => api.users(signal),
  });
}

export function useUpdateTicket(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: TicketUpdate | { status: TicketStatus }) =>
      api.updateTicket(id, payload),
    onSuccess: () => invalidateTicket(queryClient, id),
  });
}

export function useRetryTicket(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.retryTicket(id),
    onSuccess: () => invalidateTicket(queryClient, id),
  });
}

export function useCreateApiKey() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => api.createApiKey(name),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["api-keys"] }),
  });
}

export function useRevokeApiKey() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.revokeApiKey(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["api-keys"] }),
  });
}

export function useCreateUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: Parameters<typeof api.createUser>[0]) => api.createUser(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["users"] });
      void queryClient.invalidateQueries({ queryKey: ["assignable"] });
    },
  });
}

export function useUpdateUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (variables: {
      id: string;
      payload: Parameters<typeof api.updateUser>[1];
    }) => api.updateUser(variables.id, variables.payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["users"] });
      void queryClient.invalidateQueries({ queryKey: ["assignable"] });
    },
  });
}
