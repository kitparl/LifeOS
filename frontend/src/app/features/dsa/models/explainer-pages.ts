import { PatternSummary } from './dsa.models';

/**
 * Lesson pages in public/dsa/pattern (see the README there).
 * A missing file would answer with the app itself, so problems that have a page are listed here.
 */
const PROBLEM_PAGES: Readonly<Record<string, readonly string[]>> = {
  '01-two-pointers': [
    '3sum',
    'remove-nth-node-from-end-of-list',
    'sort-colors',
    'reverse-words-in-a-string',
    'valid-palindrome',
    'valid-word-abbreviation',
    'valid-palindrome-ii',
    'lowest-common-ancestor-of-a-binary-tree-iii',
    'strobogrammatic-number',
    'minimum-number-of-moves-to-make-palindrome',
    'next-palindrome-using-same-digits',
    'count-subarrays-with-fixed-bounds',
    'find-the-lexicographically-largest-string-from-box-ii',
    'get-the-maximum-score',
    'create-maximum-number',
    'append-characters-to-string-to-make-subsequence',
    'squares-of-a-sorted-array',
    'reverse-string',
    'intersection-of-two-linked-lists',
    'partition-labels',
    'remove-element',
    'string-compression',
    'rotate-array',
    'next-permutation',
    'remove-duplicates-from-sorted-array',
    'reverse-vowels-of-a-string',
    'is-subsequence',
    'merge-strings-alternately',
    'compare-version-numbers',
    'move-zeroes',
    'longest-subarray-of-1-s-after-deleting-one-element',
    'backspace-string-compare',
    'next-greater-element-iii',
    'rotating-the-box',
    'count-the-number-of-fair-pairs',
    'remove-duplicates-from-sorted-list-ii',
    'sum-of-square-numbers',
  ],
  '02-fast-and-slow-pointers': [
    'happy-number',
    'linked-list-cycle',
    'middle-of-the-linked-list',
    'circular-array-loop',
    'find-the-duplicate-number',
    'palindrome-linked-list',
    'linked-list-cycle-iii',
    'linked-list-cycle-iv',
    'maximum-twin-sum-of-a-linked-list',
    'split-a-circular-linked-list',
  ],
  '03-sliding-window': [
    'longest-repeating-character-replacement',
    'minimum-window-substring',
    'longest-substring-without-repeating-characters',
    'best-time-to-buy-and-sell-stock',
    'repeated-dna-sequences',
    'sliding-window-maximum',
    'minimum-window-subsequence',
    'minimum-size-subarray-sum',
    'fruit-into-baskets',
    'frequency-of-the-most-frequent-element',
    'maximum-average-subarray-i',
    'diet-plan-performance',
    'subarrays-with-k-different-integers',
    'count-subarrays-with-score-less-than-k',
    'count-substrings-with-k-frequency-characters-ii',
    'substring-with-concatenation-of-all-words',
    'binary-subarrays-with-sum',
    'permutation-in-string',
    'number-of-substrings-containing-all-three-characters',
    'find-the-index-of-the-first-occurrence-in-a-string',
    'max-consecutive-ones-iii',
    'longest-subarray-with-diff-at-most-limit',
    'subarray-product-less-than-k',
    'count-number-of-nice-subarrays',
  ],
  '04-intervals': [
    'merge-intervals',
    'insert-interval',
    'meeting-rooms-ii',
    'interval-list-intersections',
    'employee-free-time',
    'task-scheduler',
    'remove-covered-intervals',
    'count-days-without-meetings',
    'car-pooling',
    'data-stream-as-disjoint-intervals',
    'minimum-interval-to-include-each-query',
  ],
};

export function patternExplainerPage(pattern: Pick<PatternSummary, 'number' | 'slug'>): string {
  return `${String(pattern.number).padStart(2, '0')}-${pattern.slug}/index.html`;
}

/** The lesson page of a problem, or null when it has none. */
export function problemExplainerPage(slug: string): string | null {
  const folder = Object.keys(PROBLEM_PAGES).find((name) => PROBLEM_PAGES[name].includes(slug));
  return folder ? `${folder}/${slug}.html` : null;
}
