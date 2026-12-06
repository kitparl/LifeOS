import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of, Subject } from 'rxjs';
import { HabitsService } from '../habits/services/habits.service';
import { Routine, RoutineBlock } from './models/routine.models';
import { RoutineFormComponent } from './routine-form.component';
import { RoutinesService } from './services/routines.service';

function block(id: string, title: string, sortOrder: number): RoutineBlock {
  return {
    id,
    title,
    start_time: '08:30:00',
    end_time: '09:45:00',
    area: 'learning',
    category: 'learning',
    notes: null,
    sort_order: sortOrder,
  };
}

const routine: Routine = {
  id: 'routine-1',
  name: 'Morning',
  description: null,
  days_of_week: [1, 3],
  timezone: 'Asia/Kolkata',
  start_date: '2026-11-01',
  end_date: null,
  skip_dates: [],
  is_active: true,
  blocks: [block('first', 'Read', 0), block('second', 'Practice', 1)],
  created_at: '2026-11-01T00:00:00Z',
  updated_at: '2026-11-01T00:00:00Z',
};

describe('RoutineFormComponent', () => {
  let fixture: ComponentFixture<RoutineFormComponent>;
  let page: HTMLElement;
  let routineResponse: Subject<Routine>;
  let saveResponse: Subject<Routine>;
  let route: { snapshot: { paramMap: ReturnType<typeof convertToParamMap> } };
  let create: jasmine.Spy;
  let update: jasmine.Spy;

  function button(label: string): HTMLButtonElement {
    return Array.from(page.querySelectorAll('button')).find((b) => b.textContent?.trim() === label)!;
  }

  function titles(): HTMLInputElement[] {
    return Array.from(page.querySelectorAll('input[formControlName="title"]'));
  }

  beforeEach(() => {
    routineResponse = new Subject<Routine>();
    saveResponse = new Subject<Routine>();
    route = { snapshot: { paramMap: convertToParamMap({}) } };
    create = jasmine.createSpy('create').and.returnValue(saveResponse);
    update = jasmine.createSpy('update').and.returnValue(saveResponse);
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        { provide: ActivatedRoute, useValue: route },
        {
          provide: RoutinesService,
          useValue: {
            get: () => routineResponse,
            create,
            update,
            listAreas: () => of(['other', 'learning']),
            listCategories: () => of(['personal', 'learning']),
          },
        },
        { provide: HabitsService, useValue: { list: () => of({ items: [] }) } },
      ],
    });
  });

  function openEditor(id: string | null = routine.id): void {
    route.snapshot.paramMap = convertToParamMap(id === null ? {} : { id });
    fixture = TestBed.createComponent(RoutineFormComponent);
    page = fixture.nativeElement;
    fixture.detectChanges();
  }

  function loadRoutine(): void {
    openEditor();
    routineResponse.next(routine);
    routineResponse.complete();
    fixture.detectChanges();
  }

  async function selectSpreadsheet(file: File): Promise<void> {
    const importBlocks = spyOn(fixture.componentInstance, 'importBlocks').and.callThrough();
    const input = page.querySelector<HTMLInputElement>('#routine-block-file')!;
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    input.dispatchEvent(new Event('change'));
    await importBlocks.calls.mostRecent().returnValue;
    fixture.detectChanges();
  }

  it('shows the saved blocks after the edit request finishes', () => {
    loadRoutine();

    expect(titles().map((input) => input.value)).toEqual(['Read', 'Practice']);
    expect(page.querySelector<HTMLInputElement>('input[aria-label="Start time"]')?.value).toBe('8:30 am');
  });

  it('keeps the editor closed if the routine cannot be loaded', () => {
    openEditor();
    expect(page.querySelector('[role="status"]')?.textContent).toContain('Loading routine');
    expect(titles()).toEqual([]);

    routineResponse.error(new Error('Load failed'));
    fixture.detectChanges();

    expect(page.querySelector('[role="alert"]')?.textContent).toContain('Could not load this routine');
    expect(page.querySelector('form')).toBeNull();
    expect(update).not.toHaveBeenCalled();
  });

  it('keeps the remaining row editable after removing the first block, and saves a new block with it', () => {
    loadRoutine();
    button('Remove').click();
    fixture.detectChanges();
    expect(titles().map((input) => input.value)).toEqual(['Practice']);

    button('+ Block').click();
    fixture.detectChanges();
    const [existing, added] = titles();
    expect(document.activeElement).toBe(added);

    existing.value = 'Practice edit';
    existing.dispatchEvent(new Event('input'));
    added.value = 'Walk';
    added.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    button('Save').click();

    expect(update).toHaveBeenCalledOnceWith(routine.id, jasmine.objectContaining({
      blocks: [
        jasmine.objectContaining({ title: 'Practice edit', start_time: '08:30:00', sort_order: 0 }),
        jasmine.objectContaining({ title: 'Walk', start_time: '09:00:00', sort_order: 1 }),
      ],
    }));
  });

  it('shows a failed save by the Save button and keeps the edited row', () => {
    loadRoutine();
    const [title] = titles();
    title.value = 'Read more';
    title.dispatchEvent(new Event('input'));
    button('Save').click();

    saveResponse.error({ error: { detail: 'Failed to save changes' } });
    fixture.detectChanges();

    expect(page.querySelector('[role="alert"]')?.textContent).toContain('Failed to save changes');
    expect(titles()[0].value).toBe('Read more');
    expect(button('Save').disabled).toBeFalse();
  });

  it('previews CSV rows including an overnight block and submits them together on Save', async () => {
    openEditor(null);
    const csv = '\uFEFFTitle,Start,End,Area,Notes\r\n"Read, review",7:00 AM,7:30 AM,book,"Part ""one"""\r\nSleep,21:30,05:00,,';

    await selectSpreadsheet(new File([csv], 'schedule.csv'));

    expect(titles().map((input) => input.value)).toEqual(['Read, review', 'Sleep']);
    expect(page.textContent).toContain('Ends next day');
    expect(create).not.toHaveBeenCalled();
    button('Save').click();
    expect(create).toHaveBeenCalledOnceWith(jasmine.objectContaining({
      blocks: [
        {
          title: 'Read, review', start_time: '07:00:00', end_time: '07:30:00', area: 'book',
          category: 'learning', notes: 'Part "one"', sort_order: 0, habit_ids: [],
        },
        {
          title: 'Sleep', start_time: '21:30:00', end_time: '05:00:00', area: 'other',
          category: 'personal', notes: null, sort_order: 1, habit_ids: [],
        },
      ],
    }));
  });

  it('appends native Excel time cells to a saved routine without replacing existing blocks', async () => {
    loadRoutine();
    const template = await fetch('/_karma_webpack_/routine-blocks-template.xlsx');
    expect(template.ok).toBeTrue();

    await selectSpreadsheet(new File([await template.arrayBuffer()], 'schedule.xlsx'));

    expect(titles().map((input) => input.value)).toEqual(['Read', 'Practice', 'Read', 'Gym']);
    expect(update).not.toHaveBeenCalled();
    button('Save').click();
    expect(update).toHaveBeenCalledOnceWith(routine.id, jasmine.objectContaining({
      blocks: [
        jasmine.objectContaining({ title: 'Read', start_time: '08:30:00', sort_order: 0 }),
        jasmine.objectContaining({ title: 'Practice', sort_order: 1 }),
        jasmine.objectContaining({ title: 'Read', start_time: '07:00:00', end_time: '07:30:00', sort_order: 2 }),
        jasmine.objectContaining({ title: 'Gym', start_time: '18:00:00', end_time: '19:00:00', sort_order: 3 }),
      ],
    }));
  });

  it('reports the invalid row without adding any blocks from a failed import', async () => {
    loadRoutine();
    const csv = 'title,start_time,end_time\nRead,07:00,07:30\nWalk,18:00,18:00';

    await selectSpreadsheet(new File([csv], 'schedule.csv'));

    expect(page.querySelector('[role="alert"]')?.textContent).toContain('Row 3 needs different start and end times.');
    expect(titles().map((input) => input.value)).toEqual(['Read', 'Practice']);
    expect(update).not.toHaveBeenCalled();
  });
});
