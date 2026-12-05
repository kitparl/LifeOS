import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { FilesService } from '../files/services/files.service';
import { ListPaginatorComponent } from '../../shared/pagination/list-paginator.component';
import {
  WISHLIST_STATUS_FILTERS,
  WishlistListItem,
  WishlistStatusFilter,
  wishlistStatusAccent,
  wishlistStatusBadge,
} from './models/wishlist.models';
import { WishlistService } from './services/wishlist.service';

@Component({
  selector: 'app-wishlist-list',
  standalone: true,
  imports: [ReactiveFormsModule, RouterLink, DatePipe, ListPaginatorComponent],
  template: `
    <div class="space-y-3">
      <form class="flex flex-wrap items-center justify-between gap-2 text-sm" [formGroup]="filters">
        <div class="flex flex-wrap items-center gap-2">
          <div class="flex flex-wrap gap-1">
            @for (s of statusFilters; track s.value) {
              <button
                type="button"
                class="text-xs"
                [class.btn-primary]="isStatusSelected(s.value)"
                [class.btn-secondary]="!isStatusSelected(s.value)"
                (click)="setStatus(s.value)"
              >
                {{ s.label }}
              </button>
            }
          </div>
          <input type="number" aria-label="Target year" placeholder="Target year" min="1900" max="9999"
                 class="input-field !w-28" formControlName="targetYear" (change)="applyFilters()" />
          <select class="input-field !w-auto" formControlName="category" (change)="applyFilters()">
            <option value="">All categories</option>
            @for (c of categories(); track c) {
              <option [value]="c">{{ c }}</option>
            }
          </select>
        </div>
        <a routerLink="/wishlist/new" class="btn-primary text-xs no-underline">New Item</a>
      </form>

      @if (loading) {
        <p class="text-sm" style="color: var(--text-muted)">Loading…</p>
      } @else if (total === 0) {
        <div class="panel">
          <p class="text-sm" style="color: var(--text-muted)">
            {{ emptyMessage }}
          </p>
          <a routerLink="/wishlist/new" class="btn-primary mt-2 inline-block text-xs no-underline">Add dream</a>
        </div>
      } @else {
        <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          @for (item of items; track item.id) {
            <div
              class="panel text-sm space-y-2 border-l-4 cursor-pointer"
              role="link"
              tabindex="0"
              [style.border-left-color]="statusAccent(item.status)"
              [style.background]="cardBackground(item.status)"
              (click)="open(item.id)"
              (keydown.enter)="open(item.id)"
            >
              @if (covers[item.id]; as cover) {
                <img [src]="cover" [alt]="item.title" class="h-32 w-full object-cover border border-[var(--xp-border)]" />
              }
              <div class="flex flex-wrap items-start justify-between gap-2">
                <a
                  [routerLink]="['/wishlist', item.id]"
                  class="font-medium text-[var(--xp-blue)] underline"
                  (click)="$event.stopPropagation()"
                >
                  {{ item.title }}
                </a>
                <div class="flex items-center gap-2">
                  <span [class]="statusBadge(item.status)">{{ statusLabel(item.status) }}</span>
                  <a
                    [routerLink]="['/wishlist', item.id, 'edit']"
                    class="text-xs underline"
                    (click)="$event.stopPropagation()"
                    (keydown.enter)="$event.stopPropagation()"
                  >Edit</a>
                </div>
              </div>
              <p class="text-xs capitalize" style="color: var(--text-muted)">
                {{ item.category }} · {{ priorityLabel(item.priority) }}
              </p>
              @if (item.target_year) {
                <p class="text-xs">Target: {{ item.target_year }}</p>
              }
              @if (item.achieved_date) {
                <p class="text-xs" style="color: var(--text-muted)">Achieved {{ item.achieved_date | date: 'mediumDate' }}</p>
              }
            </div>
          }
        </div>
        <app-list-paginator
          [total]="total"
          [pageSize]="pageSize"
          [currentPage]="currentPage"
          (pageChange)="setPage($event)"
        />
      }
    </div>
  `,
})
export class WishlistListComponent implements OnInit {
  private readonly wishlistService = inject(WishlistService);
  private readonly fb = inject(FormBuilder);
  private readonly router = inject(Router);
  private readonly filesService = inject(FilesService);

  readonly categories = signal<string[]>([]);
  readonly statusFilters = WISHLIST_STATUS_FILTERS;
  items: WishlistListItem[] = [];
  /** Browser-loadable cover URL per item id (private files get a short-lived token). */
  covers: Record<string, string> = {};
  total = 0;
  loading = false;
  currentPage = 1;
  readonly pageSize = 25;
  filters = this.fb.nonNullable.group({
    status: '' as WishlistStatusFilter,
    category: '',
    targetYear: this.fb.control<number | null>(null),
  });

  ngOnInit(): void {
    this.wishlistService.listCategories().subscribe({ next: (c) => this.categories.set(c) });
    this.load();
  }

  get emptyMessage(): string {
    const status = this.filters.getRawValue().status;
    if (status === 'incomplete') return 'No incomplete wishlist items.';
    if (status === 'completed') return 'No completed items yet.';
    if (status === 'delayed') return 'No delayed items.';
    if (status === 'in_progress') return 'No items in progress.';
    return 'Your bucket list is empty.';
  }

  statusLabel(status: string): string {
    if (status === 'in_progress') return 'In progress';
    return status.replace('_', ' ');
  }

  statusBadge(status: string): string {
    return wishlistStatusBadge(status);
  }

  statusAccent(status: string): string {
    return wishlistStatusAccent(status);
  }

  cardBackground(status: string): string {
    switch (status) {
      case 'completed':
        return 'color-mix(in srgb, var(--success-soft) 70%, var(--surface))';
      case 'delayed':
        return 'color-mix(in srgb, var(--warning-soft) 70%, var(--surface))';
      case 'in_progress':
        return 'color-mix(in srgb, var(--info-soft) 70%, var(--surface))';
      default:
        return 'var(--surface)';
    }
  }

  priorityLabel(priority: string): string {
    return priority.charAt(0).toUpperCase() + priority.slice(1);
  }

  open(id: string): void {
    this.router.navigate(['/wishlist', id]);
  }

  isStatusSelected(status: WishlistStatusFilter): boolean {
    return this.filters.getRawValue().status === status;
  }

  setStatus(status: WishlistStatusFilter): void {
    this.filters.patchValue({ status });
    this.applyFilters();
  }

  applyFilters(): void {
    this.currentPage = 1;
    this.load();
  }

  load(): void {
    this.loading = true;
    const { category, status, targetYear } = this.filters.getRawValue();
    const offset = (this.currentPage - 1) * this.pageSize;
    this.wishlistService
      .list({
        category: category || undefined,
        status: status || undefined,
        targetYear: targetYear !== null && targetYear >= 1900 && targetYear <= 9999 ? targetYear : undefined,
        limit: this.pageSize,
        offset,
      })
      .subscribe({
        next: (result) => {
          this.items = result.items;
          this.resolveCovers(result.items);
          this.total = result.total;
          this.clampPage();
          this.loading = false;
        },
        error: () => (this.loading = false),
      });
  }

  private resolveCovers(items: WishlistListItem[]): void {
    this.covers = {};
    for (const item of items) {
      if (!item.image_url) continue;
      this.filesService.displayUrl(item.image_url).subscribe((src) => (this.covers = { ...this.covers, [item.id]: src }));
    }
  }

  setPage(page: number): void {
    this.currentPage = page;
    this.load();
  }

  private clampPage(): void {
    const totalPages = Math.max(1, Math.ceil(this.total / this.pageSize));
    if (this.currentPage > totalPages) {
      this.currentPage = totalPages;
      this.load();
    }
  }
}
