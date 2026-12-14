// Ava's answers cite entries as [entry:<uuid>] and holdings as [holding:<uuid>] for its
// grounding check; people don't need them. The sources list shows the cited entries only.
const CITATION = /\s*\[(?:entry|holding):[0-9a-fA-F-]{36}\]/g
const ENTRY_CITATION = /\s*\[entry:[0-9a-fA-F-]{36}\]/g

export function withoutCitations(answer: string): string {
  return answer.replace(CITATION, '').trim()
}

// The different entries an answer cites, in the order it cites them.
export function citedEntryIds(answer: string): string[] {
  const ids = (answer.match(ENTRY_CITATION) ?? []).map((citation) => citation.trim().slice('[entry:'.length, -1))
  return [...new Set(ids)]
}
