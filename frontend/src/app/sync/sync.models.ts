export type SyncStatus = 'synced' | 'syncing' | 'offline' | 'error';

export interface SyncOperationRecord {
  id: string;
  accountId?: string;
  method: string;
  url: string;
  body: string | null;
  createdAt: number;
  retries: number;
}

export interface EntityCacheRecord {
  key: string;
  data: unknown;
  fetchedAt: number;
  totalCount?: string;
  totalAmount?: string;
}
