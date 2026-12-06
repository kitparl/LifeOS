import {
  Component,
  ElementRef,
  Injector,
  OnInit,
  afterNextRender,
  inject,
  signal,
  viewChildren,
} from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { DateChipsComponent } from '../../shared/date-chips/date-chips.component';
import { TypeSelectComponent } from '../../shared/type-select/type-select.component';
import { HabitListItem } from '../habits/models/habit.models';
import { HabitsService } from '../habits/services/habits.service';
import {
  ROUTINE_AREAS,
  ROUTINE_CATEGORIES,
  RoutineArea,
  WEEKDAYS,
  defaultCategoryForArea,
} from './models/routine.models';
import { readRoutineBlocks } from './routine-block-import';
import { RoutinesService } from './services/routines.service';
import { utcIsoDate } from '../../core/utils/date';
import { DateInputComponent } from '../../shared/date-input/date-input.component';

@Component({
  selector: 'app-routine-form',
  standalone: true,
  imports: [DateInputComponent, ReactiveFormsModule, RouterLink, DateChipsComponent, TypeSelectComponent],
  template: `
    @if (loading) {
      <p class="text-sm" role="status">Loading routine…</p>
    } @else if (loadError) {
      <p class="mb-2 text-sm" role="alert" style="color: var(--danger)">Could not load this routine.</p>
      <a routerLink="/routines" class="btn-secondary no-underline">Back to routines</a>
    } @else {
      <form class="max-w-2xl space-y-3" [formGroup]="form" (ngSubmit)="submit()">
        <div class="panel !p-0 overflow-hidden">
          <div class="title-bar justify-between rounded-none border-x-0 border-t-0">
            <span>{{ isEdit ? 'Edit Routine' : 'New Routine' }} — Details</span>
            <button type="button" class="text-xs underline" (click)="blocksHeading.focus()">
              Time blocks ({{ blocks.length }})
            </button>
          </div>
          <div class="space-y-4 p-4 text-sm">
            <div>
              <label class="mb-1 block">Name</label>
              <input class="input-field" formControlName="name" placeholder="Weekday Focus" />
            </div>

            <div>
              <label class="mb-1 block">Description</label>
              <textarea
                class="input-field min-h-[60px]"
                formControlName="description"
                placeholder="Protect time for DSA, gym, learning…"
              ></textarea>
            </div>

            <div>
              <label class="mb-1 block">Timezone</label>
              <input class="input-field" formControlName="timezone" placeholder="Asia/Kolkata" />
            </div>

            <div class="grid gap-3 sm:grid-cols-2">
              <div>
                <label class="mb-1 block">Period start</label>
                <app-date-input formControlName="start_date" ariaLabel="Period start" />
              </div>
              <div>
                <label class="mb-1 block">Period end (optional)</label>
                <app-date-input formControlName="end_date" ariaLabel="Period end" />
              </div>
            </div>

            <div>
              <label class="mb-1 block">Skip days</label>
              <p class="mb-1 text-xs" style="color: var(--text-muted)">
                Exclude specific dates even if that weekday is normally active.
              </p>
              <app-date-chips formControlName="skip_dates" />
            </div>

            <div>
              <label class="mb-1 block">Active days</label>
              <div class="flex flex-wrap gap-2">
                @for (d of weekdays; track d.value) {
                  <label class="flex items-center gap-1 text-xs border border-[var(--xp-border)] px-2 py-1">
                    <input
                      type="checkbox"
                      [checked]="isDaySelected(d.value)"
                      (change)="toggleDay(d.value, $event)"
                    />
                    {{ d.short }}
                  </label>
                }
              </div>
            </div>

            @if (isEdit) {
              <label class="flex items-center gap-2">
                <input type="checkbox" formControlName="is_active" />
                Active (show on Calendar)
              </label>
            }
          </div>
        </div>

        <div class="panel !p-0">
          <h2 #blocksHeading tabindex="-1" class="title-bar rounded-none border-x-0 border-t-0">Time blocks</h2>
          <div class="space-y-3 p-4 text-sm">
            <div class="flex justify-end">
              <button type="button" class="btn-secondary text-xs" (click)="addBlock()">+ Block</button>
            </div>

            <details class="rounded border border-[var(--xp-border)] p-3">
              <summary class="cursor-pointer font-medium">Import CSV or Excel</summary>
              <div class="mt-2 space-y-2 text-xs">
                <p>
                  Use one row per block with <code>title</code>, <code>start_time</code>, and <code>end_time</code>.
                  <code>area</code>, <code>category</code>, and <code>notes</code> are optional.
                </p>
                <p>Use times like 09:30. For .xlsx files, put the blocks on the first worksheet.</p>
                <p>An earlier end time means the block ends the next day.</p>
                <div class="flex flex-wrap gap-3">
                  <a class="underline" href="routine-blocks-template.csv" download>Download CSV template</a>
                  <a class="underline" href="routine-blocks-template.xlsx" download>Download Excel template</a>
                </div>
                <label class="block" for="routine-block-file">Spreadsheet (.csv or .xlsx, up to 5 MB)</label>
                <input
                  id="routine-block-file"
                  class="input-field"
                  type="file"
                  accept=".csv,.xlsx"
                  [disabled]="importing || saving"
                  (change)="importBlocks($event)"
                />
              </div>
            </details>
            @if (importing) {
              <p class="text-xs" role="status">Reading time blocks…</p>
            } @else if (importError) {
              <p class="text-xs" role="alert" style="color: var(--danger)">{{ importError }}</p>
            } @else if (importMessage) {
              <p class="text-xs" role="status">{{ importMessage }}</p>
            }

            <div class="space-y-3" formArrayName="blocks">
              @for (ctrl of blocks.controls; track ctrl; let i = $index) {
                <div class="border border-[var(--xp-border)] p-3 space-y-2" [formGroupName]="i">
                  <div class="flex items-center justify-between gap-2">
                    <span class="text-xs" style="color: var(--text-muted)">Block {{ i + 1 }}</span>
                    <button
                      type="button"
                      class="text-xs text-red-700 underline"
                      (click)="removeBlock(i)"
                      [disabled]="blocks.length <= 1"
                    >
                      Remove
                    </button>
                  </div>
                  <div>
                    <label class="mb-1 block text-xs" [attr.for]="'routine-block-title-' + i">Title</label>
                    <input
                      #blockTitle
                      [id]="'routine-block-title-' + i"
                      class="input-field"
                      formControlName="title"
                      placeholder="DSA practice"
                    />
                  </div>
                  <div class="grid grid-cols-2 gap-2">
                    <div>
                      <label class="mb-1 block text-xs">Start</label>
                      <app-date-input mode="time" formControlName="start_time" ariaLabel="Start time" />
                    </div>
                    <div>
                      <label class="mb-1 block text-xs">End</label>
                      <app-date-input mode="time" formControlName="end_time" ariaLabel="End time" />
                      @if (ctrl.controls.end_time.value && ctrl.controls.end_time.value < ctrl.controls.start_time.value) {
                        <p class="mt-1 text-xs" style="color: var(--text-muted)">Ends next day</p>
                      }
                    </div>
                  </div>
                  <div class="grid grid-cols-2 gap-2">
                    <div>
                      <label class="mb-1 block text-xs">Area</label>
                      <app-type-select
                        formControlName="area"
                        placeholder="Select or create area…"
                        [options]="areaOptions()"
                        (created)="onAreaCreated($event)"
                      />
                    </div>
                    <div>
                      <label class="mb-1 block text-xs">Calendar category</label>
                      <app-type-select
                        formControlName="category"
                        placeholder="Select or create category…"
                        [options]="categoryOptions()"
                        (created)="onCategoryCreated($event)"
                      />
                    </div>
                  </div>
                  <div>
                    <label class="mb-1 block text-xs">Notes</label>
                    <input class="input-field" formControlName="notes" placeholder="Optional" />
                  </div>
                  <div class="space-y-2 rounded border border-[var(--xp-border)] p-2.5" style="background: var(--surface-2, var(--surface))">
                    <label class="block text-xs font-medium">Block source</label>
                    <div class="grid gap-2 sm:grid-cols-2">
                      <label
                        class="flex cursor-pointer items-start gap-2 rounded border px-2.5 py-2 text-xs"
                        [style.border-color]="linkModeAt(i) === 'custom' ? 'var(--info)' : 'var(--xp-border)'"
                        [style.background]="linkModeAt(i) === 'custom' ? 'var(--info-soft)' : 'transparent'"
                      >
                        <input
                          type="radio"
                          class="mt-0.5"
                          [name]="'linkMode-' + i"
                          [checked]="linkModeAt(i) === 'custom'"
                          (change)="setLinkMode(i, 'custom')"
                        />
                        <span>
                          <span class="block font-medium">Custom item</span>
                          <span style="color: var(--text-muted)">Use this block’s title as-is</span>
                        </span>
                      </label>
                      <label
                        class="flex cursor-pointer items-start gap-2 rounded border px-2.5 py-2 text-xs"
                        [style.border-color]="linkModeAt(i) === 'habits' ? 'var(--info)' : 'var(--xp-border)'"
                        [style.background]="linkModeAt(i) === 'habits' ? 'var(--info-soft)' : 'transparent'"
                      >
                        <input
                          type="radio"
                          class="mt-0.5"
                          [name]="'linkMode-' + i"
                          [checked]="linkModeAt(i) === 'habits'"
                          (change)="setLinkMode(i, 'habits')"
                        />
                        <span>
                          <span class="block font-medium">Link habits</span>
                          <span style="color: var(--text-muted)">Track against existing habits</span>
                        </span>
                      </label>
                    </div>

                    @if (linkModeAt(i) === 'habits') {
                      @if (availableHabits.length === 0) {
                        <p class="text-xs" style="color: var(--text-muted)">
                          No active habits yet.
                          <a routerLink="/habits/new" class="underline" style="color: var(--xp-blue)">Create a habit</a>
                          first, then come back.
                        </p>
                      } @else {
                        <div class="flex flex-wrap gap-1.5">
                          @for (h of availableHabits; track h.id) {
                            <label
                              class="flex cursor-pointer items-center gap-1.5 rounded border px-2 py-1 text-xs"
                              [style.border-color]="isHabitSelected(i, h.id) ? 'var(--info)' : 'var(--xp-border)'"
                              [style.background]="isHabitSelected(i, h.id) ? 'var(--info-soft)' : 'transparent'"
                            >
                              <input
                                type="checkbox"
                                [checked]="isHabitSelected(i, h.id)"
                                (change)="toggleHabit(i, h.id, $event)"
                              />
                              {{ h.name }}
                            </label>
                          }
                        </div>
                        <p class="text-[10px]" style="color: var(--text-muted)">
                          Pick one or more habits this time block represents.
                        </p>
                      }
                    }
                  </div>
                </div>
              }
            </div>

            @if (error) {
              <p class="text-xs" role="alert" style="color: var(--danger)">{{ error }}</p>
            }
            <div class="flex gap-2">
              <button type="submit" class="btn-primary" [disabled]="form.invalid || saving || importing || !hasDays()">
                {{ saving ? 'Saving…' : 'Save' }}
              </button>
              <a routerLink="/routines" class="btn-secondary no-underline">Cancel</a>
            </div>
          </div>
        </div>
      </form>
    }
  `,
})
export class RoutineFormComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly routinesService = inject(RoutinesService);
  private readonly habitsService = inject(HabitsService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly injector = inject(Injector);
  private readonly blockTitles = viewChildren<ElementRef<HTMLInputElement>>('blockTitle');
  private readonly initialBlock = this.newBlockGroup();

  weekdays = WEEKDAYS;
  areaOptions = signal<string[]>(ROUTINE_AREAS.map((a) => a.value));
  categoryOptions = signal<string[]>(ROUTINE_CATEGORIES.map((c) => c.value));
  availableHabits: HabitListItem[] = [];
  readonly routineId = this.route.snapshot.paramMap.get('id');
  readonly isEdit = this.routineId !== null;
  loading = this.isEdit;
  loadError = false;
  saving = false;
  error = '';
  importing = false;
  importError = '';
  importMessage = '';
  selectedDays = new Set<number>([0, 1, 2, 3, 4]);

  form = this.fb.nonNullable.group({
    name: ['Weekday Focus', Validators.required],
    description: [''],
    timezone: ['Asia/Kolkata', Validators.required],
    start_date: [utcIsoDate(), Validators.required],
    end_date: [''],
    skip_dates: [[] as string[]],
    is_active: [true],
    blocks: this.fb.array([this.initialBlock]),
  });

  get blocks() {
    return this.form.controls.blocks;
  }

  ngOnInit(): void {
    this.habitsService.list({ activeOnly: true, limit: 100 }).subscribe({
      next: (result) => (this.availableHabits = result.items),
    });
    this.routinesService.listAreas().subscribe({ next: (a) => this.areaOptions.set(a) });
    this.routinesService.listCategories().subscribe({ next: (c) => this.categoryOptions.set(c) });
    if (this.routineId) {
      this.routinesService.get(this.routineId).subscribe({
        next: (r) => {
          this.selectedDays = new Set(r.days_of_week);
          this.form.patchValue({
            name: r.name,
            description: r.description ?? '',
            timezone: r.timezone,
            start_date: r.start_date ? r.start_date.slice(0, 10) : '',
            end_date: r.end_date ? r.end_date.slice(0, 10) : '',
            skip_dates: r.skip_dates ?? [],
            is_active: r.is_active,
          });
          if (r.blocks.length > 0) {
            const blockGroups = r.blocks.map((b) =>
              this.newBlockGroup(
                b.title,
                b.start_time.slice(0, 5),
                b.end_time.slice(0, 5),
                b.area,
                b.category,
                b.notes ?? '',
                b.habit_ids ?? b.habits?.map((h) => h.id) ?? [],
              ),
            );
            this.form.setControl('blocks', this.fb.array(blockGroups));
          }
          this.loading = false;
        },
        error: () => {
          this.loading = false;
          this.loadError = true;
        },
      });
    }
  }

  newBlockGroup(
    title = '',
    start = '09:00',
    end = '10:00',
    area: RoutineArea = 'other',
    category = defaultCategoryForArea(area),
    notes = '',
    habitIds: string[] = [],
  ) {
    return this.fb.nonNullable.group({
      title: [title, Validators.required],
      start_time: [start, Validators.required],
      end_time: [end, Validators.required],
      area: [area, Validators.required],
      category: [category, Validators.required],
      notes: [notes],
      habit_ids: [habitIds],
      link_mode: [habitIds.length > 0 ? ('habits' as const) : ('custom' as const)],
    });
  }

  onAreaCreated(name: string): void {
    this.areaOptions.update((list) => (list.includes(name) ? list : [...list, name].sort()));
    this.routinesService.createArea(name).subscribe({ next: (a) => this.areaOptions.set(a) });
  }

  onCategoryCreated(name: string): void {
    this.categoryOptions.update((list) => (list.includes(name) ? list : [...list, name].sort()));
    this.routinesService.createCategory(name).subscribe({ next: (c) => this.categoryOptions.set(c) });
  }

  habitIdsAt(index: number): string[] {
    return this.blocks.at(index).controls.habit_ids.value;
  }

  linkModeAt(index: number): 'custom' | 'habits' {
    return this.blocks.at(index).controls.link_mode.value;
  }

  setLinkMode(index: number, mode: 'custom' | 'habits'): void {
    const group = this.blocks.at(index);
    group.patchValue({
      link_mode: mode,
      habit_ids: mode === 'custom' ? [] : this.habitIdsAt(index),
    });
  }

  isHabitSelected(index: number, habitId: string): boolean {
    return this.habitIdsAt(index).includes(habitId);
  }

  toggleHabit(index: number, habitId: string, event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    const current = this.habitIdsAt(index);
    const next = checked
      ? [...current, habitId]
      : current.filter((id) => id !== habitId);
    this.blocks.at(index).patchValue({ habit_ids: next, link_mode: 'habits' });
  }

  addBlock(): void {
    this.blocks.push(this.newBlockGroup());
    afterNextRender(
      () => this.blockTitles().at(-1)?.nativeElement.focus(),
      { injector: this.injector },
    );
  }

  async importBlocks(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file || this.importing || this.saving) return;

    this.importing = true;
    this.importError = '';
    this.importMessage = '';
    try {
      const imported = await readRoutineBlocks(file);
      const groups = imported.map((block) =>
        this.newBlockGroup(
          block.title,
          block.start_time,
          block.end_time,
          block.area,
          block.category,
          block.notes ?? '',
        ),
      );
      for (const group of groups) this.blocks.push(group);
      if (this.blocks.at(0) === this.initialBlock &&
          this.initialBlock.pristine &&
          this.initialBlock.controls.link_mode.value === 'custom') {
        this.blocks.removeAt(0);
      }
      this.blocks.markAsDirty();
      const label = groups.length === 1 ? 'time block' : 'time blocks';
      this.importMessage = `Added ${groups.length} ${label} to the draft. Review the blocks and select Save.`;
    } catch (error) {
      this.importError = error instanceof Error ? error.message : 'Could not read this file.';
    } finally {
      this.importing = false;
    }
  }

  removeBlock(index: number): void {
    if (this.blocks.length <= 1) return;
    this.blocks.removeAt(index);
  }

  onAreaChange(index: number): void {
    const group = this.blocks.at(index);
    const area = group.get('area')?.value as RoutineArea;
    group.patchValue({ category: defaultCategoryForArea(area) });
  }

  isDaySelected(day: number): boolean {
    return this.selectedDays.has(day);
  }

  toggleDay(day: number, event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    if (checked) this.selectedDays.add(day);
    else this.selectedDays.delete(day);
  }

  hasDays(): boolean {
    return this.selectedDays.size > 0;
  }

  submit(): void {
    if (this.loading || this.loadError || this.saving || this.importing || this.form.invalid || !this.hasDays()) return;
    this.saving = true;
    this.error = '';
    const raw = this.form.getRawValue();
    const blocks = raw.blocks.map((b, i) => ({
      title: b.title,
      start_time: b.start_time.length === 5 ? `${b.start_time}:00` : b.start_time,
      end_time: b.end_time.length === 5 ? `${b.end_time}:00` : b.end_time,
      area: b.area,
      category: b.category,
      notes: b.notes || null,
      sort_order: i,
      habit_ids: b.link_mode === 'habits' ? b.habit_ids || [] : [],
    }));

    const payload = {
      name: raw.name,
      description: raw.description || null,
      days_of_week: [...this.selectedDays].sort((a, b) => a - b),
      timezone: raw.timezone,
      start_date: raw.start_date,
      end_date: raw.end_date || null,
      skip_dates: raw.skip_dates || [],
      blocks,
      ...(this.isEdit ? { is_active: raw.is_active } : {}),
    };

    const req =
      this.isEdit && this.routineId
        ? this.routinesService.update(this.routineId, payload)
        : this.routinesService.create(payload);

    req.subscribe({
      next: (routine) => this.router.navigate(['/routines', routine.id]),
      error: (err) => {
        const detail = err?.error?.detail;
        this.error =
          typeof detail === 'string'
            ? detail
            : Array.isArray(detail)
              ? detail.map((d: { msg?: string }) => d.msg).join(', ')
              : 'Failed to save routine';
        this.saving = false;
      },
    });
  }
}
