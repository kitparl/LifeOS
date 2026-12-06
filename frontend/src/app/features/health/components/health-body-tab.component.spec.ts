import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { HealthService } from '../services/health.service';
import { HealthBodyTabComponent } from './health-body-tab.component';

describe('HealthBodyTabComponent blood pressure log', () => {
  const now = new Date(2026, 11, 6, 8, 25, 30);
  const values = { systolic: 120, diastolic: 80 };
  let health: jasmine.SpyObj<HealthService>;

  beforeEach(() => {
    jasmine.clock().install();
    jasmine.clock().mockDate(now);
    health = jasmine.createSpyObj<HealthService>('HealthService', ['addMeasurement', 'listMeasurements']);
    health.listMeasurements.and.returnValue(of([]));
    health.addMeasurement.and.callFake((data) => of({
      ...data,
      id: 'reading-1',
      measured_at: data.measured_at ?? now.toISOString(),
      source: 'manual',
    }));
    TestBed.configureTestingModule({
      imports: [HealthBodyTabComponent],
      providers: [{ provide: HealthService, useValue: health }],
    });
  });

  afterEach(() => jasmine.clock().uninstall());

  it('saves just the pressure values and lets the server timestamp the reading', () => {
    const fixture = TestBed.createComponent(HealthBodyTabComponent);
    fixture.detectChanges();
    const form = fixture.nativeElement.querySelector('[data-testid="health-pressure-form"]') as HTMLFormElement;
    for (const [id, value] of [['bp-sys', '120'], ['bp-dia', '80']]) {
      const input = form.querySelector<HTMLInputElement>(`#${id}`)!;
      input.value = value;
      input.dispatchEvent(new Event('input'));
    }
    fixture.detectChanges();
    form.querySelector<HTMLButtonElement>('button[type="submit"]')!.click();
    fixture.detectChanges();

    expect(health.addMeasurement).toHaveBeenCalledOnceWith({ kind: 'blood_pressure', values });
    expect(form.querySelector('[role="status"]')?.textContent).toContain('Blood pressure 120/80 saved');
  });

  const overrides = [
    { date: '2026-12-04', time: '19:10', expected: new Date(2026, 11, 4, 19, 10) },
    { date: '2026-12-04', time: '', expected: new Date(2026, 11, 4, 8, 25) },
    { date: '', time: '07:10', expected: new Date(2026, 11, 6, 7, 10) },
  ];

  for (const { date, time, expected } of overrides) {
    it(`saves the local reading time with date ${date || 'blank'} and time ${time || 'blank'}`, () => {
      const fixture = TestBed.createComponent(HealthBodyTabComponent);
      const component = fixture.componentInstance;
      component.pressureForm.patchValue({ ...values, date, time });

      component.addPressure();

      expect(health.addMeasurement).toHaveBeenCalledOnceWith({
        kind: 'blood_pressure',
        values,
        measured_at: expected.toISOString(),
      });
      expect(component.pressureForm.getRawValue()).toEqual({
        systolic: null,
        diastolic: null,
        pulse: null,
        date: '',
        time: '',
      });
    });
  }
});
