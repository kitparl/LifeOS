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
};

export function patternExplainerPage(pattern: Pick<PatternSummary, 'number' | 'slug'>): string {
  return `${String(pattern.number).padStart(2, '0')}-${pattern.slug}/index.html`;
}

/** The lesson page of a problem, or null when it has none. */
export function problemExplainerPage(slug: string): string | null {
  const folder = Object.keys(PROBLEM_PAGES).find((name) => PROBLEM_PAGES[name].includes(slug));
  return folder ? `${folder}/${slug}.html` : null;
}
