// Split a file into reviewable chunks. Below TARGET_LINES → one chunk.
// Above → split on top-level function/class/export boundaries, never mid-construct.
//
// Each chunk records `lineStart` (1-indexed real source line) so issue citations
// from the model land on real file lines, not chunk-local ones.

const TARGET_LINES = 200; // preferred chunk size
const HARD_CAP_LINES = 400; // hard split if no boundary found within cap

export interface Chunk {
  content: string;
  lineStart: number; // real source line of first line (1-indexed)
  lineEnd: number; // real source line of last line (inclusive)
}

// Heuristic: a line is a top-level boundary if it starts (zero indent) with
// a function/class/export declaration AND the previous line is blank or comment.
function isBoundary(prev: string | undefined, cur: string): boolean {
  if (
    prev !== undefined &&
    prev.trim() !== "" &&
    !prev.trim().startsWith("//") &&
    !prev.trim().startsWith("#")
  ) {
    return false;
  }
  return (
    // JS/TS
    /^(export\s+(default\s+)?)?(async\s+)?(function|class)\s/.test(cur) ||
    /^export\s+(const|let|var|interface|type|enum)\s/.test(cur) ||
    /^(const|let|var)\s+\w+\s*=\s*(async\s*)?\(/.test(cur) ||
    // Python
    /^(async\s+)?def\s/.test(cur) ||
    /^class\s/.test(cur) ||
    // Go
    /^func\s/.test(cur) ||
    // Rust
    /^(pub\s+)?(async\s+)?fn\s/.test(cur) ||
    /^impl[\s<]/.test(cur) ||
    // Java / C# / Kotlin / Swift
    /^(public|private|protected|internal|fileprivate)\s+(static\s+)?(final\s+)?(class|interface|fun|func|void|enum|struct)\s/.test(
      cur,
    ) ||
    // Ruby / PHP
    /^def\s/.test(cur) ||
    /^function\s/.test(cur)
  );
}

export function chunkFile(content: string): Chunk[] {
  const lines = content.split("\n");
  if (lines.length <= TARGET_LINES) {
    return [{ content, lineStart: 1, lineEnd: lines.length }];
  }

  // Collect candidate boundary line indices.
  const boundaries: number[] = [0];
  for (let i = 1; i < lines.length; i++) {
    if (isBoundary(lines[i - 1], lines[i])) boundaries.push(i);
  }
  boundaries.push(lines.length); // sentinel

  const chunks: Chunk[] = [];
  let chunkStart = 0;

  for (let i = 1; i < boundaries.length; i++) {
    const next = boundaries[i];
    const chunkSize = next - chunkStart;

    if (chunkSize >= TARGET_LINES || next === lines.length) {
      // Emit chunk [chunkStart, next) — but if it exceeds hard cap, hard-split.
      let emitStart = chunkStart;
      while (next - emitStart > HARD_CAP_LINES) {
        const emitEnd = emitStart + HARD_CAP_LINES;
        chunks.push({
          content: lines.slice(emitStart, emitEnd).join("\n"),
          lineStart: emitStart + 1,
          lineEnd: emitEnd,
        });
        emitStart = emitEnd;
      }
      if (next > emitStart) {
        chunks.push({
          content: lines.slice(emitStart, next).join("\n"),
          lineStart: emitStart + 1,
          lineEnd: next,
        });
      }
      chunkStart = next;
    }
  }

  return chunks;
}
