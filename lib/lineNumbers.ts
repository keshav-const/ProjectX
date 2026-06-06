// Prefix every line of source with its 1-indexed line number, padded so the prefix
// width is constant. Sent to the model so issue line citations are grounded.
//
// startLine: the real source line number of the first line in `code`. For a
// whole-file analysis pass 1 (default); for a chunk starting at line 250 pass 250,
// so issue citations reference real file lines, not chunk-local lines.
export function withLineNumbers(code: string, startLine = 1): string {
  const lines = code.split("\n");
  const maxLineNo = startLine + lines.length - 1;
  const width = String(maxLineNo).length;
  return lines
    .map(
      (line, i) =>
        `${String(startLine + i).padStart(width, " ")}| ${line}`,
    )
    .join("\n");
}
