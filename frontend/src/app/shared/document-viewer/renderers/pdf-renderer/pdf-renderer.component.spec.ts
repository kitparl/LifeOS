import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { PdfRendererComponent } from './pdf-renderer.component';

/** Same flex row the universal viewer puts its renderers in. */
@Component({
  standalone: true,
  imports: [PdfRendererComponent],
  template: `<div style="display: flex; width: 600px; height: 400px"><app-pdf-renderer /></div>`,
})
class FlexRowHostComponent {}

describe('PdfRendererComponent layout', () => {
  it('fills the viewer, so the page is not fitted to its own content width', () => {
    const fixture = TestBed.createComponent(FlexRowHostComponent);
    fixture.detectChanges();

    const container = (fixture.nativeElement as HTMLElement).querySelector<HTMLElement>('.pdf-renderer')!;
    expect(container.clientWidth).toBe(600);
    expect(container.clientHeight).toBe(400);
  });
});
