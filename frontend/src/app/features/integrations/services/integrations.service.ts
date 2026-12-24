import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';
import { environment } from '../../../../environments/environment';
import { GarminSyncMonths, ImportJob } from '../../running/models/activity.models';

export interface IntegrationProvider {
  provider: string;
  display_name: string;
  description: string;
  oauth_required: boolean;
  group: 'general' | 'ai' | 'language' | 'news';
}

export interface IntegrationConnection {
  id: string;
  provider: string;
  display_name: string;
  enabled: boolean;
  status: string;
  last_sync_at: string | null;
}

export interface TelegramConfigStatus {
  connection_id: string;
  provider: string;
  enabled: boolean;
  status: string;
  configured: boolean;
  bot_token_masked: string | null;
  chat_id: string | null;
  last_sync_at: string | null;
  last_digest_at: string | null;
  notify_on: string[];
  digest_enabled: boolean;
  digest_time: string;
  digest_frequency: string;
  digest_weekday: number;
  timezone: string;
  morning_enabled: boolean;
  morning_time: string;
  midday_enabled: boolean;
  midday_time: string;
  night_enabled: boolean;
  night_time: string;
  weekly_enabled: boolean;
  weekly_time: string;
  weekly_weekday: number;
  ai_briefing_enabled: boolean;
  ai_briefing_time: string;
  birthday_reminders_enabled: boolean;
  immutable_reminders_enabled: boolean;
  routine_reminders_enabled: boolean;
  webhook_configured: boolean;
  webhook_url: string | null;
  next_runs: Record<string, string | null>;
  scheduler_warning: string | null;
}

export interface TelegramConfigUpdate {
  bot_token?: string | null;
  chat_id?: string | null;
  enabled?: boolean | null;
  notify_on?: string[] | null;
  digest_enabled?: boolean | null;
  digest_time?: string | null;
  digest_frequency?: string | null;
  digest_weekday?: number | null;
  timezone?: string | null;
  morning_enabled?: boolean | null;
  morning_time?: string | null;
  midday_enabled?: boolean | null;
  midday_time?: string | null;
  night_enabled?: boolean | null;
  night_time?: string | null;
  weekly_enabled?: boolean | null;
  weekly_time?: string | null;
  weekly_weekday?: number | null;
  ai_briefing_enabled?: boolean | null;
  ai_briefing_time?: string | null;
  birthday_reminders_enabled?: boolean | null;
  immutable_reminders_enabled?: boolean | null;
  routine_reminders_enabled?: boolean | null;
}

export interface ReportRun {
  id: string;
  job_type: string;
  job_id: string;
  status: string;
  skip_reason: string | null;
  error: string | null;
  sections_json: string | null;
  dedupe_key: string | null;
  message_chars: number | null;
  scheduled_for: string | null;
  started_at: string;
  finished_at: string | null;
  created_at: string;
}

export interface TelegramTestResponse {
  ok: boolean;
  detail: string;
  bot_username: string | null;
}

export interface ChatCandidate {
  chat_id: string;
  type: string | null;
  title: string | null;
  username: string | null;
}

export interface DetectChatIdResponse {
  candidates: ChatCandidate[];
  detail: string;
}

export interface DigestResponse {
  sent: boolean;
  detail: string;
  sections: Record<string, number>;
}

export interface TelegramWebhookStatus {
  configured: boolean;
  url: string | null;
  pending_update_count: number | null;
  last_error_message: string | null;
  detail: string;
}

export interface TelegramWebhookRegisterResponse {
  ok: boolean;
  detail: string;
  webhook_url: string | null;
}

export interface GitHubConfigStatus {
  connection_id: string;
  provider: string;
  enabled: boolean;
  status: string;
  configured: boolean;
  token_masked: string | null;
  repo: string | null;
  branch: string;
  base_path: string;
  notify_github_sync_in_app: boolean;
  notify_github_sync_telegram: boolean;
  last_sync_at: string | null;
}

export interface GitHubConfigUpdate {
  token?: string | null;
  repo?: string | null;
  branch?: string | null;
  base_path?: string | null;
  enabled?: boolean | null;
  notify_github_sync_in_app?: boolean | null;
  notify_github_sync_telegram?: boolean | null;
}

export interface GitHubTestResponse {
  ok: boolean;
  detail: string;
  repo_full_name: string | null;
  branch?: string | null;
  can_push?: boolean | null;
}

export interface McpKey {
  authorized?: boolean;
  id: string;
  name: string;
  domains: string[];
  write: boolean;
  created_at: string;
  expires_at: string;
}

/** Returned once, when the key is created. */
export interface McpKeyCreated extends McpKey {
  key: string;
}

export type McpKeyDays = 30 | 90 | 365;

export interface McpKeyCreate {
  name: string;
  domains: string[];
  write: boolean;
  expires_in_days: McpKeyDays;
}

export interface McpStatus {
  enabled: boolean;
  url: string | null;
  domains: { name: string; writable: boolean; private: boolean }[];
  keys: McpKey[];
}

export interface ChatGPTClientCreated extends McpKey {
  client_secret: string;
}

export interface ChatGPTConsent {
  client: McpKey;
  offline: boolean;
  redirect: string | null;
}

export interface WordnikConfigStatus {
  connection_id: string;
  enabled: boolean;
  status: string;
  configured: boolean;
  api_key_masked: string | null;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
  usage_remaining_pct: number | null;
}

export interface WordnikConfigUpdate {
  api_key?: string | null;
  enabled?: boolean | null;
}

export interface WordnikTestResponse {
  ok: boolean;
  detail: string;
}

export type NewsProviderKeyState = 'ok' | 'rate_limited' | 'quota_exhausted' | 'invalid';

export interface NewsProviderKey {
  id: string;
  masked: string;
  state: NewsProviderKeyState;
  /** When a rate-limited / out-of-quota key may be used again. */
  retry_at: string | null;
  /** Last quota reading from the vendor; null until the key has been used or tested this month. */
  quota_remaining: number | null;
  quota_limit: number | null;
  quota_renews_at: string | null;
}

/** Shared by every news provider's card (FreeNewsAPI today; the provider id is the URL segment). Keys are tried in order. */
export interface NewsProviderConfigStatus {
  connection_id: string;
  enabled: boolean;
  status: string;
  configured: boolean;
  keys: NewsProviderKey[];
  last_tested_at: string | null;
  last_test_ok: boolean | null;
  public_access: boolean;
  /** The caller is an admin, so may change `public_access`. */
  can_share: boolean;
}

export interface NewsProviderConfigUpdate {
  api_key?: string | null;
  enabled?: boolean | null;
  public_access?: boolean | null;
}

export type NewsProviderTestResponse = WordnikTestResponse;

export interface GoogleMapsConfigStatus {
  connection_id: string;
  enabled: boolean;
  status: string;
  configured: boolean;
  api_key_masked: string | null;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
}

export interface GoogleMapsConfigUpdate {
  api_key?: string | null;
  enabled?: boolean | null;
}

export type GoogleMapsTestResponse = WordnikTestResponse;

export interface GitHubSyncResponse {
  status: string;
  message: string;
  md_path: string | null;
  synced_at: string | null;
  remote_commit_sha?: string | null;
}

export type GitHubSectionSyncDisplay = 'never' | 'synced' | 'outdated' | 'syncing' | 'failed';

export interface SectionSyncStatus {
  section_id: string;
  status: GitHubSectionSyncDisplay;
  synced_at: string | null;
  last_error: string | null;
}

export interface SubjectSectionSyncStatusResponse {
  sections: SectionSyncStatus[];
}

export interface AiProviderConfigStatus {
  connection_id: string;
  provider: string;
  display_name: string;
  enabled: boolean;
  status: string;
  configured: boolean;
  api_key_masked: string | null;
  default_model: string | null;
  base_url: string | null;
  supports_base_url: boolean;
  supports_model_listing: boolean;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
  models_refreshed_at: string | null;
  model_count: number;
  models_refresh_error: string | null;
}

export interface AiProviderConfigUpdate {
  api_key?: string | null;
  enabled?: boolean | null;
  default_model?: string | null;
  custom_model?: boolean;
  base_url?: string | null;
}

export interface AiProviderTestResponse {
  ok: boolean;
  detail: string;
  model?: string | null;
}

export type AiModelSource = 'fetched' | 'manual';

export interface AiModelItem {
  model_id: string;
  display_name: string;
  capabilities: string[];
  source: AiModelSource;
}

export interface AiModelTestResponse {
  ok: boolean;
  detail: string;
  model_id: string;
}

export interface AiModelsResponse {
  provider: string;
  models: AiModelItem[];
  refreshed_at: string | null;
}

/** Garmin Personal API connection. Never carries the key or a token. */
export interface GarminConnectionStatus {
  connected: boolean;
  key_masked: string;
  status: string;
  last_sync_at: string | null;
  last_sync_message: string | null;
  last_sync_ok: boolean | null;
  /** Last date whose health data is fully pulled; null before the first sync. */
  synced_through: string | null;
  /** Same for activities; Health and Running can each sync only their own part. */
  activities_synced_through: string | null;
}

/** What a Garmin sync pulls: everything (Integrations), health data (Health) or activities (Running). */
export type GarminSyncScope = 'all' | 'health' | 'activities';

export type GoogleCalendarSyncDirection = 'google_to_lifeos' | 'two_way';

export interface GoogleCalendarConfigStatus {
  connection_id: string;
  provider: string;
  enabled: boolean;
  status: string;
  configured: boolean;
  server_configured: boolean;
  sync_direction: GoogleCalendarSyncDirection;
  can_write: boolean;
  last_sync_at: string | null;
  last_sync_message: string | null;
  last_sync_ok: boolean | null;
}

export interface GoogleCalendarConfigUpdate {
  enabled?: boolean | null;
  sync_direction?: GoogleCalendarSyncDirection | null;
}

export interface IntegrationSyncResult {
  provider: string;
  status: string;
  message: string;
  synced_at: string;
}

export const TELEGRAM_EVENT_OPTIONS: { key: string; label: string }[] = [
  { key: 'task_created', label: 'New task' },
  { key: 'race_added', label: 'New race' },
  { key: 'calendar_event_created', label: 'New calendar event' },
  { key: 'habit_created', label: 'New habit' },
];

export type ReportJobType = 'morning' | 'midday' | 'night' | 'weekly' | 'ai_briefing';

@Injectable({ providedIn: 'root' })
export class IntegrationsService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiUrl}/integrations`;

  providers(): Observable<IntegrationProvider[]> {
    return this.http.get<IntegrationProvider[]>(`${this.api}/providers`);
  }

  list(): Observable<IntegrationConnection[]> {
    return this.http.get<IntegrationConnection[]>(this.api);
  }

  connect(provider: string): Observable<IntegrationConnection> {
    return this.http.post<IntegrationConnection>(this.api, { provider, enabled: true });
  }

  toggle(id: string, enabled: boolean): Observable<IntegrationConnection> {
    return this.http.patch<IntegrationConnection>(`${this.api}/${id}`, { enabled });
  }

  sync(id: string): Observable<{ message: string }> {
    return this.http.post<{ message: string }>(`${this.api}/${id}/sync`, {});
  }

  remove(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${id}`);
  }

  getTelegram(): Observable<TelegramConfigStatus> {
    return this.http.get<TelegramConfigStatus>(`${this.api}/telegram`);
  }

  saveTelegramConfig(body: TelegramConfigUpdate): Observable<TelegramConfigStatus> {
    return this.http.put<TelegramConfigStatus>(`${this.api}/telegram/config`, body);
  }

  testConnection(connId: string): Observable<TelegramTestResponse> {
    return this.http.post<TelegramTestResponse>(`${this.api}/${connId}/test`, {});
  }

  detectChatId(connId: string, body?: { bot_token?: string }): Observable<DetectChatIdResponse> {
    return this.http.post<DetectChatIdResponse>(`${this.api}/${connId}/detect-chat-id`, body ?? {});
  }

  sendDigest(): Observable<DigestResponse> {
    return this.http.post<DigestResponse>(`${this.api}/telegram/digest`, {});
  }

  runReport(jobType: ReportJobType): Observable<DigestResponse> {
    return this.http.post<DigestResponse>(`${this.api}/telegram/reports/${jobType}/run`, {});
  }

  listReportRuns(limit = 20): Observable<ReportRun[]> {
    const params = new HttpParams().set('limit', String(limit));
    return this.http.get<ReportRun[]>(`${this.api}/telegram/report-runs`, { params });
  }

  getWebhookStatus(): Observable<TelegramWebhookStatus> {
    return this.http.get<TelegramWebhookStatus>(`${this.api}/telegram/webhook`);
  }

  registerWebhook(): Observable<TelegramWebhookRegisterResponse> {
    return this.http.post<TelegramWebhookRegisterResponse>(`${this.api}/telegram/webhook/register`, {});
  }

  deleteWebhook(): Observable<TelegramWebhookRegisterResponse> {
    return this.http.delete<TelegramWebhookRegisterResponse>(`${this.api}/telegram/webhook`);
  }

  getGitHub(): Observable<GitHubConfigStatus> {
    return this.http.get<GitHubConfigStatus>(`${this.api}/github`);
  }

  saveGitHubConfig(body: GitHubConfigUpdate): Observable<GitHubConfigStatus> {
    return this.http.put<GitHubConfigStatus>(`${this.api}/github/config`, body);
  }

  testGitHub(): Observable<GitHubTestResponse> {
    return this.http.post<GitHubTestResponse>(`${this.api}/github/test`, {});
  }

  getMcp(): Observable<McpStatus> {
    return this.http.get<McpStatus>(`${this.api}/mcp`);
  }

  createMcpKey(body: McpKeyCreate): Observable<McpKeyCreated> {
    return this.http.post<McpKeyCreated>(`${this.api}/mcp/keys`, body);
  }

  revokeMcpKey(keyId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/mcp/keys/${encodeURIComponent(keyId)}`);
  }

  getChatGPTMcp(): Observable<McpStatus> {
    return this.http.get<Omit<McpStatus, 'keys'> & { clients: McpKey[] }>(`${this.api}/mcp/chatgpt`).pipe(
      map(({ clients, ...status }) => ({ ...status, keys: clients })),
    );
  }

  createChatGPTClient(body: McpKeyCreate & { redirect_uri?: string }): Observable<ChatGPTClientCreated> {
    return this.http.post<ChatGPTClientCreated>(`${this.api}/mcp/chatgpt`, body);
  }

  revokeChatGPTClient(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/mcp/chatgpt/${encodeURIComponent(id)}`);
  }

  chatGPTConsent(query: string, decision: 'review' | 'allow' | 'deny'): Observable<ChatGPTConsent> {
    return this.http.post<ChatGPTConsent>(`${this.api}/mcp/chatgpt/consent`, { query, decision });
  }

  getWordnik(): Observable<WordnikConfigStatus> {
    return this.http.get<WordnikConfigStatus>(`${this.api}/wordnik`);
  }

  saveWordnikConfig(body: WordnikConfigUpdate): Observable<WordnikConfigStatus> {
    return this.http.put<WordnikConfigStatus>(`${this.api}/wordnik/config`, body);
  }

  testWordnik(): Observable<WordnikTestResponse> {
    return this.http.post<WordnikTestResponse>(`${this.api}/wordnik/test`, {});
  }

  getNewsProvider(provider: string): Observable<NewsProviderConfigStatus> {
    return this.http.get<NewsProviderConfigStatus>(`${this.api}/${provider}`);
  }

  saveNewsProviderConfig(provider: string, body: NewsProviderConfigUpdate): Observable<NewsProviderConfigStatus> {
    return this.http.put<NewsProviderConfigStatus>(`${this.api}/${provider}/config`, body);
  }

  removeNewsProviderKey(provider: string, keyId: string): Observable<NewsProviderConfigStatus> {
    return this.http.delete<NewsProviderConfigStatus>(`${this.api}/${provider}/keys/${encodeURIComponent(keyId)}`);
  }

  testNewsProviderKey(provider: string, keyId: string): Observable<NewsProviderTestResponse> {
    return this.http.post<NewsProviderTestResponse>(`${this.api}/${provider}/keys/${encodeURIComponent(keyId)}/test`, {});
  }

  testNewsProvider(provider: string): Observable<NewsProviderTestResponse> {
    return this.http.post<NewsProviderTestResponse>(`${this.api}/${provider}/test`, {});
  }

  getGarmin(): Observable<GarminConnectionStatus> {
    return this.http.get<GarminConnectionStatus>(`${this.api}/garmin/connection`);
  }

  /** Checks the key with Garmin, stores it encrypted and starts the first sync over the last `months`. */
  saveGarminKey(apiKey: string, months: GarminSyncMonths): Observable<GarminConnectionStatus> {
    return this.http.put<GarminConnectionStatus>(`${this.api}/garmin/connection`, { api_key: apiKey, months });
  }

  disconnectGarmin(): Observable<void> {
    return this.http.delete<void>(`${this.api}/garmin/connection`);
  }

  /** Without `months` the sync continues from the last synced day. */
  syncGarmin(months: GarminSyncMonths | null = null, scope: GarminSyncScope = 'all'): Observable<ImportJob> {
    return this.http.post<ImportJob>(`${this.api}/garmin/sync`, months ? { months, scope } : { scope });
  }

  getGoogleMaps(): Observable<GoogleMapsConfigStatus> {
    return this.http.get<GoogleMapsConfigStatus>(`${this.api}/google-maps`);
  }

  saveGoogleMapsConfig(body: GoogleMapsConfigUpdate): Observable<GoogleMapsConfigStatus> {
    return this.http.put<GoogleMapsConfigStatus>(`${this.api}/google-maps/config`, body);
  }

  testGoogleMaps(): Observable<GoogleMapsTestResponse> {
    return this.http.post<GoogleMapsTestResponse>(`${this.api}/google-maps/test`, {});
  }

  syncSectionToGitHub(sectionId: string): Observable<GitHubSyncResponse> {
    return this.http.post<GitHubSyncResponse>(`${this.api}/github/sync/section/${sectionId}`, {});
  }

  getGitHubSectionSyncStatuses(subjectId: string): Observable<SubjectSectionSyncStatusResponse> {
    return this.http.get<SubjectSectionSyncStatusResponse>(
      `${this.api}/github/sync/status/subject/${subjectId}`
    );
  }

  getAiProvider(provider: string): Observable<AiProviderConfigStatus> {
    return this.http.get<AiProviderConfigStatus>(`${this.api}/ai/${provider}/config`);
  }

  saveAiProvider(provider: string, body: AiProviderConfigUpdate): Observable<AiProviderConfigStatus> {
    return this.http.put<AiProviderConfigStatus>(`${this.api}/ai/${provider}/config`, body);
  }

  testAiProvider(provider: string): Observable<AiProviderTestResponse> {
    return this.http.post<AiProviderTestResponse>(`${this.api}/ai/${provider}/test`, {});
  }

  listAiModels(provider: string): Observable<AiModelsResponse> {
    return this.http.get<AiModelsResponse>(`${this.api}/ai/${provider}/models`);
  }

  refreshAiModels(provider: string): Observable<AiModelsResponse> {
    return this.http.post<AiModelsResponse>(`${this.api}/ai/${provider}/models/refresh`, {});
  }

  addAiModel(provider: string, modelId: string, capability: 'chat' | 'embedding' = 'chat'): Observable<AiModelsResponse> {
    return this.http.post<AiModelsResponse>(`${this.api}/ai/${provider}/models`, { model_id: modelId, capability });
  }

  removeAiModel(provider: string, modelId: string): Observable<AiModelsResponse> {
    return this.http.post<AiModelsResponse>(`${this.api}/ai/${provider}/models/remove`, { model_id: modelId });
  }

  testAiModel(provider: string, modelId: string): Observable<AiModelTestResponse> {
    return this.http.post<AiModelTestResponse>(`${this.api}/ai/${provider}/models/test`, { model_id: modelId });
  }

  getGoogleCalendar(): Observable<GoogleCalendarConfigStatus> {
    return this.http.get<GoogleCalendarConfigStatus>(`${this.api}/google-calendar`);
  }

  saveGoogleCalendarConfig(body: GoogleCalendarConfigUpdate): Observable<GoogleCalendarConfigStatus> {
    return this.http.put<GoogleCalendarConfigStatus>(`${this.api}/google-calendar/config`, body);
  }

  startGoogleCalendarOAuth(mode: GoogleCalendarSyncDirection): Observable<{ auth_url: string }> {
    const params = new HttpParams().set('mode', mode);
    return this.http.get<{ auth_url: string }>(`${this.api}/google-calendar/oauth/start`, { params });
  }

  completeGoogleCalendarOAuth(code: string, state: string): Observable<GoogleCalendarConfigStatus> {
    return this.http.post<GoogleCalendarConfigStatus>(`${this.api}/google-calendar/oauth/callback`, {
      code,
      state,
    });
  }

  syncGoogleCalendar(): Observable<IntegrationSyncResult> {
    return this.http.post<IntegrationSyncResult>(`${this.api}/google-calendar/sync`, {});
  }

  disconnectGoogleCalendar(): Observable<void> {
    return this.http.delete<void>(`${this.api}/google-calendar`);
  }
}
