import { Component, ElementRef, Input, OnDestroy, OnInit, ViewChild, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DevToolShellComponent } from './dev-tool-shell.component';
import { CopyButtonComponent } from './copy-button.component';
import { DevHistoryPanelComponent } from './dev-history-panel.component';
import { DevHistoryEntry, DevHistoryService } from './dev-history.service';

export type TransformDirection = 'forward' | 'backward';

const HISTORY_DEBOUNCE_MS = 900;

/**
 * Generic bidirectional text-transform engine. Reused by every Encoding & Decoding tool
 * that is a pure, reversible pair (Base64, URL, HTML entities, Hex, Binary, ASCII, Unicode,
 * Base32, Base58) so each route component is a thin wrapper supplying only the two functions.
 */
@Component({
  selector: 'app-text-transform-tool',
  standalone: true,
  imports: [FormsModule, DevToolShellComponent, CopyButtonComponent, DevHistoryPanelComponent],
  template: `
    <app-dev-tool-shell [title]="title" [description]="description" [icon]="icon" [toolId]="toolId">
      <div class="flex flex-wrap items-center justify-between gap-2 pb-3">
        <div class="inline-flex overflow-hidden rounded-[var(--radius-sm)] border border-[var(--border)]">
          <button
            type="button"
            class="px-3 py-1.5 text-sm"
            [attr.aria-pressed]="mode() === 'forward'"
            [style.background]="mode() === 'forward' ? 'var(--primary)' : 'transparent'"
            [style.color]="mode() === 'forward' ? '#fff' : 'var(--text)'"
            (click)="setMode('forward')"
          >
            {{ forwardLabel }}
          </button>
          <button
            type="button"
            class="px-3 py-1.5 text-sm border-l border-[var(--border)]"
            [attr.aria-pressed]="mode() === 'backward'"
            [style.background]="mode() === 'backward' ? 'var(--primary)' : 'transparent'"
            [style.color]="mode() === 'backward' ? '#fff' : 'var(--text)'"
            (click)="setMode('backward')"
          >
            {{ backwardLabel }}
          </button>
        </div>
        @if (formatJson) {
          <label class="mr-auto flex items-center gap-1.5 text-sm sm:ml-2">
            <input type="checkbox" [checked]="prettyJson()" (change)="togglePrettyJson()" />
            Auto-format JSON
          </label>
        }
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="btn-secondary" title="Use the output as input and reverse the direction" (click)="swap()">Swap</button>
          @if (example && !input()) {
            <button type="button" class="btn-ghost" (click)="loadExample()">Try example</button>
          } @else {
            <button type="button" class="btn-ghost" (click)="clear()">Clear</button>
          }
          @if (!encodedLabel) {
            <app-copy-button [text]="displayOutput()" />
          }
        </div>
      </div>

      <div class="grid gap-3 md:grid-cols-2">
        <div class="space-y-1">
          <label class="form-label" [for]="toolId + '-input'">
            @if (mode() === 'forward') {
              {{ formatJson ? 'Text or JSON' : 'Input' }}
            } @else {
              {{ encodedLabel || backwardLabel }} input
            }
          </label>
          <textarea
            #mainInput
            [id]="toolId + '-input'"
            class="input-field h-56 resize-y font-mono text-sm"
            [placeholder]="mode() === 'backward' && encodedLabel ? 'Paste ' + encodedLabel + ' to decode…' : placeholder"
            [ngModel]="editingInside() ? input() : displayInput()"
            (ngModelChange)="onInputChange($event, mainInput.selectionStart < $event.length)"
            (blur)="editingInside.set(false)"
          ></textarea>
          <p class="text-xs text-[var(--text-muted)]">{{ displayInput().length }} chars · {{ byteCount() }} bytes</p>
          @if (formatJson && mode() === 'forward') {
            <p class="text-xs text-[var(--text-muted)]">
              @if (!prettyJson()) {
                Encoding the original text, including whitespace.
              } @else if (displayInput() !== input()) {
                Encoding formatted JSON. Turn off auto-format to use the original text.
              } @else if (input()) {
                Encoding text as entered.
              } @else {
                JSON objects and arrays are formatted before encoding. Other text stays unchanged.
              }
            </p>
          }
        </div>
        <div class="space-y-1">
          <label class="form-label" [for]="toolId + '-output'">
            {{ encodedLabel ? (mode() === 'forward' ? encodedLabel + ' output' : 'Decoded text') : 'Output' }}
          </label>
          <textarea
            [id]="toolId + '-output'"
            class="input-field h-56 resize-y font-mono text-sm"
            readonly
            [ngModel]="displayOutput()"
          ></textarea>
          <div class="flex items-center justify-between gap-2">
            @if (error()) {
              <p role="alert" class="text-xs text-[var(--danger)]">{{ error() }}</p>
            } @else {
              <p class="text-xs text-[var(--text-muted)]">
                {{ displayOutput().length }} chars
                @if (displayOutput() !== output()) {
                  · Formatted JSON. Turn off auto-format to see the original text.
                }
              </p>
            }
            @if (encodedLabel) {
              <app-copy-button [text]="displayOutput()" label="Copy output" />
            }
          </div>
        </div>
      </div>

      <app-dev-history-panel [toolId]="toolId" (reuse)="onReuse($event)" />
    </app-dev-tool-shell>
  `,
})
export class TextTransformToolComponent implements OnInit, OnDestroy {
  @Input({ required: true }) title = '';
  @Input({ required: true }) description = '';
  @Input() icon = '';
  @Input({ required: true }) toolId = '';
  @Input() forwardLabel = 'Encode';
  @Input() backwardLabel = 'Decode';
  @Input({ required: true }) encodeFn!: (value: string) => string;
  @Input({ required: true }) decodeFn!: (value: string) => string;
  @Input() placeholder = 'Type or paste text…';
  @Input() encodedLabel = '';
  /** Opt in to formatting the plain-text side of the conversion. */
  @Input() formatJson?: (text: string) => string;
  @Input() example = '';

  @ViewChild('mainInput') private readonly mainInput?: ElementRef<HTMLTextAreaElement>;

  private readonly historyService = inject(DevHistoryService);
  private historyTimer: ReturnType<typeof setTimeout> | undefined;

  readonly mode = signal<TransformDirection>('forward');
  readonly input = signal('');
  readonly output = signal('');
  readonly error = signal<string | null>(null);
  readonly prettyJson = signal(true);
  // Defer rewriting the editor during an edit in the middle of a document to keep the caret in place.
  readonly editingInside = signal(false);
  readonly displayInput = computed(() =>
    this.formatJson && this.prettyJson() && this.mode() === 'forward' ? this.formatJson(this.input()) : this.input(),
  );
  readonly displayOutput = computed(() =>
    this.formatJson && this.prettyJson() && this.mode() === 'backward' ? this.formatJson(this.output()) : this.output(),
  );
  readonly byteCount = computed(() => new TextEncoder().encode(this.displayInput()).length);

  ngOnInit(): void {
    this.recompute();
  }

  ngOnDestroy(): void {
    clearTimeout(this.historyTimer);
  }

  onInputChange(value: string, editingInside = false): void {
    this.editingInside.set(!!this.formatJson && editingInside);
    this.input.set(value);
    this.recompute();
  }

  togglePrettyJson(): void {
    this.prettyJson.update((enabled) => !enabled);
    if (this.mode() === 'forward') this.recompute();
  }

  loadExample(): void {
    this.onInputChange(this.mode() === 'forward' ? this.example : this.encodeFn(this.example));
    this.mainInput?.nativeElement.focus();
  }

  onReuse(entry: DevHistoryEntry): void {
    this.onInputChange(entry.input);
    this.mainInput?.nativeElement.focus();
    this.mainInput?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  setMode(mode: TransformDirection): void {
    this.mode.set(mode);
    this.recompute();
  }

  swap(): void {
    const previousOutput = this.output();
    this.mode.set(this.mode() === 'forward' ? 'backward' : 'forward');
    if (!this.error()) {
      this.input.set(previousOutput);
    }
    this.recompute();
  }

  clear(): void {
    this.input.set('');
    this.recompute();
  }

  private recompute(): void {
    clearTimeout(this.historyTimer);
    const text = this.displayInput();
    if (!text) {
      this.output.set('');
      this.error.set(null);
      return;
    }
    try {
      const fn = this.mode() === 'forward' ? this.encodeFn : this.decodeFn;
      const result = fn(text);
      this.output.set(result);
      this.error.set(null);
      this.scheduleHistoryRecord(text, result);
    } catch (e) {
      this.output.set('');
      this.error.set(e instanceof Error ? e.message : String(e));
    }
  }

  private scheduleHistoryRecord(input: string, output: string): void {
    this.historyTimer = setTimeout(() => {
      void this.historyService.addEntry(this.toolId, input, output);
    }, HISTORY_DEBOUNCE_MS);
  }
}
