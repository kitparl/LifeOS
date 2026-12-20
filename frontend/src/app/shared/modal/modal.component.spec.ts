import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ModalComponent } from './modal.component';

@Component({
  standalone: true,
  imports: [ModalComponent],
  template: `
    <app-modal [open]="confirm" (closed)="confirm = false" />
    <app-modal [open]="details" (closed)="details = false" />
  `,
})
class StackedDialogsComponent {
  confirm = false;
  details = false;
}

describe('ModalComponent', () => {
  let fixture: ComponentFixture<StackedDialogsComponent>;

  beforeEach(() => {
    fixture = TestBed.createComponent(StackedDialogsComponent);
  });

  function set(state: Partial<StackedDialogsComponent>): void {
    Object.assign(fixture.componentInstance, state);
    fixture.detectChanges();
  }

  function pressEscape(): void {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    fixture.detectChanges();
  }

  it('closes one dialog per Escape, the top one first', () => {
    set({ details: true });
    set({ confirm: true });
    pressEscape();
    expect(fixture.componentInstance.confirm).toBeFalse();
    expect(fixture.componentInstance.details).toBeTrue();
    expect(document.body.style.overflow).toBe('hidden');

    pressEscape();
    expect(fixture.componentInstance.details).toBeFalse();
    expect(document.body.style.overflow).toBe('');
  });

  it('unlocks the page when a dialog is removed while open', () => {
    set({ details: true });
    fixture.destroy();
    expect(document.body.style.overflow).toBe('');
  });
});
