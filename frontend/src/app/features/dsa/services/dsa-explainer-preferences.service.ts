import { Injectable, inject, signal } from '@angular/core';
import { PreferencesApiService } from '../../../core/services/preferences-api.service';
import {
  STORAGE_ACCOUNT_ID,
  accountStorageKey,
  readJsonLocalStorage,
  writeJsonLocalStorage,
} from '../../../core/services/preferences-sync';

/** `hi` is Hinglish (Hindi in Latin letters). */
export type ExplainerLanguage = 'en' | 'hi';

interface ExplainerPrefsValue {
  language: ExplainerLanguage;
}

const STORAGE_KEY = 'lifeos-dsa-explainer-prefs';
const PREFS_KEY = 'dsa-explainer';

function normalize(raw: unknown): ExplainerPrefsValue {
  const language = raw && typeof raw === 'object' ? (raw as Partial<ExplainerPrefsValue>).language : null;
  return { language: language === 'hi' ? 'hi' : 'en' };
}

/** The language pattern explainers open in, stored as the `dsa-explainer` user preference. */
@Injectable({ providedIn: 'root' })
export class DsaExplainerPreferencesService {
  private readonly prefsApi = inject(PreferencesApiService);
  private readonly accountId = inject(STORAGE_ACCOUNT_ID);

  private readonly languageState = signal<ExplainerLanguage>('en');
  readonly language = this.languageState.asReadonly();
  /** Bumped by every local choice, so a slower server answer never undoes it. */
  private choices = 0;

  init(): void {
    const accountId = this.accountId();
    const choices = this.choices;
    this.languageState.set(normalize(readJsonLocalStorage<unknown>(this.storageKey(), null)).language);

    this.prefsApi.get<ExplainerPrefsValue>(PREFS_KEY).subscribe({
      next: (resp) => {
        if (!resp.value || accountId !== this.accountId() || choices !== this.choices) return;
        this.apply(normalize(resp.value));
      },
      error: () => {
        // Offline / unauthenticated: keep the locally cached choice
      },
    });
  }

  setLanguage(language: ExplainerLanguage): void {
    this.choices++;
    const value = normalize({ language });
    this.apply(value);
    this.prefsApi.put(PREFS_KEY, value).subscribe({ error: () => undefined });
  }

  private apply(value: ExplainerPrefsValue): void {
    this.languageState.set(value.language);
    writeJsonLocalStorage(this.storageKey(), value);
  }

  private storageKey(): string {
    return accountStorageKey(STORAGE_KEY, this.accountId());
  }
}
