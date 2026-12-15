export const DEFAULT_ADVISORY_AUTO_MIN_QUALITY = 55;
const AUTO_TIERS = new Set(["A", "B", "C"]);
const MANUAL_ONLY_SETUPS = new Set(["scalp_ignition", "ignition_advisory"]);

export function isConfirmedEngineSignal(s: any): boolean {
  return !!s && s.confirmed !== false && s.call_tier !== "advisory";
}

/**
 * Mirrors backend/quant/quality_policy.py for fresh signals:
 * confirmed calls are auto-eligible; advisory calls are auto-eligible only
 * when quality > advisory_auto_min_quality (default 55) AND tier is A/B/C.
 * Early Momentum Ignition stays manual-only.
 *
 * Older persisted signals that predate the backend `auto_eligible` field are
 * not retroactively labelled auto-eligible — only confirmed calls qualify in
 * that fallback, so historical manual advisories stay honestly labelled.
 */
export function isAutoEligibleEngineSignal(s: any): boolean {
  if (!s || !String(s.action || "").startsWith("BUY")) return false;
  if (s.auto_eligible != null) return !!s.auto_eligible;
  if (isConfirmedEngineSignal(s)) return true;
  // Backend-computed field absent: keep legacy advisories manual-only rather
  // than rewriting their historical execution status.
  if (s.call_tier === "advisory" || s.confirmed === false) return false;
  const setup = s.setup || {};
  const setupId = String(setup.setup_id || s.setup_id || "");
  const style = String(setup.extra?.setup_style || "");
  if (MANUAL_ONLY_SETUPS.has(setupId) || MANUAL_ONLY_SETUPS.has(style)) return false;
  const rawQ = s.quality_score ?? s.raw_score;
  const q = Number(rawQ);
  if (rawQ == null || !Number.isFinite(q)) return false;
  const tier = String(s.quality_tier ?? s.confluence?.tier ?? "").toUpperCase();
  if (!AUTO_TIERS.has(tier)) return false;
  const rawMin = s.constraints?.advisory_auto_min_quality ?? s.advisory_auto_min_quality;
  const minQ = rawMin != null && Number.isFinite(Number(rawMin))
    ? Number(rawMin)
    : DEFAULT_ADVISORY_AUTO_MIN_QUALITY;
  return q > minQ;
}
