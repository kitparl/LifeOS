import { Injectable, inject, signal } from '@angular/core';
import { SwUpdate } from '@angular/service-worker';
import { readJsonLocalStorage, writeJsonLocalStorage } from '../../../core/services/preferences-sync';

/** Every file of the DSA lessons, written at build time by scripts/build-dsa-offline.mjs. */
export const OFFLINE_LIST_URL = '/dsa/offline-files.json';
/** The same files as one download, to keep and open from disk. */
export const LESSONS_ZIP_URL = '/dsa-lessons.zip';

export type DsaOfflineStatus = 'unsupported' | 'idle' | 'saving' | 'saved' | 'error';

/** When the lessons were last saved. Per browser, like the service worker cache that holds them. */
const SAVED_KEY = 'lifeos-dsa-offline-saved-at';
const PARALLEL_DOWNLOADS = 6;
/** A file that is always part of a saved copy: if it is gone, so is the copy (e.g. after a hard refresh). */
const PROBE_URL = '/dsa/index.html';

/**
 * Saves the DSA lessons for reading without internet. The service worker caches the `/dsa/**` files lazily
 * (ngsw-config.json, group "dsa"), so fetching each of them once stores them; later app versions refresh them.
 */
@Injectable({ providedIn: 'root' })
export class DsaOfflineService {
  private readonly swUpdate = inject(SwUpdate);

  readonly status = signal<DsaOfflineStatus>('idle');
  readonly progress = signal({ done: 0, total: 0 });
  readonly savedAt = signal<string | null>(null);

  /** Whether fetches go through the app's service worker (not in development, nor before it takes control). */
  isControlled = (): boolean => this.swUpdate.isEnabled && !!navigator.serviceWorker?.controller;

  /** Whether the saved copy is still in the cache. */
  isStored = async (): Promise<boolean> => 'caches' in window && (await caches.match(PROBE_URL)) !== undefined;

  async init(): Promise<void> {
    if (this.status() === 'saving') return;
    if (!this.isControlled()) {
      this.status.set('unsupported');
      return;
    }
    const savedAt = readJsonLocalStorage<string | null>(SAVED_KEY, null);
    const stored = savedAt !== null && (await this.isStored());
    this.savedAt.set(stored ? savedAt : null);
    this.status.set(stored ? 'saved' : 'idle');
  }

  async save(): Promise<void> {
    if (this.status() === 'saving' || this.status() === 'unsupported') return;
    this.status.set('saving');
    this.progress.set({ done: 0, total: 0 });
    try {
      const urls = await this.fileList();
      this.progress.set({ done: 0, total: urls.length });
      const allSaved = await this.fetchAll(urls);
      if (!allSaved) {
        this.status.set('error');
        return;
      }
      const now = new Date().toISOString();
      writeJsonLocalStorage(SAVED_KEY, now);
      this.savedAt.set(now);
      this.status.set('saved');
    } catch {
      this.status.set('error');
    }
  }

  private async fileList(): Promise<string[]> {
    const response = await fetch(OFFLINE_LIST_URL);
    if (!response.ok) throw new Error(`${OFFLINE_LIST_URL}: ${response.status}`);
    return (await response.json()) as string[];
  }

  /** Fetches every URL, a few at a time; true when all of them arrived. */
  private async fetchAll(urls: string[]): Promise<boolean> {
    let next = 0;
    let allSaved = true;
    const worker = async (): Promise<void> => {
      while (next < urls.length) {
        const url = urls[next++];
        const saved = await fetch(url).then((response) => response.ok, () => false);
        allSaved &&= saved;
        this.progress.update(({ done, total }) => ({ done: done + 1, total }));
      }
    };
    await Promise.all(Array.from({ length: PARALLEL_DOWNLOADS }, worker));
    return allSaved;
  }
}
