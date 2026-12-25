import { Component, ElementRef, HostListener, computed, effect, inject, input, output, untracked, viewChild } from '@angular/core';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { ThemeService } from '../../../core/services/theme.service';
import { PatternSummary } from '../models/dsa.models';
import { DsaExplainerPreferencesService, ExplainerLanguage } from '../services/dsa-explainer-preferences.service';

/** Sent by public/dsa/pattern/_shared/explainer.js: Escape was pressed, or a language was chosen. */
const CLOSE_MESSAGE = 'dsa-explainer:close';
const LANGUAGE_MESSAGE = /^dsa-explainer:lang:(en|hi)$/;

/**
 * Full-screen host for a pattern's self-contained lesson page
 * (public/dsa/pattern/<NN>-<slug>/index.html, see the README there). Open for as long as it is rendered.
 */
@Component({
  selector: 'app-dsa-pattern-explainer',
  standalone: true,
  template: `
    <dialog #dialog class="explainer" [attr.aria-label]="pattern().name + ' explained'" (close)="closed.emit()">
      <iframe #frame [src]="src()" [title]="pattern().name + ' explained'" (load)="onLoad()"></iframe>
      <button type="button" class="btn-secondary" aria-label="Close" data-testid="dsa-explainer-close" (click)="close()">✕</button>
    </dialog>
  `,
  styles: `
    .explainer {
      width: 100vw;
      height: 100vh;
      height: 100dvh;
      max-width: none;
      max-height: none;
      margin: 0;
      border: 0;
      background: var(--page-bg);
      overflow: hidden;
      padding: env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left);
    }
    iframe {
      display: block;
      width: 100%;
      height: 100%;
      border: 0;
    }
    button {
      position: absolute;
      top: calc(env(safe-area-inset-top) + 10px);
      right: calc(env(safe-area-inset-right) + 10px);
      width: 36px;
      min-height: 36px;
      padding: 0;
    }
  `,
})
export class PatternExplainerComponent {
  private readonly themeService = inject(ThemeService);
  private readonly preferences = inject(DsaExplainerPreferencesService);
  private readonly sanitizer = inject(DomSanitizer);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  private readonly frame = viewChild.required<ElementRef<HTMLIFrameElement>>('frame');

  readonly pattern = input.required<Pick<PatternSummary, 'number' | 'slug' | 'name'>>();
  readonly closed = output<void>();

  protected readonly src = computed<SafeResourceUrl>(() => {
    const { number, slug } = this.pattern();
    const folder = `${String(number).padStart(2, '0')}-${encodeURIComponent(slug)}`;
    // Only the starting values: later changes are applied in place, because a new src would restart the lesson.
    const query = untracked(() => `theme=${this.themeService.resolved()}&lang=${this.preferences.language()}`);
    return this.sanitizer.bypassSecurityTrustResourceUrl(`/dsa/pattern/${folder}/index.html?${query}`);
  });

  constructor() {
    effect(() => {
      const dialog = this.dialog().nativeElement;
      if (!dialog.open) dialog.showModal();
    });
    effect(() => this.applyTheme(this.themeService.resolved()));
  }

  @HostListener('window:message', ['$event'])
  onMessage(event: MessageEvent): void {
    if (event.source !== this.frame().nativeElement.contentWindow) return;
    if (event.data === CLOSE_MESSAGE) this.close();
    const language = LANGUAGE_MESSAGE.exec(String(event.data))?.[1];
    if (language) this.preferences.setLanguage(language as ExplainerLanguage);
  }

  protected onLoad(): void {
    this.applyTheme(this.themeService.resolved());
    this.frame().nativeElement.contentWindow?.focus();
  }

  protected close(): void {
    this.dialog().nativeElement.close();
  }

  /** The page is same-origin and restyles itself from this attribute, so a theme switch keeps its state. */
  private applyTheme(theme: 'light' | 'dark'): void {
    this.frame().nativeElement.contentDocument?.documentElement.setAttribute('data-theme', theme);
  }
}
