"use client";

import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity, BookOpen, Info, Layers, RefreshCw, ShieldCheck, Target, Wallet, X,
} from "lucide-react";
import clsx from "clsx";

type GuideSection = {
  id: string;
  title: string;
  subtitle: string;
  icon: ReactNode;
  body: ReactNode;
};

function Card({ title, children, tone = "slate" }: { title?: string; children: ReactNode; tone?: "slate" | "sky" | "amber" | "green" }) {
  const border = tone === "sky" ? "border-[#2f6f55] bg-[#12241f]"
    : tone === "amber" ? "border-amber-800/60 bg-amber-950/25"
      : tone === "green" ? "border-emerald-800/60 bg-emerald-950/20"
        : "border-[#30323a] bg-[#15161a]";
  return (
    <div className={clsx("rounded-xl border p-3", border)}>
      {title && <div className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.12em] text-[#6ee7b7]">{title}</div>}
      {children}
    </div>
  );
}

function Bullet({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-2 text-[12px] leading-relaxed text-zinc-300">
      <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-[#34d399]" />
      <span>{children}</span>
    </div>
  );
}

function GateRow({ n, title, children }: { n: number | string; title: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-[#30323a] bg-[#15161a] p-3">
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-[#2f6f55] bg-[#12241f] text-[10.5px] font-bold text-[#6ee7b7] num">{n}</span>
        <div className="min-w-0">
          <div className="text-[12px] font-semibold text-white">{title}</div>
          <div className="mt-1 space-y-1 text-[11.5px] leading-relaxed text-[#c4c7cf]">{children}</div>
        </div>
      </div>
    </div>
  );
}

const CONFLUENCE_ROWS = [
  ["1", "Swing structure", "16", "15m/HFT trend aligned with the side, or a recent swing BOS/CHoCH in that side."],
  ["2", "Internal structure", "14", "5m internal trend aligned, or a recent internal BOS/CHoCH in that side."],
  ["3", "Coloured trend", "6", "Structure-coloured candle trend agrees with the side."],
  ["4", "Premium / discount", "12", "Bullish needs discount/equilibrium, bearish needs premium/equilibrium — on either the major dealing range or the recent ~1-hour leg."],
  ["5", "Order block", "18", "An active side-aligned internal or swing OB is nearby (inside or within the ATR proximity window)."],
  ["6", "Fair value gap", "12", "An active side-aligned FVG is nearby (inside or within the ATR proximity window)."],
  ["7", "Equal highs/lows", "5", "Supportive / swept / broken equal levels; no opposing pool immediately overhead."],
  ["8", "MTF highs/lows", "9", "Price defended or broke a daily/weekly/monthly level, or has clear room from opposing levels."],
  ["9", "R:R room", "8", "Structural room to the next opposing level meets the required R:R minimum."],
];

const METRICS: [string, string][] = [
  ["ATR (5m)", "Average True Range over 14 candles — used to size volatility filters for OBs, FVGs and stops."],
  ["BOS", "Break of Structure: price closes beyond a confirmed swing high/low in the direction of the existing trend (continuation)."],
  ["CHoCH", "Change of Character: the first break against the prior trend, signalling a possible reversal."],
  ["Coloured trend", "Trend implied by structure (coloured-candle concept): bullish, bearish or neutral."],
  ["Confluence score", "Weighted 0–100 score across 9 Smart Money checks. Higher = more independent factors agree."],
  ["Discount", "Lower half of the dealing range (below equilibrium) — preferred for bullish entries."],
  ["Equal highs / lows", "Two or more swing highs/lows clustered within tolerance — liquidity pool / support-resistance."],
  ["Equilibrium (EQ)", "50% midpoint of the dealing range."],
  ["Fair Value Gap (FVG)", "Three-candle imbalance where price left a gap; often revisited before continuation."],
  ["Internal structure", "Faster 5m structure (minor swings) used for earlier triggers."],
  ["MTF highs/lows", "Previous completed day, week and month highs & lows used as higher-timeframe levels."],
  ["Order Block (OB)", "Last opposing candle before a structure break; the zone is watched for a retest."],
  ["Premium", "Upper half of the dealing range (above equilibrium) — preferred for bearish entries."],
  ["R:R", "Reward-to-risk ratio of the planned option trade, measured on net P&L after charges (2R internal / 3R swing)."],
  ["Swing structure", "Higher-timeframe 15m structure (major swings) giving the primary directional bias."],
  ["Tier", "Confluence grade: A (≥75), B (≥60), C (≥45), D (<45). Calls require ≥60 so only A/B are issued."],
];

const SECTIONS: GuideSection[] = [
  {
    id: "start",
    title: "Start here",
    subtitle: "What LuxAlgo SMC mode is and how the screen works",
    icon: <BookOpen size={14} />,
    body: (
      <div className="space-y-3">
        <Card title="Mode overview" tone="sky">
          <p className="text-[12px] leading-relaxed text-zinc-200">
            LuxAlgo SMC is a completely separate decision engine from Sanyam. When the header toggle says <b>LUXALGO SMC</b>, the Sanyam pivot/EMA/VWAP scalping engine, its AI layer and its persona are paused. Lux calls come only from Smart Money Concepts: structure, order blocks, fair value gaps, equal highs/lows, MTF levels, premium/discount zones and net R:R.
          </p>
        </Card>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          <Card title="Screen layout">
            <Bullet><b>Top-left:</b> Nifty candle chart with SMC levels overlay.</Bullet>
            <Bullet><b>Top-right:</b> LuxAlgo SMC Analytics — Structure / Confluence / Zones &amp; Gaps / MTF tabs.</Bullet>
            <Bullet><b>Bottom:</b> Today&apos;s Lux Call in horizontal columns — call, confluence, rationale, paper execution.</Bullet>
            <Bullet><b>Header Guide:</b> this manual, always available in Lux mode.</Bullet>
          </Card>
          <Card title="Core rules in one line">
            <Bullet>Paper trading only — no real orders, no broker order endpoint.</Bullet>
            <Bullet>A call is issued only when an SMC trigger + confluence ≥60 + ≥2 checks + contract/R:R gates pass.</Bullet>
            <Bullet>If conditions are not met, the engine stays on <b>WAIT</b>; that is a valid decision.</Bullet>
            <Bullet>AI is disabled in Lux mode. The deterministic SMC engine is final.</Bullet>
          </Card>
        </div>
        <Card title="Suggested reading order" tone="green">
          <p className="text-[12px] leading-relaxed text-zinc-300">
            New to SMC? Read <b>Metric glossary</b> → <b>Market structure</b> → <b>Order blocks</b> → <b>FVG &amp; equal liquidity</b> → <b>MTF &amp; premium/discount</b> → <b>Confluence checks</b> → <b>Call eligibility</b> → <b>Auto paper trading</b>. Use the left list (or the Previous / Next buttons) to move through the manual.
          </p>
        </Card>
      </div>
    ),
  },
  {
    id: "glossary",
    title: "Metric glossary (A–Z)",
    subtitle: "Meanings of every metric shown in Lux mode",
    icon: <Info size={14} />,
    body: (
      <div className="space-y-3">
        <Card title="Alphabetical reference">
          <div className="divide-y divide-[#30323a]">
            {METRICS.map(([term, desc]) => (
              <div key={term} className="grid grid-cols-1 sm:grid-cols-[160px_1fr] gap-1 sm:gap-3 py-2">
                <div className="text-[12px] font-bold text-[#a7f3d0]">{term}</div>
                <div className="text-[11.5px] leading-relaxed text-[#c4c7cf]">{desc}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    ),
  },
  {
    id: "structure",
    title: "Market structure",
    subtitle: "Internal 5m, swing 15m, BOS, CHoCH and coloured trend",
    icon: <Activity size={14} />,
    body: (
      <div className="space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          <Card title="Internal structure · 5m">
            <p className="text-[12px] leading-relaxed text-zinc-300">
              Tracks minor 5m swing highs/lows. A close above the last confirmed internal swing high is an internal BOS (if already bullish) or CHoCH (if prior trend was bearish/neutral). Faster, used for earlier entries.
            </p>
          </Card>
          <Card title="Swing structure · 15m">
            <p className="text-[12px] leading-relaxed text-zinc-300">
              Tracks major 15m swings. This is the primary directional bias and produces higher-quality continuation/reversal signals. Swing setups require the stricter 3R target.
            </p>
          </Card>
        </div>
        <Card title="How BOS and CHoCH differ">
          <div className="space-y-1.5">
            <Bullet><b>BOS (Break of Structure):</b> continuation break — e.g. bullish trend, price closes above the last swing high.</Bullet>
            <Bullet><b>CHoCH (Change of Character):</b> reversal break — e.g. bearish trend, price closes above the last swing high (bullish CHoCH).</Bullet>
            <Bullet><b>Coloured trend:</b> the structure-implied trend used for the coloured candles. Neutral when structure has not chosen a side yet.</Bullet>
          </div>
        </Card>
        <Card title="How structure is used in calls" tone="sky">
          <Bullet>A recent CHoCH can itself trigger a reversal setup (internal within ~4×5m bars; swing within ~2×15m bars).</Bullet>
          <Bullet>A recent BOS can trigger a continuation setup, but only near the broken level (not chasing &gt;1.15 ATR away).</Bullet>
          <Bullet>Structure alignment contributes 16 (swing) + 14 (internal) + 6 (coloured) points to the confluence score.</Bullet>
          <Bullet>Structure is computed causally from completed candles only.</Bullet>
        </Card>
      </div>
    ),
  },
  {
    id: "order-blocks",
    title: "Order blocks",
    subtitle: "Institutional candle zones, ATR filter and mitigation",
    icon: <Layers size={14} />,
    body: (
      <div className="space-y-3">
        <Card title="Definition">
          <p className="text-[12px] leading-relaxed text-zinc-300">
            When structure breaks, the <b>last opposing candle before the break</b> becomes an order block: a bearish candle before a bullish break = bullish OB; a bullish candle before a bearish break = bearish OB. The zone is the candle&apos;s high–low.
          </p>
        </Card>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          <Card title="Filters & settings">
            <Bullet><b>ATR filter:</b> block range must be ≥ 0.35 × ATR (filters tiny noise OBs).</Bullet>
            <Bullet><b>Mitigation:</b> High/Low mode invalidates a bullish OB when price trades below its low (bearish above its high); Close mode requires a close beyond.</Bullet>
            <Bullet><b>Swing OB cap:</b> 3 most recent swing OBs shown.</Bullet>
            <Bullet><b>Internal OBs:</b> up to 6 recent internal blocks.</Bullet>
          </Card>
          <Card title="How a retest becomes a call">
            <Bullet>Price returns into an active OB aligned with the side and shows rejection/confirmation.</Bullet>
            <Bullet>Stop goes beyond the far side of the block plus a small ATR buffer.</Bullet>
            <Bullet>Swing OB setups require 3R net; internal OB setups require 2R net.</Bullet>
            <Bullet>OB confluence contributes 18 points — the heaviest single check.</Bullet>
          </Card>
        </div>
        <Card title="Reading the OB list" tone="amber">
          <p className="text-[11.5px] leading-relaxed text-zinc-300">
            Active = not invalidated. <b>retested</b> means price has revisited the zone. <b>N bars</b> is the age since the block formed. An OB with a mitigation break is removed from the active list.
          </p>
        </Card>
      </div>
    ),
  },
  {
    id: "liquidity",
    title: "FVG & equal highs/lows",
    subtitle: "Imbalance gaps and liquidity pools",
    icon: <Target size={14} />,
    body: (
      <div className="space-y-3">
        <Card title="Fair value gaps (FVG)">
          <Bullet><b>Bullish FVG:</b> current candle&apos;s low is above the candle-two-bars-ago high with a bullish middle candle → gap zone.</Bullet>
          <Bullet><b>Bearish FVG:</b> current candle&apos;s high is below the candle-two-bars-ago low with a bearish middle candle → gap zone.</Bullet>
          <Bullet><b>Auto threshold:</b> gap must be ≥ 0.20 × ATR to be significant (filters the many tiny gaps).</Bullet>
          <Bullet><b>Active / tapped / filled:</b> active = not fully filled; tapped = price has entered the gap; filled = price traded completely through the gap.</Bullet>
          <Bullet>A retest of an active aligned FVG contributes 12 confluence points and can be a standalone trigger (2R minimum).</Bullet>
        </Card>
        <Card title="Equal highs / equal lows">
          <Bullet>Detected from swing points using <b>bar confirmation = 5</b> and <b>sensitivity = 0.15</b> (ATR-normalised tolerance).</Bullet>
          <Bullet><b>Equal highs</b> above price = buy-side liquidity / resistance. <b>Equal lows</b> below price = sell-side liquidity / support.</Bullet>
          <Bullet><b>Swept:</b> price wicks beyond the level then closes back inside — potential reversal trigger.</Bullet>
          <Bullet><b>Broken:</b> price closes through the level — continuation context.</Bullet>
          <Bullet>Contributes 5 points; opposing equal levels sitting immediately overhead/below can fail the check.</Bullet>
        </Card>
      </div>
    ),
  },
  {
    id: "mtf-zone",
    title: "MTF levels & premium/discount",
    subtitle: "Higher-timeframe levels, dealing range and equilibrium",
    icon: <Target size={14} />,
    body: (
      <div className="space-y-3">
        <Card title="MTF highs / lows">
          <Bullet><b>Previous Day High/Low (PDH/PDL):</b> prior completed session high and low.</Bullet>
          <Bullet><b>Previous Week High/Low (PWH/PWL):</b> prior completed week high and low.</Bullet>
          <Bullet><b>Previous Month High/Low (PMH/PML):</b> prior completed calendar month high and low (available on live Upstox history; may be unavailable on limited saved datasets).</Bullet>
          <Bullet>A defended level, reclaim, rejection or breakout hold counts as MTF confluence (9 points). Price pressing straight into an opposing MTF level can fail the check unless it just broke/defended.</Bullet>
        </Card>
        <Card title="Premium / discount / equilibrium">
          <Bullet><b>Dealing range:</b> recent swing high–low range (extended when price breaks out). The engine also checks the recent ~1-hour leg (last 12 completed 5m bars).</Bullet>
          <Bullet><b>Discount:</b> below equilibrium (long-favorable). <b>Premium:</b> above equilibrium (short-favorable). <b>Equilibrium:</b> middle band.</Bullet>
          <Bullet>Range position % = where spot sits inside the major range (0% = low, 100% = high); the recent-leg position is shown alongside it.</Bullet>
          <Bullet>A side is favorable if <b>either</b> the major range or the recent leg is on the correct side. Deep veto: bullish rejected when both major &gt;88% and recent &gt;55% (premium); bearish rejected when both major &lt;12% and recent &lt;45% (discount).</Bullet>
          <Bullet>Correct-side location contributes 12 confluence points.</Bullet>
        </Card>
        <Card title="ATR" tone="sky">
          <p className="text-[12px] leading-relaxed text-zinc-300">
            ATR is the volatility ruler for the engine. It filters small OBs/FVGs, bounds structural stops (0.35 ATR to 2.6 ATR), sets proximity buffers for retests and measures structural room for R:R.
          </p>
        </Card>
      </div>
    ),
  },
  {
    id: "confluence",
    title: "Confluence checks & scoring",
    subtitle: "The 9 weighted checks, score thresholds and tiers",
    icon: <ShieldCheck size={14} />,
    body: (
      <div className="space-y-3">
        <Card title="How the score works" tone="sky">
          <p className="text-[12px] leading-relaxed text-zinc-200">
            Each side (bullish CE / bearish PE) is scored independently out of 100. A setup call needs at least <b>2 passing checks</b> and a final candidate score <b>≥ 60</b>. Candidate score = side confluence score + setup bonus (CHoCH / BOS / OB / sweep / FVG / MTF) minus a chase penalty, capped at 98.
          </p>
        </Card>
        <div className="overflow-x-auto rounded-xl border border-[#30323a]">
          <table className="w-full text-left text-[11.5px]">
            <thead className="bg-[#12241f] text-[10.5px] uppercase tracking-[0.09em] text-[#a3a7b3]">
              <tr>
                <th className="px-3 py-2">#</th>
                <th className="px-3 py-2">Check</th>
                <th className="px-3 py-2 text-right">Weight</th>
                <th className="px-3 py-2">What passes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#30323a] bg-[#15161a]">
              {CONFLUENCE_ROWS.map(([n, name, weight, desc]) => (
                <tr key={n}>
                  <td className="px-3 py-2 num text-[#6ee7b7]">{n}</td>
                  <td className="px-3 py-2 font-semibold text-zinc-100">{name}</td>
                  <td className="px-3 py-2 text-right num text-[#a7f3d0]">{weight}</td>
                  <td className="px-3 py-2 leading-relaxed text-[#c4c7cf]">{desc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          <Card title="Tier mapping">
            <Bullet><b>A:</b> score ≥ 75</Bullet>
            <Bullet><b>B:</b> score ≥ 60</Bullet>
            <Bullet><b>C:</b> score ≥ 45</Bullet>
            <Bullet><b>D:</b> below 45</Bullet>
            <p className="mt-2 text-[11.5px] text-[#c4c7cf]">Because calls require score ≥60, issued Lux calls are always tier A or B.</p>
          </Card>
          <Card title="Check meanings in the UI">
            <Bullet><b>PASS/FAIL:</b> whether that check currently passes; the weight shown is its maximum contribution.</Bullet>
            <Bullet><b>passed/total:</b> number of checks passing out of 9 (also used for the ≥2 gate).</Bullet>
            <Bullet><b>Room:</b> points to the next opposing structural level, used for R:R room.</Bullet>
            <Bullet>Equal highs/lows and MTF levels can be neutral when absent or clear; opposing levels nearby can fail them.</Bullet>
          </Card>
        </div>
      </div>
    ),
  },
  {
    id: "call-eligibility",
    title: "Conditions for a LuxAlgo call",
    subtitle: "Every gate that must pass before BUY CALL / BUY PUT is issued",
    icon: <Target size={14} />,
    body: (
      <div className="space-y-2.5">
        <Card title="If any gate fails, the result is WAIT" tone="amber">
          <p className="text-[12px] leading-relaxed text-zinc-300">
            LuxAlgo SMC never issues an advisory BUY. It outputs either a confirmed BUY_CE / BUY_PE or WAIT with the reason.
          </p>
        </Card>
        <GateRow n={1} title="Market & time">
          <Bullet>Market open / trading day active (simulated or replay snapshot also allowed).</Bullet>
          <Bullet>Inside the Lux entry window <b>09:25–15:20 IST</b>.</Bullet>
          <Bullet>Daily lock not active (daily loss cap, trade cap, loss streak, manual lock).</Bullet>
          <Bullet>Only completed candles: 5m internal, 15m swing; forming candle is discarded.</Bullet>
        </GateRow>
        <GateRow n={2} title="At least one SMC trigger">
          <Bullet>Recent internal or swing <b>CHoCH</b>, or recent <b>BOS</b> near the broken level (not chasing).</Bullet>
          <Bullet>Active <b>order block</b> retest, or active <b>fair value gap</b> retest.</Bullet>
          <Bullet><b>Equal highs/lows</b> liquidity sweep + reclaim/rejection.</Bullet>
          <Bullet><b>Daily / weekly / monthly</b> high or low rejection, reclaim or breakout hold.</Bullet>
        </GateRow>
        <GateRow n={3} title="Candidate geometry & confirmation">
          <Bullet>Last completed 5m candle confirms the side (bullish close/mid for CE; bearish for PE).</Bullet>
          <Bullet>Structural stop distance between <b>0.35 ATR and 2.6 ATR</b>.</Bullet>
          <Bullet>Structural room to next opposing level ≥ <b>0.75 × required R:R × risk</b>.</Bullet>
          <Bullet>Premium/discount veto: bullish rejected only if both major &gt;88% and recent leg &gt;55% premium; bearish rejected only if both major &lt;12% and recent leg &lt;45% discount.</Bullet>
          <Bullet>Required R:R: <b>2.0R net</b> for internal setups, <b>3.0R net</b> for swing setups (after charges/slippage).</Bullet>
        </GateRow>
        <GateRow n={4} title="Confluence gate">
          <Bullet>At least <b>2 of 9</b> checks passing.</Bullet>
          <Bullet>Final candidate score <b>≥ 60</b> (tier A/B; A ≥75, B ≥60).</Bullet>
          <Bullet>Score includes setup bonus (CHoCH / BOS / OB / FVG / sweep / MTF) and chase penalty.</Bullet>
        </GateRow>
        <GateRow n={5} title="Option contract & risk gates">
          <Bullet>Real option chain available; expiry found.</Bullet>
          <Bullet><b>ATM or 1-strike ITM only</b> (on expiry day after 13:00: ITM only).</Bullet>
          <Bullet>Absolute delta <b>0.45–0.70</b>; premium <b>≥ ₹55</b>; spread <b>≤ 1.5%</b>.</Bullet>
          <Bullet>Structural option stop ≤ <b>60 premium points</b>; budget and max-loss sizing must fit 1 lot (65 qty).</Bullet>
          <Bullet>Charge gate must pass; expiry/theta gate must pass.</Bullet>
          <Bullet>Net target solved until net R:R ≥ <b>2.0R</b> (internal) or <b>≥ 3.0R</b> (swing) after charges.</Bullet>
        </GateRow>
      </div>
    ),
  },
  {
    id: "auto-trade",
    title: "Conditions for auto paper trading",
    subtitle: "When a LuxAlgo call is entered automatically in the paper book",
    icon: <Wallet size={14} />,
    body: (
      <div className="space-y-2.5">
        <Card title="Important" tone="sky">
          <p className="text-[12px] leading-relaxed text-zinc-200">
            Autonomous paper mode only places <b>simulated paper trades</b>. No real broker order is ever sent. Lux paper positions are isolated: they use only their own structural stop and 2R/3R target plus session square-off; Sanyam trailing / breakeven / profit-ratchet / momentum exits do not modify them.
          </p>
        </Card>
        <GateRow n={1} title="Paper mode must be Autonomous">
          <Bullet>Settings / header paper mode = <b>Autonomous</b>. In Manual mode nothing is auto-entered; you click Paper Trade.</Bullet>
        </GateRow>
        <GateRow n={2} title="Call must be confirmed LuxAlgo SMC">
          <Bullet>Lux only issues confirmed BUY calls; WAIT produces no entry. Lux never issues auto-tradable advisory calls.</Bullet>
        </GateRow>
        <GateRow n={3} title="Tier & quality floor">
          <Bullet>Tier <b>A or B</b> (always true for confirmed Lux calls with score ≥60).</Bullet>
          <Bullet>Quality score must be strictly greater than the Lux auto-entry floor <b>auto_min_quality</b> in Settings → LuxAlgo SMC (default <b>55</b>). Current calls are ≥60 so they pass unless you raise that floor above the call score.</Bullet>
        </GateRow>
        <GateRow n={4} title="No state change during the scan">
          <Bullet>Engine mode must still be <b>LuxAlgo SMC</b> when execution happens.</Bullet>
          <Bullet>Lux config and shared risk limits (budget, max loss/trade, daily max loss, max lots, max open positions, max spread, min premium) must not change mid-scan.</Bullet>
          <Bullet>Paper mode must still be Autonomous.</Bullet>
        </GateRow>
        <GateRow n={5} title="Risk / session guards">
          <Bullet>Daily lock inactive (daily loss limit, max trades/day, consecutive loss streak, manual stop).</Bullet>
          <Bullet>Market open; not at <b>max_open_positions</b> (default 2); exact same contract not already open.</Bullet>
          <Bullet>Fast-scan mode (default instant / 5s): the <b>same call must repeat on two consecutive scans</b> before it is persisted and auto-entered.</Bullet>
          <Bullet>Candle-close mode enters on the completed-candle scan.</Bullet>
        </GateRow>
        <GateRow n={6} title="Quote / fill gates">
          <Bullet>Two-sided live bid/ask exists; spread ≤ 1.5% (configurable shared risk gate).</Bullet>
          <Bullet>Ask is within the signal entry zone (does not chase &gt;1% above zone high).</Bullet>
          <Bullet>Sizing fits 1 lot (65 qty) within budget and per-trade max-loss.</Bullet>
          <Bullet>No AI approval is involved in Lux mode.</Bullet>
        </GateRow>
      </div>
    ),
  },
  {
    id: "reading-ui",
    title: "Reading calls, statuses & paper controls",
    subtitle: "What the badges, buttons and panels mean",
    icon: <Wallet size={14} />,
    body: (
      <div className="space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          <Card title="Call statuses">
            <Bullet><b>CONFIRMED SMC:</b> passed all call gates; score ≥60 and tier A/B.</Bullet>
            <Bullet><b>Auto paper eligible:</b> confirmed + tier A/B + score &gt; auto floor. If Autonomous mode is ON, backend may enter it automatically (after two consecutive fast scans).</Bullet>
            <Bullet><b>Auto-managed:</b> button disabled because the backend owns the auto entry in Autonomous mode.</Bullet>
            <Bullet><b>Manual only:</b> not auto-eligible under current floor/mode; use Paper Trade manually.</Bullet>
            <Bullet><b>WAIT:</b> no qualified SMC setup; reasons are shown in the Why panel.</Bullet>
          </Card>
          <Card title="Reading the call columns">
            <Bullet><b>Entry:</b> option premium at/near current ask used for the plan.</Bullet>
            <Bullet><b>Stop:</b> option premium corresponding to the structural invalidation (spot stop × delta).</Bullet>
            <Bullet><b>Target:</b> option premium for the net 2R/3R target after charges.</Bullet>
            <Bullet><b>Net R:R:</b> net reward/risk after charges; must be ≥2R internal, ≥3R swing.</Bullet>
            <Bullet><b>Lots / Qty:</b> 1 lot = 65 Nifty quantity by default; budget/max-loss gates decide sizing.</Bullet>
          </Card>
        </div>
        <Card title="Paper buttons">
          <Bullet><b>Paper Trade:</b> open simulated paper position at ask + slippage; no real order.</Bullet>
          <Bullet><b>Skip:</b> dismiss the call; logged as shadow trade for counterfactual review.</Bullet>
          <Bullet><b>Manual Buy CE/PE:</b> open the manual paper ticket for any strike/type even while WAIT.</Bullet>
          <Bullet><b>Check again:</b> run a fresh LuxAlgo SMC scan.</Bullet>
          <Bullet><b>Switch Manual:</b> turn off autonomous auto-entry from the footer notice.</Bullet>
        </Card>
        <Card title="Target & stop model vs Sanyam 50/25" tone="amber">
          <Bullet><b>Sanyam normal mode:</b> uses the selected points plan, e.g. <b>+50 / −25 premium points</b> (or Small-target rupee mode). Those points controls are hidden in Lux mode.</Bullet>
          <Bullet><b>LuxAlgo mode:</b> uses a <b>structural stop</b> derived from the SMC invalidation (spot stop distance × option delta, capped at 60 premium points), then solves the option target so net reward/risk after charges is <b>≥ 2R</b> for internal setups or <b>≥ 3R</b> for swing setups.</Bullet>
          <Bullet>So Lux does not force a fixed 50-point target / 25-point stop; the actual premium target and stop depend on the setup's structure and option delta. Both are shown on the call card as Entry / Stop / Target.</Bullet>
        </Card>
        <Card title="Chart overlays in Lux mode" tone="sky">
          <Bullet>Premium/discount range high, EQ and low lines.</Bullet>
          <Bullet>Daily/weekly/monthly high & low levels (PDH/PDL, PWH/PWL, PMH/PML).</Bullet>
          <Bullet>Active order blocks (low & high), active FVG midpoints, equal highs/lows.</Bullet>
          <Bullet>Toggle all SMC levels with the <b>SMC LEVELS</b> chip above the chart. Sanyam pivots/EMA/VWAP/OI overlays are hidden in Lux mode.</Bullet>
        </Card>
      </div>
    ),
  },
  {
    id: "settings",
    title: "Settings & tuning",
    subtitle: "Every LuxAlgo parameter and minimum level is adjustable",
    icon: <ShieldCheck size={14} />,
    body: (
      <div className="space-y-3">
        <Card title="Where to edit" tone="sky">
          <Bullet>Open <b>Settings → LuxAlgo SMC</b> (the Strategy &amp; Risk tab becomes the LuxAlgo SMC tab while Lux mode is active). Sanyam’s profile and scalp controls are hidden and untouched.</Bullet>
          <Bullet>All Lux settings are saved under <b>settings.engine.luxalgo</b> in the local SQLite DB; click <b>Save settings</b> and the app re-scans with the new rules.</Bullet>
          <Bullet><b>Reset Lux defaults</b> restores every Lux engine parameter to defaults. Sanyam settings, secrets, tokens and history are never changed.</Bullet>
          <Bullet>Shared paper risk limits in that tab are shared with Sanyam paper sizing, while the decision engines remain independent.</Bullet>
        </Card>
        <Card title="Call & auto-trade minimum levels">
          <Bullet><b>min_confidence</b> — minimum final score for a call (default 60).</Bullet>
          <Bullet><b>min_confluence_checks</b> — minimum passing checks out of 9 (default 2); <b>confluence_filter</b> toggles this gate.</Bullet>
          <Bullet><b>tier_a_min / tier_b_min / tier_c_min</b> — tier cutoffs (defaults 75 / 60 / 45). Calls need tier A or B at/above call floor.</Bullet>
          <Bullet><b>auto_min_quality</b> — Lux autonomous paper floor (default 55, strict &gt;), independent of Sanyam’s advisory floor.</Bullet>
          <Bullet><b>min_rr</b> internal minimum R:R (default 2.0) and <b>swing_min_rr</b> swing minimum R:R (default 3.0), enforced on net P&amp;L after charges.</Bullet>
        </Card>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          <Card title="Confluence weights">
            <Bullet>All nine checks are editable: swing structure, internal structure, coloured candles, premium/discount, order block, fair value gap, equal highs/lows, MTF levels, R:R room.</Bullet>
            <Bullet>Default weights are 16 / 14 / 6 / 12 / 18 / 12 / 5 / 9 / 8 = 100. The score is normalised by the current total, so changing weights rescales the 0–100 score.</Bullet>
            <Bullet>Use <b>Reset weights</b> to restore defaults.</Bullet>
          </Card>
          <Card title="Structure, timing &amp; entry windows">
            <Bullet><b>timeframe</b> (default 5m), <b>htf</b> swing timeframe (default 15m), <b>internal_length</b> (2), <b>swing_length</b> (3), <b>atr_period</b> (14), <b>event_recent_bars</b> (4).</Bullet>
            <Bullet>Structure module switches: internal/swing structure, internal/swing BOS, internal/swing CHoCH.</Bullet>
            <Bullet><b>entry_windows</b> — add/remove/edit multiple IST start–end windows (default 09:25–15:20).</Bullet>
          </Card>
          <Card title="Order blocks, FVG &amp; liquidity">
            <Bullet><b>OB:</b> internal/swing order-block toggles, <b>swing_order_blocks_max</b> (3), <b>ob_filter</b> (ATR / cumulative mean range), <b>ob_atr_min</b> (0.35), <b>ob_mitigation</b> (high/low or close), <b>ob_max_age_bars</b> (60).</Bullet>
            <Bullet><b>FVG:</b> module on/off, <b>fvg_auto_threshold</b>, <b>fvg_atr_min</b> (0.20), <b>fvg_extend_bars</b> (1).</Bullet>
            <Bullet><b>Equal highs/lows:</b> module on/off, <b>equal_bar_confirm</b> (5), <b>equal_sensitivity</b> (0.15).</Bullet>
            <Bullet>Disabled modules count as neutral checks, so they do not sabotage the confluence score.</Bullet>
          </Card>
          <Card title="MTF, zones, geometry &amp; contract">
            <Bullet><b>MTF</b> module on/off and include checkboxes daily / weekly / monthly; <b>premium_discount</b> module on/off.</Bullet>
            <Bullet><b>mode</b> day/swing; <b>min_stop_atr</b> (0.35), <b>max_stop_atr</b> (2.6), <b>max_stop_points</b> (60).</Bullet>
            <Bullet><b>max_spread_pct</b> (1.5), <b>min_premium</b> (₹55), <b>delta_min</b> (0.45), <b>delta_max</b> (0.70), <b>target_expiry_itm_after</b> (13:00).</Bullet>
            <Bullet><b>Shared paper risk:</b> capital, budget, max loss/trade, daily max loss, max open positions, max lots (Lux), max trades/day, max consecutive losses.</Bullet>
          </Card>
        </div>
      </div>
    ),
  },
  {
    id: "replay",
    title: "Replay & Upstox token",
    subtitle: "Testing LuxAlgo SMC on historical sessions",
    icon: <RefreshCw size={14} />,
    body: (
      <div className="space-y-2.5">
        <GateRow n={1} title="Generate / save the read-only Upstox token">
          <Bullet>Open <b>Settings → Data &amp; Feed</b> and connect Upstox or paste a fresh access token.</Bullet>
          <Bullet>Token is read-only market data; it expires around <b>03:30 IST the next calendar day</b>.</Bullet>
          <Bullet>No real orders are ever placed.</Bullet>
        </GateRow>
        <GateRow n={2} title="Keep engine mode on LUXALGO SMC">
          <Bullet>Replay uses the active engine mode. With Lux active, the Replay tab runs the LuxAlgo SMC engine (AI disabled, 2R/3R, SMC setup names, Lux contract sizing).</Bullet>
          <Bullet>Switch to SANYAM to replay the original Sanyam engine; streams and history remain independent.</Bullet>
        </GateRow>
        <GateRow n={3} title="Run the replay">
          <Bullet>Open <b>Replay</b>; pick a date and click <b>Fetch &amp; run</b> (or Run replay if already imported).</Bullet>
          <Bullet>If the date is not imported, the app fetches Upstox 1m history using the saved token (Yahoo fallback for recent dates).</Bullet>
          <Bullet>Saved datasets can be replayed even without a new token.</Bullet>
          <Bullet>Replay decisions use the same causal snapshot, Lux gates, paper broker charges/slippage and square-off as live paper mode.</Bullet>
        </GateRow>
        <Card title="Replay summary interpretation" tone="amber">
          <Bullet>Every decision row — WAIT or BUY — is recorded in the decision tape.</Bullet>
          <Bullet>Capital, max loss/trade and daily loss limit fields still apply to Lux replay.</Bullet>
          <Bullet>AI audit is always OFF for Lux replay.</Bullet>
          <Bullet>Actual fills use next-minute quotes and full Indian F&amp;O charges.</Bullet>
        </Card>
      </div>
    ),
  },
];

export default function LuxGuideModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [active, setActive] = useState(SECTIONS[0].id);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  const idx = Math.max(0, SECTIONS.findIndex((s) => s.id === active));
  const section = SECTIONS[idx] || SECTIONS[0];
  const prev = idx > 0 ? SECTIONS[idx - 1] : null;
  const next = idx < SECTIONS.length - 1 ? SECTIONS[idx + 1] : null;

  return (
    <div
      className="fixed inset-0 z-[150] flex items-start justify-center bg-black/80 p-3 backdrop-blur-sm md:p-6 overflow-y-auto"
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className="w-full max-w-[1080px] overflow-hidden rounded-2xl border border-[#30323a] bg-[#0e0f12] text-zinc-100 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-[#30323a] bg-gradient-to-r from-[#17181c] via-[#12241f] to-[#0f1013] px-4 py-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#2f6f55] bg-[#12241f] text-[#6ee7b7] shrink-0">
              <BookOpen size={16} />
            </span>
            <div className="min-w-0">
              <div className="text-[13px] font-extrabold tracking-[0.12em] text-[#f4f4f5]">LUXALGO SMC — USER GUIDE</div>
              <div className="mt-0.5 text-[11px] text-[#a3a7b3]">
                Sorted manual: metrics → confluence → call gates → auto paper rules → replay
              </div>
            </div>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-1.5 text-[#a3a7b3] hover:bg-[#12273f] hover:text-white" aria-label="Close guide">
            <X size={17} />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-[250px_1fr] max-h-[calc(100vh-140px)] min-h-[420px]">
          <aside className="border-b border-[#30323a] md:border-b-0 md:border-r md:overflow-y-auto bg-[#0a0b0d] p-2">
            <div className="hidden md:block px-2 pb-1.5 pt-1 text-[10.5px] font-bold uppercase tracking-[0.13em] text-[#a3a7b3]">Manual contents</div>
            <div className="flex md:flex-col gap-1 overflow-x-auto md:overflow-visible pb-1 md:pb-0">
              {SECTIONS.map((s, i) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setActive(s.id)}
                  className={clsx(
                    "flex shrink-0 md:w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left transition-colors",
                    active === s.id ? "bg-[#163c30] text-[#a7f3d0] shadow-[inset_0_0_0_1px_rgba(56,189,248,0.25)]" : "text-[#c4c7cf] hover:bg-[#17181c] hover:text-white",
                  )}
                >
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md border border-[#30323a] bg-[#15161a] text-[10px] font-bold num text-[#6ee7b7]">
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[11.5px] font-semibold">{s.title}</span>
                    <span className="hidden md:block truncate text-[10px] text-[#a3a7b3]">{s.subtitle}</span>
                  </span>
                  <span className="hidden md:block text-[#6ee7b7]">{s.icon}</span>
                </button>
              ))}
            </div>
          </aside>

          <div className="flex min-h-0 flex-col">
            <div className="flex-1 overflow-y-auto overscroll-contain p-4">
              <div className="mb-3 flex items-start justify-between gap-3 border-b border-[#30323a] pb-3">
                <div>
                  <div className="text-[10.5px] font-bold uppercase tracking-[0.14em] text-[#6ee7b7]">
                    Section {String(idx + 1).padStart(2, "0")} / {String(SECTIONS.length).padStart(2, "0")}
                  </div>
                  <h2 className="mt-1 text-[19px] font-extrabold tracking-tight text-white">{section.title}</h2>
                  <p className="mt-1 text-[11.5px] text-[#a3a7b3]">{section.subtitle}</p>
                </div>
              </div>
              {section.body}
            </div>
            <div className="flex shrink-0 items-center justify-between gap-2 border-t border-[#30323a] bg-[#0a0b0d] px-4 py-2.5">
              <button
                type="button"
                disabled={!prev}
                onClick={() => prev && setActive(prev.id)}
                className="btn !py-1.5 !text-[11px] disabled:opacity-40"
              >
                ← {prev ? prev.title : "Start"}
              </button>
              <span className="hidden sm:flex items-center gap-1 text-[10.5px] text-[#a3a7b3]">
                <Info size={10} /> Paper-only decision support. Not investment advice.
              </span>
              <button
                type="button"
                disabled={!next}
                onClick={() => next && setActive(next.id)}
                className="btn btn-primary !py-1.5 !text-[11px] disabled:opacity-40"
              >
                {next ? next.title : "End"} →
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
