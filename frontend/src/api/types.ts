import type { components } from "./schema";

type Schema = components["schemas"];

export type TicketSummary = Schema["TicketSummary"];
export type TicketDetail = Schema["TicketDetail"];
export type TicketPage = Schema["TicketPage"];
export type TicketUpdate = Schema["TicketUpdate"];
export type TicketEvent = Schema["TicketEventRead"];
export type SimilarTicket = Schema["SimilarTicket"];
export type MetricsSummary = Schema["MetricsSummary"];
export type HourlyCount = Schema["HourlyCount"];
export type User = Schema["UserRead"];
export type AssigneeOption = Schema["AssigneeOption"];
export type ApiKey = Schema["ApiKeyRead"];
export type CreatedApiKey = Schema["ApiKeyCreated"];
export type LoginResponse = Schema["TokenResponse"];
export type ErrorResponse = Schema["ErrorResponse"];

export type TicketStatus = TicketSummary["status"];
export type Priority = NonNullable<TicketSummary["priority"]>;
export type CategorySource = TicketSummary["category_source"];
export type Role = User["role"];

export type TicketFilters = {
  status?: TicketStatus | "";
  priority?: Priority | "";
  category?: string;
  assignee_id?: string;
  q?: string;
};
