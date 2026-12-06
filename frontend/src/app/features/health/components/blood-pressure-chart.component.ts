import { DatePipe } from '@angular/common';
import { Component, computed, input } from '@angular/core';
import { bloodPressureRange, NORMAL_DIASTOLIC_LIMIT, NORMAL_SYSTOLIC_LIMIT } from '../health.utils';
import { Measurement } from '../models/health.models';

const LEFT = 37;
const RIGHT = 466;
const TOP = 12;
const BOTTOM = 164;

@Component({
  selector: 'app-blood-pressure-chart',
  standalone: true,
  imports: [DatePipe],
  template: `
    <section class="panel space-y-2" aria-label="Blood pressure trend" data-testid="health-bp-chart">
      <h2 class="text-sm font-medium">Blood pressure trend <span class="font-normal" style="color: var(--text-muted)">· Last {{ days() }} days</span></h2>
      @if (chart(); as plot) {
        <div class="flex flex-wrap items-baseline gap-x-2 text-sm">
          <span class="font-semibold">{{ plot.latest.systolic }}/{{ plot.latest.diastolic }} mmHg</span>
          <span>· {{ plot.latest.range.label }}</span>
          <span class="text-xs" style="color: var(--text-muted)">· {{ plot.latest.time | date: 'medium' }}</span>
        </div>
        <ul class="flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label="Chart legend">
          <li class="flex items-center gap-1.5"><span class="w-4 border-t-2" style="border-color: var(--accent)" aria-hidden="true"></span>Systolic</li>
          <li class="flex items-center gap-1.5"><span class="w-4 border-t-2 border-dashed" style="border-color: var(--info)" aria-hidden="true"></span>Diastolic</li>
          <li class="flex items-center gap-1.5"><span class="w-4 border-t border-dotted" style="border-color: var(--success)" aria-hidden="true"></span>Normal limits (&lt;120 and &lt;80 mmHg)</li>
        </ul>
        <svg viewBox="0 0 480 194" class="block h-auto w-full max-w-3xl" role="img"
          aria-label="Systolic and diastolic readings by date and time. Dotted lines mark 120 and 80 mmHg.">
          @for (tick of plot.ticks; track tick.value) {
            <line x1="37" x2="466" [attr.y1]="tick.y" [attr.y2]="tick.y"
              [attr.stroke]="tick.reference ? 'var(--success)' : 'var(--border)'"
              [attr.stroke-dasharray]="tick.reference ? '2 3' : null" />
            <text x="31" [attr.y]="tick.y" dy=".35em" text-anchor="end" font-size="13" fill="var(--text-muted)">{{ tick.value }}</text>
          }
          <polyline fill="none" stroke="var(--accent)" stroke-width="2" [attr.points]="plot.systolicLine" />
          <polyline fill="none" stroke="var(--info)" stroke-width="2" stroke-dasharray="5 4" [attr.points]="plot.diastolicLine" />
          @for (point of plot.points; track point.id) {
            <g [attr.fill]="point.range.color" stroke="var(--surface)" stroke-width="1">
              <title>{{ point.time | date: 'medium' }} · {{ point.systolic }}/{{ point.diastolic }} mmHg · {{ point.range.label }}</title>
              <circle [attr.cx]="point.x" [attr.cy]="point.systolicY" r="4" />
              <circle [attr.cx]="point.x" [attr.cy]="point.diastolicY" r="4" />
            </g>
          }
          @if (plot.firstTime !== plot.latest.time) {
            <text x="37" y="186" font-size="13" fill="var(--text-muted)">{{ plot.firstTime | date: 'MMM d, HH:mm' }}</text>
          }
          <text x="466" y="186" text-anchor="end" font-size="13" fill="var(--text-muted)">{{ plot.latest.time | date: 'MMM d, HH:mm' }}</text>
        </svg>
        <p class="text-xs" style="color: var(--text-muted)">
          Dot colors show each reading’s range. See the
          <a class="link" href="https://www.heart.org/en/health-topics/high-blood-pressure/understanding-blood-pressure-readings"
            target="_blank" rel="noopener noreferrer">American Heart Association adult reference ranges</a>.
        </p>
      } @else {
        <p class="text-sm" style="color: var(--text-muted)">Save a blood pressure reading to see it here.</p>
      }
    </section>
  `,
})
export class BloodPressureChartComponent {
  readonly readings = input.required<readonly Measurement[]>();
  readonly days = input.required<number>();

  readonly chart = computed(() => {
    const readings = this.readings()
      .map(({ id, measured_at, values }) => ({
        id,
        time: Date.parse(measured_at),
        systolic: values['systolic'],
        diastolic: values['diastolic'],
      }))
      .sort((a, b) => a.time - b.time);
    if (!readings.length) return null;

    const firstTime = readings[0].time;
    const lastTime = readings[readings.length - 1].time;
    const timeSpan = lastTime - firstTime;
    const values = readings.flatMap(({ systolic, diastolic }) => [systolic, diastolic]);
    const min = Math.floor((Math.min(70, ...values) - 10) / 10) * 10;
    const max = Math.ceil((Math.max(130, ...values) + 10) / 10) * 10;
    const y = (value: number) => BOTTOM - ((value - min) / (max - min)) * (BOTTOM - TOP);
    const points = readings.map((reading) => ({
      ...reading,
      range: bloodPressureRange(reading.systolic, reading.diastolic),
      x: timeSpan ? LEFT + ((reading.time - firstTime) / timeSpan) * (RIGHT - LEFT) : RIGHT,
      systolicY: y(reading.systolic),
      diastolicY: y(reading.diastolic),
    }));

    return {
      points,
      latest: points[points.length - 1],
      firstTime,
      ticks: [
        { value: min, y: y(min), reference: false },
        { value: NORMAL_DIASTOLIC_LIMIT, y: y(NORMAL_DIASTOLIC_LIMIT), reference: true },
        { value: NORMAL_SYSTOLIC_LIMIT, y: y(NORMAL_SYSTOLIC_LIMIT), reference: true },
        { value: max, y: y(max), reference: false },
      ],
      systolicLine: points.map(({ x, systolicY }) => `${x},${systolicY}`).join(' '),
      diastolicLine: points.map(({ x, diastolicY }) => `${x},${diastolicY}`).join(' '),
    };
  });
}
