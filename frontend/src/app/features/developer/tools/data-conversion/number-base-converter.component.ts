import { Component, computed, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DevToolShellComponent } from '../../shared/dev-tool-shell.component';
import { CopyButtonComponent } from '../../shared/copy-button.component';

type Base = 2 | 8 | 10 | 16;
const BASES: { base: Base; label: string; prefix: string }[] = [
  { base: 2, label: 'Binary', prefix: '0b' },
  { base: 8, label: 'Octal', prefix: '0o' },
  { base: 10, label: 'Decimal', prefix: '' },
  { base: 16, label: 'Hexadecimal', prefix: '0x' },
];

@Component({
  selector: 'app-number-base-converter-tool',
  standalone: true,
  imports: [FormsModule, DevToolShellComponent, CopyButtonComponent],
  template: `
    <app-dev-tool-shell
      toolId="number-base-converter"
      title="Number Base Converter"
      description="Convert a number between binary, octal, decimal, and hexadecimal."
      icon="binary"
    >
      <div class="flex flex-wrap items-end gap-3 pb-4">
        <div>
          <label class="form-label">Input base</label>
          <select class="input-field w-auto" [ngModel]="inputBase()" (ngModelChange)="setInputBase($event)">
            @for (b of bases; track b.base) {
              <option [ngValue]="b.base">{{ b.label }}</option>
            }
          </select>
        </div>
        <div class="flex-1">
          <label class="form-label">Value</label>
          <input class="input-field font-mono text-sm" [ngModel]="input()" (ngModelChange)="onInputChange($event)" />
        </div>
      </div>
      @if (error()) {
        <p class="text-sm text-[var(--danger)]">{{ error() }}</p>
      } @else {
        <div class="grid gap-2 sm:grid-cols-2">
          @for (b of bases; track b.base) {
            <div class="flex items-center gap-2 rounded-[var(--radius-sm)] border border-[var(--border)] px-3 py-2">
              <div class="min-w-0 flex-1">
                <p class="text-xs text-[var(--text-muted)]">{{ b.label }}</p>
                <p class="truncate font-mono text-sm">{{ converted()[b.base] }}</p>
              </div>
              <app-copy-button [text]="converted()[b.base]" />
            </div>
          }
        </div>
      }
    </app-dev-tool-shell>
  `,
})
export class NumberBaseConverterToolComponent {
  readonly bases = BASES;
  readonly inputBase = signal<Base>(10);
  readonly input = signal('42');
  readonly error = signal<string | null>(null);

  readonly decimalValue = computed<bigint | null>(() => {
    const { base, prefix } = this.bases.find((option) => option.base === this.inputBase())!;
    const value = this.input().trim().match(/^([+-]?)(.+)$/);
    if (!value) return null;
    const [, sign, raw] = value;
    const digits = prefix && raw.toLowerCase().startsWith(prefix) ? raw.slice(2) : raw;
    const allowed = { 2: /^[01]+$/, 8: /^[0-7]+$/, 10: /^\d+$/, 16: /^[0-9a-f]+$/i };
    if (!allowed[base].test(digits)) return null;
    const magnitude = BigInt(prefix + digits);
    return sign === '-' ? -magnitude : magnitude;
  });

  private format(base: Base, prefix: string): string {
    const value = this.decimalValue();
    if (value === null) return '';
    const magnitude = value < 0n ? -value : value;
    return (value < 0n ? '-' : '') + prefix + magnitude.toString(base);
  }

  protected readonly converted = computed<Record<Base, string>>(() => ({
    2: this.format(2, '0b'),
    8: this.format(8, '0o'),
    10: this.format(10, ''),
    16: this.format(16, '0x'),
  }));

  setInputBase(base: Base): void {
    this.inputBase.set(base);
    this.validate();
  }

  onInputChange(value: string): void {
    this.input.set(value);
    this.validate();
  }

  private validate(): void {
    if (!this.input().trim()) {
      this.error.set(null);
      return;
    }
    this.error.set(this.decimalValue() === null ? `"${this.input()}" is not valid in base ${this.inputBase()}.` : null);
  }
}
