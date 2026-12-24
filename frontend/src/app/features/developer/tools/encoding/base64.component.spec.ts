import { signal } from '@angular/core';
import { ComponentFixture, fakeAsync, flushMicrotasks, TestBed, tick } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { By } from '@angular/platform-browser';
import { NAV_LUCIDE_ICON_PROVIDERS } from '../../../../shared/layout/nav-lucide';
import { CopyButtonComponent } from '../../shared/copy-button.component';
import { DevHistoryService } from '../../shared/dev-history.service';
import { Base64ToolComponent } from './base64.component';
import { base64Decode, base64Encode } from './encodings.util';

describe('Base64ToolComponent', () => {
  let fixture: ComponentFixture<Base64ToolComponent>;
  let input: HTMLTextAreaElement;
  let output: HTMLTextAreaElement;
  let autoFormat: HTMLInputElement;

  function render(): void {
    fixture.detectChanges();
    flushMicrotasks();
    fixture.detectChanges();
  }

  function enter(text: string, caret = text.length): void {
    input.value = text;
    input.setSelectionRange(caret, caret);
    input.dispatchEvent(new Event('input'));
    render();
  }

  function click(label: string): void {
    const buttons: HTMLButtonElement[] = Array.from(fixture.nativeElement.querySelectorAll('button'));
    buttons.find(button => button.textContent?.trim() === label)!.click();
    render();
  }

  beforeEach(fakeAsync(() => {
    TestBed.configureTestingModule({
      imports: [Base64ToolComponent],
      providers: [
        provideRouter([]), ...NAV_LUCIDE_ICON_PROVIDERS,
        { provide: DevHistoryService, useValue: { getHistory: () => signal([]), addEntry: jasmine.createSpy() } },
      ],
    });
    fixture = TestBed.createComponent(Base64ToolComponent);
    render();
    input = fixture.nativeElement.querySelector('#base64-input');
    output = fixture.nativeElement.querySelector('#base64-output');
    autoFormat = fixture.nativeElement.querySelector('input[type=checkbox]');
  }));

  it('encodes formatted JSON and restores the exact original on request', fakeAsync(() => {
    const original = '  {"items":[1, {}, []]} ';
    enter(original);
    expect(input.value).toBe(JSON.stringify(JSON.parse(original), null, 2));
    expect(base64Decode(output.value)).toBe(input.value);
    autoFormat.click();
    render();
    expect(input.value).toBe(original);
    expect(base64Decode(output.value)).toBe(original);
  }));

  it('preserves large numbers, repeated keys and escaped punctuation inside strings', fakeAsync(() => {
    enter('[{"id":9007199254740993,"id":"a\\", ] : {"}]');
    expect(base64Decode(output.value)).toBe('[\n  {\n    "id": 9007199254740993,\n    "id": "a\\", ] : {"\n  }\n]');
  }));

  it('leaves ordinary text, incomplete JSON and whitespace alone', fakeAsync(() => {
    for (const text of ['  Hello 🌍\n', '{"unfinished":', '  123  ', '  \t']) {
      enter(text);
      expect(input.value).toBe(text);
      expect(base64Decode(output.value)).toBe(text);
    }
  }));

  it('keeps the caret in place during edits and formats the editor on blur', fakeAsync(() => {
    enter('[1,2]', 2);
    expect(input.selectionStart).toBe(2);
    expect(input.value).toBe('[1,2]');
    input.dispatchEvent(new Event('blur'));
    render();
    expect(input.value).toBe('[\n  1,\n  2\n]');
    expect(base64Decode(output.value)).toBe(input.value);
  }));

  it('updates decode guidance, formats the result and clears stale output on errors', fakeAsync(() => {
    click('Decode');
    expect(input.placeholder).toContain('decode');
    const copy: CopyButtonComponent = fixture.debugElement.query(By.directive(CopyButtonComponent)).componentInstance;
    enter(base64Encode('[true]'));
    expect(output.value).toBe('[\n  true\n]');
    expect(copy.text).toBe(output.value);
    autoFormat.click();
    render();
    expect(output.value).toBe('[true]');
    expect(copy.text).toBe(output.value);
    enter('!!!');
    expect(output.value).toBe('');
    expect(copy.text).toBe('');
    expect(fixture.nativeElement.querySelector('[role=alert]').textContent).toContain('Invalid Base64');
  }));

  it('provides examples in both modes and cancels pending history on clear', fakeAsync(() => {
    click('Try example');
    expect(base64Decode(output.value)).toBe(input.value);
    const formatted = input.value;
    click('Swap');
    expect(output.value).toBe(formatted);
    click('Clear');
    expect(input.value).toBe('');
    expect(output.value).toBe('');
    tick(1000);
    expect(TestBed.inject(DevHistoryService).addEntry).not.toHaveBeenCalled();
    click('Try example');
    expect(output.value).toBe(formatted);
  }));
});
