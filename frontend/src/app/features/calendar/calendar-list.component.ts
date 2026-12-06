import { A11yModule } from '@angular/cdk/a11y';
import {
  Component,
  DestroyRef,
  HostListener,
  ViewChild,
  signal,
  inject,
  OnInit,
  computed,
} from '@angular/core';
import { DatePipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { FullCalendarModule, FullCalendarComponent } from '@fullcalendar/angular';
import { CalendarOptions, EventInput, EventApi, DateSelectArg, DatesSetArg, EventClickArg, EventMountArg } from '@fullcalendar/core';
import dayGridPlugin from '@fullcalendar/daygrid';
import timeGridPlugin from '@fullcalendar/timegrid';
import listPlugin from '@fullcalendar/list';
import interactionPlugin from '@fullcalendar/interaction';
import { CategoryPickerComponent } from './category-picker.component';
import { CalendarEventModalComponent } from './calendar-event-modal.component';
import { CalendarRoutineDay, groupRoutineDays, isRoutineEvent, routineBlockTime, routineIdFromEvent } from './calendar-routine-days';
import { CalendarService } from './services/calendar.service';
import {
  CalendarEvent,
  EventCategory,
  EventCreate,
  EventKind,
  EventListItem,
  EventRecurrence,
  EVENT_CATEGORIES,
  EVENT_KINDS,
  EVENT_RECURRENCE,
  categoryColor,
  categoryLabel,
} from './models/calendar.models';
import { toDatetimeLocalValue } from '../../core/utils/date';
import { DateInputComponent } from '../../shared/date-input/date-input.component';
import { ModalComponent } from '../../shared/modal/modal.component';
import { Router, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';

interface QuickCreateState {
  startStr: string;
  endStr: string;
  allDay: boolean;
}

type CalendarRange = Pick<DatesSetArg, 'start' | 'end' | 'startStr' | 'endStr'>;

/** True when `id` is a recurring expansion — format `{uuid}:{YYYY-MM-DD}`. */
function isRecurringInstance(id: string): boolean {
  return /^[0-9a-f-]{36}:\d{4}-\d{2}-\d{2}$/i.test(id);
}

function baseEventId(id: string): string {
  return isRecurringInstance(id) ? id.slice(0, 36) : id;
}

@Component({
  selector: 'app-calendar-list',
  standalone: true,
  imports: [
    A11yModule,
    CategoryPickerComponent,
    DateInputComponent,
    FullCalendarModule,
    FormsModule,
    CalendarEventModalComponent,
    DatePipe,
    ModalComponent,
    RouterLink,
  ],
  template: `
    <!-- ====== Quick-Create Modal ====== -->
    @if (quickCreate()) {
      <div class="modal-backdrop" (click)="closeQuickCreate()">
        <div class="modal" (click)="$event.stopPropagation()" style="max-width: 440px; max-height: 90vh; overflow-y: auto">
          <div class="modal-header">
            <span>New Event</span>
            <button type="button" class="btn-ghost !px-2 text-xs" (click)="closeQuickCreate()">✕</button>
          </div>
          <form (ngSubmit)="submitQuickCreate()" #qcForm="ngForm">
            <div class="modal-body space-y-3">
              <div>
                <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Title *</label>
                <input
                  type="text"
                  class="input-field w-full"
                  [(ngModel)]="qcTitle"
                  name="title"
                  required
                  placeholder="Event title"
                  autofocus
                />
              </div>

              <div class="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="qcAllDay"
                  [(ngModel)]="qcAllDay"
                  name="allDay"
                  (ngModelChange)="onAllDayChange()"
                />
                <label for="qcAllDay" class="text-sm" style="color: var(--text)">All day</label>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Start</label>
                  <app-date-input
                    [mode]="qcAllDay ? 'date' : 'datetime'"
                    inputClass="input-field text-sm"
                    ariaLabel="Start"
                    [(ngModel)]="qcStart"
                    name="start"
                    [clearable]="false"
                    required
                  />
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">End</label>
                  <app-date-input
                    [mode]="qcAllDay ? 'date' : 'datetime'"
                    inputClass="input-field text-sm"
                    ariaLabel="End"
                    [(ngModel)]="qcEnd"
                    name="end"
                  />
                </div>
              </div>

              <div>
                <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Category</label>
                <app-category-picker
                  [categories]="categories()"
                  [value]="qcCategory"
                  (valueChange)="qcCategory = $event"
                />
              </div>

              @if (qcMore()) {
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Event type</label>
                  <select class="input-field w-full text-sm" [(ngModel)]="qcKind" name="event_kind" (ngModelChange)="onQcKindChange()">
                    @for (k of kinds; track k.value) {
                      <option [value]="k.value">{{ k.label }}</option>
                    }
                  </select>
                  @if (qcKind === 'birthday') {
                    <p class="text-xs mt-1" style="color: var(--text-muted)">Forces yearly repeat and all-day.</p>
                  }
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Repeat</label>
                  <select class="input-field w-full text-sm" [(ngModel)]="qcRecurrence" name="recurrence">
                    @for (r of recurrences; track r.value) {
                      <option [value]="r.value">{{ r.label }}</option>
                    }
                  </select>
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Location</label>
                  <input
                    type="text"
                    class="input-field w-full text-sm"
                    maxlength="200"
                    [(ngModel)]="qcLocation"
                    name="location"
                  />
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Description</label>
                  <textarea
                    class="input-field w-full text-sm min-h-[70px]"
                    [(ngModel)]="qcDescription"
                    name="description"
                  ></textarea>
                </div>
              }
            </div>
            <div class="modal-footer">
              <button type="button" class="btn-secondary text-xs" (click)="closeQuickCreate()">Cancel</button>
              <button type="button" class="btn-ghost text-xs" (click)="qcMore.set(!qcMore())">
                {{ qcMore() ? 'Fewer options' : 'More options' }}
              </button>
              <button type="submit" class="btn-primary text-xs" [disabled]="!qcTitle.trim() || saving()">
                {{ saving() ? 'Creating…' : 'Create' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    }

    <!-- ====== Inline Edit Modal ====== -->
    @if (editEvent()) {
      <div class="modal-backdrop" (click)="closeEdit()">
        <div class="modal" (click)="$event.stopPropagation()" style="max-width: 440px; max-height: 90vh; overflow-y: auto">
          <div class="modal-header">
            <span>Edit Event</span>
            <button type="button" class="btn-ghost !px-2 text-xs" (click)="closeEdit()">✕</button>
          </div>
          <form (ngSubmit)="submitEdit()" #editForm="ngForm">
            <div class="modal-body space-y-3">
              <div>
                <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Title *</label>
                <input
                  type="text"
                  class="input-field w-full"
                  [(ngModel)]="eTitle"
                  name="title"
                  required
                  autofocus
                />
              </div>

              <div class="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="eAllDay"
                  [(ngModel)]="eAllDay"
                  name="allDay"
                  (ngModelChange)="onEditAllDayChange()"
                />
                <label for="eAllDay" class="text-sm" style="color: var(--text)">All day</label>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Start</label>
                  <app-date-input
                    [mode]="eAllDay || eKind === 'birthday' ? 'date' : 'datetime'"
                    inputClass="input-field text-sm"
                    ariaLabel="Start"
                    [(ngModel)]="eStart"
                    name="start"
                    [clearable]="false"
                    required
                  />
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">End</label>
                  <app-date-input
                    [mode]="eAllDay || eKind === 'birthday' ? 'date' : 'datetime'"
                    inputClass="input-field text-sm"
                    ariaLabel="End"
                    [(ngModel)]="eEnd"
                    name="end"
                  />
                </div>
              </div>

              <div>
                <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Category</label>
                <app-category-picker
                  [categories]="categories()"
                  [value]="eCategory"
                  (valueChange)="eCategory = $event"
                />
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Event type</label>
                  <select class="input-field w-full text-sm" [(ngModel)]="eKind" name="event_kind" (ngModelChange)="onEditKindChange()">
                    @for (k of kinds; track k.value) {
                      <option [value]="k.value">{{ k.label }}</option>
                    }
                  </select>
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Repeat</label>
                  <select class="input-field w-full text-sm" [(ngModel)]="eRecurrence" name="recurrence">
                    @for (r of recurrences; track r.value) {
                      <option [value]="r.value">{{ r.label }}</option>
                    }
                  </select>
                </div>
              </div>

              <div>
                <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Location</label>
                <input
                  type="text"
                  class="input-field w-full text-sm"
                  maxlength="200"
                  [(ngModel)]="eLocation"
                  name="location"
                />
              </div>

              <div>
                <label class="block text-xs font-medium mb-1" style="color: var(--text-muted)">Description</label>
                <textarea
                  class="input-field w-full text-sm min-h-[70px]"
                  [(ngModel)]="eDescription"
                  name="description"
                ></textarea>
              </div>

              @if (editError()) {
                <p class="text-xs" style="color: var(--danger)">{{ editError() }}</p>
              }
            </div>
            <div class="modal-footer">
              <button
                type="button"
                class="btn-ghost text-xs"
                style="color: var(--danger)"
                (click)="deleteEvent(editEvent()!.id)"
                [disabled]="deleting()"
              >
                {{ deleting() ? 'Deleting…' : 'Delete' }}
              </button>
              <div class="flex-1"></div>
              <button type="button" class="btn-secondary text-xs" (click)="closeEdit()">Cancel</button>
              <button type="submit" class="btn-primary text-xs" [disabled]="!eTitle.trim() || saving()">
                {{ saving() ? 'Saving…' : 'Save' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    }

    <!-- ====== Event Detail Modal ====== -->
    @if (detailEvent(); as ev) {
      <app-calendar-event-modal
        [event]="ev"
        [deleting]="deleting()"
        (closed)="closeDetail()"
        (deleteRequested)="deleteEvent($event)"
        (editRequested)="openEdit($event)"
      />
    }

    @if (selectedRoutineDay(); as dayKey) {
      @if (routineDays().get(dayKey); as day) {
        <app-modal
          [open]="true"
          title="Routine blocks"
          maxWidth="480px"
          cdkTrapFocus
          [cdkTrapFocusAutoCapture]="true"
          (closed)="selectedRoutineDay.set(null)"
        >
          <div body>
            <p class="mb-3 text-sm font-medium">{{ day.date | date: 'EEEE, MMMM d' }}</p>
            <ul class="calendar-routine-list" aria-label="Scheduled routine blocks">
              @for (block of day.blocks; track block.id) {
                <li [style.--event-accent]="categoryColor(block.category)">
                  <p class="calendar-routine-list-time">{{ routineBlockTime(block, day.date) }}</p>
                  @if (routineIdFromEvent(block.id); as routineId) {
                    <a [routerLink]="['/routines', routineId]" (click)="selectedRoutineDay.set(null)">{{ block.title }}</a>
                  } @else {
                    <span>{{ block.title }}</span>
                  }
                </li>
              }
            </ul>
          </div>
          <div footer class="flex justify-end">
            <button type="button" class="btn-secondary text-xs" (click)="openDayView(dayKey)">View full day</button>
          </div>
        </app-modal>
      }
    }

    <!-- ====== Calendar ====== -->
    <div class="space-y-0">
      <div class="flex flex-wrap items-center justify-between gap-2 mb-3">

        <!-- Category filter pills -->
        <div class="flex flex-wrap gap-1.5">
          @for (cat of allCategories(); track cat) {
            <button
              type="button"
              class="calendar-category-filter"
              [style.--event-accent]="categoryColor(cat)"
              [attr.aria-pressed]="!hiddenCategories().has(cat)"
              [title]="(hiddenCategories().has(cat) ? 'Show ' : 'Hide ') + categoryLabel(cat)"
              (click)="toggleCategory(cat)"
            >
              {{ categoryLabel(cat) }}
            </button>
          }
          @if (hiddenCategories().size > 0) {
            <button
              type="button"
              class="rounded-full px-2 py-0.5 text-xs"
              style="color: var(--text-muted)"
              (click)="clearCategoryFilter()"
            >Show all</button>
          }
        </div>

        <div class="flex items-center gap-2">
          <div class="w-44" title="Jump to date">
            <app-date-input
              mode="date"
              inputClass="input-field text-xs"
              ariaLabel="Jump to date"
              [(ngModel)]="jumpDate"
              (ngModelChange)="jumpTo($event)"
              [clearable]="false"
            />
          </div>
          <span class="hidden sm:inline text-xs" style="color: var(--text-faint)">
            <kbd>n</kbd> new · <kbd>t</kbd> today · <kbd>m/w/d/a</kbd> view
          </span>
          <button
            type="button"
            class="btn-primary text-xs"
            (click)="openNewEventForm()"
          >
            + New event
          </button>
        </div>
      </div>

      <!-- Loading / error feedback -->
      @if (loadError()) {
        <div
          class="mb-2 flex items-center justify-between gap-2 rounded px-3 py-2 text-xs"
          style="background: color-mix(in srgb, var(--danger) 12%, transparent); color: var(--danger)"
        >
          <span>⚠ Could not load events. Check your connection.</span>
          <button type="button" class="underline" (click)="retryLoad()">Retry</button>
        </div>
      }

      <div class="relative calendar-page" [class.calendar-page--month]="calendarView() === 'dayGridMonth'">
        @if (calendarLoading()) {
          <div
            class="absolute inset-0 z-10 flex items-center justify-center rounded"
            style="background: color-mix(in srgb, var(--surface) 70%, transparent); backdrop-filter: blur(1px)"
          >
            <span class="text-sm" style="color: var(--text-muted)">Loading…</span>
          </div>
        }
        <full-calendar #calendar [options]="calendarOptions()" [events]="calendarEvents()" />
      </div>
    </div>
  `,
})
export class CalendarListComponent implements OnInit {
  @ViewChild('calendar') calendarRef!: FullCalendarComponent;

  private readonly calendarService = inject(CalendarService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);
  private range: CalendarRange | null = null;
  private eventRequest?: Subscription;
  private readonly loaded = signal<{ events: EventListItem[]; range: CalendarRange } | null>(null);

  // All categories returned by the server (built-ins + custom)
  readonly allCategories = signal<string[]>([...EVENT_CATEGORIES.map((c) => c.value)]);
  // Subset of allCategories the user clicked to hide
  readonly hiddenCategories = signal<Set<string>>(new Set());
  // Visible categories for the picker (always full list)
  readonly categories = this.allCategories;
  readonly calendarView = signal(this.getInitialView());
  readonly selectedRoutineDay = signal<string | null>(null);
  private readonly visibleEvents = computed(() => {
    const hidden = this.hiddenCategories();
    return (this.loaded()?.events ?? []).filter((event) => !hidden.has(event.category));
  });
  readonly routineDays = computed(() => {
    const range = this.loaded()?.range;
    return range ? groupRoutineDays(this.visibleEvents(), range.start, range.end) : new Map<string, CalendarRoutineDay>();
  });
  readonly calendarEvents = computed<EventInput[]>(() => {
    const visible = this.visibleEvents();
    if (this.calendarView() !== 'dayGridMonth') return visible.map((event) => this.toFCEvent(event));

    const events = visible
      .filter((event) => !isRoutineEvent(event.id, event.source_module))
      .map((event) => this.toFCEvent(event));
    for (const [date, day] of this.routineDays()) {
      const count = day.blocks.length;
      events.push({
        id: `routine-day:${date}`,
        title: `${count} routine ${count === 1 ? 'block' : 'blocks'}`,
        start: date,
        allDay: true,
        editable: false,
        classNames: ['calendar-routine-summary'],
        extendedProps: { routineDay: date, monthPriority: 1 },
      });
    }
    return events;
  });
  readonly routineBlockTime = routineBlockTime;
  readonly routineIdFromEvent = routineIdFromEvent;

  readonly recurrences = EVENT_RECURRENCE;
  readonly kinds = EVENT_KINDS;
  jumpDate = '';

  // Loading / error state
  readonly calendarLoading = signal(false);
  readonly loadError = signal(false);

  // Quick-create modal state
  readonly quickCreate = signal<QuickCreateState | null>(null);
  qcTitle = '';
  qcStart = '';
  qcEnd = '';
  qcAllDay = false;
  qcCategory: EventCategory = 'personal';
  qcRecurrence: EventRecurrence = 'none';
  qcKind: EventKind = 'normal';
  qcLocation = '';
  qcDescription = '';
  readonly qcMore = signal(false);
  readonly saving = signal(false);

  // Inline edit modal state
  readonly editEvent = signal<CalendarEvent | null>(null);
  eTitle = '';
  eStart = '';
  eEnd = '';
  eAllDay = false;
  eCategory: EventCategory = 'personal';
  eRecurrence: EventRecurrence = 'none';
  eKind: EventKind = 'normal';
  eLocation = '';
  eDescription = '';
  readonly editError = signal('');

  // Event detail modal state
  readonly detailEvent = signal<CalendarEvent | null>(null);
  readonly deleting = signal(false);

  private readonly calendarConfig: CalendarOptions = {
    plugins: [dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin],
    initialView: this.calendarView(),
    headerToolbar: {
      left: 'prev,next today',
      center: 'title',
      right: 'dayGridMonth,timeGridWeek,timeGridDay,listWeek',
    },
    buttonText: {
      today: 'Today',
      month: 'Month',
      week: 'Week',
      day: 'Day',
      list: 'Agenda',
    },
    selectable: true,
    selectMirror: true,
    editable: true,
    dayMaxEvents: true,
    navLinks: true,
    navLinkDayClick: 'timeGridDay',
    views: {
      dayGridMonth: {
        dayMaxEvents: false,
        dayMaxEventRows: 4,
        eventOrder: 'monthPriority,start,-duration,allDay,title',
        eventOrderStrict: true,
      },
    },
    weekends: true,
    nowIndicator: true,
    scrollTime: '08:00:00',
    datesSet: this.handleVisibleRange.bind(this),
    select: this.handleDateSelect.bind(this),
    eventClick: this.handleEventClick.bind(this),
    eventDrop: this.handleEventDrop.bind(this),
    eventResize: this.handleEventResize.bind(this),
    eventInteractive: true,
    eventDidMount: this.labelEvent.bind(this),
  };
  readonly calendarOptions = computed<CalendarOptions>(() => ({
    ...this.calendarConfig,
    height: this.calendarView() === 'dayGridMonth' ? 'auto' : undefined,
  }));

  readonly categoryColor = categoryColor;
  readonly categoryLabel = categoryLabel;

  ngOnInit(): void {
    this.loadCategories();
  }

  jumpTo(value: string): void {
    if (value) this.calendarRef?.getApi().gotoDate(value.slice(0, 10));
  }

  private loadCategories(): void {
    this.calendarService.categories().subscribe({
      next: (list) => this.allCategories.set(list),
    });
  }

  // ── Category filter ─────────────────────────────────────────────────────────

  toggleCategory(cat: string): void {
    const next = new Set(this.hiddenCategories());
    if (next.has(cat)) {
      next.delete(cat);
    } else {
      next.add(cat);
    }
    this.hiddenCategories.set(next);
  }

  clearCategoryFilter(): void {
    this.hiddenCategories.set(new Set());
  }

  // ── FullCalendar callbacks ──────────────────────────────────────────────────

  private handleVisibleRange(info: DatesSetArg): void {
    this.calendarView.set(info.view.type);
    this.selectedRoutineDay.set(null);
    if (this.range?.startStr === info.startStr && this.range.endStr === info.endStr) return;
    this.range = info;
    this.reloadEvents();
  }

  retryLoad(): void {
    this.reloadEvents();
  }

  private reloadEvents(): void {
    const range = this.range;
    if (!range) return;
    this.eventRequest?.unsubscribe();
    this.calendarLoading.set(true);
    this.loadError.set(false);
    this.eventRequest = this.calendarService.list(range.startStr, range.endStr)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (events) => {
          this.loaded.set({ events, range });
          this.calendarLoading.set(false);
        },
        error: () => {
          this.loadError.set(true);
          this.calendarLoading.set(false);
        },
      });
  }

  private toFCEvent(e: EventListItem): EventInput {
    const color = this.categoryColor(e.category);
    const locked = isRoutineEvent(e.id, e.source_module ?? null) || !!e.read_only;
    return {
      id: e.id,
      title: e.title,
      start: e.starts_at,
      end: e.ends_at ?? undefined,
      allDay: e.all_day,
      backgroundColor: `color-mix(in srgb, ${color} 14%, var(--surface))`,
      borderColor: color,
      textColor: 'var(--text)',
      editable: !locked,
      startEditable: !locked,
      durationEditable: !locked,
      extendedProps: {
        source_module: e.source_module ?? null,
        source_id: e.source_id ?? null,
        monthPriority: 0,
      },
    };
  }

  private labelEvent({ el, event }: EventMountArg): void {
    el.title = event.title;
    if (event.extendedProps['routineDay']) el.setAttribute('aria-haspopup', 'dialog');
  }

  openDayView(date: string): void {
    this.selectedRoutineDay.set(null);
    this.calendarRef.getApi().changeView('timeGridDay', date);
  }

  handleDateSelect(selectInfo: DateSelectArg): void {
    const start = selectInfo.allDay
      ? selectInfo.startStr
      : toDatetimeLocalValue(new Date(selectInfo.start));
    const end = selectInfo.allDay
      ? selectInfo.endStr
      : selectInfo.end
      ? toDatetimeLocalValue(new Date(selectInfo.end))
      : '';

    this.qcTitle = '';
    this.qcAllDay = selectInfo.allDay;
    this.qcStart = start;
    this.qcEnd = end;
    this.resetQuickCreateExtras();
    this.quickCreate.set({ startStr: start, endStr: end, allDay: selectInfo.allDay });
  }

  handleEventClick(clickInfo: EventClickArg): void {
    clickInfo.jsEvent.preventDefault();
    const day = clickInfo.event.extendedProps['routineDay'] as string | undefined;
    if (day) {
      this.selectedRoutineDay.set(day);
      return;
    }
    const id = clickInfo.event.id;
    const routineId = routineIdFromEvent(id);
    if (routineId) {
      this.router.navigate(['/routines', routineId]);
      return;
    }

    this.calendarService.get(baseEventId(id)).subscribe({
      next: (ev) => this.detailEvent.set(ev),
    });
  }

  handleEventDrop(dropInfo: { event: EventApi; revert: () => void }): void {
    const ev = dropInfo.event;
    if (isRoutineEvent(ev.id, ev.extendedProps['source_module'] as string | null)) {
      dropInfo.revert();
      return;
    }
    this.calendarService
      .update(baseEventId(ev.id), {
        starts_at: ev.start!.toISOString(),
        ends_at: ev.end ? ev.end.toISOString() : null,
        all_day: ev.allDay,
      })
      .subscribe({ next: () => this.reloadEvents(), error: () => dropInfo.revert() });
  }

  handleEventResize(resizeInfo: { event: EventApi; revert: () => void }): void {
    const ev = resizeInfo.event;
    if (isRoutineEvent(ev.id, ev.extendedProps['source_module'] as string | null)) {
      resizeInfo.revert();
      return;
    }
    this.calendarService
      .update(baseEventId(ev.id), {
        starts_at: ev.start!.toISOString(),
        ends_at: ev.end ? ev.end.toISOString() : null,
      })
      .subscribe({ next: () => this.reloadEvents(), error: () => resizeInfo.revert() });
  }

  // ── Quick-create form ───────────────────────────────────────────────────────

  onAllDayChange(): void {
    if (this.qcAllDay) {
      this.qcStart = this.qcStart.split('T')[0];
      this.qcEnd = this.qcEnd.split('T')[0];
    } else {
      if (!this.qcStart.includes('T')) this.qcStart = `${this.qcStart}T09:00`;
      if (!this.qcEnd.includes('T')) this.qcEnd = `${this.qcEnd}T10:00`;
    }
  }

  onQcKindChange(): void {
    if (this.qcKind === 'birthday') {
      this.qcRecurrence = 'yearly';
      this.qcAllDay = true;
      this.qcStart = this.qcStart.split('T')[0];
      this.qcEnd = this.qcEnd.split('T')[0];
    }
  }

  submitQuickCreate(): void {
    if (!this.qcTitle.trim()) return;
    this.saving.set(true);

    const isBirthday = this.qcKind === 'birthday';
    const useDate = this.qcAllDay || isBirthday;

    const payload: EventCreate = {
      title: this.qcTitle.trim(),
      starts_at: useDate
        ? new Date(this.qcStart.split('T')[0] + 'T00:00:00').toISOString()
        : new Date(this.qcStart).toISOString(),
      ends_at: this.qcEnd
        ? useDate
          ? new Date(this.qcEnd.split('T')[0] + 'T23:59:59').toISOString()
          : new Date(this.qcEnd).toISOString()
        : null,
      all_day: useDate,
      category: this.qcCategory,
      recurrence: isBirthday ? 'yearly' : this.qcRecurrence,
      event_kind: this.qcKind,
      location: this.qcLocation.trim() || null,
      description: this.qcDescription.trim() || null,
    };

    this.calendarService.create(payload).subscribe({
      next: () => {
        this.saving.set(false);
        this.closeQuickCreate();
        this.reloadEvents();
        this.loadCategories();
      },
      error: () => this.saving.set(false),
    });
  }

  private resetQuickCreateExtras(): void {
    this.qcCategory = 'personal';
    this.qcRecurrence = 'none';
    this.qcKind = 'normal';
    this.qcLocation = '';
    this.qcDescription = '';
    this.qcMore.set(false);
  }

  closeQuickCreate(): void {
    this.quickCreate.set(null);
    this.calendarRef?.getApi().unselect();
  }

  // ── Inline edit modal ───────────────────────────────────────────────────────

  openEdit(event: CalendarEvent): void {
    this.closeDetail();
    const useDate = event.all_day || event.event_kind === 'birthday';
    this.eTitle = event.title;
    this.eAllDay = event.all_day;
    this.eCategory = event.category;
    this.eRecurrence = event.recurrence;
    this.eKind = event.event_kind ?? 'normal';
    this.eLocation = event.location ?? '';
    this.eDescription = event.description ?? '';
    this.eStart = useDate ? event.starts_at.slice(0, 10) : event.starts_at.slice(0, 16);
    this.eEnd = event.ends_at
      ? useDate ? event.ends_at.slice(0, 10) : event.ends_at.slice(0, 16)
      : '';
    this.editError.set('');
    this.editEvent.set(event);
  }

  closeEdit(): void {
    this.editEvent.set(null);
  }

  onEditAllDayChange(): void {
    if (this.eAllDay) {
      this.eStart = this.eStart.split('T')[0];
      this.eEnd = this.eEnd.split('T')[0];
    } else {
      if (!this.eStart.includes('T')) this.eStart = `${this.eStart}T09:00`;
      if (!this.eEnd.includes('T')) this.eEnd = `${this.eEnd}T10:00`;
    }
  }

  onEditKindChange(): void {
    if (this.eKind === 'birthday') {
      this.eRecurrence = 'yearly';
      this.eAllDay = true;
      this.eStart = this.eStart.split('T')[0];
      this.eEnd = this.eEnd.split('T')[0];
    }
  }

  submitEdit(): void {
    const ev = this.editEvent();
    if (!ev || !this.eTitle.trim()) return;
    this.saving.set(true);
    this.editError.set('');

    const isBirthday = this.eKind === 'birthday';
    const useDate = this.eAllDay || isBirthday;
    let endsRaw = this.eEnd;
    if (isBirthday && !endsRaw) endsRaw = this.eStart.slice(0, 10);

    const payload = {
      title: this.eTitle.trim(),
      starts_at: useDate
        ? new Date(this.eStart.slice(0, 10) + 'T00:00:00').toISOString()
        : new Date(this.eStart).toISOString(),
      ends_at: endsRaw
        ? useDate
          ? new Date(endsRaw.slice(0, 10) + 'T23:59:59').toISOString()
          : new Date(endsRaw).toISOString()
        : null,
      all_day: useDate,
      category: this.eCategory,
      recurrence: isBirthday ? ('yearly' as EventRecurrence) : this.eRecurrence,
      event_kind: this.eKind,
      location: this.eLocation.trim() || null,
      description: this.eDescription.trim() || null,
    };

    this.calendarService.update(ev.id, payload).subscribe({
      next: () => {
        this.saving.set(false);
        this.closeEdit();
        this.reloadEvents();
        this.loadCategories();
      },
      error: () => {
        this.editError.set('Could not save changes. Please try again.');
        this.saving.set(false);
      },
    });
  }

  // ── Event detail modal ──────────────────────────────────────────────────────

  closeDetail(): void {
    this.detailEvent.set(null);
  }

  deleteEvent(id: string): void {
    this.deleting.set(true);
    this.calendarService.delete(id).subscribe({
      next: () => {
        this.deleting.set(false);
        this.closeDetail();
        this.closeEdit();
        this.reloadEvents();
      },
      error: () => this.deleting.set(false),
    });
  }

  openNewEventForm(): void {
    const now = new Date();
    const start = toDatetimeLocalValue(now);
    const end = toDatetimeLocalValue(new Date(now.getTime() + 60 * 60 * 1000));
    this.qcTitle = '';
    this.qcAllDay = false;
    this.qcStart = start;
    this.qcEnd = end;
    this.resetQuickCreateExtras();
    this.quickCreate.set({ startStr: start, endStr: end, allDay: false });
  }

  // ── Keyboard shortcuts ──────────────────────────────────────────────────────

  @HostListener('window:keydown', ['$event'])
  onKeydown(e: KeyboardEvent): void {
    const target = e.target as HTMLElement;
    const inInput = ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName);
    if (inInput || this.quickCreate() || this.detailEvent() || this.editEvent() || this.selectedRoutineDay()) return;

    const api = this.calendarRef?.getApi();
    if (!api) return;

    switch (e.key) {
      case 't': api.today(); break;
      case 'm': api.changeView('dayGridMonth'); break;
      case 'w': api.changeView('timeGridWeek'); break;
      case 'd': api.changeView('timeGridDay'); break;
      case 'a': api.changeView('listWeek'); break;
      case 'ArrowLeft': api.prev(); break;
      case 'ArrowRight': api.next(); break;
      case 'n':
      case 'c': this.openNewEventForm(); break;
    }
  }

  // ── Helpers ─────────────────────────────────────────────────────────────────

  private getInitialView(): string {
    if (typeof window === 'undefined') return 'dayGridMonth';
    return window.innerWidth < 768 ? 'listWeek' : 'dayGridMonth';
  }
}
