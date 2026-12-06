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

  it('plots both pressure values by time and labels the readings by range', () => {
    health.listMeasurements.withArgs('blood_pressure', jasmine.any(String), jasmine.any(String)).and.returnValue(of([
      { id: 'latest', kind: 'blood_pressure', measured_at: now.toISOString(),
        values: { systolic: 118, diastolic: 80 }, source: 'manual' },
      { id: 'earlier', kind: 'blood_pressure', measured_at: new Date(2026, 11, 5, 8).toISOString(),
        values: { systolic: 118, diastolic: 76 }, source: 'manual' },
    ]));
    const fixture = TestBed.createComponent(HealthBodyTabComponent);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const chart = element.querySelector('[data-testid="health-bp-chart"]')!;

    expect(chart.textContent).toContain('118/80 mmHg');
    expect(chart.textContent).toContain('Stage 1 range');
    expect(chart.querySelectorAll('polyline').length).toBe(2);
    expect(chart.querySelectorAll('circle').length).toBe(4);
    expect(chart.querySelector('title')?.textContent).toContain('Normal range');
    expect(element.querySelector('[data-testid="health-body-readings"]')?.textContent).toContain('Normal range');
  });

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
