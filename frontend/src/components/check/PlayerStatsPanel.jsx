import { forwardRef, useCallback, useId, useImperativeHandle, useRef, useState } from "react";
import Button from "../common/Button.jsx";
import Panel from "../common/Panel.jsx";
import ScreenshotPreview from "./ScreenshotPreview.jsx";
import ModeRegionSelect, { SelectField } from "./ModeRegionSelect.jsx";
import { PERSPECTIVES, ULTIMATE_ROYALE } from "../../utils/constants.js";
import { formatKD, formatNumber, formatPercent } from "../../utils/formatters.js";

const DASH = formatNumber(null);

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "results", label: "Results" },
  { id: "statistics", label: "Statistics" },
];

const IMPUTED_LABELS = {
  wins: "Wins",
  top10: "Top 10",
  damage: "Damage",
  accuracy_pct: "Accuracy",
};

function RefreshIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
    >
      <path d="M20 12a8 8 0 1 1-2.7-6" />
      <path d="M20 3.5V9h-5.5" />
    </svg>
  );
}

function ratio(part, whole) {
  if (part === null || part === undefined || whole === null || whole === undefined) {
    return null;
  }
  const top = Number(part);
  const bottom = Number(whole);
  if (!Number.isFinite(top) || !Number.isFinite(bottom) || bottom <= 0) {
    return null;
  }
  return (top / bottom) * 100;
}

function extraStats(source) {
  return [
    { key: "accuracy", label: "Accuracy", value: formatPercent(source.accuracy_pct, 2) },
    { key: "assists", label: "Avg assists", value: formatNumber(source.avg_assists, 2) },
    { key: "peak", label: "Most finishes", value: formatNumber(source.most_finishes) },
  ];
}

function overviewTiles(stats, meta) {
  const source = stats || {};
  return [
    { key: "matches", label: "Matches", value: formatNumber(source.matches), accent: false },
    { key: "kd", label: `${meta?.ratio_label || "K/D"} Ratio`, value: formatKD(source.kd_ratio), accent: true },
    { key: "headshot", label: "Headshot %", value: formatPercent(source.headshot_pct, 2), accent: true },
    { key: "wins", label: "Wins", value: formatNumber(source.wins), accent: false },
    { key: "top10", label: "Top 10", value: formatNumber(source.top10), accent: false },
    { key: "damage", label: "Avg damage", value: formatNumber(source.damage, 1), accent: false },
    ...extraStats(source),
  ];
}

function derivedTiles(stats) {
  const source = stats || {};
  const tiles = [];
  const winRate = ratio(source.wins, source.matches);
  if (winRate !== null) {
    tiles.push({ key: "win-rate", label: "Win rate", value: formatPercent(winRate, 1), accent: true });
  }
  const topRate = ratio(source.top10, source.matches);
  if (topRate !== null) {
    tiles.push({ key: "top10-rate", label: "Top 10 rate", value: formatPercent(topRate, 1), accent: true });
  }
  const damage = source.damage === null || source.damage === undefined ? null : Number(source.damage);
  if (damage !== null && Number.isFinite(damage)) {
    tiles.push({ key: "damage-average", label: "Avg damage", value: formatNumber(damage, 1), accent: false });
  }
  return tiles;
}

function statisticRows(stats, meta) {
  const source = stats || {};
  const confidence =
    meta && meta.ocr_mean_confidence !== null && meta.ocr_mean_confidence !== undefined
      ? formatPercent(Number(meta.ocr_mean_confidence) * 100, 0)
      : DASH;
  let imputed = DASH;
  if (meta && Array.isArray(meta.imputed_fields)) {
    imputed = meta.imputed_fields.length
      ? meta.imputed_fields.map((field) => IMPUTED_LABELS[field] || field).join(", ")
      : "None";
  }
  return [
    { key: "matches", label: "Matches", value: formatNumber(source.matches) },
    { key: "kd", label: `${meta?.ratio_label || "K/D"} ratio`, value: formatNumber(source.kd_ratio, 2) },
    { key: "headshot", label: "Headshot %", value: formatPercent(source.headshot_pct, 2) },
    { key: "wins", label: "Wins", value: formatNumber(source.wins) },
    { key: "top10", label: "Top 10", value: formatNumber(source.top10) },
    { key: "damage", label: "Avg damage", value: formatNumber(source.damage, 1) },
    ...extraStats(source),
    meta?.reviewed
      ? { key: "source", label: "Stats source", value: "Manually reviewed" }
      : { key: "ocr", label: "OCR confidence", value: confidence },
    { key: "imputed", label: "Imputed fields", value: imputed },
  ];
}

function Tiles({ items }) {
  return (
    <dl className="tiles">
      {items.map((item) => (
        <div key={item.key} className="tile">
          <dt className="tile__label">{item.label}</dt>
          <dd className={item.accent ? "tile__value tile__value--accent" : "tile__value"}>{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function StatTable({ rows }) {
  return (
    <table className="stat-table">
      <caption className="sr-only">Parsed screenshot values</caption>
      <tbody>
        {rows.map((row) => (
          <tr key={row.key}>
            <th scope="row">{row.label}</th>
            <td>{row.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const PlayerStatsPanel = forwardRef(function PlayerStatsPanel(
  {
    stats = null,
    meta = null,
    previewUrl = null,
    file = null,
    perspective,
    gameMode,
    region,
    loading = false,
    stage = "idle",
    fileError = null,
    onSelectFile,
    onChangeOptions,
    onAnalyzeAgain,
  },
  ref
) {
  const baseId = useId();
  const dropRef = useRef(null);
  const tabRefs = useRef({});
  const [tab, setTab] = useState("overview");

  const hasResult = Boolean(stats);
  const panelId = `${baseId}-panel`;

  useImperativeHandle(
    ref,
    () => ({
      openPicker: () => {
        if (dropRef.current) {
          dropRef.current.openPicker();
        }
      },
    }),
    []
  );

  const emit = useCallback(
    (field, value) => {
      if (typeof onChangeOptions === "function") {
        onChangeOptions(field, value);
      }
    },
    [onChangeOptions]
  );

  const handlePerspective = useCallback((value) => emit("perspective", value), [emit]);

  const openPicker = useCallback(() => {
    if (dropRef.current) {
      dropRef.current.openPicker();
    }
  }, []);

  const handleAnalyze = useCallback(() => {
    if (typeof onAnalyzeAgain === "function") {
      onAnalyzeAgain();
    }
  }, [onAnalyzeAgain]);

  const handleTabKey = (event) => {
    const index = TABS.findIndex((item) => item.id === tab);
    let next = index;
    if (event.key === "ArrowDown" || event.key === "ArrowRight") {
      next = (index + 1) % TABS.length;
    } else if (event.key === "ArrowUp" || event.key === "ArrowLeft") {
      next = (index - 1 + TABS.length) % TABS.length;
    } else if (event.key === "Home") {
      next = 0;
    } else if (event.key === "End") {
      next = TABS.length - 1;
    } else {
      return;
    }
    event.preventDefault();
    const target = TABS[next].id;
    setTab(target);
    const node = tabRefs.current[target];
    if (node) {
      node.focus();
    }
  };

  let content;
  if (tab === "results") {
    const derived = derivedTiles(stats);
    content = derived.length ? (
      <Tiles items={derived} />
    ) : (
      <p className="stats-panel__note">
        {hasResult
          ? "Not enough data to work out more stats."
          : "Run an analysis to see win rate, top 10 rate and damage."}
      </p>
    );
  } else if (tab === "statistics") {
    content = <StatTable rows={statisticRows(stats, meta)} />;
  } else {
    content = <Tiles items={overviewTiles(stats, meta)} />;
  }

  const label = loading ? "Analyzing..." : stage === "review" || hasResult ? "Scan again" : "Analyze";

  return (
    <Panel title="Player stats" className="stats-panel">
      <ScreenshotPreview
        ref={dropRef}
        file={file}
        previewUrl={previewUrl}
        onReplace={onSelectFile}
        status={stage}
        error={fileError}
      />

      {hasResult && (
        <div className="stats-panel__top">
          <div className="tabs" role="tablist" aria-label="Stats view" onKeyDown={handleTabKey}>
            {TABS.map((item) => {
              const active = item.id === tab;
              return (
                <button key={item.id} ref={(node) => { tabRefs.current[item.id] = node; }}
                  type="button" role="tab" id={baseId + "-tab-" + item.id} aria-selected={active}
                  aria-controls={panelId} tabIndex={active ? 0 : -1} onClick={() => setTab(item.id)}>
                  {item.label}
                </button>
              );
            })}
          </div>
          <div role="tabpanel" id={panelId} aria-labelledby={baseId + "-tab-" + tab}>
            {content}
          </div>
        </div>
      )}

      <SelectField label="Perspective" value={perspective} options={PERSPECTIVES}
        formatOption={gameMode === ULTIMATE_ROYALE ? option => option.replace(/^Classic \((.+)\)$/, "$1") : undefined}
        onChange={handlePerspective} disabled={loading} />

      <ModeRegionSelect gameMode={gameMode} region={region} onChange={emit} disabled={loading} />

      <div className="stats-panel__actions">
        <Button variant="primary" icon={hasResult && <RefreshIcon />} loading={loading} disabled={!file} fullWidth onClick={handleAnalyze}>
          {label}
        </Button>
        {file && <Button variant="link" disabled={loading} onClick={openPicker}>
          Upload new screenshot
        </Button>}
      </div>
    </Panel>
  );
});

export default PlayerStatsPanel;
