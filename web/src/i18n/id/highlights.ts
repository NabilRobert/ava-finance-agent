// Indonesian, Wawasan's highlights for a span (lib/highlights.ts, components/insights): the
// first language, so the others are checked against these keys.
const highlights = {
  charts: {
    kind: 'Jenis grafik',
    bars: 'Batang',
    line: 'Garis',
    pace: 'Laju bulan ini',
    paceNote: 'Pengeluaran yang terkumpul per tanggal',
    paceSummary: 'Tanggal {day}: {amount}. {prev} di tanggal yang sama {prevSoFar}, sebulan penuh {prevTotal}.',
    paceChange: '{change} dibanding tanggal yang sama di {prev}.',
    paceAria:
      'Pengeluaran kumulatif: {month} {amount} sampai tanggal {day}, {prev} {prevSoFar} di tanggal yang sama dan {prevTotal} sebulan penuh',
  },
  highlights: {
    compare: 'Bandingkan dengan',
    compareTo: { before: 'Sebelumnya', yearAgo: 'Tahun ke tahun' },
    vsYearAgo: 'vs tahun lalu',
    changeBy: '{amount} dari {month}',
    legend: { now: 'Rentang ini', yearAgo: 'Setahun sebelumnya' },
    totalVsYearAgo: '{pct}% vs tahun lalu',
    kept: 'Tersisa {pct}% dari pemasukan',
    spentOfIncome: '{pct}% dari pemasukan',
    overBy: 'Melebihi pemasukan {pct}%',
    stats: {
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
