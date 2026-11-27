import { useEffect, useState } from "react";
import {
  Bot, BarChart2, Calendar, ChevronRight, Clock, Home, MapPin, MessageSquare, Phone, PieChart,
  type LucideIcon,
} from "lucide-react";
import { QUICK_TOPICS } from "../lib/constants";

// ─────────────────────────────────────────────────────────────────────────────
// Landing page SIAP-ASN — BKD Provinsi Jawa Timur
//
// Palet
//   Navy     #0A2342  hero, header, footer
//   Navy 2   #0F2D5C  bagian "Alur kerja"
//   Biru     #1D4ED8  aksi dan kartu unggulan
//   Biru muda #EAF1FC latar bagian fitur
//   Emas     #F2B843  tombol utama di atas latar gelap, angka urutan
//
// Tipografi: Source Serif 4 untuk judul, Plus Jakarta Sans untuk teks.
// Halaman ini tidak menampilkan statistik; semua angka ada di dalam dashboard.
// ─────────────────────────────────────────────────────────────────────────────

const LANDING_CSS = `
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,500;8..60,600;8..60,700&display=swap');

.lp-serif {
  font-family: 'Source Serif 4', Georgia, 'Times New Roman', serif;
  font-optical-sizing: auto;
  font-variant-numeric: lining-nums;
}
.lp-h1 { font-size: clamp(34px, 2.6vw + 20px, 58px); line-height: 1.08; letter-spacing: -0.015em; font-weight: 600; }
.lp-h2 { font-size: clamp(26px, 1.4vw + 18px, 38px); line-height: 1.15; letter-spacing: -0.01em; font-weight: 600; }

.lp-hero {
  background-color: #0A2342;
  background-image: radial-gradient(rgba(255,255,255,0.075) 1px, transparent 1px);
  background-size: 24px 24px;
}
.lp :focus-visible { outline: 2px solid #1D4ED8; outline-offset: 2px; }
.lp-dark :focus-visible { outline-color: #F2B843; }
`;

const usePrefersReducedMotion = () => {
  const [reduce, setReduce] = useState(
    () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduce(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduce;
};

// ── Data konten ──────────────────────────────────────────────────────────────

type Module = { page: string; title: string; desc: string; icon: LucideIcon; tint: string; ink: string };

const MODULES: Module[] = [
  { page: "beranda", title: "Beranda",                   desc: "Ringkasan kondisi kepegawaian",         icon: Home,          tint: "rgba(96,165,250,0.18)",  ink: "#93C5FD" },
  { page: "opd",     title: "Perbandingan Antar OPD",    desc: "Bandingkan kondisi tiap OPD",           icon: BarChart2,     tint: "rgba(45,212,191,0.18)",  ink: "#5EEAD4" },
  { page: "pensiun", title: "Proyeksi Pensiun",          desc: "Antisipasi ASN yang akan pensiun",      icon: Calendar,      tint: "rgba(251,146,60,0.18)",  ink: "#FDBA74" },
  { page: "formasi", title: "Simulator Alokasi Formasi", desc: "Susun usulan formasi antar OPD",        icon: PieChart,      tint: "rgba(242,184,67,0.20)",  ink: "#F2B843" },
  { page: "chatbot", title: "Asisten AI",                desc: "Tanya jawab seputar data ASN",          icon: MessageSquare, tint: "rgba(167,139,250,0.20)", ink: "#C4B5FD" },
];

const STEPS = [
  { title: "Baca kondisi kepegawaian",  text: "Mulai dari ringkasan dan perbandingan antar OPD untuk melihat di mana kebutuhan paling mendesak." },
  { title: "Antisipasi pensiun",        text: "Lihat proyeksi pensiun beberapa tahun ke depan supaya rekrutmen pengganti tidak terlambat." },
  { title: "Susun usulan formasi",      text: "Simulasikan alokasi formasi, lalu tanyakan hal yang belum jelas kepada Asisten AI." },
];

const BANTUAN = [
  "Panduan Penggunaan",
  "FAQ / Pertanyaan Umum",
  "Kebijakan Privasi",
  "Syarat & Ketentuan",
  "Kontak Helpdesk",
  "Portal BKD Jatim",
];

const FEATURE_LINK =
  "cursor-pointer text-[14.5px] font-semibold underline underline-offset-4 transition-colors";

// ── Halaman ──────────────────────────────────────────────────────────────────

export default function LandingPage({ onEnter }: { onEnter: (page?: string) => void }) {
  const reduce = usePrefersReducedMotion();

  const scrollTo = (id: string) =>
    document.getElementById(id)?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });

  const sampleQuestions = [QUICK_TOPICS[1], QUICK_TOPICS[4]];

  return (
    <div className="lp min-h-screen bg-[#EAF1FC] text-[#3B4A60]" style={{ fontFamily: "var(--font-sans)" }}>
      <style>{LANDING_CSS}</style>

      {/* Header + hero berbagi latar navy */}
      <div className="lp-hero lp-dark">
        <div className="border-b border-white/10 text-[12.5px] text-[#B7C6DE]">
          <div className="mx-auto flex max-w-[1200px] items-center justify-between px-5 py-2 sm:px-8">
            <span className="font-medium">Pemerintah Provinsi Jawa Timur</span>
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden /> Sistem aktif
            </span>
          </div>
        </div>

        <header className="sticky top-0 z-40 border-b border-white/10 bg-[#0A2342]/95 backdrop-blur">
          <div className="mx-auto flex h-[68px] max-w-[1200px] items-center justify-between gap-6 px-5 sm:px-8">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#F2B843] text-[12px] font-extrabold tracking-wide text-[#0A2342]">
                BKD
              </span>
              <div className="leading-tight">
                <p className="text-[16px] font-bold text-white">SIAP-ASN</p>
                <p className="hidden text-[12px] text-[#9FB2D0] sm:block">Badan Kepegawaian Daerah Provinsi Jawa Timur</p>
              </div>
            </div>

            <nav aria-label="Navigasi halaman" className="hidden items-center gap-8 md:flex">
              {[
                { label: "Fitur",      anchor: "fitur"      },
                { label: "Alur kerja", anchor: "alur-kerja" },
                { label: "Kontak",     anchor: "kontak"     },
              ].map(({ label, anchor }) => (
                <button
                  key={anchor}
                  type="button"
                  onClick={() => scrollTo(anchor)}
                  className="cursor-pointer text-[14px] font-medium text-[#C9D5E8] transition-colors hover:text-white">
                  {label}
                </button>
              ))}
            </nav>

            <button
              type="button"
              onClick={() => onEnter()}
              className="inline-flex min-h-[40px] cursor-pointer items-center justify-center rounded-lg border border-white/35 px-5 text-[14px] font-semibold text-white transition-colors hover:bg-white/10">
              Masuk
            </button>
          </div>
        </header>

        {/* Hero */}
        <section className="relative overflow-hidden">
          {/* cincin dekoratif */}
          <svg aria-hidden className="pointer-events-none absolute -right-40 top-1/2 hidden -translate-y-1/2 lg:block" width="760" height="760" viewBox="0 0 760 760" fill="none">
            <circle cx="380" cy="380" r="370" stroke="rgba(255,255,255,0.07)" />
            <circle cx="380" cy="380" r="280" stroke="rgba(255,255,255,0.07)" />
            <circle cx="380" cy="380" r="190" stroke="rgba(242,184,67,0.18)" />
          </svg>

          <div className="relative mx-auto grid max-w-[1200px] items-center gap-12 px-5 pb-16 pt-14 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,460px)] lg:gap-16 lg:pb-24 lg:pt-20">
            <div>
              <div className="mb-6 h-1 w-14 rounded-full bg-[#F2B843]" aria-hidden />
              <h1 className="lp-serif lp-h1 max-w-[17ch] text-white">
                Satu tempat untuk merencanakan kebutuhan ASN Jawa Timur
              </h1>
              <p className="mt-6 max-w-[52ch] text-[17px] leading-[1.7] text-[#C3D0E6]">
                SIAP-ASN membantu BKD dan OPD membaca kondisi kepegawaian, mengantisipasi pensiun, dan menyusun usulan
                formasi berbasis data.
              </p>
              <div className="mt-9 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => onEnter()}
                  className="inline-flex min-h-[50px] cursor-pointer items-center justify-center rounded-lg bg-[#F2B843] px-7 text-[15px] font-bold text-[#0A2342] transition-colors hover:bg-[#F7C968]">
                  Masuk ke dashboard
                </button>
                <button
                  type="button"
                  onClick={() => onEnter("chatbot")}
                  className="inline-flex min-h-[50px] cursor-pointer items-center justify-center gap-2 rounded-lg border border-white/35 px-6 text-[15px] font-semibold text-white transition-colors hover:bg-white/10">
                  <Bot size={17} aria-hidden /> Tanya Asisten AI
                </button>
              </div>
            </div>

            {/* Akses cepat ke menu dashboard */}
            <nav
              aria-label="Menu dashboard"
              className="rounded-2xl border border-white/15 bg-white/[0.07] p-3 shadow-[0_30px_60px_-30px_rgba(0,0,0,0.6)] backdrop-blur-sm">
              <p className="px-3 pb-2 pt-2 text-[14px] font-semibold text-white">Langsung ke menu dashboard</p>
              <ul>
                {MODULES.map(({ page, title, desc, icon: Icon, tint, ink }) => (
                  <li key={page}>
                    <button
                      type="button"
                      onClick={() => onEnter(page)}
                      className="group flex w-full cursor-pointer items-center gap-4 rounded-xl px-3 py-3 text-left transition-colors hover:bg-white/10">
                      <span
                        className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-lg"
                        style={{ background: tint }}>
                        <Icon size={20} style={{ color: ink }} aria-hidden />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-[15px] font-semibold text-white">{title}</span>
                        <span className="block text-[13px] text-[#A9BAD6]">{desc}</span>
                      </span>
                      <ChevronRight size={18} className="flex-shrink-0 text-[#7F93B5] transition-transform group-hover:translate-x-0.5 group-hover:text-white" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
          </div>
        </section>
      </div>

      <main>
        {/* Fitur */}
        <section id="fitur" className="scroll-mt-20 py-16 lg:py-24">
          <div className="mx-auto max-w-[1200px] px-5 sm:px-8">
            <div className="max-w-[640px]">
              <h2 className="lp-serif lp-h2 text-[#0A2342]">Yang bisa Anda kerjakan di SIAP-ASN</h2>
              <p className="mt-3 text-[16px] leading-[1.65] text-[#3B4A60]">
                Empat alat untuk membaca data kepegawaian dan menyiapkan keputusan perencanaan.
              </p>
            </div>

            <div className="mt-10 grid gap-5 lg:grid-cols-3 lg:grid-rows-[auto_auto]">
              {/* Unggulan: Asisten AI */}
              <article className="flex flex-col rounded-2xl bg-[#1D4ED8] p-7 text-white lg:row-span-2 lg:p-8">
                <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-white/15">
                  <Bot size={24} aria-hidden />
                </span>
                <h3 className="lp-serif mt-6 text-[26px] font-semibold leading-tight">Asisten AI</h3>
                <p className="mt-3 text-[15px] leading-[1.7] text-[#DCE7FF]">
                  Tanyakan kondisi kepegawaian dengan bahasa sehari-hari. Jawaban bersumber dari data agregat ASN
                  Provinsi Jawa Timur.
                </p>
                <ul className="mt-6 space-y-2.5">
                  {sampleQuestions.map(q => (
                    <li key={q} className="rounded-xl border border-white/20 bg-white/10 px-4 py-3 text-[14px] leading-snug">
                      {q}
                    </li>
                  ))}
                </ul>
                <div className="mt-auto pt-8">
                  <button
                    type="button"
                    onClick={() => onEnter("chatbot")}
                    className="inline-flex min-h-[46px] cursor-pointer items-center justify-center rounded-lg bg-white px-5 text-[14.5px] font-semibold text-[#1D4ED8] transition-colors hover:bg-[#EAF1FC]">
                    Coba Asisten AI
                  </button>
                </div>
              </article>

              {/* Proyeksi pensiun */}
              <article className="rounded-2xl border border-[#D3DFF5] bg-white p-7">
                <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#FFEDE0]">
                  <Calendar size={24} className="text-[#C2410C]" aria-hidden />
                </span>
                <h3 className="mt-5 text-[18px] font-bold text-[#0A2342]">Proyeksi Pensiun</h3>
                <p className="mt-2 text-[15px] leading-[1.65]">
                  Lihat kapan ASN mencapai batas usia pensiun, sehingga pengganti bisa disiapkan jauh sebelumnya.
                </p>
                <button type="button" onClick={() => onEnter("pensiun")} className={`${FEATURE_LINK} mt-5 text-[#1D4ED8] decoration-[#1D4ED8]/30 hover:decoration-[#1D4ED8]`}>
                  Buka proyeksi pensiun
                </button>
              </article>

              {/* Perbandingan OPD */}
              <article className="rounded-2xl border border-[#D3DFF5] bg-white p-7">
                <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#DCF3EE]">
                  <BarChart2 size={24} className="text-[#0B6B63]" aria-hidden />
                </span>
                <h3 className="mt-5 text-[18px] font-bold text-[#0A2342]">Perbandingan Antar OPD</h3>
                <p className="mt-2 text-[15px] leading-[1.65]">
                  Bandingkan kondisi kepegawaian tiap OPD dan temukan yang paling rawan kekurangan pegawai.
                </p>
                <button type="button" onClick={() => onEnter("opd")} className={`${FEATURE_LINK} mt-5 text-[#1D4ED8] decoration-[#1D4ED8]/30 hover:decoration-[#1D4ED8]`}>
                  Buka perbandingan OPD
                </button>
              </article>

              {/* Simulator formasi */}
              <article className="rounded-2xl border border-[#D3DFF5] bg-white p-7 lg:col-span-2">
                <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:gap-6">
                  <span className="flex h-12 w-12 flex-shrink-0 items-center justify-center rounded-xl bg-[#FDF3D0]">
                    <PieChart size={24} className="text-[#8A5A00]" aria-hidden />
                  </span>
                  <div>
                    <h3 className="text-[18px] font-bold text-[#0A2342]">Simulator Alokasi Formasi</h3>
                    <p className="mt-2 max-w-[60ch] text-[15px] leading-[1.65]">
                      Simulasikan pembagian formasi rekrutmen antar OPD dengan metode Greedy, Genetic Algorithm, dan
                      Simulated Annealing, lalu bandingkan hasilnya sebelum menentukan usulan.
                    </p>
                    <button type="button" onClick={() => onEnter("formasi")} className={`${FEATURE_LINK} mt-5 text-[#1D4ED8] decoration-[#1D4ED8]/30 hover:decoration-[#1D4ED8]`}>
                      Buka simulator formasi
                    </button>
                  </div>
                </div>
              </article>
            </div>
          </div>
        </section>

        {/* Alur kerja */}
        <section id="alur-kerja" className="lp-dark scroll-mt-20 bg-[#0F2D5C] py-16 text-white lg:py-24">
          <div className="mx-auto max-w-[1200px] px-5 sm:px-8">
            <div className="max-w-[640px]">
              <h2 className="lp-serif lp-h2">Dari membaca data sampai menyusun formasi</h2>
              <p className="mt-3 text-[16px] leading-[1.65] text-[#C3D0E6]">
                Urutan yang biasa dipakai tim perencanaan, dari kondisi saat ini sampai usulan.
              </p>
            </div>

            <ol className="mt-12 grid gap-6 md:grid-cols-3">
              {STEPS.map((s, i) => (
                <li key={s.title} className="rounded-2xl border border-white/15 bg-white/[0.06] p-7">
                  <span className="lp-serif text-[44px] font-semibold leading-none text-[#F2B843]">{i + 1}</span>
                  <h3 className="mt-5 text-[18px] font-bold">{s.title}</h3>
                  <p className="mt-2 text-[15px] leading-[1.65] text-[#C3D0E6]">{s.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Ajakan masuk */}
        <section className="bg-[#1D4ED8] py-14 text-white">
          <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-6 px-5 sm:px-8">
            <h2 className="lp-serif max-w-[26ch] text-[28px] font-semibold leading-[1.2]">
              Mulai dari data kepegawaian OPD Anda
            </h2>
            <button
              type="button"
              onClick={() => onEnter()}
              className="inline-flex min-h-[50px] cursor-pointer items-center justify-center rounded-lg bg-[#F2B843] px-7 text-[15px] font-bold text-[#0A2342] transition-colors hover:bg-[#F7C968]">
              Masuk ke dashboard
            </button>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer id="kontak" className="lp-dark scroll-mt-20 bg-[#071A33] text-[#B7C3D6]">
        <div className="mx-auto max-w-[1200px] px-5 sm:px-8">
          <div className="grid gap-10 py-12 md:grid-cols-[1.3fr_1fr_1fr]">
            <div>
              <div className="mb-3 flex items-center gap-2.5">
                <span className="flex h-8 w-8 items-center justify-center rounded-md bg-[#F2B843] text-[11px] font-extrabold text-[#0A2342]">BKD</span>
                <span className="text-[16px] font-bold text-white">SIAP-ASN</span>
              </div>
              <p className="max-w-[40ch] text-[14px] leading-[1.65]">
                Sistem Informasi Analitik dan Prediksi ASN untuk perencanaan SDM berbasis data kepegawaian Provinsi Jawa Timur.
              </p>
            </div>

            <div>
              <p className="mb-4 text-[14px] font-semibold text-white">Kontak</p>
              <ul className="space-y-3 text-[14px]">
                <li className="flex items-start gap-2.5">
                  <Phone size={15} className="mt-0.5 flex-shrink-0 text-[#F2B843]" aria-hidden />
                  <span>031-8491008 (Helpdesk BKD Jatim)</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <Clock size={15} className="mt-0.5 flex-shrink-0 text-[#F2B843]" aria-hidden />
                  <span>Senin–Jumat, 07.30–16.00 WIB</span>
                </li>
                <li className="flex items-start gap-2.5">
                  <MapPin size={15} className="mt-0.5 flex-shrink-0 text-[#F2B843]" aria-hidden />
                  <span>Jl. Pahlawan No.110, Surabaya 60174</span>
                </li>
              </ul>
            </div>

            <div>
              <p className="mb-4 text-[14px] font-semibold text-white">Bantuan</p>
              <ul className="space-y-2.5 text-[14px]">
                {BANTUAN.map(l => (
                  <li key={l}>
                    {/* Ganti href="#" dengan tautan sebenarnya */}
                    <a href="#" onClick={e => e.preventDefault()} className="underline-offset-4 transition-colors hover:text-white hover:underline">
                      {l}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/10 py-6 text-[13px]">
            <p>© 2026 Badan Kepegawaian Daerah Provinsi Jawa Timur. Hak cipta dilindungi.</p>
            <p className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden /> Sistem aktif
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
