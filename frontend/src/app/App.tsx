import React, { useState } from "react";
import {
  Home, BarChart2, Calendar, MessageSquare,
  PieChart, ExternalLink, User, Menu, X,
} from "lucide-react";
import { GRAD } from "../lib/ui";
import LandingPage from "./LandingPage";
import BerandaPage   from "../pages/Beranda";
import OPDPage       from "../pages/PerbandinganAntarOPD";
import PensiunPage   from "../pages/ProyeksiPensiunBUP";
import FormasiPage   from "../pages/SimulatorFormasi";
import ChatbotPage   from "../pages/AsistenAI";

// ── Nav registry ──────────────────────────────────────────────────────────────

const NAV = [
  { id: "beranda",  label: "Beranda",                          icon: Home          },
  { id: "opd",      label: "Perbandingan Antar OPD",            icon: BarChart2     },
  { id: "pensiun",  label: "Proyeksi Pensiun (BUP)",            icon: Calendar      },
  { id: "formasi",  label: "Simulator Alokasi Formasi",         icon: PieChart      },
  { id: "chatbot",  label: "Asisten AI",                        icon: MessageSquare },
];

const PAGES: Record<string, React.FC<any>> = {
  beranda:  BerandaPage,
  opd:      OPDPage,
  pensiun:  PensiunPage,
  formasi:  FormasiPage,
  chatbot:  ChatbotPage,
};

// ── Sidebar ───────────────────────────────────────────────────────────────────
// FIX: collapsed state (56px) shows ONLY the BKD logo — no hamburger.
// The topbar hamburger is the single toggle source of truth, eliminating
// the double-☰ bug that appeared when sidebar was collapsed.

const Sidebar = ({ active, onNav, onLanding, open, onToggle }: {
  active: string; onNav: (id: string) => void; onLanding: () => void;
  open: boolean; onToggle: () => void;
}) => (
  <aside
    className="flex-shrink-0 h-full bg-white border-r border-gray-200 flex flex-col overflow-hidden transition-all duration-300"
    style={{ width: open ? 240 : 56 }}>

    {/* Header — toggle button at fixed left-edge position in both open and collapsed states */}
    <div className="border-b border-gray-100 flex-shrink-0 flex items-center" style={{ minHeight: 56 }}>
      <button onClick={onToggle} title={open ? "Tutup sidebar" : "Buka sidebar"}
        className="w-14 h-14 flex-shrink-0 flex items-center justify-center text-gray-500 hover:text-gray-700 hover:bg-gray-50 transition-colors">
        {open ? <X size={16} /> : <Menu size={16} />}
      </button>
      {open && (
        <div className="flex items-center gap-2 pr-3 min-w-0 flex-1">
          <div className="w-7 h-7 rounded-lg flex items-center justify-center flex-shrink-0" style={{ background: GRAD.blue }}>
            <span className="text-white text-[9px] font-black tracking-wide">BKD</span>
          </div>
          <div className="min-w-0">
            <p className="text-xs font-black text-gray-800 leading-none truncate" style={{ fontFamily: "var(--font-display)" }}>SIAP-ASN</p>
            <p className="text-[10px] font-semibold text-blue-600 leading-tight mt-0.5">BKD Jawa Timur</p>
          </div>
        </div>
      )}
    </div>

    {/* Nav items */}
    <nav className="flex-1 overflow-y-auto py-3 px-1.5 space-y-0.5">
      {open && <p className="text-[10px] font-bold text-gray-400 uppercase tracking-widest px-2 mb-2">Menu Utama</p>}
      {NAV.map(({ id, label, icon: Icon }) => {
        const isActive = active === id;
        return (
          <button key={id} onClick={() => onNav(id)} title={!open ? label : undefined}
            className={`w-full flex items-center py-2 rounded-xl transition-all duration-150 text-[13px] font-semibold
              ${open ? "gap-2.5 px-2.5" : "justify-center px-2"}
              ${isActive
                ? open
                  ? "bg-blue-50 text-blue-700 border-l-[3px] border-blue-600 pl-[7px]"
                  : "bg-blue-50 text-blue-700"
                : "text-gray-600 hover:bg-gray-50 hover:text-gray-900" + (open ? " border-l-[3px] border-transparent" : "")}`}>
            <Icon size={15} className={isActive ? "text-blue-600 flex-shrink-0" : "text-gray-400 flex-shrink-0"} />
            {open && <span className="leading-tight truncate">{label}</span>}
          </button>
        );
      })}
    </nav>

    {/* Footer */}
    <div className={`border-t border-gray-100 flex-shrink-0 ${open ? "px-3 py-3 space-y-1" : "px-1.5 py-2 flex flex-col items-center gap-2"}`}>
      {open ? (
        <>
          <button onClick={onLanding}
            className="w-full flex items-center gap-2 px-2 py-2 rounded-xl text-gray-500 hover:bg-gray-50 text-xs font-semibold transition-colors">
            <ExternalLink size={12} /> Kembali ke Beranda Publik
          </button>
          <div className="flex items-center gap-2 px-2 py-1.5">
            <div className="w-7 h-7 rounded-full bg-blue-100 flex items-center justify-center flex-shrink-0">
              <User size={13} className="text-blue-600" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-bold text-gray-700 truncate">Analis Kepegawaian</p>
              <p className="text-[10px] text-gray-400">Tim SPK · BKD Jatim</p>
            </div>
          </div>
        </>
      ) : (
        <>
          <button onClick={onLanding} title="Beranda Publik"
            className="p-2 rounded-xl text-gray-400 hover:bg-gray-50 hover:text-gray-600 transition-colors">
            <ExternalLink size={14} />
          </button>
          <div className="w-7 h-7 rounded-full bg-blue-100 flex items-center justify-center">
            <User size={13} className="text-blue-600" />
          </div>
        </>
      )}
    </div>
  </aside>
);

// ── Topbar ────────────────────────────────────────────────────────────────────
// Single toggle control — icon changes between ☰ and ✕ based on sidebar state.

const Topbar = ({ activePage }: { activePage: string }) => {
  const pageLabel = NAV.find(n => n.id === activePage)?.label ?? "Dashboard";
  return (
    <header className="bg-white border-b border-gray-200 flex items-center gap-3 px-4 flex-shrink-0"
      style={{ height: 56 }}>
      <span className="text-sm font-bold text-gray-700 truncate">{pageLabel}</span>
      <div className="ml-auto flex items-center gap-2.5">
        <div className="hidden sm:flex items-center gap-1.5 bg-blue-50 border border-blue-100 rounded-full px-3 py-1">
          <div className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
          <span className="text-[11px] font-bold text-blue-600">Data Agustus 2026</span>
        </div>
        <div className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center flex-shrink-0">
          <User size={14} className="text-blue-600" />
        </div>
      </div>
    </header>
  );
};

// ── App Shell ─────────────────────────────────────────────────────────────────

export default function App() {
  const [view, setView]               = useState<"landing" | "dashboard">("landing");
  const [activePage, setActivePage]   = useState("beranda");
  const [sidebarOpen, setSidebarOpen] = useState(true);

  const Page      = PAGES[activePage] ?? BerandaPage;
  const isChatbot = activePage === "chatbot";

  if (view === "landing") return <LandingPage onEnter={(page = "beranda") => { setActivePage(page); setView("dashboard"); }} />;

  return (
    <div className="flex h-screen overflow-hidden" style={{ background: "#FAFAF8", fontFamily: "var(--font-sans)" }}>
      <Sidebar
        active={activePage}
        onNav={setActivePage}
        onLanding={() => setView("landing")}
        open={sidebarOpen}
        onToggle={() => setSidebarOpen(o => !o)}
      />
      <div className="flex-1 flex flex-col overflow-hidden min-w-0">
        <Topbar activePage={activePage} />
        <main className={`flex-1 ${isChatbot ? "overflow-hidden" : "overflow-y-auto"} min-w-0`}>
          {isChatbot
            ? <div className="h-full flex flex-col"><Page onNav={setActivePage} /></div>
            : <Page onNav={setActivePage} />}
        </main>
      </div>
    </div>
  );
}
