import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { ImageRendererComponent } from './image-renderer.component';

const IMAGE = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"/>';

/** Same flex row the universal viewer puts its renderers in. */
@Component({
  standalone: true,
  imports: [ImageRendererComponent],
  template: `<div style="display: flex; width: 600px; height: 400px"><app-image-renderer [src]="src" /></div>`,
})
class FlexRowHostComponent {
  readonly src = IMAGE;
}

describe('ImageRendererComponent layout', () => {
  it('centres the image in the viewer', async () => {
    const fixture = TestBed.createComponent(FlexRowHostComponent);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    const img = el.querySelector('img')!;
    await img.decode();

    const viewer = el.querySelector('div')!.getBoundingClientRect();
    const box = img.getBoundingClientRect();
    expect(box.left - viewer.left).toBeCloseTo(250, 0);
    expect(box.top - viewer.top).toBeCloseTo(150, 0);
  });
});
