// Indonesian, Wawasan's highlights for a span (lib/highlights.ts, components/insights): the
// first language, so the others are checked against these keys.
const highlights = {
  highlights: {
    compare: 'Bandingkan dengan',
    compareTo: { before: 'Sebelumnya', yearAgo: 'Tahun ke tahun' },
    vsYearAgo: 'vs tahun lalu',
    changeBy: '{amount} dari {month}',
    legend: { now: 'Rentang ini', yearAgo: 'Setahun sebelumnya' },
    totalVsYearAgo: '{pct}% vs tahun lalu',
    kept: 'Tersisa {pct}% dari pemasukan',
    stats: {
      perDay: { spending: 'Keluar per hari', income: 'Masuk per hari' },
      days: '{n} hari',
      entries: 'Catatan',
      noCategory: '{n} tanpa kategori',
      topCategory: 'Kategori terbesar',
      biggest: { spending: 'Pengeluaran terbesar', income: 'Pemasukan terbesar' },
    },
    biggestTitle: { spending: 'Pengeluaran terbesar', income: 'Pemasukan terbesar' },
    weekday: {
      title: 'Per hari dalam seminggu',
      businessTitle: 'Omzet & biaya per hari',
      most: { spending: 'Paling banyak keluar hari {day}', income: 'Paling banyak masuk hari {day}' },
    },
  },
}

export default highlights
