import { Component, OnInit, effect, inject, untracked } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { AuthService } from './core/services/auth.service';
import { EditorPreferencesService } from './core/services/editor-preferences.service';
import { CurrencyPreferencesService } from './core/services/currency-preferences.service';
import { HomePreferencesService } from './core/services/home-preferences.service';
import { NavPreferencesService } from './core/services/nav-preferences.service';
import { NewsPreferencesService } from './core/services/news-preferences.service';
import { PwaService } from './core/services/pwa.service';
import { ThemeService } from './core/services/theme.service';
import { STORAGE_ACCOUNT_ID } from './core/services/preferences-sync';
import { SyncService } from './sync/sync.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet],
  template: '<router-outlet />',
  styles: [
    `
      :host {
        display: block;
        height: 100dvh;
        overflow: hidden;
      }
    `,
  ],
})
export class AppComponent implements OnInit {
  private readonly sync = inject(SyncService);
  private readonly theme = inject(ThemeService);
  private readonly pwa = inject(PwaService);
  private readonly navPrefs = inject(NavPreferencesService);
  private readonly editorPrefs = inject(EditorPreferencesService);
  private readonly currencyPrefs = inject(CurrencyPreferencesService);
  private readonly homePrefs = inject(HomePreferencesService);
  private readonly newsPrefs = inject(NewsPreferencesService);
  private readonly auth = inject(AuthService);
  private readonly storageAccount = inject(STORAGE_ACCOUNT_ID);

  constructor() {
    effect(() => {
      const user = this.auth.user();
      this.theme.setTimezone(user?.timezone);
    });
    effect(() => {
      this.storageAccount();
      untracked(() => {
        this.navPrefs.init();
        this.editorPrefs.init();
        this.currencyPrefs.init();
        this.homePrefs.init();
        this.newsPrefs.init();
      });
    });
  }

  ngOnInit(): void {
    this.theme.init();
    this.pwa.init();
    void this.sync.init();
  }
}
