import { InjectionToken, Signal, signal } from '@angular/core';

export const STORAGE_ACCOUNT_ID = new InjectionToken<Signal<string | null>>('browser storage account', {
  providedIn: 'root',
  factory: () => signal(null),
});

export function accountStorageKey(key: string, accountId: string | null): string {
  return `${key}:${accountId ?? 'guest'}`;
}

export function readJsonLocalStorage<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export function writeJsonLocalStorage(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* ignore quota / private mode */
  }
}
