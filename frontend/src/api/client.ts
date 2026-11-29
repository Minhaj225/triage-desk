import type {
  ApiKey,
  AssigneeOption,
  CreatedApiKey,
  LoginResponse,
  MetricsSummary,
  SimilarTicket,
  TicketDetail,
  TicketEvent,
  TicketFilters,
  TicketPage,
  TicketStatus,
  TicketUpdate,
  User,
} from "./types";

const API_BASE = "/api/v1";
export const TOKEN_KEY = "triagedesk.token";
export const UNAUTHORIZED_EVENT = "triagedesk:unauthorized";

type RequestOptions = {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  auth?: boolean;
  redirectOn401?: boolean;
  signal?: AbortSignal;
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown[];

  constructor(status: number, code: string, message: string, details: unknown[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  sessionStorage.removeItem(TOKEN_KEY);
}

function encodeQuery(params: Record<string, string | number | undefined | null>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  const text = query.toString();
  return text ? `?${text}` : "";
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, auth = true, redirectOn401 = true, signal } = options;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  const token = getToken();
  if (auth && token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError(0, "network_error", "Could not reach the TriageDesk API.");
  }

  if (response.status === 401) {
    if (redirectOn401) {
      clearToken();
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(401, "unauthorized", "Your session has expired. Sign in again.");
  }

  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const envelope = payload as { error?: { code?: string; message?: string; details?: unknown[] } } | null;
    throw new ApiError(
      response.status,
      envelope?.error?.code ?? "api_error",
      envelope?.error?.message ?? "The request failed.",
      envelope?.error?.details ?? [],
    );
  }

  return payload as T;
}

export const api = {
  login(email: string, password: string): Promise<LoginResponse> {
    return request<LoginResponse>("/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
      redirectOn401: false,
    });
  },

  me(signal?: AbortSignal): Promise<User> {
    return request<User>("/auth/me", { signal });
  },

  tickets(filters: TicketFilters, cursor?: string, limit = 25, signal?: AbortSignal): Promise<TicketPage> {
    const query = encodeQuery({
      status: filters.status || undefined,
      priority: filters.priority || undefined,
      category: filters.category || undefined,
      assignee_id: filters.assignee_id || undefined,
      q: filters.q || undefined,
      cursor,
      limit,
    });
    return request<TicketPage>(`/tickets${query}`, { signal });
  },

  ticket(id: string, signal?: AbortSignal): Promise<TicketDetail> {
    return request<TicketDetail>(`/tickets/${id}`, { signal });
  },

  events(id: string, signal?: AbortSignal): Promise<TicketEvent[]> {
    return request<TicketEvent[]>(`/tickets/${id}/events`, { signal });
  },

  similar(id: string, signal?: AbortSignal): Promise<SimilarTicket[]> {
    return request<SimilarTicket[]>(`/tickets/${id}/similar?limit=5`, { signal });
  },

  updateTicket(id: string, payload: TicketUpdate): Promise<TicketDetail> {
    return request<TicketDetail>(`/tickets/${id}`, { method: "PATCH", body: payload });
  },

  updateStatus(id: string, status: TicketStatus): Promise<TicketDetail> {
    return request<TicketDetail>(`/tickets/${id}`, { method: "PATCH", body: { status } });
  },

  retryTicket(id: string): Promise<{ id: string; status: TicketStatus }> {
    return request<{ id: string; status: TicketStatus }>(`/tickets/${id}/retry`, {
      method: "POST",
    });
  },

  metrics(signal?: AbortSignal): Promise<MetricsSummary> {
    return request<MetricsSummary>("/metrics/summary", { signal });
  },

  assignable(signal?: AbortSignal): Promise<AssigneeOption[]> {
    return request<AssigneeOption[]>("/users/assignable", { signal });
  },

  apiKeys(signal?: AbortSignal): Promise<ApiKey[]> {
    return request<ApiKey[]>("/api-keys", { signal });
  },

  createApiKey(name: string): Promise<CreatedApiKey> {
    return request<CreatedApiKey>("/api-keys", { method: "POST", body: { name } });
  },

  revokeApiKey(id: string): Promise<ApiKey> {
    return request<ApiKey>(`/api-keys/${id}`, { method: "DELETE" });
  },

  users(signal?: AbortSignal): Promise<User[]> {
    return request<User[]>("/users", { signal });
  },

  createUser(payload: {
    email: string;
    password: string;
    display_name: string;
    role: User["role"];
    skills: string[];
  }): Promise<User> {
    return request<User>("/users", { method: "POST", body: payload });
  },

  updateUser(
    id: string,
    payload: {
      display_name?: string;
      role?: User["role"];
      skills?: string[];
      is_active?: boolean;
      password?: string;
    },
  ): Promise<User> {
    return request<User>(`/users/${id}`, { method: "PATCH", body: payload });
  },
};
