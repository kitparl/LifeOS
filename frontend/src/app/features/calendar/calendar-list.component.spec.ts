import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { from, of } from 'rxjs';
import { CalendarListComponent } from './calendar-list.component';
import { EventListItem } from './models/calendar.models';
import { CalendarService } from './services/calendar.service';

const day = '2026-12-10';
const followingDay = '2026-12-11';

function event(id: string, title: string, start: string, end: string, category: string): EventListItem {
  return {
    id,
    title,
    starts_at: start,
    ends_at: end,
    category,
    all_day: false,
    recurrence: 'none',
    location: null,
    source_module: id.startsWith('routine:') ? 'routine' : null,
  };
}

const events = [
  event('routine:schedule:study:2026-12-10', 'Study and review notes', day + 'T05:15:00', day + 'T06:30:00', 'learning'),
  event('appointment', 'Dentist appointment', day + 'T16:00:00', day + 'T17:00:00', 'personal'),
  event('routine:schedule:sleep:2026-12-10', 'Sleep', day + 'T21:30:00', followingDay + 'T05:00:00', 'personal'),
];

describe('Calendar month overview', () => {
  let fixture: ComponentFixture<CalendarListComponent>;
  let page: HTMLElement;
  let list: jasmine.Spy;

  function cell(date: string): HTMLElement {
    return page.querySelector(`.fc-daygrid-day[data-date="${date}"]`)!;
  }

  async function render(): Promise<void> {
    // FullCalendar keeps a timer running for the current-time indicator.
    await new Promise(requestAnimationFrame);
    fixture.detectChanges();
    await new Promise(requestAnimationFrame);
  }

  beforeEach(async () => {
    list = jasmine.createSpy('list').and.callFake(() => from(Promise.resolve(events)));
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        { provide: CalendarService, useValue: { list, categories: () => of(['personal', 'learning']) } },
      ],
    });
    fixture = TestBed.createComponent(CalendarListComponent);
    page = fixture.nativeElement;
    fixture.detectChanges();
    fixture.componentInstance.calendarRef.getApi().changeView('dayGridMonth', day);
    await render();
  });

  it('shows individual appointments and a single routine summary per day', () => {
    const scrollArea = page.querySelector('.fc-view-harness')!;
    expect(scrollArea.getBoundingClientRect().height).toBeGreaterThan(0);
    expect(cell(day).querySelectorAll('.calendar-routine-summary').length).toBe(1);
    expect(cell(day).textContent).toContain('2 routine blocks');
    expect(cell(day).textContent).toContain('Dentist appointment');
    expect(cell(day).textContent).not.toContain('Study and review notes');
    expect(cell(followingDay).textContent).toContain('1 routine block');
  });

  it('opens the selected day’s routine, including a block continuing after midnight', async () => {
    cell(followingDay).querySelector<HTMLElement>('.calendar-routine-summary')!.click();
    await render();
    const dialog = page.querySelector('[role="dialog"]');
    expect(dialog?.textContent).toContain('Sleep');
    expect(dialog?.textContent).toContain('Continuing until 05:00');
    expect(dialog?.textContent).not.toContain('Study and review notes');
    expect(dialog?.querySelector('a')?.getAttribute('href')).toBe('/routines/schedule');
  });

  it('updates the count when filtered and renders individual blocks in Day view', async () => {
    const requests = list.calls.count();
    fixture.componentInstance.toggleCategory('learning');
    await render();
    expect(cell(day).textContent).toContain('1 routine block');
    expect(list.calls.count()).toBe(requests);

    fixture.componentInstance.clearCategoryFilter();
    fixture.componentInstance.openDayView(day);
    await render();
    expect(page.querySelector('.calendar-routine-summary')).toBeNull();
    expect(page.querySelector('.fc-timeGridDay-view')?.textContent).toContain('Study and review notes');
  });
});
