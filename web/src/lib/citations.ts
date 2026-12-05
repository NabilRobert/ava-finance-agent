// Ava's answers cite entries as [entry:<uuid>] for its grounding check; people don't need them.
const CITATION = /\s*\[entry:[0-9a-fA-F-]{36}\]/g

export function withoutCitations(answer: string): string {
  return answer.replace(CITATION, '').trim()
}

// How many different entries an answer cites: "Dijawab dari 2 catatanmu".
export function citedEntryCount(answer: string): number {
  return new Set(answer.match(CITATION)?.map((citation) => citation.trim())).size
}
