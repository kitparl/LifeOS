import { Component } from '@angular/core';
import { TextTransformToolComponent } from '../../shared/text-transform-tool.component';
import { base64Encode, base64Decode } from './encodings.util';

@Component({
  selector: 'app-base64-tool',
  standalone: true,
  imports: [TextTransformToolComponent],
  template: `
    <app-text-transform-tool
      toolId="base64"
      title="Base64 Encode / Decode"
      description="Convert UTF-8 text and JSON to Base64. Decode standard or URL-safe Base64."
      icon="binary"
      forwardLabel="Encode"
      backwardLabel="Decode"
      [encodeFn]="encode"
      [decodeFn]="decode"
      [formatJson]="formatJson"
      [example]="example"
      encodedLabel="Base64"
      placeholder="Type or paste text or JSON…"
    />
  `,
})
export class Base64ToolComponent {
  readonly example = '{"message":"Hello, LifeOS!","items":[1,2,3]}';
  readonly formatJson = formatJsonText;
  readonly encode = base64Encode;
  readonly decode = base64Decode;
}

function formatJsonText(text: string): string {
  if (!/^\s*[{[]/.test(text)) return text;
  try {
    JSON.parse(text);
  } catch {
    // Incomplete JSON and ordinary text are both valid encoder input.
    return text;
  }

  // Change only whitespace. Stringifying parsed JSON can round large IDs and drop duplicate keys.
  let depth = 0;
  // Cap indentation so deeply nested input cannot expand quadratically.
  const newline = () => '\n' + '  '.repeat(Math.min(depth, 32));
  return text.replace(/"(?:\\.|[^"\\])*"|\{\s*\}|\[\s*\]|\s+|[{}[\],:]/g, (token) => {
    switch (token[0]) {
      case '"': return token;
      case '{':
      case '[':
        if (token.length > 1) return token[0] + token.at(-1);
        depth++;
        return token + newline();
      case '}':
      case ']':
        depth--;
        return newline() + token;
      case ',': return ',' + newline();
      case ':': return ': ';
      default: return '';
    }
  });
}
