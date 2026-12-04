/** Remove common Markdown decoration while preserving meaningful punctuation. */
export function formatAnswerText(content: string): string {
  return content
    .replace(/[\u200B-\u200D\uFEFF]/g, "")
    .replace(/```[\w+-]*\s*/g, "")
    .replace(/```/g, "")
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")
    .replace(/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/gm, "")
    .replace(/\*\*|__|~~|`/g, "")
    .replace(/(^|\s)[*+-]\s+(?=\S)/gm, "$1")
    .replace(/\\([\\`*_{}\[\]()#+.!>|-])/g, "$1")
    .replace(/^\s*\|(?:\s*:?-+:?\s*\|)+\s*$/gm, "")
    .replace(/^\s*\|(.+?)\|\s*$/gm, (_line, row: string) =>
      row.split("|").map((cell) => cell.trim()).filter(Boolean).join("  ·  ")
    )
    .replace(/[ \t]{2,}/g, " ")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}
