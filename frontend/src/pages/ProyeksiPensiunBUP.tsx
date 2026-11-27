import React, { useEffect, useState } from "react";
import {
  ComposedChart, LineChart, Line, Bar, BarChart, PieChart, Pie, Cell, LabelList,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, ReferenceLine,
} from "recharts";
import { AlertTriangle, ChevronLeft, ChevronRight, Info, Loader2, Bot } from "lucide-react";
import { C, GRAD } from "../lib/constants";
import { Card, SectionTitle, PageHeader, ChartTip } from "../lib/ui";

// Sesuaikan jika base URL API-mu berbeda / dikelola lewat file .env frontend
const API_BASE_URL = (import.meta as any).env?.VITE_API_BASE_URL || "http://localhost:8000";

// ============================================================
// Tipe data — GET /api/dashboard/pensiun-bup
// ============================================================
// Halaman ini hanya menyajikan PROYEKSI pensiun (kapan, siapa, di mana,
// apa yang jatuh tempo). Skor ketahanan/kritis per OPD sengaja TIDAK
// dihitung atau ditampilkan di sini: itu milik Perbandingan Antar OPD.
// Yang ditampilkan di sini murni fakta dari kolom BUP (jumlah & persentase).

type StatusFilter = "SEMUA" | "PNS" | "PPPK" | "PPPK PW";

interface Kpi {
  pensiun_tahun_ini: { tahun: number; total: number };
  kumulatif_5_tahun: { dari_tahun: number; sampai_tahun: number; total: number };
  tahun_puncak: { tahun: number; total: number };
  klaster_terbanyak: { nama: string; total: number; persen: number } | null;
  opd_tertinggi: { nama: string | null; total_5_tahun: number };
  top5_opd_persen_dari_total: number;
}
interface Lonjakan { dari_tahun: number; ke_tahun: number; pct: number }
interface TrenRow {
  year: string; total: number; kumulatif: number; kumulatif_persen: number;
  pns: number; pppk: number; pppk_pw: number;
}
interface KlasterRow {
  klaster: string; y: number[]; total: number; total_5_tahun?: number; persen_dari_total: number;
  puncak_tahun: number; puncak_total: number;
}
// Satu baris per OPD; y = jumlah pensiun per tahun pada jendela 5 tahun.
interface OpdBeban {
  opd: string;
  total: number;            // total pensiun pada jendela 5 tahun
  total_asn_opd: number;    // seluruh pegawai OPD (mengikuti filter jenis)
  persen_pegawai: number;   // total / total pegawai Jawa Timur * 100
  puncak_tahun: number | null;
  y: number[];
}
interface AgendaBulan { label: string; year: number; month: number; total: number }
interface Agenda {
  tanggal_acuan: string; dari: string; sampai: string; total: number; rata_rata_per_bulan: number;
  bulan_puncak: { label: string; total: number } | null; bulan: AgendaBulan[];
}
interface Resp {
  kpi: Kpi | null;
  lonjakan: Lonjakan | null;
  filter_status: string | null;
  chart_tren: TrenRow[];
  opd_beban?: OpdBeban[];
  total_asn_provinsi?: number;  // seluruh pegawai Jawa Timur (penyebut persentase)
  klaster_heatmap: { years: string[]; rows: KlasterRow[] } | null;
  agenda_bulanan: Agenda | null;
}

interface AiInsightItem { level: "critical" | "warning" | "info"; text: string }
interface AiInsightResponse {
  headline: string; insights: AiInsightItem[]; generated_at: string;
  cached: boolean; stale: boolean; stale_reason?: string;
}

const numId = (n: number) => n.toLocaleString("id-ID");
const pctId = (n: number) => n.toLocaleString("id-ID", { maximumFractionDigits: 1 });

// Warna jenis ASN dipakai konsisten di grafik tren dan pie (sama dengan Beranda:
// PNS biru, PPPK teal, PPPK Paruh Waktu ungu).
const JENIS = [
  { key: "pns" as const, label: "PNS", color: C.blue },
  { key: "pppk" as const, label: "PPPK", color: C.teal },
  { key: "pppk_pw" as const, label: "PPPK Paruh Waktu", color: C.purple },
];

const STATUS_OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: "SEMUA", label: "Semua ASN" },
  { value: "PNS", label: "PNS" },
  { value: "PPPK", label: "PPPK" },
  { value: "PPPK PW", label: "PPPK Paruh Waktu" },
];

const OPD_ROWS_PER_PAGE = 10;

const fmtTanggal = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("id-ID", { day: "numeric", month: "long", year: "numeric" });

const potong = (s: string, n = 26) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

// Satu kalimat "pertanyaan yang dijawab" di bawah judul kartu, supaya tiap
// bagian jelas tujuannya.
const Tujuan = ({ children }: { children: React.ReactNode }) => (
  <p className="text-[11px] text-gray-400 italic mt-0.5 mb-2">{children}</p>
);

const PensiunPage = ({ onLihatOpd }: { onLihatOpd?: (namaOpd: string) => void }) => {
  const [data, setData] = useState<Resp | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("SEMUA");

  const [opdPage, setOpdPage] = useState(0);

  const [aiInsight, setAiInsight] = useState<AiInsightResponse | null>(null);
  const [aiLoading, setAiLoading] = useState(true);
  const [aiError, setAiError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      try {
        setLoading(true);
        setError(null);
        const qs = statusFilter === "SEMUA" ? "" : `?status=${encodeURIComponent(statusFilter)}`;
        const res = await fetch(`${API_BASE_URL}/api/dashboard/pensiun-bup${qs}`, { signal: controller.signal });
        if (!res.ok) throw new Error(`Gagal memuat data (status ${res.status})`);
        setData(await res.json());
        setOpdPage(0);
      } catch (err) {
        if ((err as Error).name !== "AbortError") setError((err as Error).message || "Gagal memuat data dari server");
      } finally {
        setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [statusFilter]);

  // Insight AI dimuat terpisah; kalau gagal, kartu rekomendasi memakai narasi otomatis.
  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      try {
        setAiLoading(true);
        setAiError(false);
        const qs = statusFilter === "SEMUA" ? "" : `?status=${encodeURIComponent(statusFilter)}`;
        const res = await fetch(`${API_BASE_URL}/api/insights/pensiun-bup${qs}`, { signal: controller.signal });
        if (!res.ok) throw new Error(`Gagal memuat insight (status ${res.status})`);
        const json: AiInsightResponse = await res.json();
        setAiInsight(json.headline || json.insights.length > 0 ? json : null);
      } catch (err) {
        if ((err as Error).name !== "AbortError") { setAiInsight(null); setAiError(true); }
      } finally {
        setAiLoading(false);
      }
    })();
    return () => controller.abort();
  }, [statusFilter]);

  if (loading) {
    return (
      <div className="p-6 flex items-center justify-center h-64 text-gray-400 gap-2">
        <Loader2 size={18} className="animate-spin" />
        <span className="text-sm">Memuat data proyeksi pensiun…</span>
      </div>
    );
  }
  if (error || !data || !data.kpi) {
    return (
      <div className="p-6">
        <div className="flex items-start gap-3 bg-red-50 border border-red-200 rounded-2xl px-4 py-3">
          <AlertTriangle size={15} className="text-red-500 flex-shrink-0 mt-0.5" />
          <p className="text-sm text-red-800 leading-snug">{error || "Data proyeksi pensiun belum tersedia."}</p>
        </div>
      </div>
    );
  }

  const { kpi, lonjakan, chart_tren, klaster_heatmap, agenda_bulanan } = data;
  const opdBeban = data.opd_beban ?? [];

  // ---------- Turunan data ----------
  const tahunAwal = chart_tren[0]?.year;
  const tahunAkhir = chart_tren[chart_tren.length - 1]?.year;
  const tahunJendela = kpi.kumulatif_5_tahun.sampai_tahun;
  const dariJendela = kpi.kumulatif_5_tahun.dari_tahun;
  const labelTahunJendela = Array.from({ length: tahunJendela - dariJendela + 1 }, (_, i) => dariJendela + i);

  const rataTahunan = Math.round(chart_tren.reduce((s, r) => s + r.total, 0) / Math.max(chart_tren.length, 1));
  const rasioPuncak = rataTahunan ? (kpi.tahun_puncak.total / rataTahunan).toFixed(1).replace(".", ",") : "—";

  const jenisAda = JENIS.filter(j => chart_tren.some(r => r[j.key] > 0));

  // Komposisi jenis ASN pada jendela 5 tahun
  const jendela = chart_tren.filter(r => Number(r.year) <= tahunJendela);
  const komposisi = JENIS
    .map(j => ({ name: j.label, total: jendela.reduce((s, r) => s + r[j.key], 0), color: j.color }))
    .filter(j => j.total > 0);
  const totalKomposisi = komposisi.reduce((s, j) => s + j.total, 0);
  const persenPns = totalKomposisi ? Math.round(((komposisi.find(j => j.name === "PNS")?.total ?? 0) * 100) / totalKomposisi) : 0;

  // Klaster pada jendela 5 tahun; urutan dari backend (Lainnya di akhir)
  const klasterData = (klaster_heatmap?.rows ?? []).map(r => ({
    nama: r.klaster,
    total: r.total_5_tahun ?? r.y.slice(0, labelTahunJendela.length).reduce((a, b) => a + b, 0),
  }));
  const adaKomposisi = komposisi.length > 1; // satu jenis saja (tab PNS/PPPK/PPPK PW) = pie tidak informatif

  // Berapa % pegawai provinsi yang pensiun dalam 5 tahun
  const totalPegawaiProv = data.total_asn_provinsi ?? 0;
  const persenProv = totalPegawaiProv ? (kpi.kumulatif_5_tahun.total * 100) / totalPegawaiProv : 0;

  // Tabel OPD: urut sesuai pilihan, pagination
  const opdUrut = [...opdBeban].sort((a, b) => b.total - a.total);
  const opdTotalPages = Math.max(1, Math.ceil(opdUrut.length / OPD_ROWS_PER_PAGE));
  const opdPageSafe = Math.min(opdPage, opdTotalPages - 1);
  const opdRows = opdUrut.slice(opdPageSafe * OPD_ROWS_PER_PAGE, (opdPageSafe + 1) * OPD_ROWS_PER_PAGE);
  const maxCell = Math.max(1, ...opdBeban.flatMap(o => o.y));
  const maxPersen = Math.max(1, ...opdBeban.map(o => o.persen_pegawai));
  const opdTerbanyak = opdUrut[0];

  const filterLabel = STATUS_OPTIONS.find(o => o.value === statusFilter)?.label ?? "Semua ASN";

  const kpiCards = [
    { label: `Pensiun Tahun Ini (${kpi.pensiun_tahun_ini.tahun})`, val: numId(kpi.pensiun_tahun_ini.total), sub: "Estimasi ASN · tahun berjalan", color: C.blue },
    {
      label: `Kumulatif 5 Tahun (${dariJendela}–${tahunJendela})`, val: numId(kpi.kumulatif_5_tahun.total),
      sub: totalPegawaiProv ? `${pctId(persenProv)}% dari seluruh pegawai` : "Total ASN pensiun dalam 5 tahun",
      color: C.coral,
    },
    { label: "Tahun Puncak Pensiun", val: String(kpi.tahun_puncak.tahun), sub: `${numId(kpi.tahun_puncak.total)} ASN`, color: C.amber },
    {
      label: "Klaster Jabatan Terbanyak", val: kpi.klaster_terbanyak?.nama ?? "—",
      sub: kpi.klaster_terbanyak ? `${pctId(kpi.klaster_terbanyak.persen)}% dari seluruh pensiun ${tahunAwal}–${tahunAkhir}` : "Data klaster belum tersedia",
      color: C.teal,
    },
  ];

  return (
    <div className="p-6 space-y-5">
      <PageHeader
        title="Proyeksi Pensiun (BUP)"
        subtitle={`Estimasi ASN memasuki batas usia pensiun berdasarkan kolom bup (${tahunAwal}–${tahunAkhir}) · ${filterLabel}`}
        crumbs={["Proyeksi Pensiun (BUP)"]}
      />

      {/* Filter jenis kepegawaian: gaya segmented control sama dengan tab di Perbandingan Antar OPD */}
      <div className="flex gap-1 bg-gray-100 rounded-xl p-1 w-fit">
        {STATUS_OPTIONS.map(({ value, label }) => (
          <button key={value} onClick={() => setStatusFilter(value)}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
              statusFilter === value ? "bg-white shadow-sm text-blue-700" : "text-gray-500 hover:text-gray-700"
            }`}>
            {label}
          </button>
        ))}
      </div>

      {/* KPI */}
      <div className="grid grid-cols-4 gap-4">
        {kpiCards.map(({ label, val, sub, color }) => (
          <Card key={label} hover>
            <p className="text-xs text-gray-500 mb-1 flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full flex-shrink-0" style={{ backgroundColor: color }} />
              {label}
            </p>
            <p className="text-2xl font-black text-gray-900 leading-tight truncate" title={val} style={{ fontFamily: "var(--font-display)" }}>{val}</p>
            <p className="text-xs text-gray-400 mt-1 leading-snug">{sub}</p>
          </Card>
        ))}
      </div>

      {lonjakan && lonjakan.pct > 0 && (
        <div className="flex items-start gap-3 bg-orange-50 border border-orange-200 rounded-2xl px-4 py-3">
          <AlertTriangle size={15} className="text-orange-500 flex-shrink-0 mt-0.5" />
          <p className="text-sm text-orange-800 leading-snug">
            <strong>Lonjakan tajam {lonjakan.dari_tahun} → {lonjakan.ke_tahun} (+{lonjakan.pct}%)</strong> — kenaikan proyeksi pensiun terbesar pada rentang data ini.
          </p>
        </div>
      )}

      {/* ── 1. KAPAN: tren per tahun ── */}
      <Card>
        <SectionTitle>Kapan Gelombang Pensiun Terjadi ({tahunAwal}–{tahunAkhir})</SectionTitle>
        <Tujuan>
          Puncak pada {kpi.tahun_puncak.tahun} ({numId(kpi.tahun_puncak.total)} ASN, ±{rasioPuncak}× rata-rata tahunan {numId(rataTahunan)}).
          Garis tebal = total pensiun per tahun; garis tipis = rincian per jenis kepegawaian; garis putus-putus (sumbu kanan) = persentase kumulatif dari seluruh pensiun {tahunAwal}–{tahunAkhir}.
        </Tujuan>
        <ResponsiveContainer width="100%" height={320}>
          <ComposedChart data={chart_tren} margin={{ top: 24, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#cbd5e1" strokeOpacity={0.6} />
            <XAxis dataKey="year" tick={{ fontSize: 11 }} axisLine={false} tickLine={false} />
            <YAxis yAxisId="kiri" tick={{ fontSize: 10 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => numId(v)} />
            <YAxis yAxisId="kanan" orientation="right" domain={[0, 100]} tick={{ fontSize: 10 }} axisLine={false} tickLine={false}
              tickFormatter={(v: number) => `${v}%`} />
            <Tooltip content={<ChartTip />} />
            <Legend iconSize={10} formatter={v => <span style={{ fontSize: 11 }}>{v}</span>} />
            <ReferenceLine yAxisId="kiri" x={String(kpi.tahun_puncak.tahun)} stroke={C.coral} strokeDasharray="4 2"
              label={{ value: "Puncak", position: "top", fill: C.coral, fontSize: 11, fontWeight: 700 }} />
            <Line yAxisId="kiri" type="monotone" dataKey="total" name="Total" stroke="#334155" strokeWidth={3} dot={{ r: 3 }} />
            {jenisAda.length > 1 && jenisAda.map(j => (
              <Line key={j.key} yAxisId="kiri" type="monotone" dataKey={j.key} name={j.label} stroke={j.color} strokeWidth={2} dot={false} />
            ))}
            <Line yAxisId="kanan" type="monotone" dataKey="kumulatif_persen" name="Kumulatif (%)" stroke="#94a3b8"
              strokeWidth={2} strokeDasharray="5 4" dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </Card>

      {/* ── 2. RINCIAN 12 BULAN TERDEKAT (zoom-in dari tren tahunan) ── */}
      {agenda_bulanan && (
        <Card>
          <SectionTitle>Rincian 12 Bulan Terdekat ({agenda_bulanan.dari} – {agenda_bulanan.sampai}) · {filterLabel}</SectionTitle>
          <Tujuan>
            {numId(agenda_bulanan.total)} ASN pensiun{agenda_bulanan.bulan_puncak ? `, terpadat di ${agenda_bulanan.bulan_puncak.label} (${numId(agenda_bulanan.bulan_puncak.total)} orang)` : ""}.
            Titik coral = bulan terpadat; garis putus-putus = rata-rata per bulan. Dihitung dari {fmtTanggal(agenda_bulanan.tanggal_acuan)}, tanggal acuan yang sama dengan Perbandingan Antar OPD.
          </Tujuan>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={agenda_bulanan.bulan} margin={{ top: 24, right: 16, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#cbd5e1" strokeOpacity={0.6} />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} axisLine={false} tickLine={false} interval={0} />
              <YAxis tick={{ fontSize: 10 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => numId(v)} />
              <Tooltip content={<ChartTip />} />
              <ReferenceLine y={agenda_bulanan.rata_rata_per_bulan} stroke="#94a3b8" strokeDasharray="4 3"
                label={{ value: `Rata-rata ${numId(agenda_bulanan.rata_rata_per_bulan)}`, position: "insideTopRight", fontSize: 10, fill: "#64748b" }} />
              <Line type="monotone" dataKey="total" name="ASN pensiun" stroke={C.blue} strokeWidth={2.5}
                dot={(p: any) => {
                  const puncak = p.payload.label === agenda_bulanan.bulan_puncak?.label;
                  return <circle key={p.key ?? p.index} cx={p.cx} cy={p.cy} r={puncak ? 6 : 4} fill={puncak ? C.coral : C.blue} stroke="#fff" strokeWidth={1.5} />;
                }}>
                <LabelList dataKey="total" position="top" formatter={(v: any) => numId(Number(v))}
                  style={{ fontSize: 10, fontWeight: 700, fill: "#374151", fontFamily: "var(--font-mono)" }} />
              </Line>
            </LineChart>
          </ResponsiveContainer>
        </Card>
      )}

      {/* ── 3. SIAPA: jenis kepegawaian + klaster ── */}
      <section className="grid gap-5" style={{ gridTemplateColumns: adaKomposisi ? "2fr 3fr" : "1fr" }}>
        {adaKomposisi && (
        <Card>
          <SectionTitle>Komposisi Pensiun per Jenis Kepegawaian ({dariJendela}–{tahunJendela})</SectionTitle>
          <Tujuan>
            Total {numId(totalKomposisi)} ASN. PNS, PPPK, dan PPPK Paruh Waktu diganti lewat jalur dan lead time berbeda, jadi komposisi ini menentukan jenis formasi yang harus disiapkan. {persenPns}% adalah PNS.
          </Tujuan>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie data={komposisi} dataKey="total" nameKey="name" innerRadius={55} outerRadius={95} paddingAngle={2}
                label={(p: any) => `${Math.round(p.percent * 100)}%`} labelLine={false}>
                {komposisi.map(k => <Cell key={k.name} fill={k.color} />)}
              </Pie>
              <Tooltip formatter={(v: any) => `${numId(Number(v))} ASN`} />
              <Legend iconSize={10} formatter={v => <span style={{ fontSize: 11 }}>{v}</span>} />
            </PieChart>
          </ResponsiveContainer>
        </Card>
        )}

        <Card>
          <SectionTitle>Klaster Jabatan yang Akan Pensiun ({dariJendela}–{tahunJendela})</SectionTitle>
          <Tujuan>Menunjukkan bidang pekerjaan yang paling banyak ditinggalkan, sebagai dasar prioritas formasi. Klaster di luar 8 terbesar digabung ke Lainnya.</Tujuan>
          <ResponsiveContainer width="100%" height={Math.max(280, klasterData.length * 34 + 30)}>
            <BarChart data={klasterData} layout="vertical" margin={{ top: 8, right: 48, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#cbd5e1" strokeOpacity={0.6} />
              <XAxis type="number" tick={{ fontSize: 10 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => numId(v)} />
              <YAxis type="category" dataKey="nama" width={150} tick={{ fontSize: 10 }} axisLine={false} tickLine={false}
                tickFormatter={(v: string) => potong(v)} />
              <Tooltip content={<ChartTip />} />
              <Bar dataKey="total" name="ASN pensiun" fill={C.blue} radius={[0, 4, 4, 0]}>
                <LabelList dataKey="total" position="right" formatter={(v: any) => numId(Number(v))}
                  style={{ fontSize: 10, fontWeight: 700, fill: "#374151", fontFamily: "var(--font-mono)" }} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </section>

      {/* ── 4. DI MANA: beban pensiun per OPD × tahun ── */}
      {opdBeban.length > 0 && (
        <Card className="p-0 overflow-hidden">
          <div className="px-5 py-3.5 border-b border-gray-100">
            <div className="flex items-center justify-between gap-3 flex-wrap">
              <SectionTitle>Beban Pensiun per OPD ({dariJendela}–{tahunJendela})</SectionTitle>
              <div className="flex items-center gap-3">
                <span className="text-[11px] text-gray-400 italic whitespace-nowrap">{opdBeban.length} OPD</span>
              </div>
            </div>
            <p className="text-xs text-gray-500 mt-1 leading-snug">
              Diurutkan dari jumlah pensiun terbanyak; terbanyak adalah <span className="font-semibold text-gray-700">{opdTerbanyak?.opd}</span> ({numId(opdTerbanyak?.total ?? 0)} orang, {pctId(opdTerbanyak?.persen_pegawai ?? 0)}% dari seluruh pegawai Jawa Timur).
              Warna sel makin pekat = makin banyak yang pensiun pada tahun itu.
            </p>
          </div>

          <table className="w-full">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200">
                <th className="px-4 py-3 text-left text-xs font-bold text-gray-500">OPD</th>
                {labelTahunJendela.map(t => (
                  <th key={t} className="px-2 py-3 text-center text-xs font-bold text-gray-500">{t}</th>
                ))}
                <th className="px-4 py-3 text-right text-xs font-bold text-gray-500">Total</th>
                <th className="px-4 py-3 text-left text-xs font-bold text-gray-500 w-36">% dari ASN Jatim</th>
                {onLihatOpd && <th className="px-3 py-3 w-8" />}
              </tr>
            </thead>
            <tbody>
              {opdRows.map(o => (
                <tr key={o.opd} className="border-b border-gray-100 last:border-0 hover:bg-gray-50">
                  <td className="px-4 py-2.5">
                    <p className="text-sm font-bold text-gray-900" title={o.opd}>{potong(o.opd, 40)}</p>
                    <p className="text-[10px] text-gray-400">{numId(o.total_asn_opd)} pegawai OPD</p>
                  </td>
                  {labelTahunJendela.map((t, i) => {
                    const v = o.y[i] ?? 0;
                    const ratio = v / maxCell;
                    return (
                      <td key={t} className="px-1 py-1.5">
                        <div className="relative rounded-md h-9 flex items-center justify-center overflow-hidden">
                          <div className="absolute inset-0" style={{ backgroundColor: C.blue, opacity: v ? 0.08 + ratio * 0.85 : 0 }} />
                          <span className={`relative text-xs font-bold ${ratio > 0.55 ? "text-white" : v ? "text-gray-800" : "text-gray-300"}`}
                            style={{ fontFamily: "var(--font-mono)" }}>
                            {v ? numId(v) : "–"}
                          </span>
                        </div>
                      </td>
                    );
                  })}
                  <td className="px-4 py-2.5 text-right text-sm font-black text-gray-900" style={{ fontFamily: "var(--font-mono)" }}>
                    {numId(o.total)}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-2">
                      <div className="w-16 h-1.5 bg-gray-100 rounded-full overflow-hidden flex-shrink-0">
                        <div className="h-full rounded-full" style={{ width: `${(o.persen_pegawai / maxPersen) * 100}%`, backgroundColor: C.coral }} />
                      </div>
                      <span className="text-sm font-black text-gray-900" style={{ fontFamily: "var(--font-mono)" }}>
                        {pctId(o.persen_pegawai)}%
                      </span>
                    </div>
                  </td>
                  {onLihatOpd && (
                    <td className="px-3 py-2.5 text-gray-400">
                      <button onClick={() => onLihatOpd(o.opd)} title="Lihat di Perbandingan Antar OPD" className="hover:text-blue-600">
                        <ChevronRight size={16} />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>

          {opdTotalPages > 1 && (
            <div className="px-5 py-2.5 border-t border-gray-100 flex items-center justify-between">
              <p className="text-xs text-gray-500">
                Menampilkan {opdPageSafe * OPD_ROWS_PER_PAGE + 1}–{Math.min((opdPageSafe + 1) * OPD_ROWS_PER_PAGE, opdUrut.length)} dari {opdUrut.length} OPD
              </p>
              <div className="flex items-center gap-1.5">
                <button onClick={() => setOpdPage(p => Math.max(0, p - 1))} disabled={opdPageSafe === 0}
                  className="p-2 rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 disabled:opacity-40 transition-colors">
                  <ChevronLeft size={14} />
                </button>
                <span className="text-xs font-bold text-gray-600 px-2">{opdPageSafe + 1} / {opdTotalPages}</span>
                <button onClick={() => setOpdPage(p => Math.min(opdTotalPages - 1, p + 1))} disabled={opdPageSafe >= opdTotalPages - 1}
                  className="p-2 rounded-lg border border-gray-200 text-gray-500 hover:bg-gray-50 disabled:opacity-40 transition-colors">
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          )}
        </Card>
      )}

      {/* ── Rekomendasi & Insight (gaya sama dengan Beranda) ── */}
      <section className="space-y-3">
        <h2 className="text-sm font-black text-gray-700 uppercase tracking-widest flex items-center gap-2">
          <Bot size={14} className="text-blue-500" />
          Rekomendasi &amp; Insight Utama
          {aiInsight && !aiLoading && (
            <span className="text-[10px] font-bold normal-case tracking-normal text-white bg-indigo-500 rounded-full px-2 py-0.5">AI</span>
          )}
        </h2>
        <div className="flex items-start gap-4 bg-slate-800 rounded-2xl p-5">
          <div className="w-9 h-9 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5" style={{ background: GRAD.blue }}>
            {aiLoading ? <Loader2 size={15} className="text-white animate-spin" /> : <Bot size={16} className="text-white" />}
          </div>
          <div className="flex-1 space-y-3">
            <div>
              <p className="text-white text-sm font-bold mb-1.5">Rencanakan formasi sebelum puncak {kpi.tahun_puncak.tahun}</p>
              <p className="text-white text-sm leading-relaxed">
                {aiInsight?.headline ||
                  `${numId(kpi.kumulatif_5_tahun.total)} ASN memasuki BUP pada ${dariJendela}–${tahunJendela}. Karena ${persenPns}% adalah PNS yang penggantinya lewat seleksi nasional, pengajuan formasi perlu dimulai jauh sebelum tahun puncak.`}
              </p>
              {aiInsight?.stale && (
                <p className="text-amber-400/80 text-[11px] mt-1.5 italic">Insight AI belum diperbarui untuk data terbaru; menampilkan versi terakhir yang tersimpan.</p>
              )}
              {aiError && !aiInsight && (
                <p className="text-slate-500 text-[11px] mt-1.5 italic">Insight AI belum tersedia saat ini; menampilkan ringkasan otomatis.</p>
              )}
            </div>
            <div className="border-t border-slate-700 pt-3">
              <p className="text-slate-400 text-[11px] font-bold uppercase tracking-wider mb-2">Insight Kunci</p>
              <ul className="space-y-2">
                {aiInsight && aiInsight.insights.length > 0 ? (
                  aiInsight.insights.map((item, i) => {
                    const st = item.level === "critical" ? { icon: "▲", color: "text-red-400" }
                      : item.level === "info" ? { icon: "◆", color: "text-emerald-400" }
                      : { icon: "→", color: "text-orange-400" };
                    return (
                      <li key={i} className="flex items-start gap-2.5 text-white text-sm">
                        <span className={`${st.color} font-bold flex-shrink-0 mt-0.5`}>{st.icon}</span>
                        <span>{item.text}</span>
                      </li>
                    );
                  })
                ) : (
                  <>
                    {kpi.klaster_terbanyak && (
                      <li className="flex items-start gap-2.5 text-white text-sm">
                        <span className="text-orange-400 font-bold flex-shrink-0 mt-0.5">▲</span>
                        <span>Klaster {kpi.klaster_terbanyak.nama} paling banyak pensiun. Cocokkan tahun puncaknya dengan rencana rekrutmen agar kebutuhan formasi tidak menumpuk bersamaan.</span>
                      </li>
                    )}
                    {opdTerbanyak && (
                      <li className="flex items-start gap-2.5 text-white text-sm">
                        <span className="text-orange-400 font-bold flex-shrink-0 mt-0.5">▲</span>
                        <span>
                          {opdTerbanyak.opd} menyumbang pensiun terbanyak pada {dariJendela}–{tahunJendela} ({numId(opdTerbanyak.total)} orang, {pctId(opdTerbanyak.persen_pegawai)}% dari seluruh pegawai Jawa Timur). Cek skor ketahanannya di Perbandingan Antar OPD sebelum menentukan prioritas formasi.
                        </span>
                      </li>
                    )}
                    <li className="flex items-start gap-2.5 text-white text-sm">
                      <span className="text-blue-400 font-bold flex-shrink-0 mt-0.5">→</span>
                      <span>Pisahkan kebutuhan formasi per jenis kepegawaian (gunakan filter di atas); PNS, PPPK, dan PPPK Paruh Waktu punya jalur dan lead time berbeda.</span>
                    </li>
                    {agenda_bulanan?.bulan_puncak && (
                      <li className="flex items-start gap-2.5 text-white text-sm">
                        <span className="text-emerald-400 font-bold flex-shrink-0 mt-0.5">◆</span>
                        <span>Siapkan proses SK pensiun lebih awal untuk {agenda_bulanan.bulan_puncak.label}, bulan terpadat dalam 12 bulan ke depan ({numId(agenda_bulanan.bulan_puncak.total)} orang).</span>
                      </li>
                    )}
                  </>
                )}
              </ul>
            </div>
          </div>
        </div>
      </section>

      <p className="text-[11px] text-gray-400">
        Sumber: kolom <span style={{ fontFamily: "var(--font-mono)" }}>bup</span> / <span style={{ fontFamily: "var(--font-mono)" }}>tmt_bup</span> dan <span style={{ fontFamily: "var(--font-mono)" }}>klaster</span> dari SIMPEG. Angka merupakan estimasi berdasarkan tanggal BUP yang tercatat.
      </p>
    </div>
  );
};

export default PensiunPage;
