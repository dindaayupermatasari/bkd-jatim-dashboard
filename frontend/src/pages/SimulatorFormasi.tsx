import React, { useState, useMemo, useCallback, useEffect } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip as RechartTooltip,
  Legend, ResponsiveContainer, ReferenceLine,
} from "recharts";
import {
  Play, Info, AlertTriangle, ChevronUp, ChevronDown,
  RotateCcw, Search, ChevronLeft, ChevronRight, ExternalLink,
  TrendingUp, Cpu, Clock, CheckCircle2, Award, Lightbulb,
} from "lucide-react";
import { C, fmt } from "../lib/constants";
import { GRAD } from "../lib/ui";
import {
  jalankanGreedy, jalankanGA, jalankanSA, jalankanBandingkan, jalankanSensitivitas,
} from "../lib/formasi";
import type {
  HasilFormasi, HasilBandingkan, HasilSensitivitas,
  AlokasiOPD, GAParams, SAParams,
} from "../lib/formasi";

// ── Konstanta ────────────────────────────────────────────────────────────────
const ALGO_COLOR = { greedy: C.coral, ga: C.blue, sa: C.teal } as const;
const ALGO_LABEL = { greedy: "Greedy", ga: "Genetic Algorithm", sa: "Simulated Annealing" } as const;
type AlgoKey = "greedy" | "ga" | "sa";
type TabKey = AlgoKey | "all";

// ── Helper state loading ─────────────────────────────────────────────────────
type Status = "idle" | "loading" | "error" | "success";
interface Loadable<T> { status: Status; data: T | null; error: string | null; }
const idle    = <T,>(): Loadable<T> => ({ status: "idle",    data: null, error: null });
const loading = <T,>(): Loadable<T> => ({ status: "loading", data: null, error: null });
const errored = <T,>(e: string): Loadable<T> => ({ status: "error",   data: null, error: e });
const success = <T,>(d: T): Loadable<T> => ({ status: "success", data: d, error: null });

// ── Formatter ────────────────────────────────────────────────────────────────
const fmtPct  = (n: number) => n.toFixed(1) + "%";
const fmtDtk  = (n: number) => n.toFixed(2) + " dtk";
const fmtSkor = (n: number) => n.toFixed(1);

// Sumbu-y kurva pencarian: mulai dari sedikit di bawah nilai terendah supaya kurva terlihat bergerak
const yDomainKurva: [(min: number) => number, number] = [(min: number) => Math.max(0, Math.floor((min - 0.1) / 10) * 10), 100];

// ─────────────────────────────────────────────────────────────────────────────
// Komponen kecil
// ─────────────────────────────────────────────────────────────────────────────
function RiskBadge({ kategori }: { kategori: AlokasiOPD["kategori"] }) {
  const map = {
    Kritis:  "bg-red-50 text-red-600 border border-red-200",
    Waspada: "bg-amber-50 text-amber-600 border border-amber-200",
    Aman:    "bg-emerald-50 text-emerald-600 border border-emerald-200",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold whitespace-nowrap ${map[kategori]}`}>
      {kategori}
    </span>
  );
}

// Legenda ambang kategori risiko (ditampilkan di atas tabel alokasi)
function KategoriLegend() {
  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-gray-500">
      <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-red-500 flex-shrink-0" />Kritis (paling rawan): skor di bawah 60</span>
      <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-amber-500 flex-shrink-0" />Waspada: skor 60–75</span>
      <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-500 flex-shrink-0" />Aman: skor di atas 75</span>
    </div>
  );
}

function SliderField({
  label, value, min, max, step = 1, unit = "", onChange, description, format,
}: {
  label: string; value: number; min: number; max: number; step?: number;
  unit?: string; onChange: (v: number) => void; description?: string;
  format?: (v: number) => string;
}) {
  const shown = format ? format(value) : value.toLocaleString("id-ID");
  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <label className="text-xs font-semibold text-gray-700">{label}</label>
        <span className="text-xs font-black text-blue-700 font-mono">
          {shown}{unit ? ` ${unit}` : ""}
        </span>
      </div>
      <input
        type="range" min={min} max={max} step={step} value={value}
        onChange={e => onChange(Number(e.target.value))}
        aria-label={label}
        className="w-full h-1.5 rounded-full appearance-none cursor-pointer accent-blue-600 bg-gray-200"
      />
      {description && <p className="text-[10px] text-gray-400 mt-1">{description}</p>}
    </div>
  );
}

function SummaryCard({
  label, value, sub, color, icon: Icon,
}: {
  label: string; value: string; sub?: string; color: string;
  icon: React.ComponentType<{ size?: number; className?: string }>;
}) {
  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
      <div className="flex items-start justify-between mb-2">
        <p className="text-xs font-semibold text-gray-500">{label}</p>
        <div className="w-7 h-7 rounded-lg flex items-center justify-center flex-shrink-0" style={{ background: color + "20" }}>
          <Icon size={13} style={{ color }} />
        </div>
      </div>
      <p className="text-xl font-black text-gray-900 font-mono leading-none">{value}</p>
      {sub && <p className="text-[11px] text-gray-400 mt-1">{sub}</p>}
    </div>
  );
}

// Kalimat rekomendasi tegas di atas hasil, supaya pengguna tahu hasil mana yang dipakai
function Rekomendasi({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2 px-4 py-3 rounded-xl border border-blue-100 bg-blue-50 text-xs text-blue-800 leading-relaxed">
      <Lightbulb size={13} className="flex-shrink-0 mt-0.5 text-blue-500" />
      <div>{children}</div>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center bg-white rounded-xl border border-dashed border-gray-200">
      <div className="w-12 h-12 rounded-2xl flex items-center justify-center mb-4 bg-blue-50">
        <Play size={20} className="text-blue-500 ml-0.5" />
      </div>
      <p className="text-sm font-semibold text-gray-700 mb-1">Siap Menjalankan Simulasi</p>
      <p className="text-xs text-gray-400 max-w-xs">Atur kuota dan parameter di panel kiri, lalu klik tombol Jalankan.</p>
    </div>
  );
}

function LoadingSkeleton() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[0, 1, 2, 3].map(i => <div key={i} className="bg-gray-100 rounded-xl h-20" />)}
      </div>
      <div className="bg-gray-100 rounded-xl h-52" />
      <div className="bg-gray-100 rounded-xl h-64" />
    </div>
  );
}

function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center py-14 bg-white rounded-xl border border-red-100">
      <AlertTriangle size={28} className="text-red-400 mb-3" />
      <p className="text-sm font-semibold text-gray-700 mb-1">Gagal Menjalankan Simulasi</p>
      <p className="text-xs text-gray-400 mb-4 max-w-xs text-center">{message}</p>
      <button onClick={onRetry}
        className="flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold text-white bg-red-500 hover:bg-red-600 transition-colors">
        <RotateCcw size={13} /> Coba Lagi
      </button>
    </div>
  );
}

// ── Kurva pencarian (1 algoritma). Greedy tidak punya proses bertahap, jadi tidak ditampilkan.
function ConvergenceChart({ hasil, algo }: { hasil: HasilFormasi; algo: AlgoKey }) {
  if (algo === "greedy" || hasil.kurva_konvergensi.length === 0) return null;

  const kurva = hasil.kurva_konvergensi;
  const step = Math.max(1, Math.floor(kurva.length / 50));
  const chartData = kurva
    .filter((_, i) => i % step === 0 || i === kurva.length - 1)
    .map((v, i, arr) => ({
      iter: i === arr.length - 1 ? kurva.length : i * step + 1,
      nilai: v,
    }));
  const konvX = hasil.konvergen_iterasi
    ? chartData.find(d => d.iter >= hasil.konvergen_iterasi!)?.iter
    : undefined;

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
      <div className="flex items-center justify-between mb-1">
        <p className="text-xs font-bold text-gray-700">Proses Pencarian</p>
        {hasil.konvergen_iterasi && (
          <span className="text-[11px] text-gray-400 font-mono">
            98% hasil akhir tercapai di langkah ke-{fmt(hasil.konvergen_iterasi)}
          </span>
        )}
      </div>
      <p className="text-[11px] text-gray-400 mb-3">
        Grafik ini menunjukkan skor terbaik yang sudah ditemukan di tiap langkah pencarian (100 = sebaik Greedy).
        Garis putus-putus menandai langkah saat skor sudah mencapai 98% dari hasil akhir.
      </p>
      <ResponsiveContainer width="100%" height={160}>
        <LineChart data={chartData} margin={{ top: 14, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#F3F4F6" />
          <XAxis dataKey="iter" tick={{ fontSize: 10, fill: "#9CA3AF" }} interval="preserveStartEnd" minTickGap={30} />
          <YAxis width={36} tick={{ fontSize: 10, fill: "#9CA3AF" }} domain={yDomainKurva} />
          <RechartTooltip
            contentStyle={{ fontSize: 11, borderRadius: 8, border: "1px solid #E5E7EB" }}
            formatter={(v) => [fmtSkor(Number(v)), "Nilai Kualitas"]}
            labelFormatter={(l) => `Langkah ke-${l}`}
          />
          {konvX !== undefined && (
            <ReferenceLine
              x={konvX} stroke="#9CA3AF" strokeDasharray="4 2"
              label={{ value: "98% tercapai", position: "top", fontSize: 9, fill: "#9CA3AF" }}
            />
          )}
          <Line type="monotone" dataKey="nilai" stroke={ALGO_COLOR[algo]}
            strokeWidth={2} dot={false} name="Nilai Kualitas" />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

// ── Tabel alokasi ────────────────────────────────────────────────────────────
type SortKey = keyof AlokasiOPD;
const TABLE_COLS: { key: SortKey; label: string }[] = [
  { key: "nama",             label: "OPD" },
  { key: "skor_risiko",      label: "Skor Risiko (rendah = rawan)" },
  { key: "kekurangan_abk",   label: "Pegawai Kurang" },
  { key: "alokasi",          label: "Formasi Diberikan" },
  { key: "sisa_kekurangan",  label: "Masih Kurang" },
  { key: "persen_terpenuhi", label: "% Kebutuhan Terpenuhi" },
];
const ROWS_PER_PAGE = 15;

function SortIcon({ active, dir }: { active: boolean; dir: "asc" | "desc" }) {
  if (!active) return <ChevronDown size={10} className="opacity-30" />;
  return dir === "asc" ? <ChevronUp size={10} /> : <ChevronDown size={10} />;
}

function AllocationTable({ alokasi, algoColor }: { alokasi: AlokasiOPD[]; algoColor: string }) {
  const [sortKey, setSortKey] = useState<SortKey>("alokasi");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [search, setSearch]   = useState("");
  const [page, setPage]       = useState(1);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortDir(d => (d === "asc" ? "desc" : "asc"));
    else { setSortKey(key); setSortDir("desc"); }
    setPage(1);
  };

  const maxAlokasi = useMemo(() => Math.max(1, ...alokasi.map(o => o.alokasi)), [alokasi]);

  const filtered = useMemo(() => {
    const d = search
      ? alokasi.filter(o => o.nama.toLowerCase().includes(search.toLowerCase()))
      : [...alokasi];
    d.sort((a, b) => {
      const va = a[sortKey], vb = b[sortKey];
      const cmp = typeof va === "string"
        ? (va as string).localeCompare(vb as string)
        : (va as number) - (vb as number);
      return sortDir === "asc" ? cmp : -cmp;
    });
    return d;
  }, [alokasi, sortKey, sortDir, search]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / ROWS_PER_PAGE));
  const paginated  = filtered.slice((page - 1) * ROWS_PER_PAGE, page * ROWS_PER_PAGE);
  const from = filtered.length === 0 ? 0 : (page - 1) * ROWS_PER_PAGE + 1;
  const to   = Math.min(page * ROWS_PER_PAGE, filtered.length);

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-hidden">
      <div className="flex items-center justify-between gap-2 flex-wrap px-4 py-3 border-b border-gray-100">
        <div>
          <p className="text-xs font-bold text-gray-700">
            Pembagian Formasi per OPD <span className="font-normal text-gray-400">({filtered.length} dari {alokasi.length} OPD)</span>
          </p>
          <KategoriLegend />
        </div>
        <div className="relative">
          <Search size={12} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-300" />
          <input
            value={search} onChange={e => { setSearch(e.target.value); setPage(1); }}
            placeholder="Cari OPD…" aria-label="Cari OPD"
            className="pl-7 pr-3 py-1.5 text-xs border border-gray-200 rounded-lg focus:outline-none focus:border-blue-400 w-44"
          />
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="bg-gray-50 border-b border-gray-200">
              {TABLE_COLS.map(col => (
                <th key={col.key}
                  className={`py-2.5 font-semibold text-gray-500 cursor-pointer select-none hover:text-gray-700 transition-colors whitespace-nowrap ${col.key === "nama" ? "pl-4 text-left" : "pr-4 text-right"}`}
                  onClick={() => toggleSort(col.key)}>
                  <span className="inline-flex items-center gap-1">
                    {col.key !== "nama" && <SortIcon active={sortKey === col.key} dir={sortDir} />}
                    {col.label}
                    {col.key === "nama" && <SortIcon active={sortKey === col.key} dir={sortDir} />}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paginated.map(row => (
              <tr key={row.id} className="border-b border-gray-50 hover:bg-gray-50/60 transition-colors">
                <td className="py-2.5 pl-4 pr-2">
                  <div className="flex items-center gap-2">
                    <RiskBadge kategori={row.kategori} />
                    <span className="text-gray-800">{row.nama}</span>
                  </div>
                </td>
                <td className="py-2.5 pr-4 text-right font-mono font-semibold"
                  style={{ color: row.skor_risiko < 60 ? C.coral : row.skor_risiko < 75 ? C.amber : C.teal }}>
                  {row.skor_risiko.toFixed(1)}
                </td>
                <td className="py-2.5 pr-4 text-right font-mono text-gray-600">{fmt(row.kekurangan_abk)}</td>
                <td className="py-2.5 pr-4">
                  <div className="flex items-center gap-2 justify-end">
                    <div className="w-20 h-1.5 bg-gray-100 rounded-full overflow-hidden flex-shrink-0">
                      <div className="h-full rounded-full transition-all"
                        style={{ width: `${(row.alokasi / maxAlokasi) * 100}%`, backgroundColor: algoColor }} />
                    </div>
                    <span className="font-mono font-bold text-gray-800 w-12 text-right">{fmt(row.alokasi)}</span>
                  </div>
                </td>
                <td className="py-2.5 pr-4 text-right font-mono text-gray-500">{fmt(row.sisa_kekurangan)}</td>
                <td className="py-2.5 pr-4 text-right">
                  <span className="font-mono font-bold"
                    style={{ color: row.persen_terpenuhi >= 100 ? C.teal : row.persen_terpenuhi > 50 ? C.blue : C.coral }}>
                    {fmtPct(row.persen_terpenuhi)}
                  </span>
                </td>
              </tr>
            ))}
            {paginated.length === 0 && (
              <tr><td colSpan={6} className="py-8 text-center text-gray-400">Tidak ada OPD yang cocok</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between px-4 py-2.5 border-t border-gray-100">
        <p className="text-[11px] text-gray-400">{fmt(from)}–{fmt(to)} dari {fmt(filtered.length)}</p>
        <div className="flex items-center gap-1">
          <button disabled={page === 1} onClick={() => setPage(p => p - 1)} aria-label="Halaman sebelumnya"
            className="w-7 h-7 rounded-lg border border-gray-200 flex items-center justify-center text-gray-500 hover:bg-gray-50 disabled:opacity-30 transition-colors">
            <ChevronLeft size={12} />
          </button>
          {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
            const n = totalPages <= 5 ? i + 1 : page <= 3 ? i + 1 : page >= totalPages - 2 ? totalPages - 4 + i : page - 2 + i;
            return (
              <button key={n} onClick={() => setPage(n)}
                className="w-7 h-7 rounded-lg border text-xs font-semibold transition-all"
                style={page === n ? { borderColor: C.blue, color: C.blue } : { borderColor: "#E5E7EB", color: "#6B7280" }}>
                {n}
              </button>
            );
          })}
          <button disabled={page === totalPages} onClick={() => setPage(p => p + 1)} aria-label="Halaman berikutnya"
            className="w-7 h-7 rounded-lg border border-gray-200 flex items-center justify-center text-gray-500 hover:bg-gray-50 disabled:opacity-30 transition-colors">
            <ChevronRight size={12} />
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Perbandingan dengan alokasi merata ───────────────────────────────────────
function ComparisonSection({ hasil }: { hasil: HasilFormasi }) {
  const opt = hasil.porsi_kritis_persen;
  const mrt = hasil.baseline_merata.porsi_kritis_persen;
  const selisih = opt - mrt;
  const optKekurangan = hasil.pengurangan_risiko_persen;
  const mrtKekurangan = hasil.baseline_merata.pengurangan_risiko_persen;

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
      <p className="text-xs font-bold text-gray-700 mb-1">Dibanding Pembagian Rata</p>
      <p className="text-[11px] text-gray-400 mb-3">
        Pembagian rata = formasi dibagi sebanding dengan kekurangan pegawai tiap OPD, tanpa memperhatikan seberapa rawan OPD-nya.
        Ini pembanding untuk melihat apa bedanya kalau tingkat kerawanan ikut diperhitungkan.
      </p>

      <p className="text-[11px] font-semibold text-gray-600 mb-2">Porsi formasi yang masuk ke OPD berstatus Kritis</p>
      <div className="space-y-3">
        {[
          { label: ALGO_LABEL[hasil.algoritma], value: opt, color: ALGO_COLOR[hasil.algoritma] },
          { label: "Dibagi rata (sebanding kekurangan)", value: mrt, color: "#9CA3AF" },
        ].map(item => (
          <div key={item.label}>
            <div className="flex items-center justify-between mb-1">
              <span className="text-[11px] text-gray-600">{item.label}</span>
              <span className="text-xs font-black font-mono" style={{ color: item.color }}>{fmtPct(item.value)}</span>
            </div>
            <div className="h-2.5 bg-gray-100 rounded-full overflow-hidden">
              <div className="h-full rounded-full" style={{ width: `${Math.min(100, Math.max(0, item.value))}%`, backgroundColor: item.color }} />
            </div>
          </div>
        ))}
      </div>

      <div className="mt-3 flex items-center gap-2 px-3 py-2 rounded-xl text-xs"
        style={{ backgroundColor: selisih >= 0 ? "#F0FDF4" : "#FEF2F2", color: selisih >= 0 ? C.teal : C.coral }}>
        <TrendingUp size={13} />
        <span className="font-semibold">
          {Math.abs(selisih) < 0.05
            ? "Porsi untuk OPD Kritis sama dengan pembagian rata"
            : selisih > 0
              ? `Pembagian ini memberi ${fmtPct(selisih)} poin lebih banyak formasi ke OPD Kritis dibanding pembagian rata`
              : `Pembagian ini justru ${fmtPct(Math.abs(selisih))} poin lebih sedikit ke OPD Kritis dibanding pembagian rata`}
        </span>
      </div>

      <p className="text-[11px] text-gray-400 mt-3">
        Dari seluruh kekurangan pegawai, {fmtPct(optKekurangan)} tertutup oleh pembagian ini dan {fmtPct(mrtKekurangan)} oleh pembagian rata
        (OPD yang rawan dihitung lebih berat).
      </p>
    </div>
  );
}

// ── Uji coba perubahan kuota ─────────────────────────────────────────────────
// Greedy: otomatis jalan (hasilnya pasti dan cepat). GA/SA: lewat tombol, karena
// algoritma dijalankan 6 kali dan hasilnya mengandung unsur acak.
function SensitivitySection({
  algo, kuota, params,
}: { algo: AlgoKey; kuota: number; params?: Record<string, number> }) {
  const auto = algo === "greedy";
  const [state, setState] = useState<Loadable<HasilSensitivitas>>(auto ? loading() : idle());
  const paramsKey = JSON.stringify(params ?? {});

  // Daftar kuota mengikuti kuota hasil yang sedang tampil: 0,5x sampai 3x
  const kuotaList = useMemo(
    () => [0.5, 1, 1.5, 2, 2.5, 3].map(f => Math.max(50, Math.round((kuota * f) / 50) * 50)),
    [kuota],
  );

  const run = useCallback(async () => {
    setState(loading());
    try {
      setState(success(await jalankanSensitivitas(algo, kuotaList, JSON.parse(paramsKey))));
    } catch (e) {
      setState(errored(e instanceof Error ? e.message : String(e)));
    }
  }, [algo, kuotaList, paramsKey]);

  useEffect(() => {
    if (auto) run();          // greedy cepat: langsung jalan
    else setState(idle());    // GA/SA: buang hasil lama kalau kuota/parameter berubah
  }, [auto, run]);

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
      <div className="flex items-center justify-between gap-2 flex-wrap mb-1">
        <div>
          <p className="text-xs font-bold text-gray-700">Bagaimana Kalau Jumlah Formasi Berubah?</p>
          <p className="text-[11px] text-gray-400">
            Melihat seberapa besar hasil berubah kalau kuota dinaikkan atau diturunkan ({fmt(kuotaList[0])} sampai {fmt(kuotaList[kuotaList.length - 1])} formasi)
          </p>
        </div>
        {!auto && (
          <button onClick={run} disabled={state.status === "loading"}
            className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg text-white transition-all hover:opacity-90 disabled:opacity-60"
            style={{ background: GRAD.teal }}>
            {state.status === "loading"
              ? <><span className="animate-spin">⟳</span> Menghitung…</>
              : <><Play size={11} /> Jalankan Uji Coba</>}
          </button>
        )}
      </div>
      <p className="text-[11px] text-gray-400 mb-3">
        {auto
          ? "Dihitung otomatis karena Greedy cepat. "
          : `Menjalankan ${ALGO_LABEL[algo]} 6 kali di kuota berbeda dengan parameter yang sedang dipilih, jadi butuh waktu lebih lama dari satu kali proses. `}
        Berguna untuk mengecek apakah hasil ini masih masuk akal kalau anggaran rekrutmen berubah.
      </p>

      {state.status === "idle" && (
        <div className="flex items-center justify-center h-32 bg-gray-50 rounded-xl">
          <p className="text-xs text-gray-400">Klik "Jalankan Uji Coba" untuk melihat hasilnya</p>
        </div>
      )}
      {state.status === "loading" && (
        <div className="h-40 bg-gray-50 rounded-xl animate-pulse flex items-center justify-center">
          <p className="text-xs text-gray-400">Menghitung…</p>
        </div>
      )}
      {state.status === "error" && (
        <div className="flex flex-col items-center py-8 gap-2">
          <AlertTriangle size={18} className="text-red-400" />
          <p className="text-xs text-red-500">{state.error}</p>
          <button onClick={run} className="text-xs font-semibold text-blue-600">Coba lagi</button>
        </div>
      )}
      {state.status === "success" && state.data && (
        <div className="space-y-4">
          <ResponsiveContainer width="100%" height={160}>
            <LineChart data={state.data.titik} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F3F4F6" />
              <XAxis dataKey="kuota" tick={{ fontSize: 10, fill: "#9CA3AF" }} tickFormatter={v => fmt(Number(v))} />
              <YAxis width={44} tick={{ fontSize: 10, fill: "#9CA3AF" }} domain={[0, "auto"]}
                tickFormatter={v => `${Math.round(Number(v) * 10) / 10}%`} />
              <RechartTooltip
                contentStyle={{ fontSize: 11, borderRadius: 8, border: "1px solid #E5E7EB" }}
                formatter={(v) => [fmtPct(Number(v)), "Kebutuhan Terpenuhi"]}
                labelFormatter={v => `Kuota: ${fmt(Number(v))}`}
              />
              <Line type="monotone" dataKey="pengurangan_risiko_persen"
                stroke={ALGO_COLOR[algo]} strokeWidth={2.5}
                dot={{ r: 4, fill: ALGO_COLOR[algo] }} name="Kebutuhan Terpenuhi" />
            </LineChart>
          </ResponsiveContainer>

          {!auto && (
            <p className="text-[11px] text-amber-700 bg-amber-50 border border-amber-100 rounded-lg px-3 py-2">
              Catatan: {ALGO_LABEL[algo]} mengandung unsur acak, jadi pergeseran alokasi yang kecil di bawah ini bisa jadi
              kebetulan, bukan efek kuota. Untuk membaca efek kuota yang bersih, lihat tab Greedy.
            </p>
          )}

          {state.data.perubahan_alokasi.length > 0 && (
            <div>
              <p className="text-[11px] font-bold text-gray-500 mb-2">
                5 OPD dengan perubahan alokasi terbesar (kuota {fmt(kuotaList[1])} → {fmt(kuotaList[2])})
              </p>
              <div className="space-y-1.5">
                {state.data.perubahan_alokasi.map(item => (
                  <div key={item.nama} className="flex items-center gap-2 text-xs">
                    <span className="flex-1 text-gray-600 truncate">{item.nama}</span>
                    <span className="font-mono text-gray-400">{fmt(item.dari)}</span>
                    <span className="text-gray-300">→</span>
                    <span className="font-mono font-bold" style={{ color: item.ke > item.dari ? C.blue : C.coral }}>
                      {fmt(item.ke)}
                    </span>
                    <span className="text-[11px] font-semibold" style={{ color: item.ke > item.dari ? C.teal : C.coral }}>
                      ({item.ke > item.dari ? "+" : ""}{fmt(item.ke - item.dari)})
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Hasil 1 algoritma ────────────────────────────────────────────────────────
function SingleResult({
  hasil, algo, kuota, params, onRetry,
}: { hasil: Loadable<HasilFormasi>; algo: AlgoKey; kuota: number; params?: Record<string, number>; onRetry: () => void }) {
  if (hasil.status === "idle") return <EmptyState />;
  if (hasil.status === "loading") return <LoadingSkeleton />;
  if (hasil.status === "error") return <ErrorState message={hasil.error ?? "Terjadi kesalahan"} onRetry={onRetry} />;

  const d = hasil.data!;
  const color = ALGO_COLOR[algo];

  return (
    <div className="space-y-4">
      {d.kuota !== kuota && (
        <div className="flex items-start gap-2 px-4 py-2.5 rounded-xl border border-amber-200 bg-amber-50 text-xs text-amber-700">
          <AlertTriangle size={13} className="flex-shrink-0 mt-0.5" />
          <span>
            Hasil di bawah ini untuk kuota {fmt(d.kuota)}, sedangkan slider sekarang {fmt(kuota)}.
            Klik Jalankan lagi untuk memperbarui.
          </span>
        </div>
      )}

      {algo === "greedy" ? (
        <Rekomendasi>
          <strong>Disarankan memakai hasil Greedy.</strong> Cara ini menghasilkan pembagian terbaik menurut aturan yang
          dipakai (bisa dibuktikan secara matematika). Tab GA dan SA hanya sebagai pembanding.
        </Rekomendasi>
      ) : (
        <Rekomendasi>
          <strong>Hasil ini sebagai pembanding.</strong> Nilai Kualitas 100 berarti sebaik Greedy.
          Skor di bawah 100 berarti pembagian ini sedikit kalah dari Greedy, dan itu wajar karena {ALGO_LABEL[algo]} mencari
          dengan cara coba-coba.
        </Rekomendasi>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <SummaryCard label="Formasi Terbagi" icon={CheckCircle2} value={fmt(d.formasi_terpakai)}
          sub={`dari ${fmt(d.kuota)} kuota (${fmtPct(d.kuota > 0 ? (d.formasi_terpakai / d.kuota) * 100 : 0)})`} color={color} />
        <SummaryCard label="Kebutuhan Terpenuhi" icon={TrendingUp} value={fmtPct(d.pengurangan_risiko_persen)}
          sub="dari seluruh kekurangan pegawai (OPD rawan dihitung lebih berat)" color={C.teal} />
        <SummaryCard label="Nilai Kualitas Pembagian" icon={Award} value={fmtSkor(d.nilai_objektif)}
          sub="100 = sama bagusnya dengan hasil terbaik (Greedy)" color={C.purple} />
        <SummaryCard label="Lama Proses" icon={Clock} value={fmtDtk(d.waktu_eksekusi_detik)}
          sub={d.konvergen_iterasi ? `98% hasil akhir di langkah ke-${fmt(d.konvergen_iterasi)}` : "sekali jalan"} color={C.amber} />
      </div>

      <ConvergenceChart hasil={d} algo={algo} />
      <AllocationTable alokasi={d.alokasi} algoColor={color} />
      <ComparisonSection hasil={d} />
      <SensitivitySection algo={algo} kuota={d.kuota} params={params} />
    </div>
  );
}

// ── Tab Bandingkan Semua ─────────────────────────────────────────────────────
function BandingkanResult({ state, onRetry }: { state: Loadable<HasilBandingkan>; onRetry: () => void }) {
  if (state.status === "idle") return <EmptyState />;
  if (state.status === "loading") return <LoadingSkeleton />;
  if (state.status === "error") return <ErrorState message={state.error ?? "Terjadi kesalahan"} onRetry={onRetry} />;

  const d = state.data!;
  const algos: AlgoKey[] = ["greedy", "ga", "sa"];
  const topSkor = Math.max(d.greedy.nilai_objektif, d.ga.nilai_objektif, d.sa.nilai_objektif);

  // Persen formasi yang ditempatkan di OPD berbeda dibanding Greedy (0% = alokasi identik)
  const bedaDariGreedy = (h: HasilFormasi) => {
    const total = d.greedy.formasi_terpakai || 1;
    const selisih = h.alokasi.reduce(
      (sum, o, i) => sum + Math.abs(o.alokasi - d.greedy.alokasi[i].alokasi), 0) / 2;
    return (selisih / total) * 100;
  };

  // GA (generasi) dan SA (iterasi) punya panjang berbeda, jadi disejajarkan
  // ke 100 titik "progres" (0-100% dari total langkah masing-masing).
  const N = 100;
  const pick = (arr: number[], fallback: number, i: number) =>
    arr.length ? arr[Math.min(arr.length - 1, Math.round((i / (N - 1)) * (arr.length - 1)))] : fallback;
  const jointData = Array.from({ length: N }, (_, i) => ({
    progres: i + 1,
    Greedy: d.greedy.nilai_objektif,
    GA: pick(d.ga.kurva_konvergensi, d.ga.nilai_objektif, i),
    SA: pick(d.sa.kurva_konvergensi, d.sa.nilai_objektif, i),
  }));

  const top10 = [...d.greedy.alokasi]
    .sort((a, b) => b.alokasi - a.alokasi)
    .slice(0, 10)
    .map(opd => ({
      opd,
      greedy: opd.alokasi,
      ga: d.ga.alokasi.find(o => o.id === opd.id)?.alokasi ?? 0,
      sa: d.sa.alokasi.find(o => o.id === opd.id)?.alokasi ?? 0,
    }));

  return (
    <div className="space-y-4">
      <Rekomendasi>
        <strong>Disarankan memakai hasil Greedy.</strong> GA dan SA ditampilkan untuk menguji apakah cara pencarian
        lain bisa menyamai atau mengalahkannya.
      </Rekomendasi>

      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100">
          <p className="text-xs font-bold text-gray-700">Ringkasan Perbandingan</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200">
                {["Algoritma", "Waktu", "Nilai Kualitas", "Selisih dengan Greedy", "Formasi Terpakai", "98% Tercapai di Langkah"].map(h => (
                  <th key={h} className="py-2.5 pl-4 text-left font-semibold text-gray-500 whitespace-nowrap">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {algos.map(algo => {
                const h = d[algo];
                const isBest = h.nilai_objektif >= topSkor - 0.05;
                return (
                  <tr key={algo} className="border-b border-gray-50 hover:bg-gray-50">
                    <td className="py-3 pl-4 pr-2">
                      <div className="flex items-center gap-2">
                        <div className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: ALGO_COLOR[algo] }} />
                        <span className="font-semibold text-gray-800 whitespace-nowrap">{ALGO_LABEL[algo]}</span>
                        {isBest && (
                          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full text-white ml-1"
                            style={{ background: ALGO_COLOR[algo] }}>Terbaik</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 pl-4 font-mono text-gray-600">{fmtDtk(h.waktu_eksekusi_detik)}</td>
                    <td className="py-3 pl-4 font-mono font-black" style={{ color: ALGO_COLOR[algo] }}>{fmtSkor(h.nilai_objektif)}</td>
                    <td className="py-3 pl-4 font-mono text-gray-700">{algo === "greedy" ? "—" : fmtPct(bedaDariGreedy(h))}</td>
                    <td className="py-3 pl-4 font-mono text-gray-700">{fmt(h.formasi_terpakai)}</td>
                    <td className="py-3 pl-4 font-mono text-gray-500">{h.konvergen_iterasi ? fmt(h.konvergen_iterasi) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
        <p className="text-xs font-bold text-gray-700 mb-1">Proses Pencarian Gabungan</p>
        <p className="text-[11px] text-gray-400 mb-3">
          Sumbu-x menunjukkan seberapa jauh proses pencarian sudah berjalan (dari awal ke selesai), bukan persentase keberhasilan.
          GA dan SA punya jumlah langkah berbeda, jadi disetarakan ke skala 0–100%.
          Garis putus-putus oranye adalah hasil Greedy, ditampilkan sebagai acuan karena Greedy tidak mencari bertahap.
        </p>
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={jointData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#F3F4F6" />
            <XAxis dataKey="progres" tick={{ fontSize: 10, fill: "#9CA3AF" }} tickFormatter={v => v + "%"}
              interval="preserveStartEnd" minTickGap={30} />
            <YAxis width={36} tick={{ fontSize: 10, fill: "#9CA3AF" }} domain={yDomainKurva} />
            <RechartTooltip
              contentStyle={{ fontSize: 11, borderRadius: 8, border: "1px solid #E5E7EB" }}
              formatter={(v, name) => [fmtSkor(Number(v)), String(name)]}
              labelFormatter={l => `Progres ${l}%`}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {(["Greedy", "GA", "SA"] as const).map(name => (
              <Line key={name} type="monotone" dataKey={name}
                stroke={ALGO_COLOR[name.toLowerCase() as AlgoKey]}
                strokeWidth={name === "Greedy" ? 1.5 : 2}
                strokeDasharray={name === "Greedy" ? "5 3" : undefined}
                dot={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100">
          <p className="text-xs font-bold text-gray-700">Alokasi 10 OPD Teratas (menurut Greedy)</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200">
                <th className="py-2.5 pl-4 text-left font-semibold text-gray-500 w-8">#</th>
                <th className="py-2.5 pl-2 text-left font-semibold text-gray-500">OPD</th>
                <th className="py-2.5 pl-4 text-right font-semibold" style={{ color: ALGO_COLOR.greedy }}>Greedy</th>
                <th className="py-2.5 pl-4 text-right font-semibold" style={{ color: ALGO_COLOR.ga }}>GA</th>
                <th className="py-2.5 pl-4 pr-4 text-right font-semibold" style={{ color: ALGO_COLOR.sa }}>SA</th>
              </tr>
            </thead>
            <tbody>
              {top10.map((row, i) => (
                <tr key={row.opd.id} className="border-b border-gray-50 hover:bg-gray-50">
                  <td className="py-2.5 pl-4 font-mono text-gray-400">{i + 1}</td>
                  <td className="py-2.5 pl-2 pr-2 text-gray-700">
                    <div className="flex items-center gap-1.5">
                      <RiskBadge kategori={row.opd.kategori} />
                      {row.opd.nama}
                    </div>
                  </td>
                  <td className="py-2.5 pl-4 text-right font-mono font-bold" style={{ color: ALGO_COLOR.greedy }}>{fmt(row.greedy)}</td>
                  <td className="py-2.5 pl-4 text-right font-mono font-bold" style={{ color: ALGO_COLOR.ga }}>{fmt(row.ga)}</td>
                  <td className="py-2.5 pl-4 pr-4 text-right font-mono font-bold" style={{ color: ALGO_COLOR.sa }}>{fmt(row.sa)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Halaman utama
// ─────────────────────────────────────────────────────────────────────────────
export default function SimulatorFormasi({ onNav }: { onNav?: (id: string) => void }) {
  const [tab, setTab] = useState<TabKey>("greedy");

  // Parameter
  const [kuota, setKuota] = useState(1000);
  const [gaP, setGaP] = useState<GAParams>({ populasi: 100, generasi: 200, mutasi: 10 });
  const [saP, setSaP] = useState<SAParams>({ suhuAwal: 1000, lajuPendinginan: 0.95, iterasi: 250 });

  // Hasil per tab
  const [rGreedy, setRGreedy] = useState<Loadable<HasilFormasi>>(idle());
  const [rGA, setRGA]         = useState<Loadable<HasilFormasi>>(idle());
  const [rSA, setRSA]         = useState<Loadable<HasilFormasi>>(idle());
  const [rAll, setRAll]       = useState<Loadable<HasilBandingkan>>(idle());

  // Total kekurangan dihitung dari hasil (bukan angka tulis tangan)
  const totalKekurangan = useMemo(() => {
    const h = rGreedy.data ?? rGA.data ?? rSA.data ?? rAll.data?.greedy;
    return h ? h.alokasi.reduce((s, o) => s + o.kekurangan_abk, 0) : null;
  }, [rGreedy.data, rGA.data, rSA.data, rAll.data]);

  const handleRun = useCallback(async () => {
    try {
      if (tab === "greedy") {
        setRGreedy(loading()); setRGreedy(success(await jalankanGreedy(kuota)));
      } else if (tab === "ga") {
        setRGA(loading()); setRGA(success(await jalankanGA(kuota, gaP)));
      } else if (tab === "sa") {
        setRSA(loading()); setRSA(success(await jalankanSA(kuota, saP)));
      } else {
        setRAll(loading()); setRAll(success(await jalankanBandingkan(kuota)));
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (tab === "greedy") setRGreedy(errored(msg));
      else if (tab === "ga") setRGA(errored(msg));
      else if (tab === "sa") setRSA(errored(msg));
      else setRAll(errored(msg));
    }
  }, [tab, kuota, gaP, saP]);

  const isLoading =
    (tab === "greedy" && rGreedy.status === "loading") ||
    (tab === "ga"     && rGA.status     === "loading") ||
    (tab === "sa"     && rSA.status     === "loading") ||
    (tab === "all"    && rAll.status    === "loading");

  const TABS: { id: TabKey; label: string }[] = [
    { id: "greedy", label: "Greedy" },
    { id: "ga",     label: "GA" },
    { id: "sa",     label: "SA" },
    { id: "all",    label: "Bandingkan Semua" },
  ];

  const kuotaMelebihi = totalKekurangan !== null && kuota > totalKekurangan;

  return (
    <div className="p-4 sm:p-6 space-y-5">

      {/* Header */}
      <div>
        <p className="text-xs text-gray-400 mb-1">Dashboard / Simulator Alokasi Formasi</p>
        <div className="flex items-start gap-3 flex-wrap">
          <div className="flex-1 min-w-0">
            <h1 className="text-xl font-black text-gray-900 leading-tight" style={{ fontFamily: "var(--font-display)" }}>
              Simulator Alokasi Formasi
            </h1>
            <p className="text-sm text-gray-500 mt-0.5">
              Membagi jumlah formasi yang tersedia ke OPD, berdasarkan pegawai yang masih kurang dan tingkat kerawanan tiap OPD
            </p>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0 flex-wrap">
            {/* id "opd" harus sama dengan id halaman Perbandingan Antar OPD di router/sidebar */}
            <button onClick={() => onNav?.("opd")}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-blue-600 bg-blue-50 hover:bg-blue-100 border border-blue-100 transition-colors">
              <ExternalLink size={11} /> Perbandingan Antar OPD
            </button>
          </div>
        </div>

        <div className="mt-3 flex items-start gap-2 bg-blue-50 border border-blue-100 rounded-xl px-4 py-3">
          <Info size={13} className="text-blue-500 flex-shrink-0 mt-0.5" />
          <div className="text-xs text-blue-700 leading-relaxed space-y-1">
            <p><strong>Cara membaca halaman ini</strong></p>
            <p>• <strong>Pegawai Kurang</strong>: berapa pegawai yang masih dibutuhkan sebuah OPD.</p>
            <p>• <strong>Skor Risiko</strong>: nilai 0–100 dari halaman Perbandingan Antar OPD. Makin kecil skornya, makin rawan OPD tersebut (misalnya banyak pegawai yang sebentar lagi pensiun).</p>
            <p>• <strong>Hasilnya</strong>: simulator membagi formasi yang tersedia ke OPD dengan memperhatikan kebutuhan sekaligus kerawanan. Satu OPD tidak akan mendapat lebih dari jumlah pegawai yang kurang.</p>
          </div>
        </div>
      </div>

      {/* Tab */}
      <div className="flex border-b border-gray-200 overflow-x-auto">
        {TABS.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)}
            className="px-5 py-3 text-sm font-semibold transition-colors border-b-2 whitespace-nowrap -mb-px"
            style={tab === t.id
              ? { borderBottomColor: C.blue, color: C.blue }
              : { borderBottomColor: "transparent", color: "#6B7280" }}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Isi: parameter kiri | hasil kanan */}
      <div className="flex flex-col lg:flex-row gap-5">

        {/* Panel kiri */}
        <div className="w-full lg:w-72 flex-shrink-0 space-y-3">

          <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4 space-y-4">
            <p className="text-xs font-bold text-gray-700 uppercase tracking-wider">Kuota Formasi</p>
            <SliderField
              label="Jumlah Kuota" value={kuota} min={250} max={30000} step={250} unit="formasi"
              onChange={setKuota}
              description={totalKekurangan !== null
                ? `Total pegawai yang masih kurang di seluruh OPD: ${fmt(totalKekurangan)}. Geser untuk mencoba jumlah formasi yang berbeda.`
                : "Jalankan simulasi untuk melihat total pegawai yang kurang di seluruh OPD"}
            />
            {kuotaMelebihi && (
              <p className="text-[11px] text-amber-600 bg-amber-50 border border-amber-100 rounded-lg px-2.5 py-2">
                Jumlah formasi melebihi total pegawai yang kurang, jadi semua OPD terpenuhi penuh dan ketiga algoritma menghasilkan pembagian yang sama.
              </p>
            )}
          </div>

          <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4 space-y-4">
            {tab === "greedy" && (
              <>
                <p className="text-xs font-bold text-gray-700 uppercase tracking-wider">Parameter: Greedy</p>
                <div className="bg-gray-50 rounded-xl p-3 text-[11px] text-gray-500 leading-relaxed">
                  <p className="font-semibold text-gray-700 mb-1">Cara kerja</p>
                  Greedy membagikan formasi satu per satu ke OPD yang saat itu memberi manfaat tambahan terbesar
                  (memperhitungkan tingkat risiko, besar kekurangan, dan jumlah formasi yang sudah diterima OPD tersebut)
                  sampai kuota habis. Tidak ada parameter tambahan, hasil langsung ditemukan dalam satu kali proses.
                </div>
              </>
            )}
            {tab === "ga" && (
              <>
                <p className="text-xs font-bold text-gray-700 uppercase tracking-wider">Parameter: Genetic Algorithm</p>
                <div className="bg-gray-50 rounded-xl p-3 text-[11px] text-gray-500 leading-relaxed">
                  <p className="font-semibold text-gray-700 mb-1">Cara kerja</p>
                  Meniru seleksi alam: mencoba banyak kombinasi alokasi sekaligus, lalu menggabungkan kombinasi terbaik
                  dan sesekali mengubahnya secara acak untuk mencari hasil yang lebih baik secara bertahap.
                </div>
                <SliderField label="Ukuran Populasi" value={gaP.populasi} min={20} max={300} unit="individu"
                  onChange={v => setGaP(p => ({ ...p, populasi: v }))}
                  description="Jumlah kombinasi alokasi yang dicoba sekaligus di tiap tahap" />
                <SliderField label="Jumlah Generasi" value={gaP.generasi} min={50} max={500} unit="generasi"
                  onChange={v => setGaP(p => ({ ...p, generasi: v }))}
                  description="Berapa kali proses seleksi dan penggabungan diulang" />
                <SliderField label="Tingkat Mutasi" value={gaP.mutasi} min={1} max={30} unit="%"
                  onChange={v => setGaP(p => ({ ...p, mutasi: v }))}
                  description="Peluang tiap OPD diubah acak. Tinggi = lebih banyak variasi, tapi bisa memperlambat" />
              </>
            )}
            {tab === "sa" && (
              <>
                <p className="text-xs font-bold text-gray-700 uppercase tracking-wider">Parameter: Simulated Annealing</p>
                <div className="bg-gray-50 rounded-xl p-3 text-[11px] text-gray-500 leading-relaxed">
                  <p className="font-semibold text-gray-700 mb-1">Cara kerja</p>
                  Memindahkan sebagian formasi dari satu OPD ke OPD lain secara berulang. Di awal, perpindahan yang kurang
                  baik kadang diterima supaya tidak terjebak, lalu makin selektif seiring proses berjalan.
                </div>
                <SliderField label="Suhu Awal" value={saP.suhuAwal} min={100} max={5000} step={100}
                  onChange={v => setSaP(p => ({ ...p, suhuAwal: v }))}
                  description="Makin tinggi, makin sering menerima perpindahan yang kurang baik di awal" />
                <SliderField label="Laju Pendinginan" value={Math.round(saP.lajuPendinginan * 100)} min={80} max={99}
                  format={v => (v / 100).toFixed(2)}
                  onChange={v => setSaP(p => ({ ...p, lajuPendinginan: v / 100 }))}
                  description="Nilai lebih kecil = proses lebih cepat menjadi selektif" />
                <SliderField label="Jumlah Iterasi" value={saP.iterasi} min={50} max={500} unit="iterasi"
                  onChange={v => setSaP(p => ({ ...p, iterasi: v }))}
                  description="Berapa putaran pencarian dilakukan" />
              </>
            )}
            {tab === "all" && (
              <>
                <p className="text-xs font-bold text-gray-700 uppercase tracking-wider">Parameter: Bandingkan Semua</p>
                <div className="bg-gray-50 rounded-xl p-3 text-[11px] text-gray-500 leading-relaxed">
                  Menjalankan Greedy, GA, dan SA dengan parameter default masing-masing. Hasil ditampilkan berdampingan untuk dibandingkan langsung.
                </div>
                <div className="space-y-1 text-[11px]">
                  {([
                    ["greedy", "Greedy", "Tidak ada parameter"],
                    ["ga",     "GA",     "Populasi 100, Gen. 200, Mutasi 10%"],
                    ["sa",     "SA",     "Suhu 1.000, Pendinginan 0,95, Iter. 250"],
                  ] as const).map(([key, name, desc]) => (
                    <div key={key} className="flex items-start gap-2">
                      <span className="w-2 h-2 rounded-full mt-1 flex-shrink-0" style={{ background: ALGO_COLOR[key] }} />
                      <div>
                        <span className="font-semibold text-gray-700">{name}: </span>
                        <span className="text-gray-500">{desc}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
            <div className="flex items-center gap-1.5 mb-3">
              <Cpu size={12} className="text-gray-400" />
              <p className="text-xs font-bold text-gray-700">Bagaimana Model Ini Bekerja</p>
            </div>
            <div className="space-y-2 text-[11px] text-gray-500">
              <div><span className="font-semibold text-gray-700">Yang dicari:</span> berapa formasi yang dialokasikan ke tiap OPD</div>
              <div><span className="font-semibold text-gray-700">Tujuannya:</span> memenuhi kekurangan pegawai sebanyak mungkin, dengan prioritas ke OPD yang lebih berisiko</div>
              <div><span className="font-semibold text-gray-700">Aturan 1:</span> total alokasi tidak boleh melebihi kuota</div>
              <div><span className="font-semibold text-gray-700">Aturan 2:</span> alokasi 1 OPD tidak boleh melebihi kekurangan pegawainya sendiri</div>
              <div><span className="font-semibold text-gray-700">Cara menilai prioritas:</span> OPD dengan skor risiko makin rendah (makin rawan) diberi nilai prioritas makin besar, dihitung (100 − skor) / 100.</div>
              <div><span className="font-semibold text-gray-700">Mengapa menyebar:</span> formasi pertama di sebuah OPD dinilai lebih berharga daripada formasi ke-sekian, sehingga formasi tidak menumpuk di satu OPD saja.</div>
            </div>
          </div>

          <button onClick={handleRun} disabled={isLoading}
            className="w-full flex items-center justify-center gap-2 py-3 rounded-xl text-sm font-bold text-white transition-all hover:opacity-90 hover:-translate-y-0.5 hover:shadow-lg disabled:opacity-60 disabled:translate-y-0"
            style={{ background: GRAD.blue }}>
            {isLoading
              ? <><span className="animate-spin text-base">⟳</span> Menjalankan…</>
              : <><Play size={14} />{tab === "all" ? "Jalankan Perbandingan Semua Algoritma" : `Jalankan ${ALGO_LABEL[tab as AlgoKey]}`}</>}
          </button>
        </div>

        {/* Hasil kanan */}
        <div className="flex-1 min-w-0">
          {tab === "greedy" && <SingleResult hasil={rGreedy} algo="greedy" kuota={kuota} onRetry={handleRun} />}
          {tab === "ga"     && <SingleResult hasil={rGA}     algo="ga"     kuota={kuota} params={{ populasi: gaP.populasi, generasi: gaP.generasi, mutasi: gaP.mutasi }} onRetry={handleRun} />}
          {tab === "sa"     && <SingleResult hasil={rSA}     algo="sa"     kuota={kuota} params={{ suhu_awal: saP.suhuAwal, laju_pendinginan: saP.lajuPendinginan, iterasi: saP.iterasi }} onRetry={handleRun} />}
          {tab === "all"    && <BandingkanResult state={rAll} onRetry={handleRun} />}
        </div>
      </div>
    </div>
  );
}