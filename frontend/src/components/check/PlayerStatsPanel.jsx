import { forwardRef, useCallback, useId, useImperativeHandle, useRef, useState } from "react";
import Button from "../common/Button.jsx";
import Panel from "../common/Panel.jsx";
import ScreenshotPreview from "./ScreenshotPreview.jsx";
import ModeRegionSelect, { SelectField } from "./ModeRegionSelect.jsx";
import { AVATAR_IMAGE, PERSPECTIVES } from "../../utils/constants.js";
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

function TabChevron() {
  return (
    <svg
      className="tabs__chevron"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M9 5l7 7-7 7" />
    </svg>
  );
}

function HelmetFallback() {
  return (
    <svg className="avatar__fallback" viewBox="0 0 110 110" role="img" aria-label="Player avatar">
      <rect className="avatar__bg" width="110" height="110" />
      <path className="avatar__shoulders" d="M6 110 C8 86 30 76 55 76 C80 76 102 86 104 110 Z" />
      <path className="avatar__chin" d="M36 62 H80 L76 82 H40 Z" />
      <path className="avatar__helmet" d="M24 58 C24 30 38 14 56 14 C74 14 88 30 88 58 L88 64 L24 64 Z" />
      <rect className="avatar__visor" x="30" y="46" width="52" height="10" rx="3" />
    </svg>
  );
}

function Avatar() {
  const [failed, setFailed] = useState(false);

  return (
    <div className="avatar">
      {failed ? (
        <HelmetFallback />
      ) : (
        <img
          className="avatar__image"
          src={AVATAR_IMAGE}
          alt="Player avatar"
          draggable={false}
          onError={() => setFailed(true)}
        />
      )}
    </div>
  );
}

function GearStrip() {
  return (
    <div className="gear" aria-hidden="true">
      <svg className="gear__rifle" viewBox="0 0 170 56" focusable="false">
        <polygon className="gear__rifle-dark" points="2,20 30,18 30,32 11,41 2,35" />
        <rect className="gear__rifle-body" x="30" y="18" width="50" height="14" rx="2" />
        <rect className="gear__rifle-dark" x="44" y="12" width="20" height="6" rx="1.5" />
        <rect className="gear__rifle-accent" x="48" y="6" width="12" height="7" rx="2" />
        <rect className="gear__rifle-accent" x="80" y="19" width="46" height="12" rx="2" />
        <rect className="gear__rifle-body" x="126" y="23" width="34" height="4" />
        <rect className="gear__rifle-dark" x="160" y="21" width="7" height="8" rx="1" />
        <rect className="gear__rifle-dark" x="134" y="17" width="3" height="6" />
        <polygon className="gear__rifle-dark" points="54,32 68,32 71,48 59,52" />
        <polygon className="gear__rifle-dark" points="36,32 47,32 45,46 37,46" />
      </svg>
      <svg className="gear__medal" viewBox="0 0 48 48" focusable="false">
        <circle className="gear__medal-ring gear__medal-ring--gold" cx="24" cy="24" r="21" />
        <circle className="gear__medal-face gear__medal-face--gold" cx="24" cy="24" r="16" />
        <polygon
          className="gear__star"
          points="24,15 26.12,21.09 32.56,21.22 27.42,25.11 29.29,31.28 24,27.6 18.71,31.28 20.58,25.11 15.44,21.22 21.88,21.09"
        />
      </svg>
      <svg className="gear__medal" viewBox="0 0 48 48" focusable="false">
        <circle className="gear__medal-ring gear__medal-ring--silver" cx="24" cy="24" r="21" />
        <circle className="gear__medal-face gear__medal-face--silver" cx="24" cy="24" r="16" />
        <path
          className="gear__shield"
          d="M24 14 L33 17.5 V25 C33 30 29 33.5 24 35.5 C19 33.5 15 30 15 25 V17.5 Z"
        />
        <path className="gear__shield-mark" d="M24 19 V29 M19.5 24 H28.5" />
      </svg>
    </div>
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

function overviewTiles(stats, meta) {
  const source = stats || {};
  return [
    { key: "matches", label: "Matches", value: formatNumber(source.matches), accent: false },
    { key: "kd", label: `${meta?.ratio_label || "K/D"} Ratio`, value: formatKD(source.kd_ratio), accent: true },
    { key: "headshot", label: "Headshot %", value: formatPercent(source.headshot_pct, 1), accent: true },
    { key: "wins", label: "Wins", value: formatNumber(source.wins), accent: false },
    { key: "top10", label: "Top 10", value: formatNumber(source.top10), accent: false },
    { key: "damage", label: "Damage", value: formatNumber(source.damage, 1), accent: false },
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
    { key: "headshot", label: "Headshot %", value: formatPercent(source.headshot_pct, 1) },
    { key: "wins", label: "Wins", value: formatNumber(source.wins) },
    { key: "top10", label: "Top 10", value: formatNumber(source.top10) },
    { key: "damage", label: "Damage", value: formatNumber(source.damage, 1) },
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

  let label = "Analyze";
  if (loading) {
    label = "Analyzing...";
  } else if (stage === "error" && hasResult) {
    label = "Scan again";
  } else if (hasResult) {
    label = "Analyze again";
  }

  return (
    <Panel title="Player stats" className="stats-panel">
      <div className="stats-panel__top">
        <div className="stats-panel__side">
          <Avatar />
          <div className="tabs" role="tablist" aria-label="Stats view" aria-orientation="vertical" onKeyDown={handleTabKey}>
            {TABS.map((item) => {
              const active = item.id === tab;
              return (
                <button
                  key={item.id}
                  ref={(node) => {
                    tabRefs.current[item.id] = node;
                  }}
                  type="button"
                  role="tab"
                  id={`${baseId}-tab-${item.id}`}
                  aria-selected={active}
                  aria-controls={panelId}
                  tabIndex={active ? 0 : -1}
                  className={active ? "tabs__tab tabs__tab--active" : "tabs__tab"}
                  onClick={() => setTab(item.id)}
                >
                  <span>{item.label}</span>
                  {active ? <TabChevron /> : null}
                </button>
              );
            })}
          </div>
        </div>

        <div className="stats-panel__main">
          <div className="stats-panel__select">
            <SelectField
              label="Perspective"
              hideLabel
              compact
              value={perspective}
              options={PERSPECTIVES}
              onChange={handlePerspective}
              disabled={loading}
            />
          </div>
          <div className="stats-panel__heading">
            <h3 className="stats-panel__subtitle">Stats</h3>
            <span className="stats-panel__rule" aria-hidden="true" />
          </div>
          <div role="tabpanel" id={panelId} aria-labelledby={`${baseId}-tab-${tab}`} className="stats-panel__content">
            {content}
          </div>
          <GearStrip />
        </div>
      </div>

      <ScreenshotPreview
        ref={dropRef}
        file={file}
        previewUrl={previewUrl}
        onReplace={onSelectFile}
        status={stage}
        error={fileError}
      />

      <ModeRegionSelect gameMode={gameMode} region={region} onChange={emit} disabled={loading} />

      <div className="stats-panel__actions">
        <Button variant="primary" icon={<RefreshIcon />} loading={loading} disabled={!file} fullWidth onClick={handleAnalyze}>
          {label}
        </Button>
        <Button variant="link" disabled={loading} onClick={openPicker}>
          Upload new screenshot
        </Button>
      </div>
    </Panel>
  );
});

export default PlayerStatsPanel;
