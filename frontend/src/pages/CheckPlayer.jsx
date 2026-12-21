import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import useAnalyze from "../hooks/useAnalyze.js";
import StepTracker from "../components/check/StepTracker.jsx";
import PlayerStatsPanel from "../components/check/PlayerStatsPanel.jsx";
import AnalysisPanel from "../components/check/AnalysisPanel.jsx";
import { DEFAULT_GAME_MODE, DEFAULT_PERSPECTIVE, DEFAULT_REGION } from "../utils/constants.js";

export default function CheckPlayer() {
  const location = useLocation();
  const navigate = useNavigate();
  const statsRef = useRef(null);
  const [actionError, setActionError] = useState(null);

  const {
    file,
    previewUrl,
    perspective,
    gameMode,
    region,
    stage,
    result,
    error,
    elapsed,
    currentStep,
    isBusy,
    isDownloading,
    setPerspective,
    setGameMode,
    setRegion,
    selectFile,
    analyze,
    reset,
    download,
    share,
  } = useAnalyze();

  useEffect(() => {
    const incoming = location.state && location.state.file;
    if (!incoming) {
      return;
    }
    if (selectFile(incoming)) {
      analyze(incoming);
    }
    navigate(location.pathname, { replace: true, state: null });
  }, []);

  const handleSelectFile = useCallback(
    (selected) => {
      setActionError(null);
      selectFile(selected);
    },
    [selectFile]
  );

  const handleAnalyze = useCallback(() => {
    setActionError(null);
    analyze();
  }, [analyze]);

  const handleOptions = useCallback(
    (field, value) => {
      if (field === "perspective") {
        setPerspective(value);
      } else if (field === "gameMode") {
        setGameMode(value);
      } else if (field === "region") {
        setRegion(value);
      }
    },
    [setPerspective, setGameMode, setRegion]
  );

  const handleDownload = useCallback(async () => {
    setActionError(null);
    const outcome = await download();
    if (!outcome.ok && outcome.error) {
      setActionError(outcome.error.message);
    }
  }, [download]);

  const handleShare = useCallback(() => share(), [share]);

  const handleCheckAnother = useCallback(() => {
    setActionError(null);
    reset();
    setGameMode(DEFAULT_GAME_MODE);
    setRegion(DEFAULT_REGION);
    setPerspective(DEFAULT_PERSPECTIVE);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [reset, setGameMode, setRegion, setPerspective]);

  const handleRetry = useCallback(() => {
    if (statsRef.current) {
      statsRef.current.openPicker();
    }
  }, []);

  const analysisError = stage === "error" ? error : null;
  const fileError = stage === "error" ? null : error;

  return (
    <div className="page check">
      <header className="check__head">
        <h1 className="check__title">
          <span className="check__slashes" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
          Check Player
        </h1>
        <p className="check__subtitle">Upload a BGMI stats screenshot to check for unusual patterns.</p>
      </header>

      <StepTracker currentStep={currentStep} />

      <div className="check__grid">
        <PlayerStatsPanel
          ref={statsRef}
          stats={result?.stats ?? analysisError?.partialStats}
          meta={result?.meta ?? { ratio_label: analysisError?.ratioLabel }}
          file={file}
          previewUrl={previewUrl}
          perspective={perspective}
          gameMode={gameMode}
          region={region}
          loading={isBusy}
          stage={stage}
          fileError={fileError}
          onSelectFile={handleSelectFile}
          onChangeOptions={handleOptions}
          onAnalyzeAgain={handleAnalyze}
        />
        <AnalysisPanel
          stage={stage}
          result={result}
          error={analysisError}
          elapsed={elapsed}
          onDownload={handleDownload}
          onShare={handleShare}
          onCheckAnother={handleCheckAnother}
          onRetry={handleRetry}
          onReview={(review) => analyze(null, review)}
          downloading={isDownloading}
          actionError={actionError}
        />
      </div>
    </div>
  );
}
