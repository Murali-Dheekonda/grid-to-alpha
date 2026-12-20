"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type WindowKey = "full_2022_2026" | "ai_cycle_2024_2026" | "recent_1y";
type CorrWindowKey = "trailing_252d" | "full_2022_2026";
type TabKey = "overview" | "equities" | "capex" | "nlp" | "grid" | "quality";
type FundBasis = "FY" | "TTM";

interface HealthResponse {
  status: string;
  db_path: string;
  row_counts: Record<string, number>;
  freshness: {
    max_equity_date: string;
    max_grid_complete_date: string;
    max_sec_filing_date: string;
  };
}

interface PitSnapshot {
  trade_date: string;
  hyperscaler_fy_capex_usd_b: number;
  hyperscaler_fy_ocf_usd_b: number;
  hyperscaler_fy_fcf_usd_b: number;
  hyperscaler_capex_to_ocf_pct: number;
  latest_hyperscaler_filing_date: string;
}

interface EquityStatRow {
  ticker: string;
  entity_name: string;
  asset_class: string;
  total_return_pct: number | null;
  cagr_pct: number | null;
  ann_vol_pct: number | null;
  sharpe_rf0: number | null;
  max_drawdown_pct: number | null;
  spy_beta: number | null;
  spy_beta_tstat?: number | null;
  ann_alpha_pct: number | null;
  r_squared?: number | null;
}

interface GridSnapshotRow {
  respondent: string;
  respondent_name: string;
  complete_days: number;
  avg_daily_mwh: number;
  avg_clean_pct: number;
  avg_peak_ratio: number;
}

interface SmhCorrRow {
  ticker: string;
  pearson_corr: number;
  n_obs: number;
}

interface OverviewResponse {
  window: WindowKey;
  hyperscaler_pit_latest: PitSnapshot | null;
  hyperscaler_pit_timeline: PitSnapshot[];
  equity_leaderboard: EquityStatRow[];
  grid_snapshot: GridSnapshotRow[];
  smh_trailing_corr: SmhCorrRow[];
}

interface EquitySeriesRow {
  trade_date: string;
  ticker: string;
  rebased_100: number | null;
}

interface CorrMatrixRow {
  ticker_a: string;
  ticker_b: string;
  pearson_corr: number;
  n_obs: number;
}

interface FundamentalRow {
  ticker: string;
  form: string;
  period_basis: string;
  period_end_date: string;
  filing_date: string;
  capex_usd_b: number;
  ocf_usd_b: number;
  free_cash_flow_usd_b: number;
  capex_to_ocf_pct: number | null;
}

interface FundamentalsResponse {
  basis: string;
  latest_fy: FundamentalRow[];
  data: FundamentalRow[];
}

interface NlpRow {
  ticker: string;
  period_of_report: string;
  filing_date: string;
  word_count: number;
  yoy_novelty_score: number | null;
  power_grid_per_10k_words: number;
  data_center_capex_per_10k_words: number;
  cooling_water_env_per_10k_words: number;
  ai_roi_depreciation_per_10k_words: number;
  sample_power_snippet: string | null;
}

interface GridDailyRow {
  grid_date: string;
  respondent: string;
  total_mwh: number;
}

interface GridProfileRow {
  respondent: string;
  grid_hour: number;
  avg_nuclear_mwh: number;
  avg_solar_mwh: number;
  avg_wind_mwh: number;
  avg_gas_mwh: number;
  avg_coal_mwh: number;
}

interface AuditRow {
  table_name: string;
  source_name: string;
  row_count: number;
  null_row_pct: number;
  duplicate_key_count: number;
  negative_value_count: number;
  min_date: string;
  max_date: string;
  validation_status: string;
}

const INK_PALETTE: Record<string, string> = {
  SMH: "#1f4e5f",
  NVDA: "#2d6a4f",
  AVGO: "#6b4c35",
  TSM: "#8c5a2b",
  AMD: "#9b2c2c",
  SPY: "#52525b",
  MSFT: "#3b5b76",
  AMZN: "#b45309",
  GOOGL: "#2f6f5e",
  META: "#7c3aed",
  ORCL: "#991b1b",
};

const SELECTABLE_TICKERS = [
  "SMH",
  "NVDA",
  "AVGO",
  "TSM",
  "AMD",
  "SPY",
  "MSFT",
  "AMZN",
  "GOOGL",
  "META",
  "ORCL",
];
const HYPERSCALERS = ["AMZN", "MSFT", "GOOGL", "META", "ORCL"];
const RESPONDENTS = ["MIDA", "CISO", "CAR", "NYIS"];

const BA_SHORT: Record<string, string> = {
  MIDA: "PJM / Mid-Atlantic",
  CISO: "CAISO / California",
  CAR: "Carolinas",
  NYIS: "NYISO / New York",
};

const WINDOW_START: Record<WindowKey, string> = {
  full_2022_2026: "2022-01-03",
  ai_cycle_2024_2026: "2024-01-01",
  recent_1y: "2025-12-18",
};

const TOOLTIP_STYLE = {
  backgroundColor: "#ffffff",
  borderColor: "#cbd5e1",
  borderRadius: 2,
  color: "#18181b",
  fontSize: 12,
};

function toNum(v: unknown): number | null {
  if (typeof v === "number" && Number.isFinite(v)) return v;
  if (typeof v === "string") {
    const n = Number(v);
    if (Number.isFinite(n)) return n;
  }
  return null;
}

function fmtB(v: number | null | undefined, d = 1): string {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${v < 0 ? "-" : ""}$${Math.abs(v).toFixed(d)}B`;
}

function fmtPct(v: number | null | undefined, d = 1, plus = false): string {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${plus && v > 0 ? "+" : ""}${v.toFixed(d)}%`;
}

function fmtN(v: number | null | undefined, d = 2): string {
  if (v == null || !Number.isFinite(v)) return "—";
  return v.toFixed(d);
}

export default function Home() {
  const [tab, setTab] = useState<TabKey>("overview");
  const [windowKey, setWindowKey] = useState<WindowKey>("full_2022_2026");
  const [corrWindow, setCorrWindow] = useState<CorrWindowKey>("trailing_252d");
  const [fundBasis, setFundBasis] = useState<FundBasis>("FY");
  const [selectedTickers, setSelectedTickers] = useState<string[]>([
    "SMH",
    "NVDA",
    "AVGO",
    "SPY",
    "MSFT",
    "ORCL",
  ]);
  const [selectedBa, setSelectedBa] = useState<string>("MIDA");
  const [showNotes, setShowNotes] = useState<boolean>(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [equityStats, setEquityStats] = useState<EquityStatRow[]>([]);
  const [equitySeries, setEquitySeries] = useState<EquitySeriesRow[]>([]);
  const [corrRows, setCorrRows] = useState<CorrMatrixRow[]>([]);
  const [fundamentals, setFundamentals] = useState<FundamentalsResponse | null>(null);
  const [nlpRows, setNlpRows] = useState<NlpRow[]>([]);
  const [gridDaily, setGridDaily] = useState<GridDailyRow[]>([]);
  const [gridProfile, setGridProfile] = useState<GridProfileRow[]>([]);
  const [auditRows, setAuditRows] = useState<AuditRow[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetch(`${API_BASE}/api/health`),
      fetch(`${API_BASE}/api/nlp`),
      fetch(`${API_BASE}/api/grid/daily?respondents=MIDA,CISO,CAR,NYIS`),
      fetch(`${API_BASE}/api/grid/profile`),
      fetch(`${API_BASE}/api/quality`),
    ])
      .then(async ([h, n, gd, gp, q]) => {
        if (!h.ok) throw new Error(`HTTP ${h.status}`);
        const [hj, nj, gdj, gpj, qj] = await Promise.all([
          h.json(),
          n.json(),
          gd.json(),
          gp.json(),
          q.json(),
        ]);
        if (!active) return;
        setHealth(hj);
        setNlpRows(nj.data || []);
        setGridDaily(gdj.data || []);
        setGridProfile(gpj.data || []);
        setAuditRows(qj.latest_run || []);
        setErrorMsg(null);
      })
      .catch((e) => {
        if (active) setErrorMsg(e instanceof Error ? e.message : "API unreachable");
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetch(`${API_BASE}/api/overview?window=${windowKey}`),
      fetch(`${API_BASE}/api/equities/stats?window=${windowKey}`),
    ])
      .then(async ([ov, st]) => {
        if (!ov.ok || !st.ok) return;
        const [ovj, stj] = await Promise.all([ov.json(), st.json()]);
        if (!active) return;
        setOverview(ovj);
        setEquityStats(stj.data || []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [windowKey]);

  useEffect(() => {
    if (!selectedTickers.length) return;
    let active = true;
    fetch(
      `${API_BASE}/api/equities/series?tickers=${encodeURIComponent(
        selectedTickers.join(",")
      )}&start=${WINDOW_START[windowKey]}`
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (active && j) setEquitySeries(j.data || []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [selectedTickers, windowKey]);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/equities/correlations?window=${corrWindow}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (active && j) setCorrRows(j.data || []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [corrWindow]);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/fundamentals?basis=${fundBasis}&deduped=true`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (active && j) setFundamentals(j);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [fundBasis]);

  const rebasedData = useMemo(() => {
    const map = new Map<string, Record<string, string | number | null>>();
    for (const r of equitySeries) {
      const row = map.get(r.trade_date) ?? { trade_date: r.trade_date };
      row[r.ticker] = r.rebased_100;
      map.set(r.trade_date, row);
    }
    return Array.from(map.values()).sort((a, b) =>
      String(a.trade_date).localeCompare(String(b.trade_date))
    );
  }, [equitySeries]);

  const corrMap = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of corrRows) m.set(`${r.ticker_a}|${r.ticker_b}`, r.pearson_corr);
    return m;
  }, [corrRows]);

  const corrTickers = [
    "SMH",
    "SOXX",
    "NVDA",
    "AVGO",
    "TSM",
    "AMD",
    "SPY",
    "ORCL",
    "GOOGL",
    "AMZN",
    "META",
    "MSFT",
  ];

  const capexTrend = useMemo(() => {
    if (!fundamentals) return [];
    const m = new Map<string, Record<string, string | number>>();
    for (const r of fundamentals.data) {
      const key =
        fundBasis === "FY"
          ? r.period_end_date.slice(0, 4)
          : r.period_end_date.slice(0, 7);
      const row = m.get(key) ?? { period: key };
      row[r.ticker] = r.capex_usd_b;
      m.set(key, row);
    }
    return Array.from(m.values()).sort((a, b) =>
      String(a.period).localeCompare(String(b.period))
    );
  }, [fundamentals, fundBasis]);

  const nlpLatest = useMemo(() => {
    const m = new Map<string, NlpRow>();
    for (const r of nlpRows) {
      const prev = m.get(r.ticker);
      if (!prev || r.period_of_report > prev.period_of_report) m.set(r.ticker, r);
    }
    return Array.from(m.values()).sort(
      (a, b) => b.power_grid_per_10k_words - a.power_grid_per_10k_words
    );
  }, [nlpRows]);

  const nlpTrend = useMemo(() => {
    const m = new Map<string, Record<string, string | number>>();
    for (const r of nlpRows) {
      const yr = r.period_of_report.slice(0, 4);
      const row = m.get(yr) ?? { year: yr };
      row[r.ticker] = r.power_grid_per_10k_words;
      m.set(yr, row);
    }
    return Array.from(m.values()).sort((a, b) =>
      String(a.year).localeCompare(String(b.year))
    );
  }, [nlpRows]);

  const baProfile = useMemo(
    () =>
      gridProfile
        .filter((r) => r.respondent === selectedBa)
        .sort((a, b) => a.grid_hour - b.grid_hour)
        .map((r) => ({ ...r, hour: `${String(r.grid_hour).padStart(2, "0")}` })),
    [gridProfile, selectedBa]
  );

  const gridDailySeries = useMemo(() => {
    const m = new Map<string, Record<string, string | number>>();
    for (const r of gridDaily) {
      const row = m.get(r.grid_date) ?? { grid_date: r.grid_date };
      row[r.respondent] = Math.round(r.total_mwh / 1000);
      m.set(r.grid_date, row);
    }
    return Array.from(m.values()).sort((a, b) =>
      String(a.grid_date).localeCompare(String(b.grid_date))
    );
  }, [gridDaily]);

  const pit = overview?.hyperscaler_pit_latest;

  function toggleTicker(t: string) {
    setSelectedTickers((prev) =>
      prev.includes(t) ? (prev.length > 1 ? prev.filter((x) => x !== t) : prev) : [...prev, t]
    );
  }

  return (
    <div className="min-h-screen bg-[#f5f3ed] text-zinc-900">
      <header className="border-b border-[#d6d1c4] bg-[#fbfaf7]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-end justify-between gap-4 px-6 pt-5 pb-4">
          <div>
            <div className="flex items-baseline gap-3">
              <h1 className="font-serif text-2xl tracking-tight text-zinc-950">
                Grid-to-Alpha
              </h1>
              <span className="font-mono text-[11px] uppercase tracking-wider text-zinc-500">
                {health?.status === "ok" ? "duckdb · ro" : "offline"}
              </span>
            </div>
            <p className="mt-1 font-mono text-[11px] text-zinc-500">
              {health?.freshness
                ? `eq ${health.freshness.max_equity_date} · grid ${health.freshness.max_grid_complete_date} · sec ${health.freshness.max_sec_filing_date}`
                : "waiting for local api"}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs">
            <div className="flex border border-[#d6d1c4] bg-white">
              {(
                [
                  ["full_2022_2026", "22-26"],
                  ["ai_cycle_2024_2026", "24+"],
                  ["recent_1y", "1Y"],
                ] as [WindowKey, string][]
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  onClick={() => setWindowKey(k)}
                  className={`px-2.5 py-1 font-mono ${
                    windowKey === k
                      ? "bg-zinc-900 text-[#fbfaf7]"
                      : "text-zinc-600 hover:bg-zinc-100"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <button
              onClick={() => setShowNotes((v) => !v)}
              className="border border-[#d6d1c4] bg-white px-2.5 py-1 font-mono text-zinc-700 hover:bg-zinc-100"
            >
              {showNotes ? "Hide notes" : "Methodology"}
            </button>
          </div>
        </div>

        <nav className="mx-auto flex max-w-6xl gap-6 overflow-x-auto px-6 text-sm">
          {(
            [
              ["overview", "Overview"],
              ["equities", "Equities & HAC"],
              ["capex", "CapEx / FCF"],
              ["nlp", "10-K Text"],
              ["grid", "EIA-930"],
              ["quality", "Audit"],
            ] as [TabKey, string][]
          ).map(([id, label]) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`shrink-0 border-b-2 pb-2.5 pt-1 ${
                tab === id
                  ? "border-zinc-900 font-medium text-zinc-950"
                  : "border-transparent text-zinc-500 hover:text-zinc-800"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-6">
        {showNotes && (
          <div className="mb-6 border border-[#d6d1c4] bg-white p-4 text-xs leading-relaxed text-zinc-700">
            <p className="font-medium text-zinc-900">Desk notes</p>
            <p className="mt-1">
              Hyperscaler aggregates use 10-K FY rows only (point-in-time on{" "}
              <code>filing_date</code>); AMZN 10-Q TTM figures live in the{" "}
              <code>TTM</code> toggle. EIA-930 hours are UTC on days with &ge;23h
              reported; <code>OTH</code> reflects net balancing residuals.
            </p>
          </div>
        )}

        {errorMsg && (
          <div className="mb-6 border border-red-300 bg-red-50 p-3 font-mono text-xs text-red-900">
            API error: {errorMsg} ({API_BASE})
          </div>
        )}

        {tab === "overview" && overview && (
          <div className="space-y-8">
            <section className="grid grid-cols-2 border border-[#d6d1c4] bg-white lg:grid-cols-4">
              <div className="border-b border-r border-[#d6d1c4] p-4 lg:border-b-0">
                <div className="font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                  5-Firm FY CapEx
                </div>
                <div className="mt-1 font-mono text-2xl tabular-nums text-zinc-950">
                  {fmtB(pit?.hyperscaler_fy_capex_usd_b)}
                </div>
                <div className="mt-1 text-[11px] text-zinc-500">
                  filed {pit?.latest_hyperscaler_filing_date || "—"}
                </div>
              </div>
              <div className="border-b border-[#d6d1c4] p-4 lg:border-b-0 lg:border-r">
                <div className="font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                  FY OCF
                </div>
                <div className="mt-1 font-mono text-2xl tabular-nums text-zinc-950">
                  {fmtB(pit?.hyperscaler_fy_ocf_usd_b)}
                </div>
                <div className="mt-1 text-[11px] text-zinc-500">
                  as of {pit?.trade_date || "—"}
                </div>
              </div>
              <div className="border-r border-[#d6d1c4] p-4">
                <div className="font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                  FY FCF
                </div>
                <div className="mt-1 font-mono text-2xl tabular-nums text-zinc-950">
                  {fmtB(pit?.hyperscaler_fy_fcf_usd_b)}
                </div>
                <div className="mt-1 text-[11px] text-zinc-500">
                  ORCL -$23.7B in FY26
                </div>
              </div>
              <div className="p-4">
                <div className="font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                  CapEx / OCF
                </div>
                <div className="mt-1 font-mono text-2xl tabular-nums text-zinc-950">
                  {fmtPct(pit?.hyperscaler_capex_to_ocf_pct)}
                </div>
                <div className="mt-1 text-[11px] text-zinc-500">
                  10-K basis
                </div>
              </div>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <div className="border border-[#d6d1c4] bg-white p-5">
                <div className="flex items-baseline justify-between">
                  <h2 className="text-sm font-medium text-zinc-900">
                    PIT hyperscaler cash flows
                  </h2>
                  <span className="font-mono text-[11px] text-zinc-500">$B</span>
                </div>
                <div className="mt-4 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={overview.hyperscaler_pit_timeline}>
                      <CartesianGrid stroke="#e5e2d9" vertical={false} />
                      <XAxis
                        dataKey="trade_date"
                        tick={{ fontSize: 11, fill: "#71717a" }}
                        minTickGap={50}
                      />
                      <YAxis
                        tick={{ fontSize: 11, fill: "#71717a" }}
                        tickFormatter={(v) => `${v}`}
                      />
                      <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => fmtB(toNum(v))} />
                      <Area
                        type="stepAfter"
                        dataKey="hyperscaler_fy_ocf_usd_b"
                        name="OCF"
                        stroke="#2f6f5e"
                        fill="#2f6f5e"
                        fillOpacity={0.12}
                        strokeWidth={1.75}
                        isAnimationActive={false}
                      />
                      <Area
                        type="stepAfter"
                        dataKey="hyperscaler_fy_capex_usd_b"
                        name="CapEx"
                        stroke="#b45309"
                        fill="#b45309"
                        fillOpacity={0.14}
                        strokeWidth={1.75}
                        isAnimationActive={false}
                      />
                      <Line
                        type="stepAfter"
                        dataKey="hyperscaler_fy_fcf_usd_b"
                        name="FCF"
                        stroke="#1f4e5f"
                        strokeWidth={1.5}
                        dot={false}
                        isAnimationActive={false}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="border border-[#d6d1c4] bg-white p-5">
                <div className="flex items-baseline justify-between">
                  <h2 className="text-sm font-medium text-zinc-900">
                    252d correlation vs SMH
                  </h2>
                  <span className="font-mono text-[11px] text-zinc-500">Pearson</span>
                </div>
                <div className="mt-4 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={overview.smh_trailing_corr.filter((x) => x.ticker !== "SMH")}
                      layout="vertical"
                      margin={{ left: 6, right: 16 }}
                    >
                      <CartesianGrid stroke="#e5e2d9" horizontal={false} />
                      <XAxis type="number" domain={[0, 1]} tick={{ fontSize: 11, fill: "#71717a" }} />
                      <YAxis
                        type="category"
                        dataKey="ticker"
                        interval={0}
                        width={54}
                        tick={{ fontSize: 11, fill: "#27272a" }}
                      />
                      <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => fmtN(toNum(v), 3)} />
                      <Bar dataKey="pearson_corr" name="Corr" isAnimationActive={false}>
                        {overview.smh_trailing_corr
                          .filter((x) => x.ticker !== "SMH")
                          .map((entry) => (
                            <Cell
                              key={entry.ticker}
                              fill={
                                entry.pearson_corr >= 0.7
                                  ? "#1f4e5f"
                                  : entry.pearson_corr >= 0.45
                                  ? "#b45309"
                                  : "#94a3b8"
                              }
                            />
                          ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </section>

            <section className="border border-[#d6d1c4] bg-white">
              <div className="border-b border-[#d6d1c4] px-5 py-3 text-sm font-medium text-zinc-900">
                Balancing authorities (complete UTC days &ge; 23h)
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs tabular-nums">
                  <thead className="border-b border-[#e5e2d9] font-mono text-[11px] text-zinc-500">
                    <tr>
                      <th className="px-5 py-2.5">BA</th>
                      <th className="px-5 py-2.5">Region</th>
                      <th className="px-5 py-2.5 text-right">Days</th>
                      <th className="px-5 py-2.5 text-right">Avg MWh/d</th>
                      <th className="px-5 py-2.5 text-right">Clean %</th>
                      <th className="px-5 py-2.5 text-right">Peak/Avg</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#efece4] font-mono">
                    {overview.grid_snapshot.map((ba) => (
                      <tr key={ba.respondent}>
                        <td className="px-5 py-2.5 font-semibold text-zinc-900">
                          {ba.respondent}
                        </td>
                        <td className="px-5 py-2.5 font-sans text-zinc-600">
                          {BA_SHORT[ba.respondent] || ba.respondent_name}
                        </td>
                        <td className="px-5 py-2.5 text-right">{ba.complete_days}</td>
                        <td className="px-5 py-2.5 text-right">
                          {Math.round(ba.avg_daily_mwh).toLocaleString()}
                        </td>
                        <td className="px-5 py-2.5 text-right">{fmtPct(ba.avg_clean_pct)}</td>
                        <td className="px-5 py-2.5 text-right">{ba.avg_peak_ratio.toFixed(3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}

        {tab === "equities" && (
          <div className="space-y-8">
            <section className="border border-[#d6d1c4] bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-sm font-medium text-zinc-900">
                  Rebased close (100 = window start)
                </h2>
                <div className="flex flex-wrap gap-1">
                  {SELECTABLE_TICKERS.map((t) => {
                    const active = selectedTickers.includes(t);
                    return (
                      <button
                        key={t}
                        onClick={() => toggleTicker(t)}
                        className={`border px-2 py-0.5 font-mono text-xs ${
                          active
                            ? "border-zinc-900 bg-zinc-900 text-white"
                            : "border-[#d6d1c4] bg-white text-zinc-600"
                        }`}
                      >
                        {t}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="mt-4 h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={rebasedData}>
                    <CartesianGrid stroke="#e5e2d9" vertical={false} />
                    <XAxis dataKey="trade_date" tick={{ fontSize: 11, fill: "#71717a" }} minTickGap={50} />
                    <YAxis tick={{ fontSize: 11, fill: "#71717a" }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => fmtN(toNum(v), 1)} />
                    <ReferenceLine y={100} stroke="#a1a1aa" strokeDasharray="3 3" />
                    {selectedTickers.map((t) => (
                      <Line
                        key={t}
                        type="monotone"
                        dataKey={t}
                        stroke={INK_PALETTE[t] || "#1f4e5f"}
                        strokeWidth={1.6}
                        dot={false}
                        isAnimationActive={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="border border-[#d6d1c4] bg-white">
              <div className="border-b border-[#d6d1c4] px-5 py-3 text-sm font-medium">
                Return, drawdown &amp; Newey-West HAC OLS vs SPY
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs tabular-nums">
                  <thead className="border-b border-[#e5e2d9] font-mono text-[11px] text-zinc-500">
                    <tr>
                      <th className="px-4 py-2.5">Ticker</th>
                      <th className="px-4 py-2.5 text-right">Total</th>
                      <th className="px-4 py-2.5 text-right">CAGR</th>
                      <th className="px-4 py-2.5 text-right">Vol</th>
                      <th className="px-4 py-2.5 text-right">Sharpe</th>
                      <th className="px-4 py-2.5 text-right">Max DD</th>
                      <th className="px-4 py-2.5 text-right">Beta</th>
                      <th className="px-4 py-2.5 text-right">t-stat</th>
                      <th className="px-4 py-2.5 text-right">Alpha</th>
                      <th className="px-4 py-2.5 text-right">R²</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#efece4] font-mono">
                    {equityStats.map((r) => (
                      <tr key={r.ticker}>
                        <td className="px-4 py-2 font-semibold text-zinc-900">{r.ticker}</td>
                        <td className="px-4 py-2 text-right">{fmtPct(r.total_return_pct, 1, true)}</td>
                        <td className="px-4 py-2 text-right">{fmtPct(r.cagr_pct, 1, true)}</td>
                        <td className="px-4 py-2 text-right">{fmtPct(r.ann_vol_pct, 1)}</td>
                        <td className="px-4 py-2 text-right">{fmtN(r.sharpe_rf0, 2)}</td>
                        <td className="px-4 py-2 text-right">{fmtPct(r.max_drawdown_pct, 1)}</td>
                        <td className="px-4 py-2 text-right">{fmtN(r.spy_beta, 2)}</td>
                        <td className="px-4 py-2 text-right text-zinc-500">{fmtN(r.spy_beta_tstat, 1)}</td>
                        <td className="px-4 py-2 text-right">{fmtPct(r.ann_alpha_pct, 1, true)}</td>
                        <td className="px-4 py-2 text-right text-zinc-500">{fmtN(r.r_squared, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="border border-[#d6d1c4] bg-white p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-medium">Correlation matrix</h2>
                <div className="flex border border-[#d6d1c4] text-xs font-mono">
                  {(
                    [
                      ["trailing_252d", "252d"],
                      ["full_2022_2026", "all"],
                    ] as [CorrWindowKey, string][]
                  ).map(([k, lbl]) => (
                    <button
                      key={k}
                      onClick={() => setCorrWindow(k)}
                      className={`px-2.5 py-1 ${
                        corrWindow === k ? "bg-zinc-900 text-white" : "text-zinc-600"
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse font-mono text-[11px] tabular-nums">
                  <thead>
                    <tr>
                      <th className="p-1.5" />
                      {corrTickers.map((t) => (
                        <th key={t} className="p-1.5 text-zinc-600">
                          {t}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {corrTickers.map((rt) => (
                      <tr key={rt}>
                        <td className="p-1.5 pr-3 text-right font-semibold text-zinc-800">{rt}</td>
                        {corrTickers.map((ct) => {
                          const v = corrMap.get(`${rt}|${ct}`);
                          const alpha = v == null ? 0 : Math.max(0.06, Math.min(0.85, Math.abs(v) * 0.85));
                          return (
                            <td
                              key={ct}
                              className="border border-[#efece4] p-1.5 text-center"
                              style={{
                                backgroundColor:
                                  v == null
                                    ? "#f5f3ed"
                                    : v >= 0
                                    ? `rgba(31, 78, 95, ${alpha})`
                                    : `rgba(153, 27, 27, ${alpha})`,
                                color: v != null && Math.abs(v) > 0.65 ? "#ffffff" : "#18181b",
                              }}
                            >
                              {v == null ? "—" : v.toFixed(2)}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}

        {tab === "capex" && fundamentals && (
          <div className="space-y-8">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium text-zinc-900">
                Hyperscaler cash flows
              </h2>
              <div className="flex border border-[#d6d1c4] bg-white font-mono text-xs">
                {(
                  [
                    ["FY", "10-K FY"],
                    ["TTM", "10-Q TTM"],
                  ] as [FundBasis, string][]
                ).map(([b, lbl]) => (
                  <button
                    key={b}
                    onClick={() => setFundBasis(b)}
                    className={`px-3 py-1 ${
                      fundBasis === b ? "bg-zinc-900 text-white" : "text-zinc-600"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <div className="border border-[#d6d1c4] bg-white p-5">
                <h3 className="text-xs font-mono uppercase text-zinc-500">
                  Latest FY ($B)
                </h3>
                <div className="mt-3 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={fundamentals.latest_fy}>
                      <CartesianGrid stroke="#e5e2d9" vertical={false} />
                      <XAxis dataKey="ticker" tick={{ fontSize: 11, fill: "#27272a" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#71717a" }} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => fmtB(toNum(v))} />
                      <ReferenceLine y={0} stroke="#71717a" />
                      <Bar dataKey="ocf_usd_b" name="OCF" fill="#2f6f5e" isAnimationActive={false} />
                      <Bar dataKey="capex_usd_b" name="CapEx" fill="#b45309" isAnimationActive={false} />
                      <Bar dataKey="free_cash_flow_usd_b" name="FCF" fill="#1f4e5f" isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="border border-[#d6d1c4] bg-white p-5">
                <h3 className="text-xs font-mono uppercase text-zinc-500">
                  CapEx history ({fundBasis}, $B)
                </h3>
                <div className="mt-3 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={capexTrend}>
                      <CartesianGrid stroke="#e5e2d9" vertical={false} />
                      <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#71717a" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#71717a" }} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => fmtB(toNum(v))} />
                      {HYPERSCALERS.map((t) => (
                        <Line
                          key={t}
                          type="monotone"
                          dataKey={t}
                          stroke={INK_PALETTE[t]}
                          strokeWidth={1.8}
                          connectNulls
                          dot={{ r: 2.5 }}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="border border-[#d6d1c4] bg-white overflow-x-auto">
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b border-[#e5e2d9] font-mono text-[11px] text-zinc-500">
                  <tr>
                    <th className="px-4 py-2.5">Ticker</th>
                    <th className="px-4 py-2.5">Basis</th>
                    <th className="px-4 py-2.5">Period</th>
                    <th className="px-4 py-2.5">Filed</th>
                    <th className="px-4 py-2.5 text-right">CapEx</th>
                    <th className="px-4 py-2.5 text-right">OCF</th>
                    <th className="px-4 py-2.5 text-right">FCF</th>
                    <th className="px-4 py-2.5 text-right">CapEx/OCF</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#efece4] font-mono">
                  {fundamentals.data
                    .slice()
                    .reverse()
                    .slice(0, 25)
                    .map((r) => (
                      <tr key={`${r.ticker}-${r.period_end_date}-${r.period_basis}`}>
                        <td className="px-4 py-2 font-semibold">{r.ticker}</td>
                        <td className="px-4 py-2 text-zinc-500">{r.period_basis}</td>
                        <td className="px-4 py-2">{r.period_end_date}</td>
                        <td className="px-4 py-2 text-zinc-500">{r.filing_date}</td>
                        <td className="px-4 py-2 text-right">{fmtB(r.capex_usd_b, 2)}</td>
                        <td className="px-4 py-2 text-right">{fmtB(r.ocf_usd_b, 2)}</td>
                        <td className="px-4 py-2 text-right">{fmtB(r.free_cash_flow_usd_b, 2)}</td>
                        <td className="px-4 py-2 text-right">{fmtPct(r.capex_to_ocf_pct)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === "nlp" && (
          <div className="space-y-8">
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="border border-[#d6d1c4] bg-white p-5">
                <h2 className="text-sm font-medium">Power/grid hits per 10k words (Item 1A)</h2>
                <div className="mt-4 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={nlpTrend}>
                      <CartesianGrid stroke="#e5e2d9" vertical={false} />
                      <XAxis dataKey="year" tick={{ fontSize: 11, fill: "#71717a" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#71717a" }} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} />
                      {HYPERSCALERS.map((t) => (
                        <Line
                          key={t}
                          type="monotone"
                          dataKey={t}
                          stroke={INK_PALETTE[t]}
                          strokeWidth={1.9}
                          dot={{ r: 3 }}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="border border-[#d6d1c4] bg-white p-5">
                <h2 className="text-sm font-medium">Latest filing theme density</h2>
                <div className="mt-4 h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={nlpLatest}>
                      <CartesianGrid stroke="#e5e2d9" vertical={false} />
                      <XAxis dataKey="ticker" tick={{ fontSize: 11, fill: "#27272a" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#71717a" }} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} />
                      <Bar dataKey="data_center_capex_per_10k_words" name="CapEx/DC" fill="#b45309" isAnimationActive={false} />
                      <Bar dataKey="power_grid_per_10k_words" name="Grid" fill="#1f4e5f" isAnimationActive={false} />
                      <Bar dataKey="ai_roi_depreciation_per_10k_words" name="Depr/ROI" fill="#71717a" isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="divide-y divide-[#d6d1c4] border border-[#d6d1c4] bg-white">
              {nlpLatest.map((r) => (
                <article key={r.ticker} className="p-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 font-mono text-xs">
                    <span className="font-semibold text-zinc-950">
                      {r.ticker} · {r.period_of_report}
                    </span>
                    <span className="text-zinc-500">
                      grid {r.power_grid_per_10k_words.toFixed(2)}/10k · novelty{" "}
                      {r.yoy_novelty_score == null ? "—" : r.yoy_novelty_score.toFixed(3)} ·{" "}
                      {r.word_count.toLocaleString()}w
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-zinc-700">
                    {r.sample_power_snippet ? `“${r.sample_power_snippet}”` : "No matches."}
                  </p>
                </article>
              ))}
            </div>
          </div>
        )}

        {tab === "grid" && (
          <div className="space-y-8">
            <section className="border border-[#d6d1c4] bg-white p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-medium">
                  Mean 24h generation by fuel · {selectedBa} (UTC)
                </h2>
                <div className="flex border border-[#d6d1c4] font-mono text-xs">
                  {RESPONDENTS.map((r) => (
                    <button
                      key={r}
                      onClick={() => setSelectedBa(r)}
                      className={`px-2.5 py-1 ${
                        selectedBa === r ? "bg-zinc-900 text-white" : "text-zinc-600"
                      }`}
                    >
                      {r}
                    </button>
                  ))}
                </div>
              </div>
              <div className="mt-4 h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={baProfile}>
                    <CartesianGrid stroke="#e5e2d9" vertical={false} />
                    <XAxis dataKey="hour" tick={{ fontSize: 11, fill: "#71717a" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#71717a" }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Area type="monotone" dataKey="avg_nuclear_mwh" stackId="1" name="Nuclear" stroke="#3f3f46" fill="#52525b" fillOpacity={0.65} isAnimationActive={false} />
                    <Area type="monotone" dataKey="avg_solar_mwh" stackId="1" name="Solar" stroke="#b45309" fill="#d97706" fillOpacity={0.65} isAnimationActive={false} />
                    <Area type="monotone" dataKey="avg_wind_mwh" stackId="1" name="Wind" stroke="#2f6f5e" fill="#2f6f5e" fillOpacity={0.55} isAnimationActive={false} />
                    <Area type="monotone" dataKey="avg_gas_mwh" stackId="1" name="Gas" stroke="#1f4e5f" fill="#1f4e5f" fillOpacity={0.55} isAnimationActive={false} />
                    <Area type="monotone" dataKey="avg_coal_mwh" stackId="1" name="Coal" stroke="#78716c" fill="#a8a29e" fillOpacity={0.65} isAnimationActive={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="border border-[#d6d1c4] bg-white p-5">
              <h2 className="text-sm font-medium">Daily total generation (k MWh, UTC)</h2>
              <div className="mt-4 h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={gridDailySeries}>
                    <CartesianGrid stroke="#e5e2d9" vertical={false} />
                    <XAxis dataKey="grid_date" tick={{ fontSize: 11, fill: "#71717a" }} minTickGap={35} />
                    <YAxis tick={{ fontSize: 11, fill: "#71717a" }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    {RESPONDENTS.map((r) => (
                      <Line
                        key={r}
                        type="monotone"
                        dataKey={r}
                        stroke={INK_PALETTE[r] || "#1f4e5f"}
                        strokeWidth={1.6}
                        dot={false}
                        isAnimationActive={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>
        )}

        {tab === "quality" && (
          <div className="space-y-6">
            <section className="border border-[#d6d1c4] bg-white overflow-x-auto">
              <div className="border-b border-[#d6d1c4] px-5 py-3 text-sm font-medium">
                Ingestion audit log
              </div>
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b border-[#e5e2d9] font-mono text-[11px] text-zinc-500">
                  <tr>
                    <th className="px-4 py-2.5">Table</th>
                    <th className="px-4 py-2.5 text-right">Rows</th>
                    <th className="px-4 py-2.5 text-right">Null %</th>
                    <th className="px-4 py-2.5 text-right">Dups</th>
                    <th className="px-4 py-2.5 text-right">Neg</th>
                    <th className="px-4 py-2.5">Range</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#efece4] font-mono">
                  {auditRows.map((a) => (
                    <tr key={a.table_name}>
                      <td className="px-4 py-2 font-semibold">{a.table_name}</td>
                      <td className="px-4 py-2 text-right">{a.row_count.toLocaleString()}</td>
                      <td className="px-4 py-2 text-right">{a.null_row_pct.toFixed(1)}%</td>
                      <td className="px-4 py-2 text-right">{a.duplicate_key_count}</td>
                      <td className="px-4 py-2 text-right">{a.negative_value_count.toLocaleString()}</td>
                      <td className="px-4 py-2 text-zinc-500">
                        {a.min_date}..{a.max_date}
                      </td>
                      <td className="px-4 py-2">{a.validation_status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}