import { DatePipe } from '@angular/common';
import { Component, HostListener, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { LucideDynamicIcon } from '@lucide/angular';
import { DsaStateComponent } from '../components/dsa-state.component';
import { PatternExplainerComponent } from '../components/pattern-explainer.component';
import { PatternSummary } from '../models/dsa.models';
import { LESSONS_INDEX_PAGE } from '../models/explainer-pages';
import { DsaExplainerPreferencesService } from '../services/dsa-explainer-preferences.service';
import { DsaOfflineService, LESSONS_ZIP_URL } from '../services/dsa-offline.service';
import { DsaService } from '../services/dsa.service';

interface PhaseGroup {
  phase: number;
  patterns: PatternSummary[];
}

@Component({
  selector: 'app-dsa-overview-page',
  standalone: true,
  imports: [DatePipe, RouterLink, LucideDynamicIcon, DsaStateComponent, PatternExplainerComponent],
  template: `
    <div class="mx-auto max-w-6xl space-y-6">
      <header class="space-y-1">
        <div class="flex items-start justify-between gap-3">
          <h1 class="text-xl font-semibold">DSA Practice</h1>
          <div class="flex shrink-0 gap-2">
            <div class="relative">
              <button type="button" class="btn-secondary !min-h-8 !px-3 text-xs" data-testid="dsa-overview-download-button"
                aria-haspopup="menu" [attr.aria-expanded]="downloadOpen()" (click)="toggleDownload($event)">
                <svg class="h-3.5 w-3.5" lucideIcon="download" aria-hidden="true"></svg>
                Download
              </button>
              @if (downloadOpen()) {
                <div class="menu absolute right-0 top-full z-20 mt-1 w-72" role="menu" (click)="$event.stopPropagation()">
                  <button type="button" class="menu-item !flex-col !items-start !gap-0.5 disabled:cursor-default disabled:opacity-60"
                    role="menuitem" data-testid="dsa-overview-save-offline" [disabled]="!canSave()" (click)="offline.save()">
                    @switch (offline.status()) {
                      @case ('saving') {
                        <span>Saving {{ offline.progress().done }} / {{ offline.progress().total }}…</span>
                        <span class="text-xs" style="color: var(--text-muted)">Keep LifeOS open until it finishes</span>
                      }
                      @case ('saved') {
                        <span>Update offline copy</span>
                        <span class="text-xs" style="color: var(--text-muted)">Saved {{ offline.savedAt() | date: 'd MMM, h:mm a' }} · read it in LifeOS without internet</span>
                      }
                      @case ('error') {
                        <span>Retry saving for offline</span>
                        <span class="text-xs" style="color: var(--danger)">Some files could not be saved</span>
                      }
                      @case ('unsupported') {
                        <span>Save for offline</span>
                        <span class="text-xs" style="color: var(--text-muted)">Reload LifeOS once, then try again</span>
                      }
                      @default {
                        <span>Save for offline</span>
                        <span class="text-xs" style="color: var(--text-muted)">Read every lesson in LifeOS without internet</span>
                      }
                    }
                  </button>
                  <a class="menu-item !flex-col !items-start !gap-0.5" role="menuitem" data-testid="dsa-overview-download-zip"
                    [href]="zipUrl" download (click)="downloadOpen.set(false)">
                    <span>Download .zip</span>
                    <span class="text-xs" style="color: var(--text-muted)">All lessons as files: unzip, then open index.html</span>
                  </a>
                </div>
              }
            </div>
            <button type="button" class="btn-secondary !min-h-8 !px-3 text-xs" data-testid="dsa-overview-lessons-button"
              aria-haspopup="dialog" (click)="openLessons()">
              <svg class="h-3.5 w-3.5" lucideIcon="graduation-cap" aria-hidden="true"></svg>
              Lessons
            </button>
          </div>
        </div>
        <p class="text-sm" style="color: var(--text-muted)">
          29 coding-interview patterns. Pick a pattern, solve its problems, and track your progress.
        </p>
        @if (totals(); as t) {
          <p class="text-xs" style="color: var(--text-muted)" data-testid="dsa-overview-totals">
            {{ t.solved }} solved · {{ t.attempted }} attempted · {{ t.total }} available
          </p>
        }
      </header>

      @if (lessonsOpen()) {
        <app-dsa-pattern-explainer [page]="lessonsPage" name="DSA lessons" (closed)="lessonsOpen.set(false)" />
      }

      @if (loading()) {
        <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          @for (i of skeletons; track i) {
            <div class="panel skeleton h-28"></div>
          }
        </div>
      } @else if (error()) {
        <app-dsa-state title="We couldn't load the patterns." [retryable]="true" (retry)="load()" />
      } @else {
        @for (group of phases(); track group.phase) {
          <section class="space-y-2" [attr.aria-label]="'Phase ' + group.phase">
            <h2 class="section-heading">Phase {{ group.phase }}</h2>
            <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              @for (p of group.patterns; track p.slug) {
                <a
                  class="panel flex flex-col gap-2 no-underline transition-colors hover:border-[var(--primary)]"
                  style="color: inherit"
                  [routerLink]="['patterns', p.slug]"
                  [attr.data-testid]="'dsa-overview-pattern-' + p.slug"
                >
                  <div class="flex items-baseline justify-between gap-2">
                    <span class="font-medium">{{ p.number }}. {{ p.name }}</span>
                    <span class="shrink-0 text-xs" style="color: var(--text-muted)">{{ p.solved }}/{{ p.total }}</span>
                  </div>
                  <p class="line-clamp-2 text-xs" style="color: var(--text-muted)">{{ p.description }}</p>
                  <div class="progress-bar mt-auto" role="progressbar" [attr.aria-valuenow]="p.solved" [attr.aria-valuemax]="p.total">
                    <div class="progress-bar__fill" [style.width.%]="percent(p)"></div>
                  </div>
                  @if (p.total === 0) {
                    <span class="text-xs" style="color: var(--text-faint)">Problems coming soon</span>
                  } @else if (p.attempted > 0) {
                    <span class="text-xs" style="color: var(--text-muted)">{{ p.attempted }} in progress</span>
                  }
                </a>
              }
            </div>
          </section>
        }
      }
    </div>
  `,
})
export class DsaOverviewPageComponent implements OnInit {
  private readonly dsa = inject(DsaService);
  private readonly explainerPreferences = inject(DsaExplainerPreferencesService);
  protected readonly offline = inject(DsaOfflineService);

  readonly skeletons = [1, 2, 3, 4, 5, 6];
  readonly patterns = signal<PatternSummary[]>([]);
  readonly loading = signal(true);
  readonly error = signal(false);
  readonly lessonsOpen = signal(false);
  readonly lessonsPage = LESSONS_INDEX_PAGE;
  readonly zipUrl = LESSONS_ZIP_URL;
  readonly downloadOpen = signal(false);
  readonly canSave = computed(() => !['saving', 'unsupported'].includes(this.offline.status()));

  /** Patterns grouped into study phases (the API's `week` field is the phase number). */
  readonly phases = computed<PhaseGroup[]>(() => {
    const byPhase = new Map<number, PatternSummary[]>();
    for (const p of this.patterns()) {
      byPhase.set(p.week, [...(byPhase.get(p.week) ?? []), p]);
    }
    return [...byPhase.entries()].sort(([a], [b]) => a - b).map(([phase, patterns]) => ({ phase, patterns }));
  });

  readonly totals = computed(() => {
    const list = this.patterns();
    if (list.length === 0) return null;
    return list.reduce(
      (acc, p) => ({ solved: acc.solved + p.solved, attempted: acc.attempted + p.attempted, total: acc.total + p.total }),
      { solved: 0, attempted: 0, total: 0 },
    );
  });

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.error.set(false);
    this.dsa.patterns().subscribe({
      next: (list) => {
        this.patterns.set(list);
        this.loading.set(false);
      },
      error: () => {
        this.error.set(true);
        this.loading.set(false);
      },
    });
  }

  /** Loads the lesson language only when needed, so that the overview itself makes no extra request. */
  openLessons(): void {
    this.explainerPreferences.init();
    this.lessonsOpen.set(true);
  }

  /** The saved state is checked on every open: the cache can be cleared while the page stays open. */
  toggleDownload(event: Event): void {
    event.stopPropagation();
    const open = !this.downloadOpen();
    this.downloadOpen.set(open);
    if (open) void this.offline.init();
  }

  @HostListener('document:click')
  @HostListener('document:keydown.escape')
  closeDownload(): void {
    this.downloadOpen.set(false);
  }

  percent(p: PatternSummary): number {
    return p.total === 0 ? 0 : Math.round((p.solved / p.total) * 100);
  }
}
