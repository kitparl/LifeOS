import { Component, input } from '@angular/core';
import { LucideDynamicIcon } from '@lucide/angular';
import { LeetCodeLink } from '../models/dsa.models';

@Component({
  selector: 'app-dsa-leetcode-link',
  standalone: true,
  imports: [LucideDynamicIcon],
  template: `
    <a
      class="btn-ghost !min-h-8 !px-2 text-xs"
      [href]="link().url"
      target="_blank"
      rel="noopener noreferrer"
      [attr.aria-label]="(link().related ? 'Related on LeetCode for ' + problemTitle() : 'Open ' + problemTitle() + ' on LeetCode') + ' (opens in a new tab)'"
      data-testid="dsa-leetcode-link"
    >
      @if (compact()) {
        {{ link().related ? 'Related' : 'Open' }}
      } @else {
        {{ link().related ? 'Related on LeetCode' : 'LeetCode' }}
      }
      <svg class="h-3.5 w-3.5 shrink-0" lucideIcon="external-link" aria-hidden="true"></svg>
    </a>
  `,
})
export class LeetCodeLinkComponent {
  readonly link = input.required<LeetCodeLink>();
  readonly problemTitle = input.required<string>();
  readonly compact = input(false);
}
