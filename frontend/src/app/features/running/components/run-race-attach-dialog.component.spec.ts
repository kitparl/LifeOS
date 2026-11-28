import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { RaceEvent } from '../models/running.models';
import { RunningService } from '../services/running.service';
import { RunRaceAttachDialogComponent } from './run-race-attach-dialog.component';

const race = { id: 'r1', name: 'City 10K', race_date: '2026-05-03' } as RaceEvent;

describe('RunRaceAttachDialogComponent', () => {
  let running: jasmine.SpyObj<RunningService>;

  function create() {
    const fixture = TestBed.createComponent(RunRaceAttachDialogComponent);
    fixture.componentRef.setInput('runId', 'run1');
    fixture.componentRef.setInput('open', true);
    fixture.detectChanges();
    return fixture;
  }

  beforeEach(() => {
    running = jasmine.createSpyObj<RunningService>('RunningService', ['listRunRaceCandidates', 'attachRun']);
    TestBed.configureTestingModule({
      imports: [RunRaceAttachDialogComponent],
      providers: [{ provide: RunningService, useValue: running }],
    });
  });

  it('lists events near the run and attaches the chosen one', () => {
    running.listRunRaceCandidates.and.returnValue(of([race]));
    running.attachRun.and.returnValue(of(race));
    const fixture = create();
    const attached = jasmine.createSpy('attached');
    fixture.componentInstance.attached.subscribe(attached);

    fixture.nativeElement.querySelector('[data-testid="run-attach-choose-r1"]').click();

    expect(running.listRunRaceCandidates).toHaveBeenCalledOnceWith('run1');
    expect(running.attachRun).toHaveBeenCalledOnceWith('r1', 'run1');
    expect(attached).toHaveBeenCalledWith(race);
  });

  it('explains when there is no event to attach to', () => {
    running.listRunRaceCandidates.and.returnValue(of([]));

    const fixture = create();

    expect(fixture.nativeElement.querySelector('[data-testid="run-attach-empty"]')).toBeTruthy();
  });
});
