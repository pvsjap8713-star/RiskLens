export interface DataStatus {
  versionId: string;
  startDate: string;
  dataThrough: string;
  endExclusive: string;
  provider: string;
  rowCount: number;
  changeCount: number;
  sha256: string;
  tickers: string[];
  displayNames: Record<string, string>;
  defaultWeights: Record<string, number>;
  sourceNote: string;
  minAssets: number;
  maxAssets: number;
  capacityNote?: string;
  portfolioValueInr: number;
  defaultRiskFreeRate: number;
  minReturns: number;
  rawDownloadedAt: string | null;
}

export interface SymbolEntry {
  symbol: string;
  name: string;
  type: string;
  asset_class: string;
}

export type PortfolioMode = "percent" | "amount";

export interface Holding {
  ticker: string;
  symbol: string;
  name: string;
  assetClass: string;
  weight: number;
  amountInr: number;
  shareOfRisk: number;
}

export interface ConcentrationMetrics {
  hhiWeight: number;
  effectiveNWeight: number | null;
  hhiRisk: number;
  effectiveNRisk: number | null;
  top1Weight: number;
  top3Weight: number;
  top5Weight: number;
  top10Weight: number;
  label: "Diversified" | "Moderate" | "Concentrated";
}

export interface AssetClassRow {
  assetClass: string;
  count: number;
  weight: number;
  amountInr: number;
  shareOfRisk: number;
}

export interface BenchmarkMetrics {
  label: string;
  ticker: string;
  disclaimer: string;
  startDate: string;
  endDate: string;
  matchedDays: number;
  portfolioAnnReturn: number | null;
  benchmarkAnnReturn: number | null;
  activeReturnAnn: number | null;
  portfolioAnnVolatility: number | null;
  benchmarkAnnVolatility: number | null;
  benchmarkMaxDrawdown: number | null;
  beta: number | null;
  correlation: number | null;
  trackingError: number | null;
  informationRatio: number | null;
  series: { date: string; portfolio: number; benchmark: number }[];
}

export interface ComparisonSummary {
  holdingCount: number;
  portfolioValueInr: number;
  totalReturn: number | null;
  annualisedReturn: number | null;
  annualisedVolatility: number | null;
  maxDrawdown: number | null;
  sharpe: number | null;
  sortino: number | null;
  calmar: number | null;
  var99: number | null;
  var99Inr: number | null;
  es99: number | null;
  es99Inr: number | null;
  var95: number | null;
  var95Inr: number | null;
  es95: number | null;
  es95Inr: number | null;
  var99Fhs: number | null;
  var99FhsInr: number | null;
  hhiWeight: number | null;
  effectiveNWeight: number | null;
  largestRiskContributor: string;
  largestRiskShare: number | null;
  beta: number | null;
  trackingError: number | null;
}

export interface ComparisonPayload {
  labelA: string;
  labelB: string;
  startDate: string;
  endDate: string;
  matchedDays: number;
  portfolioValueInr: number;
  riskFreeRate: number;
  portfolioA: ComparisonSummary;
  portfolioB: ComparisonSummary;
  deltaBMinusA: Record<string, number | null>;
  series: { date: string; portfolioA: number; portfolioB: number; benchmark?: number }[];
  insights: string[];
  holdingsA: { ticker: string; symbol: string; name: string; weight: number }[];
  holdingsB: { ticker: string; symbol: string; name: string; weight: number }[];
}

export interface CustomStressPayload {
  scenario: string;
  disclaimer: string;
  portfolioValueInr: number;
  portfolioReturn: number;
  portfolioInr: number;
  holdings: {
    ticker: string;
    symbol: string;
    name: string;
    assetClass: string;
    weight: number;
    shock: number;
    shockSource: string;
    contribution: number;
    impactInr: number;
  }[];
}

export interface PerformanceRow {
  ticker: string;
  name: string;
  isPortfolio: boolean;
  totalReturn: number;
  annualisedReturn: number;
  annualisedVolatility: number;
  maxDrawdown: number;
  drawdownPeak: string | null;
  drawdownTrough: string | null;
  drawdownRecovery: string | null;
  bestDay: number;
  worstDay: number;
}

export interface RiskContributionRow {
  ticker: string;
  name: string;
  assetClass: string;
  weight: number;
  amountInr: number;
  volatility: number;
  marginalContribution: number;
  riskContribution: number;
  shareOfRisk: number;
}

export interface LatestRiskRow {
  model: string;
  window: number;
  confidence: number;
  var: number;
  es: number;
  var_inr: number;
  es_inr: number;
}

export interface UncertaintyRow {
  confidence: number;
  window: number;
  expected_tail_days: number;
  days_in_es: number;
  var: number;
  var_low: number;
  var_high: number;
  es: number;
  es_low: number;
  es_high: number;
}

export interface ShapeRow {
  period: string;
  mean: number;
  volatility: number;
  skewness: number;
  excess_kurtosis: number;
  worst_day: number;
}

export interface WindowComparisonRow {
  confidence: number;
  model: string;
  window: number;
  average_var: number;
  lowest_var: number;
  highest_var: number;
  average_es: number;
  highest_es: number;
}

export interface CrisisRow {
  crisis: string;
  start: string;
  end: string;
  what_happened: string;
  trading_days: number;
  portfolio_return: number;
  deepest_fall: number;
  worst_day_return: number;
  worst_day: string;
}

export interface ScenarioRow {
  scenario: string;
  portfolioReturn: number;
  portfolioInr: number;
  contributions: Record<string, number>;
  assumptions: Record<string, number>;
  truncated?: boolean;
}

export interface RegimeRow {
  regime: string;
  days: number;
  share_of_days: number;
  daily_volatility: number;
  average_return: number;
  worst_day: number;
  best_day: number;
  share_of_days_losing_2_percent: number;
  average_correlation: number | null;
}

export interface PortfolioPayload {
  meta: {
    versionId: string;
    dataThrough: string;
    firstDate: string;
    tradingDays: number;
    provider: string;
    isDefaultPortfolio: boolean;
    mode: PortfolioMode;
    holdingCount: number;
    portfolioValueInr: number;
    riskFreeRate: number;
    costBps: number;
    ewmaLambda: number;
    models: string[];
    windows: number[];
    confidenceLevels: number[];
    topChartTickers: string[];
    warnings: string[];
    dataNotes: string[];
    dataQualitySummary: Record<string, string | number | null>[];
    customAssetLog: Record<string, string | number | null>[];
  };
  holdings: Holding[];
  concentration: ConcentrationMetrics;
  assetClassBreakdown?: AssetClassRow[];
  benchmark?: BenchmarkMetrics | null;
  takeaways?: string[];
  headline: {
    annualisedReturn: number;
    totalReturn: number;
    annualisedVolatility: number;
    maxDrawdown: number;
    drawdownPeak: string | null;
    drawdownTrough: string | null;
    drawdownRecovery: string | null;
    var99Historical: number;
    var99HistoricalInr: number;
    es99Historical: number;
    es99HistoricalInr: number;
    var95Historical: number;
    var95HistoricalInr: number;
    es95Historical: number;
    es95HistoricalInr: number;
    var99Fhs: number;
    var99FhsInr: number;
    es99Fhs: number;
    es99FhsInr: number;
    var95Fhs: number;
    var95FhsInr: number;
    es95Fhs: number;
    es95FhsInr: number;
    largestRiskContributor: string;
    largestRiskShare: number;
    sharpe: number | null;
    sortino: number | null;
    calmar: number | null;
  };
  performance: PerformanceRow[];
  riskContributions: RiskContributionRow[];
  buyAndHoldSummary: Record<string, string | number | null>[];
  wealthSeries: Record<string, string | number>[];
  correlation: {
    tickers: string[];
    labels: string[];
    matrix: number[][];
    isTruncated?: boolean;
    fullCount?: number;
  };
  covariance: {
    tickers: string[];
    labels: string[];
    matrix: number[][];
    isTruncated?: boolean;
    fullCount?: number;
  };
  risk: {
    latest: LatestRiskRow[];
    windowComparison: WindowComparisonRow[];
    uncertainty: UncertaintyRow[];
    shape: ShapeRow[];
    histogram: { binStart: number; binEnd: number; midPct: number; actual: number; normalExpected: number }[];
    rolling: Record<string, Record<string, string | number | null>[]>;
  };
  stress: {
    crises: CrisisRow[];
    crisisContributions: Record<string, string | number | null>[];
    crisisPaths: Record<string, { date: string; value: number }[]>;
    scenarios: ScenarioRow[];
    regimes: RegimeRow[];
    regimeThreshold: number;
    regimeCorrelations: Record<string, { labels: string[]; matrix: number[][] }>;
  };
  disclosures: {
    assumptions: string[];
    limitations: string[];
    notBacktested: string;
    generalLimitations: string[];
    scenarioLimitations: string[];
  };
}

export interface BacktestResultRow {
  model: string;
  window: number;
  confidence: number;
  days: number;
  first_date: string;
  last_date: string;
  expected: number;
  exceptions: number;
  rate: number;
  kupiec_lr: number;
  kupiec_p: number;
  binomial_p?: number;
  pairs: number;
  rate_after_quiet_day: number | null;
  rate_after_exception: number | null;
  independence_p: number | null;
  independence_p_simulated: number | null;
  conditional_p: number | null;
  conditional_p_simulated: number | null;
}

export interface BaselRow {
  model: string;
  days: number;
  first_date: string;
  last_date: string;
  exceptions: number;
  zone: string;
  multiplier: number | null;
}

export interface EsBacktestRow {
  model: string;
  window: number;
  confidence: number;
  exceptions: number;
  mean_loss_over_es: number | null;
  max_loss_over_es: number | null;
  z1: number | null;
  z2: number | null;
  normal_ref_5pct: number;
}

export interface BacktestPayload {
  label: string;
  isBaseline: boolean;
  window: number;
  significance: number;
  weights: Record<string, number>;
  portfolioValueInr: number;
  results: BacktestResultRow[];
  basel: BaselRow[];
  esBacktest: EsBacktestRow[];
  yearly: Record<string, Record<string, number | string>[]>;
  power: Record<string, number>[];
  timelines: Record<string, Record<string, string | number | boolean | null>[]>;
}

export interface CleaningLogEntry {
  date: string | null;
  ticker: string | null;
  issue: string | null;
  raw_price: number | null;
  clean_price: number | null;
  treatment: string | null;
  reason: string | null;
  source: string | null;
}

export interface FrontierPoint {
  label?: string;
  expectedReturn: number;
  volatility: number;
  sharpe: number | null;
  hhi: number;
  effectiveN: number | null;
  largestHolding: string;
  largestWeight: number;
  weights: Record<string, number>;
}

export interface FrontierAssetPoint {
  ticker: string;
  symbol: string;
  name: string;
  expectedReturn: number;
  volatility: number;
  sharpe: number | null;
  activeWeight: number;
}

export interface FrontierPayload {
  startDate: string;
  endDate: string;
  tradingDays: number;
  holdingCount: number;
  riskFreeRate: number;
  maxWeight: number;
  daysPerYear: number;
  returnConvention: string;
  disclaimer: string;
  maxSharpeNote: string | null;
  active: FrontierPoint;
  minVariance: FrontierPoint;
  maxSharpe: FrontierPoint | null;
  frontier: FrontierPoint[];
  capitalAllocationLine: { volatility: number; expectedReturn: number }[];
  assets: FrontierAssetPoint[];
  randomCloud: { expectedReturn: number; volatility: number; sharpe: number }[];
}

export type TabId = "overview" | "performance" | "var-es" | "frontier" | "stress" | "compare" | "backtest" | "method";
